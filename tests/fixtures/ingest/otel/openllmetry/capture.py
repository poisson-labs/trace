"""An app traced with OpenLLMetry (Traceloop's SDK): ``Traceloop.init`` with the harness's span
processors in place of an exporter to Traceloop, so nothing leaves the machine; the case's root is
OpenLLMetry's ``@workflow``, each tool OpenLLMetry's ``@tool``, and the OpenAI instrumentation it
bundles traces the model calls. Content is traced (``TRACELOOP_TRACE_CONTENT=true``); Traceloop's
own usage telemetry is off.

    python capture.py [primary] [v0.47]

``primary`` runs in a virtualenv holding ``requirements.txt`` (traceloop-sdk 0.63.1) and writes
``old.jsonl``, ``new.jsonl`` and ``*-logs.jsonl`` (the harness's ``gen_ai.evaluation.result``
records). ``v0.47`` runs in one holding ``requirements-v0.47.txt`` (traceloop-sdk 0.47.5, which
writes the indexed ``gen_ai.prompt.N`` spelling) and writes ``v0.47-old.jsonl``,
``v0.47-new.jsonl`` and their logs. Its OpenAI instrumentation imports ``opentelemetry._events``,
which the OpenTelemetry API dropped after 1.43.0, so that virtualenv holds OpenTelemetry 1.43.0,
and openai 2, because traceloop-sdk 0.47.5 imports ``httpx`` without declaring it. The JSON file
exporter has no release that installs beside 1.43.0, so the ``v0.47`` run sends its spans over
OTLP/HTTP to a Collector (``../collector-file.yaml``, the binary named by ``OTELCOL``), whose file
exporter writes the same OTLP JSON Lines.
"""

from __future__ import annotations

import importlib.util
from collections.abc import Callable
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

ENV = {"TRACELOOP_TRACE_CONTENT": "true", "TRACELOOP_TELEMETRY": "false"}
RUNS = {"primary": ENV, "v0.47": ENV}
PREFIX = {"primary": "", "v0.47": "v0.47-"}


def child(run: str, key: str) -> None:
    version = task.VERSIONS[key]
    spans, logs = HERE / f"{PREFIX[run]}{key}.jsonl", HERE / f"{PREFIX[run]}{key}-logs.jsonl"
    task.fresh(spans, logs)
    if run == "primary":
        traced(version, spans, logs)
        return
    port = task.free_port()
    env = {"OTELCOL_PORT": str(port), "OTELCOL_FILE": str(spans), "OTELCOL_LOGS_FILE": str(logs)}
    with task.collector(HERE.parent / "collector-file.yaml", env, [port]):
        traced(version, None, None, port)


def traced(version: str, spans: Path | None, logs: Path | None, port: int | None = None) -> None:
    from openai import OpenAI
    from opentelemetry import _logs, trace
    from opentelemetry.processor.baggage import ALLOW_ALL_BAGGAGE_KEYS, BaggageSpanProcessor
    from opentelemetry.sdk.trace.export import BatchSpanProcessor
    from traceloop.sdk import Traceloop
    from traceloop.sdk.decorators import tool, workflow

    if port is None:
        from opentelemetry.exporter.otlp.json.file import FileSpanExporter

        span_exporter = FileSpanExporter(spans)
        logger_provider = task.logger_provider_for(version, logs)
    else:
        from opentelemetry.exporter.otlp.proto.http._log_exporter import OTLPLogExporter
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter

        span_exporter = OTLPSpanExporter(endpoint=f"http://127.0.0.1:{port}/v1/traces")
        logger_provider = task.logger_provider_for(version, log_exporter=OTLPLogExporter(endpoint=f"http://127.0.0.1:{port}/v1/logs"))
    _logs.set_logger_provider(logger_provider)
    Traceloop.init(app_name=task.SERVICE, telemetry_enabled=False, disable_batch=False,
                   processor=[BaggageSpanProcessor(ALLOW_ALL_BAGGAGE_KEYS), BatchSpanProcessor(span_exporter)],
                   resource_attributes={"service.name": task.SERVICE, "service.version": version})
    server = stand_in.StandIn(version).start()
    client = OpenAI(base_url=server.base_url, api_key=task.API_KEY, max_retries=0)

    @tool(name="check_stock")
    def check_stock(item: str, note: str) -> str:
        return task.FUNCTIONS["check_stock"](item=item, note=note)

    @tool(name="search_docs")
    def search_docs(query: str) -> str:
        return task.FUNCTIONS["search_docs"](query=query)

    tools = {"check_stock": check_stock, "search_docs": search_docs}

    def agent(case: str) -> str | None:
        return task.openai_agent(client, case, version, lambda name, args, call: tools[name](**args))

    def root(case: str, body: Callable[[], str | None]) -> str | None:
        @workflow(name="run_case")
        def run_case(question: str) -> str | None:
            return body()

        return run_case(task.prompt(case))

    task.run(version, agent, root, task.plain_mark,
             lambda label, score: task.genai_evaluation(label, score, logger_provider))
    provider = trace.get_tracer_provider()
    provider.force_flush()  # type: ignore[attr-defined]
    provider.shutdown()  # type: ignore[attr-defined]
    logger_provider.shutdown()
    server.stop()


if __name__ == "__main__":
    task.capture(__file__, RUNS, child)
