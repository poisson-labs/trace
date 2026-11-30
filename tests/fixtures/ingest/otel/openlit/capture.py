"""An app traced with OpenLIT: ``openlit.init`` over the task's OpenAI client, streamed, so OpenLIT
records the time to the first token. OpenLIT prices the token counts from ``pricing.json``
beside this script (gpt-4o-mini at its list price, per 1,000 tokens), so it computes a cost
(``gen_ai.usage.cost``) and fetches no pricing file from the network.

    python capture.py

Run in a virtualenv holding ``requirements.txt``. Writes ``old.jsonl`` and ``new.jsonl``, and
``old-logs.jsonl`` and ``new-logs.jsonl``: OpenLIT's own log events (its operation-details event)
and the harness's ``gen_ai.evaluation.result`` records. OpenLIT reuses the tracer and logger
providers the harness sets, which write the files. It traces model calls only, so the harness
opens an ``execute_tool`` span for each tool call, as the conventions tell an application to.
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

RUNS: dict[str, dict[str, str]] = {"primary": {}}


def child(run: str, key: str) -> None:
    import openlit
    from openai import OpenAI

    version = task.VERSIONS[key]
    spans, logs = HERE / f"{key}.jsonl", HERE / f"{key}-logs.jsonl"
    task.fresh(spans, logs)
    tracer_provider, logger_provider = task.providers(version, spans, logs)
    openlit.init(application_name=task.SERVICE, environment="capture", pricing_json=str(HERE / "pricing.json"),
                 disable_metrics=True, capture_message_content=True)
    server = stand_in.StandIn(version).start()
    client = OpenAI(base_url=server.base_url, api_key=task.API_KEY, max_retries=0)

    def agent(case: str) -> str | None:
        return task.openai_agent(client, case, version, lambda name, args, call: task.genai_tool(name, args, call, True),
                                 stream=True)

    task.run(version, agent, task.plain_root, task.plain_mark, task.genai_evaluation)
    tracer_provider.shutdown()
    logger_provider.shutdown()
    server.stop()


if __name__ == "__main__":
    task.capture(__file__, RUNS, child)
