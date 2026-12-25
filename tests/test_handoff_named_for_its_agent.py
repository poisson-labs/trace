"""``import otel`` stores a handoff between agents under the name a capture of Prove's gives it.

OpenInference's OpenAI Agents instrumentation names the span ``handoff to <Agent>``. Prove stores it
so, and the import stored it as ``handoff``, so one span had two names. The agent's name is stored as
every agent's is: as written up to two words, else as its digest, since a longer one can hold a
person's words."""

from __future__ import annotations

from pathlib import Path

import pytest
from poisson_prove.trace import from_otel

from conftest import where
from otel_support import (
    CASE_KEY, EPOCH, MS, OUTCOME_KEY, RUN, STARTED, batch, imported, otel_argv, request, rows, sid, span, stored_name, stored_spans,
    tid, write_jsonl,
)

TOOL = {"openinference.span.kind": "TOOL"}
LONG = "the agent for refunds"


def _names(tmp_path: Path, name: str, attrs: dict[str, str]) -> tuple[str, str]:
    """The name the import stores the span under, and the name a capture does."""
    t = tid(1)
    payload = request(batch([
        span(t, sid(1, 1), "run_case", EPOCH, EPOCH + 9 * MS, attrs={CASE_KEY: "c01", OUTCOME_KEY: "fail"}),
        span(t, sid(1, 2), name, EPOCH + MS, EPOCH + 2 * MS, parent=sid(1, 1), attrs=attrs),
    ], {"service.name": "app", "service.version": "1.0.0"}))
    argv = otel_argv(write_jsonl(tmp_path / "t.jsonl", payload), tmp_path / "st", RUN, "--failed", "fail", outcome=f"attr:{OUTCOME_KEY}")
    imported([*argv, "--started", STARTED])
    (row,) = rows(tmp_path / "st", RUN)
    (stored,) = [s["name"] for s in stored_spans(row) if s["span_id"] == sid(1, 2)]
    (captured,) = [s.name for s in from_otel(payload).spans if s.span_id == sid(1, 2)]
    return stored, captured


@pytest.mark.parametrize("name", ["handoff", "handoff to Billing", "handoff to Billing Agent"])
def test_the_import_and_a_capture_store_one_name(tmp_path: Path, name: str) -> None:
    assert _names(tmp_path, name, TOOL) == (name, name)


def test_the_name_is_read_from_the_tool_s_name_where_the_span_has_one(tmp_path: Path) -> None:
    """The import stored this one as a digest, and ``where`` labelled it a tool call."""
    attrs = {"gen_ai.operation.name": "execute_tool", "gen_ai.tool.name": "handoff to Billing"}
    assert _names(tmp_path, "execute_tool", attrs) == ("handoff to Billing", "handoff to Billing")
    found = where(tmp_path / "st", RUN, ("missed",), "--json").json()
    assert [cause["cause"] for cause in found["causes"]] == ["handoff"]


def test_a_longer_agent_s_name_is_stored_as_its_digest(tmp_path: Path) -> None:
    assert _names(tmp_path, f"handoff to {LONG}", TOOL)[0] == f"handoff to {stored_name(LONG)}"
    assert stored_name(LONG).startswith("sha256:")


def test_a_handoff_to_nobody_is_a_handoff(tmp_path: Path) -> None:
    assert _names(tmp_path, "handoff to  ", TOOL)[0] == "handoff"
