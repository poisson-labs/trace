"""A Strands agent: ``strands-agents`` with its ``OpenAIModel`` at the stand-in, its own ``@tool``
tools, and its telemetry (``StrandsTelemetry``) on the harness's tracer provider. Strands traces
the agent, each event-loop cycle, each model call and each tool call itself.

    python capture.py [default] [latest] [session]

Run in a virtualenv holding ``requirements.txt``. Writes:

- ``old.jsonl``, ``new.jsonl``: Strands' default conventions (message content as span events);
- ``latest-old.jsonl``, ``latest-new.jsonl``: with ``OTEL_SEMCONV_STABILITY_OPT_IN=gen_ai_latest_experimental``;
- ``session.jsonl``: one multi-turn conversation of the new version, three turns (the prompts of
  c01, c02 and c06) to one agent, each turn its own trace, tied together by
  ``trace_attributes={"session.id": …}``;
- ``*-logs.jsonl`` beside each pair: the harness's ``gen_ai.evaluation.result`` records.

Strands retries a throttled model call itself (six attempts, from 4 s apart); the agent is given
``retry_strategy=None`` so the rate-limited case fails at once, as with the other tools' clients
set to no retries. Strands raises its own ``ModelThrottledException`` for the 429.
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

RUNS = {"default": {}, "latest": {"OTEL_SEMCONV_STABILITY_OPT_IN": "gen_ai_latest_experimental"}, "session": {}}
PREFIX = {"default": "", "latest": "latest-"}
SESSION_TURNS = ("c01", "c02", "c06")
SESSION_ID = "session-0001"


def child(run: str, key: str) -> None:
    from strands import Agent, tool
    from strands.models.openai import OpenAIModel
    from strands.telemetry import StrandsTelemetry

    version = task.VERSIONS[key]
    if run == "session":
        spans, logs = HERE / "session.jsonl", None
        task.fresh(spans)
    else:
        spans, logs = HERE / f"{PREFIX[run]}{key}.jsonl", HERE / f"{PREFIX[run]}{key}-logs.jsonl"
        task.fresh(spans, logs)
    tracer_provider, logger_provider = task.providers(version, spans, logs)
    StrandsTelemetry(tracer_provider=tracer_provider)
    server = stand_in.StandIn(version).start()

    @tool
    def check_stock(item: str, note: str) -> str:
        """Look up how many of an item are in stock."""
        return task.FUNCTIONS["check_stock"](item=item, note=note)

    @tool
    def search_docs(query: str) -> str:
        """Search the shipping docs."""
        return task.FUNCTIONS["search_docs"](query=query)

    def new_agent(attributes: dict[str, str] | None = None) -> Agent:
        model = OpenAIModel(client_args={"base_url": server.base_url, "api_key": task.API_KEY, "max_retries": 0},
                            model_id=task.MODEL)
        return Agent(model=model, tools=[check_stock, search_docs], system_prompt=task.system(version),
                     name="stock-desk", retry_strategy=None, trace_attributes=attributes, callback_handler=None)

    if run == "session":
        agent = new_agent({"session.id": SESSION_ID})
        for case in SESSION_TURNS:
            task.STATE.start(case, version)
            with task.baggage_case(case):
                agent(task.prompt(case))
            print(f"  {version} session turn {case}: {'pass' if task.grade(case, str(agent.messages[-1])) else 'fail'}")
    else:
        def run_agent(case: str) -> str | None:
            return str(new_agent()(task.prompt(case)))

        task.run(version, run_agent, task.plain_root, task.plain_mark, task.genai_evaluation)
    tracer_provider.shutdown()
    if logger_provider is not None:
        logger_provider.shutdown()
    server.stop()


if __name__ == "__main__":
    task.capture(__file__, RUNS, child, versions={"session": ("new",)})
