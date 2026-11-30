"""The files an OpenTelemetry Collector writes: the task run with the datadog capture's
instrumentation (``opentelemetry-instrumentation-openai-v2``, latest GenAI conventions, content on
the spans), sent over OTLP/HTTP to ``otelcol-contrib`` on loopback, whose ``file`` exporters write:

- ``traces.jsonl``: both versions' spans, and the log records (the evaluation results) in the same
  file, one exporter serving both pipelines;
- ``traces.binpb``: the same spans, ``format: proto`` (a 4-byte big-endian length before each message);
- ``traces.jsonl.zst``: the same spans, ``compression: zstd`` in the exporter's default framing;
- ``native.jsonl.zst``: the same spans, forwarded to a second Collector started with the feature gate
  ``exporter.file.nativeCompression``, which writes one Zstandard stream;
- ``rotated/``: one longer run of the old version (18 repeats) through an exporter that rotates at 1 MB.

    OTELCOL=/path/to/otelcol-contrib python capture.py

Run in a virtualenv holding ``requirements.txt``. The Collector's configs are ``../collector.yaml``
and ``../collector-native.yaml``.
"""

from __future__ import annotations

import importlib.util
import os
import subprocess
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

ENV = {"OTEL_SEMCONV_STABILITY_OPT_IN": "gen_ai_latest_experimental",
       "OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT": "span_only"}
ROTATED_REPEATS = 18


def child(run: str, key: str) -> None:
    from openai import OpenAI
    from opentelemetry.exporter.otlp.proto.http._log_exporter import OTLPLogExporter
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    from opentelemetry.instrumentation.openai_v2 import OpenAIInstrumentor

    version = task.VERSIONS[key]
    port = os.environ["CAPTURE_OTLP_PORT"]
    spans = OTLPSpanExporter(endpoint=f"http://127.0.0.1:{port}/v1/traces")
    logs = OTLPLogExporter(endpoint=f"http://127.0.0.1:{port}/v1/logs") if run == "both" else None
    tracer_provider, logger_provider = task.providers(version, span_exporter=spans, log_exporter=logs)
    OpenAIInstrumentor().instrument()
    server = stand_in.StandIn(version).start()
    client = OpenAI(base_url=server.base_url, api_key=task.API_KEY, max_retries=0)

    def agent(case: str) -> str | None:
        return task.openai_agent(client, case, version, lambda name, args, call: task.genai_tool(name, args, call, True))

    repeats = ROTATED_REPEATS if run == "rotated" else task.REPEATS
    task.run(version, agent, task.plain_root, task.plain_mark,
             task.genai_evaluation if logger_provider is not None else None, repeats=repeats)
    tracer_provider.shutdown()
    if logger_provider is not None:
        logger_provider.shutdown()
    server.stop()


def main() -> None:
    if len(sys.argv) == 4 and sys.argv[1] == "--child":
        child(sys.argv[2], sys.argv[3])
        return
    rotated = HERE / "rotated"
    rotated.mkdir(exist_ok=True)
    task.fresh(*(HERE / name for name in ("traces.jsonl", "traces.binpb", "traces.jsonl.zst", "native.jsonl.zst")),
               *rotated.iterdir())
    port, rotated_port, native_port = task.free_port(), task.free_port(), task.free_port()
    env = {"OTELCOL_OUT": str(HERE), "OTELCOL_PORT": str(port), "OTELCOL_ROTATED_PORT": str(rotated_port),
           "OTELCOL_NATIVE_PORT": str(native_port)}
    with task.collector(HERE.parent / "collector-native.yaml", env, [native_port], gates="exporter.file.nativeCompression"):
        with task.collector(HERE.parent / "collector.yaml", env, [port, rotated_port]):
            for run, key, to in (("both", "old", port), ("both", "new", port), ("rotated", "old", rotated_port)):
                print(f"{run} {key}", flush=True)
                subprocess.run([sys.executable, __file__, "--child", run, key], check=True,
                               env={**os.environ, **ENV, "CAPTURE_OTLP_PORT": str(to), "OTEL_SERVICE_NAME": task.SERVICE,
                                    "OTEL_RESOURCE_ATTRIBUTES": f"service.version={task.VERSIONS[key]}"})


if __name__ == "__main__":
    main()
