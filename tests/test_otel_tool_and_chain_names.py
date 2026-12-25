"""``import otel`` names a tool span one way, and reads MLflow's chains as Prove's capture does.

- A tool span that carries both ``gen_ai.tool.name`` and ``tool.name`` is named by the first, in its
  row's tool calls and in its step's label; a ``gen_ai.tool.name`` that is blank names nothing.
- An MLflow span of type ``CHAIN`` is stored with kind ``agent`` and operation ``chain``, as a capture
  stores it. An operation of the GenAI conventions, or a span kind of OpenInference or OpenLLMetry,
  still decides first.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pytest
from poisson_prove.trace import from_otel

from conftest import run_cli
from otel_support import (
    CASE_KEY, EPOCH, MS, OUTCOME_KEY, RUN, STARTED, batch, imported, otel_argv, request, rows, sid, span, stored_name, stored_spans,
    tid, write_jsonl,
)


def _payload(attrs: Mapping[str, Any]) -> dict[str, Any]:
    """A failed conversation: a root, and one step under it with these attributes."""
    t = tid(1)
    return request(batch([
        span(t, sid(1, 1), "run_case", EPOCH, EPOCH + 9 * MS, attrs={CASE_KEY: "c01", OUTCOME_KEY: "fail"}),
        span(t, sid(1, 2), "own name", EPOCH + MS, EPOCH + 2 * MS, parent=sid(1, 1), attrs=dict(attrs)),
    ], {"service.name": "app", "service.version": "1.0.0"}))


def _import(tmp_path: Path, attrs: Mapping[str, Any]) -> tuple[Path, dict[str, Any], dict[str, Any]]:
    """The store, its one row, and the step as stored."""
    root = tmp_path / "st"
    imported([*otel_argv(write_jsonl(tmp_path / "traces.jsonl", _payload(attrs)), root, RUN, "--failed", "fail",
                          outcome=f"attr:{OUTCOME_KEY}"), "--started", STARTED])
    (row,) = rows(root, RUN)
    (step,) = [s for s in stored_spans(row) if s["span_id"] == sid(1, 2)]
    return root, row, step


def _label(root: Path) -> list[str]:
    found = run_cli(["where", RUN, "--store", str(root), "--event", "missed", "--by", "step", "--json"])
    assert found.code == 0, found.text
    return [c["cause"] for c in found.json()["causes"]]


TOOL = {"gen_ai.operation.name": "execute_tool"}


@pytest.mark.parametrize(("attrs", "want"), [
    ({"gen_ai.tool.name": "search", "tool.name": "lookup"}, "search"),
    ({"gen_ai.tool.name": "  ", "tool.name": "lookup"}, "lookup"),
    ({"tool.name": "lookup"}, "lookup"),
    ({"gen_ai.tool.name": "search"}, "search"),
    ({"gen_ai.tool.name": "search the whole shop", "tool.name": "lookup"}, "search the whole shop"),
])
def test_the_step_is_named_as_the_row_names_its_tool_call(tmp_path: Path, attrs: dict[str, str], want: str) -> None:
    root, row, _ = _import(tmp_path, {**TOOL, **attrs})
    calls = [call["name"] for call in row["meta"]["trace_signals"]["tool_calls"]]
    assert calls == [stored_name(want)]
    assert _label(root) == calls


CHAIN = {"mlflow.spanType": '"CHAIN"'}


def test_an_mlflow_chain_is_stored_as_a_capture_stores_it(tmp_path: Path) -> None:
    _, _, step = _import(tmp_path, CHAIN)
    (captured,) = [s for s in from_otel(_payload(CHAIN)).spans if s.span_id == sid(1, 2)]
    assert (captured.kind, captured.operation) == ("agent", "chain")
    assert (step["kind"], step["operation"]) == ("agent", "chain")
    assert step["attrs"]["source.type"] == "CHAIN"


@pytest.mark.parametrize(("said", "kind"), [
    ({"gen_ai.operation.name": "chat"}, "llm"),
    ({"openinference.span.kind": "LLM"}, "llm"),
    ({"traceloop.span.kind": "tool"}, "tool"),
])
def test_a_convention_the_span_carries_decides_before_mlflows_type(tmp_path: Path, said: dict[str, str], kind: str) -> None:
    _, _, step = _import(tmp_path, {**CHAIN, **said})
    assert step["kind"] == kind


# ---------- the committed files ----------

FIXTURES = Path(__file__).parent / "fixtures" / "otel-names"


def _import_file(tmp_path: Path, name: str) -> tuple[Path, dict[str, Any], dict[str, dict[str, Any]]]:
    """The store the file is imported into, its one row, and its spans as stored, by id."""
    root = tmp_path / "st"
    imported([*otel_argv(FIXTURES / name, root, RUN, "--failed", "fail", case="attr:case", outcome="attr:outcome"), "--started", STARTED])
    (row,) = rows(root, RUN)
    return root, row, {s["span_id"]: s for s in stored_spans(row)}


def test_the_committed_mlflow_chain_is_stored_as_a_capture_stores_it(tmp_path: Path) -> None:
    _, _, stored = _import_file(tmp_path, "mlflow-chain.jsonl")
    captured = {s.span_id: s for s in from_otel(json.loads((FIXTURES / "mlflow-chain.jsonl").read_text(encoding="utf-8"))).spans}
    chain = f"{2:016x}"
    assert (stored[chain]["kind"], stored[chain]["operation"]) == (captured[chain].kind, captured[chain].operation) == ("agent", "chain")


def test_the_committed_tool_span_with_two_names_has_one(tmp_path: Path) -> None:
    root, row, stored = _import_file(tmp_path, "two-tool-names.jsonl")
    assert [call["name"] for call in row["meta"]["trace_signals"]["tool_calls"]] == ["search"]
    assert stored[f"{2:016x}"]["attrs"]["tool.name"] == "search"
    assert _label(root) == ["search"]
