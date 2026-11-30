"""An app traced for Arize Phoenix: ``phoenix.otel.register`` (sending OTLP to a local
``phoenix serve``, one Phoenix project a version), ``openinference-instrumentation-openai`` over the
task's OpenAI client, the case's root OpenInference's ``chain`` decorator (carrying the case's
evaluation as an ``evaluations`` entry) and each tool OpenInference's ``tool`` decorator. The same
spans are written to a file beside the export to Phoenix. Then Phoenix's own export of each
project is saved.

    WORK=/a/scratch/folder python capture.py

Run in a virtualenv holding ``requirements.txt``. Phoenix runs on 127.0.0.1 with its working folder
in ``WORK`` and its telemetry off; no account, no key. Writes:

- ``old.jsonl``, ``new.jsonl``: the app's OpenInference spans, as OTLP JSON Lines;
- ``otlpv1-old.json``, ``otlpv1-new.json``: the answers of
  ``GET /v1/projects/{project}/spans/otlpv1?limit=1000`` from the local Phoenix, as received.
"""

from __future__ import annotations

import importlib.util
from collections.abc import Callable
import json
import os
import subprocess
import sys
import time
import urllib.request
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

PROJECT = "stock-desk-{key}"


def child(key: str) -> None:
    from openai import OpenAI
    from opentelemetry.exporter.otlp.json.file import FileSpanExporter
    from opentelemetry.processor.baggage import ALLOW_ALL_BAGGAGE_KEYS, BaggageSpanProcessor
    from opentelemetry.sdk.trace.export import BatchSpanProcessor
    from openinference.instrumentation.openai import OpenAIInstrumentor
    from phoenix.otel import HTTPSpanExporter, register

    version = task.VERSIONS[key]
    spans = HERE / f"{key}.jsonl"
    task.fresh(spans)
    endpoint = f"http://127.0.0.1:{os.environ['PHOENIX_PORT']}/v1/traces"
    tracer_provider = register(endpoint=endpoint, project_name=PROJECT.format(key=key), batch=True,
                               protocol="http/protobuf")
    # the first processor added replaces the one register made, so Phoenix's exporter is added again
    tracer_provider.add_span_processor(BaggageSpanProcessor(ALLOW_ALL_BAGGAGE_KEYS))
    tracer_provider.add_span_processor(BatchSpanProcessor(HTTPSpanExporter(endpoint=endpoint)))
    tracer_provider.add_span_processor(BatchSpanProcessor(FileSpanExporter(spans)))
    OpenAIInstrumentor().instrument(tracer_provider=tracer_provider)
    tracer = tracer_provider.get_tracer("stock-desk")
    server = stand_in.StandIn(version).start()
    client = OpenAI(base_url=server.base_url, api_key=task.API_KEY, max_retries=0)

    @tracer.tool(name="check_stock")
    def check_stock(item: str, note: str) -> str:
        return task.FUNCTIONS["check_stock"](item=item, note=note)

    @tracer.tool(name="search_docs")
    def search_docs(query: str) -> str:
        return task.FUNCTIONS["search_docs"](query=query)

    tools = {"check_stock": check_stock, "search_docs": search_docs}

    def agent(case: str) -> str | None:
        return task.openai_agent(client, case, version, lambda name, args, call: tools[name](**args))

    def root(case: str, body: Callable[[], str | None]) -> str | None:
        @tracer.chain(name="run_case")
        def run_case(question: str) -> str | None:
            return body()

        return run_case(task.prompt(case))

    task.run(version, agent, root, task.plain_mark, task.openinference_evaluation(task.plain_mark))
    tracer_provider.shutdown()
    server.stop()


def export(port: str, key: str, expected: int) -> None:
    """Phoenix's ``otlpv1`` answer for a version's project, once it holds every span written."""
    url = f"http://127.0.0.1:{port}/v1/projects/{PROJECT.format(key=key)}/spans/otlpv1?limit=1000"
    for _ in range(120):
        try:
            body = urllib.request.urlopen(url, timeout=30).read()
        except OSError:
            body = b""
        if body and len(json.loads(body)["data"]) >= expected:
            (HERE / f"otlpv1-{key}.json").write_bytes(body)
            return
        time.sleep(1)
    raise RuntimeError(f"Phoenix did not hold the {expected} spans of {key}")


def spans_in(path: Path) -> int:
    return sum(len(scope["spans"]) for line in path.read_text().splitlines() if line.strip()
               for resource in json.loads(line)["resourceSpans"] for scope in resource["scopeSpans"])


def main() -> None:
    if len(sys.argv) == 3 and sys.argv[1] == "--child":
        child(sys.argv[2])
        return
    work = Path(os.environ["WORK"])
    work.mkdir(parents=True, exist_ok=True)
    port, grpc_port = task.free_port(), task.free_port()
    env = {**os.environ, "PHOENIX_WORKING_DIR": str(work), "PHOENIX_HOST": "127.0.0.1", "PHOENIX_PORT": str(port),
           "PHOENIX_GRPC_PORT": str(grpc_port), "PHOENIX_TELEMETRY_ENABLED": "false"}
    phoenix = subprocess.Popen([sys.executable, "-m", "phoenix.server.main", "serve"], env=env,
                               stdout=subprocess.DEVNULL, stderr=open(work / "phoenix.log", "w"))
    try:
        for _ in range(600):
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{port}/healthz", timeout=5)
                break
            except OSError:
                time.sleep(0.5)
        else:
            raise RuntimeError("Phoenix did not start")
        for key in ("old", "new"):
            print(key, flush=True)
            subprocess.run([sys.executable, __file__, "--child", key], check=True,
                           env={**env, "OTEL_SERVICE_NAME": task.SERVICE,
                                "OTEL_RESOURCE_ATTRIBUTES": f"service.version={task.VERSIONS[key]}"})
        for key in ("old", "new"):
            export(str(port), key, spans_in(HERE / f"{key}.jsonl"))
    finally:
        phoenix.terminate()
        phoenix.wait(timeout=120)


if __name__ == "__main__":
    main()
