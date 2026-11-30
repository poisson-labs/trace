"""Pydantic AI traced by Logfire, kept local: ``logfire.configure(send_to_logfire=False)`` with the
harness's processors (the baggage processor, and the OTLP JSON file exporters) added to Logfire's
own providers, ``logfire.instrument_pydantic_ai()`` (Pydantic AI's instrumentation, its default
version) and ``logfire.instrument_openai()``. The case's root is a ``logfire.span``. Pydantic AI's
model client is an ``AsyncOpenAI`` at the stand-in, with retries off. Nothing is sent to Logfire.

    python capture.py

Run in a virtualenv holding ``requirements.txt``. Writes ``old.jsonl`` and ``new.jsonl``, and
``old-logs.jsonl`` and ``new-logs.jsonl`` (the log records Logfire's logger provider received:
the harness's ``gen_ai.evaluation.result`` records).

Pydantic AI ends a run when a tool raises, unless the tool raises ``ModelRetry``, its way of
handing an error back to the model. So each tool here turns the task's exception into a
``ModelRetry`` carrying its text, as a Pydantic AI team writes a tool that may fail; the harness
then fails the root with the task's own exception when the agent did not recover.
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

RUNS: dict[str, dict[str, str]] = {"primary": {"LOGFIRE_SEND_TO_LOGFIRE": "false"}}


def child(run: str, key: str) -> None:
    import logfire
    from openai import AsyncOpenAI
    from opentelemetry.exporter.otlp.json.file import FileSpanExporter
    from opentelemetry.exporter.otlp.json.file._log_exporter import FileLogExporter
    from opentelemetry.processor.baggage import ALLOW_ALL_BAGGAGE_KEYS, BaggageSpanProcessor
    from opentelemetry.sdk._logs.export import BatchLogRecordProcessor
    from opentelemetry.sdk.trace.export import BatchSpanProcessor
    from pydantic_ai import Agent, ModelRetry
    from pydantic_ai.models.openai import OpenAIChatModel
    from pydantic_ai.providers.openai import OpenAIProvider

    version = task.VERSIONS[key]
    spans, logs = HERE / f"{key}.jsonl", HERE / f"{key}-logs.jsonl"
    task.fresh(spans, logs)
    logfire.configure(send_to_logfire=False, console=False, metrics=False, service_name=task.SERVICE,
                      service_version=version,
                      additional_span_processors=[BaggageSpanProcessor(ALLOW_ALL_BAGGAGE_KEYS),
                                                  BatchSpanProcessor(FileSpanExporter(spans))],
                      advanced=logfire.AdvancedOptions(log_record_processors=[BatchLogRecordProcessor(FileLogExporter(logs))]))
    logfire.instrument_pydantic_ai()
    logfire.instrument_openai()
    server = stand_in.StandIn(version).start()

    def check_stock(item: str, note: str) -> str:
        """Look up how many of an item are in stock."""
        try:
            return task.FUNCTIONS["check_stock"](item=item, note=note)
        except Exception as exc:
            raise ModelRetry(f"{type(exc).__name__}: {exc}") from exc

    def search_docs(query: str) -> str:
        """Search the shipping docs."""
        try:
            return task.FUNCTIONS["search_docs"](query=query)
        except Exception as exc:
            raise ModelRetry(f"{type(exc).__name__}: {exc}") from exc

    def agent(case: str) -> str | None:
        client = AsyncOpenAI(base_url=server.base_url, api_key=task.API_KEY, max_retries=0)
        model = OpenAIChatModel(task.MODEL, provider=OpenAIProvider(openai_client=client))
        stock_desk = Agent(model, name="stock-desk", instructions=task.system(version), tools=[check_stock, search_docs])
        return stock_desk.run_sync(task.prompt(case)).output

    def root(case: str, body: Callable[[], str | None]) -> str | None:
        with logfire.span("run_case"):
            return body()

    task.run(version, agent, root, task.plain_mark, task.genai_evaluation)
    logfire.shutdown()
    server.stop()


if __name__ == "__main__":
    task.capture(__file__, RUNS, child)
