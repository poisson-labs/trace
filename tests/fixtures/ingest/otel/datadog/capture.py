"""The spans an app sends to Datadog LLM Observability's OpenTelemetry intake, written to a file
instead: the OpenAI instrumentation Datadog's docs list (``opentelemetry-instrumentation-openai-v2``),
on the latest GenAI conventions, and a second time with its successor
(``opentelemetry-instrumentation-genai-openai``). No Datadog agent, account or key is involved.

    python capture.py [primary] [content-off] [genai-openai]

The two instrumentations need two virtualenvs: ``requirements.txt`` (for ``primary`` and
``content-off``) holds openai 2.x and ``opentelemetry-util-genai`` 1.1b0, because
``opentelemetry-instrumentation-openai-v2`` 2.4b0 imports ``httpx``, which openai 3 no longer
uses, and a module that ``opentelemetry-util-genai`` 1.2b0 renamed;
``requirements-genai-openai.txt`` (for ``genai-openai``) holds openai 3. Writes, each version in
its own file:

- ``old.jsonl``, ``new.jsonl``: openai-v2 with ``OTEL_SEMCONV_STABILITY_OPT_IN=gen_ai_latest_experimental``
  and message content captured on the spans (``span_only``);
- ``content-off-old.jsonl``, ``content-off-new.jsonl``: the same with content capture left off,
  the instrumentation's default;
- ``genai-openai-old.jsonl``, ``genai-openai-new.jsonl``: the successor, content on the spans;
- ``*-logs.jsonl`` beside each: the log records, here the harness's ``gen_ai.evaluation.result``.

The model calls go to the stand-in on 127.0.0.1. The OpenAI instrumentations trace model calls
only, so the harness opens an ``execute_tool`` span for each tool call, as the conventions tell an
application to.
"""

from __future__ import annotations

import importlib.util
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

LATEST = {"OTEL_SEMCONV_STABILITY_OPT_IN": "gen_ai_latest_experimental"}
RUNS = {
    "primary": {**LATEST, "OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT": "span_only"},
    "content-off": {**LATEST},
    "genai-openai": {"OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT": "span_only"},
}
PREFIX = {"primary": "", "content-off": "content-off-", "genai-openai": "genai-openai-"}


def child(run: str, key: str) -> None:
    from openai import OpenAI

    version = task.VERSIONS[key]
    spans, logs = HERE / f"{PREFIX[run]}{key}.jsonl", HERE / f"{PREFIX[run]}{key}-logs.jsonl"
    task.fresh(spans, logs)
    tracer_provider, logger_provider = task.providers(version, spans, logs)
    if run == "genai-openai":
        from opentelemetry.instrumentation.genai.openai import OpenAIInstrumentor
    else:
        from opentelemetry.instrumentation.openai_v2 import OpenAIInstrumentor
    OpenAIInstrumentor().instrument()
    server = stand_in.StandIn(version).start()
    client = OpenAI(base_url=server.base_url, api_key=task.API_KEY, max_retries=0)
    content = run != "content-off"

    def agent(case: str) -> str | None:
        return task.openai_agent(client, case, version, lambda name, args, call: task.genai_tool(name, args, call, content))

    task.run(version, agent, task.plain_root, task.plain_mark, task.genai_evaluation)
    tracer_provider.shutdown()
    logger_provider.shutdown()
    server.stop()


if __name__ == "__main__":
    task.capture(__file__, RUNS, child)
