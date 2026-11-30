"""A CrewAI crew, traced two ways: one agent (its role, goal and backstory planted with markers)
with the task's two tools as CrewAI ``@tool`` functions, one task (its description planted, and
holding the case's prompt), and ``LLM(model="openai/gpt-4o-mini", base_url=…)`` at the stand-in.

    python capture.py [openinference] [native]

Run in a virtualenv holding ``requirements.txt``. Writes:

- ``old.jsonl``, ``new.jsonl``: ``openinference-instrumentation-crewai`` with
  ``openinference-instrumentation-openai`` for the model calls; the case's root is OpenInference's
  ``chain`` decorator and carries the case's evaluation as an ``evaluations`` entry;
- ``native-old.jsonl``, ``native-new.jsonl``: CrewAI's own tracing, ``telemetry_session`` run
  locally with the harness's tracer provider, so its spans go to the same file as the root, and
  with the harness's root as the session's root span, so a case is one trace (left unset, each
  crew starts a trace of its own);
- ``native-*-logs.jsonl``: the harness's ``gen_ai.evaluation.result`` records for the native run.

CrewAI's anonymous usage telemetry and its hosted tracing are off (``CREWAI_DISABLE_TELEMETRY``,
``CREWAI_TRACING_ENABLED=false``); ``OTEL_SDK_DISABLED`` is never set, since it would silence the
capture's own provider. The agent's ``max_retry_limit`` is 0, so the rate-limited case is not
retried.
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

BASE = {"CREWAI_DISABLE_TELEMETRY": "true", "CREWAI_TRACING_ENABLED": "false"}
RUNS = {"openinference": BASE, "native": BASE}
PREFIX = {"openinference": "", "native": "native-"}


def child(run: str, key: str) -> None:
    from crewai import LLM, Agent, Crew, Task
    from crewai.tools import tool

    version = task.VERSIONS[key]
    spans, logs = HERE / f"{PREFIX[run]}{key}.jsonl", HERE / f"{PREFIX[run]}{key}-logs.jsonl"
    task.fresh(spans, logs)
    tracer_provider, logger_provider = task.providers(version, spans, logs if run == "native" else None)
    server = stand_in.StandIn(version).start()

    @tool("check_stock")
    def check_stock(item: str, note: str) -> str:
        """Look up how many of an item are in stock."""
        return task.FUNCTIONS["check_stock"](item=item, note=note)

    @tool("search_docs")
    def search_docs(query: str) -> str:
        """Search the shipping docs."""
        return task.FUNCTIONS["search_docs"](query=query)

    def kickoff(case: str) -> str | None:
        llm = LLM(model=f"openai/{task.MODEL}", base_url=server.base_url, api_key=task.API_KEY, max_retries=0)
        agent = Agent(role="PLANTED-ROLE stock desk agent", goal="PLANTED-GOAL answer stock questions in one line",
                      backstory=f"PLANTED-BACKSTORY {task.system(version)}", llm=llm, tools=[check_stock, search_docs],
                      max_retry_limit=0, verbose=False)
        job = Task(description=f"PLANTED-TASK {task.prompt(case)}", expected_output="One line with the count.",
                   agent=agent)
        return str(Crew(agents=[agent], tasks=[job], verbose=False).kickoff())

    if run == "openinference":
        from openinference.instrumentation import OITracer, TraceConfig
        from openinference.instrumentation.crewai import CrewAIInstrumentor
        from openinference.instrumentation.openai import OpenAIInstrumentor

        CrewAIInstrumentor().instrument(tracer_provider=tracer_provider)
        OpenAIInstrumentor().instrument(tracer_provider=tracer_provider)
        tracer = OITracer(tracer_provider.get_tracer("stock-desk"), config=TraceConfig())

        def root(case: str, body: Callable[[], str | None]) -> str | None:
            @tracer.chain(name="run_case")
            def run_case(question: str) -> str | None:
                return body()

            return run_case(task.prompt(case))

        task.run(version, kickoff, root, task.plain_mark, task.openinference_evaluation(task.plain_mark))
    else:
        from types import SimpleNamespace

        from crewai.telemetry.tracing import telemetry_session

        # the harness's tracer provider, shared by every case: a session's end flushes it, and the
        # provider is shut down once, after the last case
        providers = SimpleNamespace(tracer_provider=tracer_provider, emit_log=lambda *args, **kwargs: None,
                                    get_tracer=lambda name="crewai": tracer_provider.get_tracer(name),
                                    flush=lambda timeout_millis=30000: tracer_provider.force_flush(timeout_millis),
                                    shutdown=lambda timeout_millis=30000: tracer_provider.force_flush(timeout_millis))

        def native(case: str) -> str | None:
            from opentelemetry import trace

            with telemetry_session(f"kickoff-{case}", "stock-desk", providers=providers) as context:
                # the session's top-level spans go under its root span, which a host sets; here the
                # harness's root, so a case is one trace
                context.root_span = trace.get_current_span()
                return kickoff(case)

        task.run(version, native, task.plain_root, task.plain_mark, task.genai_evaluation)
    tracer_provider.shutdown()
    if logger_provider is not None:
        logger_provider.shutdown()
    server.stop()


if __name__ == "__main__":
    task.capture(__file__, RUNS, child)
