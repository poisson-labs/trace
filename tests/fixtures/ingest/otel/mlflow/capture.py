"""An app traced with MLflow and exported over OTLP: ``mlflow-tracing`` with
``mlflow.openai.autolog()`` over the task's OpenAI client, each case's root an ``@mlflow.trace``
function, each tool an ``@mlflow.trace(span_type="TOOL")`` one. MLflow sends its spans with its own
OTLP exporter (``OTEL_EXPORTER_OTLP_TRACES_ENDPOINT``, ``http/protobuf``) to a Collector on loopback
(``../collector-file.yaml``, the binary named by ``OTELCOL``), one Collector and one file a run. No
tracking server is used, and MLflow's telemetry is off.

    OTELCOL=/path/to/otelcol-contrib python capture.py [genai] [native]

Run in a virtualenv holding ``requirements.txt``. Writes:

- ``old.jsonl``, ``new.jsonl``: MLflow's GenAI mode (``MLFLOW_ENABLE_OTEL_GENAI_SEMCONV=true``);
- ``native-old.jsonl``, ``native-new.jsonl``: MLflow's default ``mlflow.*`` attributes;
- ``*-logs.jsonl`` beside each: the harness's ``gen_ai.evaluation.result`` records, through the
  same Collector.

``MLFLOW_USE_DEFAULT_TRACER_PROVIDER=false`` has MLflow add its exporter to the global tracer
provider the harness sets (with the baggage span processor) rather than make its own. The harness
sets its root's attributes through the OpenTelemetry API, which writes them as given; MLflow's own
``span.set_attribute`` would write each value JSON-encoded.
"""

from __future__ import annotations

import importlib.util
from collections.abc import Callable
import os
import sys
from pathlib import Path
from types import ModuleType

HERE = Path(__file__).resolve().parent


def _load(name: str) -> ModuleType:
    """``task.py`` or ``stand_in.py``, loaded from the folder above by its path: putting that folder
    on sys.path would let the capture folders (``logfire/``, ``mlflow/``, …) pass for packages."""
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, HERE.parent / f"{name}.py")
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    return sys.modules[name]


task = _load("task")
stand_in = _load("stand_in")

BASE = {"MLFLOW_DISABLE_TELEMETRY": "true", "MLFLOW_USE_DEFAULT_TRACER_PROVIDER": "false",
        "OTEL_EXPORTER_OTLP_TRACES_PROTOCOL": "http/protobuf"}
RUNS = {"genai": {**BASE, "MLFLOW_ENABLE_OTEL_GENAI_SEMCONV": "true"}, "native": BASE}
PREFIX = {"genai": "", "native": "native-"}


def child(run: str, key: str) -> None:
    version = task.VERSIONS[key]
    spans, logs = HERE / f"{PREFIX[run]}{key}.jsonl", HERE / f"{PREFIX[run]}{key}-logs.jsonl"
    task.fresh(spans, logs)
    port = task.free_port()
    os.environ["OTEL_EXPORTER_OTLP_TRACES_ENDPOINT"] = f"http://127.0.0.1:{port}/v1/traces"
    env = {"OTELCOL_PORT": str(port), "OTELCOL_FILE": str(spans), "OTELCOL_LOGS_FILE": str(logs)}
    with task.collector(HERE.parent / "collector-file.yaml", env, [port]):
        traced(version, port)


def traced(version: str, port: int) -> None:
    from opentelemetry import _logs, trace
    from opentelemetry.exporter.otlp.proto.http._log_exporter import OTLPLogExporter
    from opentelemetry.processor.baggage import ALLOW_ALL_BAGGAGE_KEYS, BaggageSpanProcessor
    from opentelemetry.sdk.trace import TracerProvider

    # the global provider, set before MLflow is imported, which adds its OTLP exporter to it
    provider = TracerProvider(resource=task.resource(version))
    provider.add_span_processor(BaggageSpanProcessor(ALLOW_ALL_BAGGAGE_KEYS))
    trace.set_tracer_provider(provider)
    logger_provider = task.logger_provider_for(
        version, log_exporter=OTLPLogExporter(endpoint=f"http://127.0.0.1:{port}/v1/logs"))
    _logs.set_logger_provider(logger_provider)

    import mlflow
    from openai import OpenAI

    mlflow.openai.autolog()
    server = stand_in.StandIn(version).start()
    client = OpenAI(base_url=server.base_url, api_key=task.API_KEY, max_retries=0)

    @mlflow.trace(name="check_stock", span_type="TOOL")
    def check_stock(item: str, note: str) -> str:
        return task.FUNCTIONS["check_stock"](item=item, note=note)

    @mlflow.trace(name="search_docs", span_type="TOOL")
    def search_docs(query: str) -> str:
        return task.FUNCTIONS["search_docs"](query=query)

    tools = {"check_stock": check_stock, "search_docs": search_docs}

    def agent(case: str) -> str | None:
        return task.openai_agent(client, case, version, lambda name, args, call: tools[name](**args))

    def root(case: str, body: Callable[[], str | None]) -> str | None:
        @mlflow.trace(name="run_case")
        def run_case(question: str) -> str | None:
            return body()

        return run_case(task.prompt(case))

    task.run(version, agent, root, task.plain_mark, task.genai_evaluation)
    trace.get_tracer_provider().shutdown()  # type: ignore[attr-defined]
    logger_provider.shutdown()
    server.stop()


if __name__ == "__main__":
    task.capture(__file__, RUNS, child)
