"""Makes the two small OTLP files ``tests/test_otel_tool_and_chain_names.py`` reads, from nothing::

    python tests/fixtures/otel-names/make.py

- ``mlflow-chain.jsonl``: one failed conversation, a root and under it an MLflow span of type
  ``CHAIN`` that holds a chat call.
- ``two-tool-names.jsonl``: one failed conversation, a root and under it a tool span that carries
  both ``gen_ai.tool.name`` (``search``) and ``tool.name`` (``lookup``).

No model is called and nothing is fetched or recorded: the ids, times, names and values are made up,
and the attribute keys are the ones MLflow, the GenAI conventions and OpenInference write. The same
files are written byte for byte on every run."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
EPOCH, MS = 1_780_000_000_000_000_000, 1_000_000


def _attributes(values: dict[str, str]) -> list[dict[str, Any]]:
    return [{"key": key, "value": {"stringValue": value}} for key, value in values.items()]


def _span(n: int, parent: int | None, name: str, first: int, last: int, attrs: dict[str, str]) -> dict[str, Any]:
    return {
        "traceId": f"{1:032x}", "spanId": f"{n:016x}", **({} if parent is None else {"parentSpanId": f"{parent:016x}"}),
        "name": name, "startTimeUnixNano": str(EPOCH + first * MS), "endTimeUnixNano": str(EPOCH + last * MS),
        "attributes": _attributes(attrs), "status": {},
    }


def _write(name: str, scope: str, spans: list[dict[str, Any]]) -> None:
    document = {"resourceSpans": [{
        "resource": {"attributes": _attributes({"service.name": "made-app", "service.version": "1.0.0"})},
        "scopeSpans": [{"scope": {"name": scope, "version": "1.0.0"}, "spans": spans}],
    }]}
    (HERE / name).write_text(json.dumps(document, separators=(",", ":")) + "\n", encoding="utf-8")


ROOT = _span(1, None, "run_case", 0, 9, {"case": "c01", "outcome": "fail"})


def main() -> None:
    _write("mlflow-chain.jsonl", "made.mlflow", [
        ROOT,
        _span(2, 1, "plan", 1, 5, {"mlflow.spanType": '"CHAIN"'}),
        _span(3, 2, "chat", 2, 4, {"mlflow.spanType": '"CHAT_MODEL"'}),
    ])
    _write("two-tool-names.jsonl", "made.tools", [
        ROOT,
        _span(2, 1, "run the tool", 1, 5, {"gen_ai.operation.name": "execute_tool", "gen_ai.tool.name": "search", "tool.name": "lookup"}),
    ])


if __name__ == "__main__":
    main()
