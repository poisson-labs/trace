"""A run killed mid-conversation: the old version of the task, traced as the datadog capture traces
it (``opentelemetry-instrumentation-openai-v2``, latest GenAI conventions, content on the spans),
with a simple span processor, so each span is written the moment it ends; the process calls
``os._exit`` inside case c03's ``check_stock`` call. The spans that ended before it are in the file
(c01 and c02 whole, c03's first model call); c03's tool span and its root never end, so they are
never written.

    python capture.py

Run in a virtualenv holding ``requirements.txt``. Writes ``crash.jsonl``.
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
OUT = HERE / "crash.jsonl"


def child() -> None:
    from openai import OpenAI
    from opentelemetry.instrumentation.openai_v2 import OpenAIInstrumentor

    version = task.VERSIONS["old"]
    task.providers(version, OUT, simple=True)
    OpenAIInstrumentor().instrument()
    server = stand_in.StandIn(version).start()
    client = OpenAI(base_url=server.base_url, api_key=task.API_KEY, max_retries=0)
    check_stock = task.FUNCTIONS["check_stock"]

    def killed_in_c03(item: str, note: str) -> str:
        if task.STATE.case == "c03":
            os._exit(137)
        return check_stock(item, note)

    task.FUNCTIONS["check_stock"] = killed_in_c03

    def agent(case: str) -> str | None:
        return task.openai_agent(client, case, version, lambda name, args, call: task.genai_tool(name, args, call, True))

    task.run(version, agent, task.plain_root, task.plain_mark)


if __name__ == "__main__":
    if sys.argv[1:] == ["--child"]:
        child()
    else:
        task.fresh(OUT)
        done = subprocess.run([sys.executable, __file__, "--child"],
                              env={**os.environ, **ENV, "OTEL_SERVICE_NAME": task.SERVICE,
                                   "OTEL_RESOURCE_ATTRIBUTES": f"service.version={task.VERSIONS['old']}"})
        print(f"the run ended with exit {done.returncode}")
