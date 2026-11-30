"""A Microsoft Agent Framework agent: ``agent-framework-core`` with ``OpenAIChatCompletionClient``
at the stand-in, the task's tools as ``@tool`` functions, and the framework's own instrumentation
(``enable_instrumentation(enable_sensitive_data=True)``) on the harness's tracer and logger
providers. The framework writes the latest GenAI conventions by default, and its message events
(the v1.36 GenAI events, on by default when sensitive data is) as log records.

    python capture.py

Run in a virtualenv holding ``requirements.txt``. Writes ``old.jsonl`` and ``new.jsonl``, and
``old-logs.jsonl`` and ``new-logs.jsonl``: the framework's message events and the harness's
``gen_ai.evaluation.result`` records.
"""

from __future__ import annotations

import importlib.util
import asyncio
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

RUNS: dict[str, dict[str, str]] = {"primary": {}}


def child(run: str, key: str) -> None:
    from agent_framework import Agent, tool
    from agent_framework.observability import enable_instrumentation
    from agent_framework_openai import OpenAIChatCompletionClient
    from openai import AsyncOpenAI

    version = task.VERSIONS[key]
    spans, logs = HERE / f"{key}.jsonl", HERE / f"{key}-logs.jsonl"
    task.fresh(spans, logs)
    tracer_provider, logger_provider = task.providers(version, spans, logs)
    enable_instrumentation(enable_sensitive_data=True)
    server = stand_in.StandIn(version).start()

    @tool
    def check_stock(item: str, note: str) -> str:
        """Look up how many of an item are in stock."""
        return task.FUNCTIONS["check_stock"](item=item, note=note)

    @tool
    def search_docs(query: str) -> str:
        """Search the shipping docs."""
        return task.FUNCTIONS["search_docs"](query=query)

    async def ask(case: str) -> str | None:
        async with AsyncOpenAI(base_url=server.base_url, api_key=task.API_KEY, max_retries=0) as openai_client:
            client = OpenAIChatCompletionClient(model=task.MODEL, async_client=openai_client)
            stock_desk = Agent(client=client, name="stock-desk", instructions=task.system(version),
                               tools=[check_stock, search_docs])
            return (await stock_desk.run(task.prompt(case))).text

    def agent(case: str) -> str | None:
        return asyncio.run(ask(case))

    task.run(version, agent, task.plain_root, task.plain_mark, task.genai_evaluation)
    tracer_provider.shutdown()
    logger_provider.shutdown()
    server.stop()


if __name__ == "__main__":
    task.capture(__file__, RUNS, child)
