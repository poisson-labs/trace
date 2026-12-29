"""The error type of a conversation where no step failed and a span above the steps did.

A step is a span with none under it. An agent framework may mark only the chain that caught an
exception, above the model call or tool call it ran, and leave the root and the steps as they are.
The kind of that failure is read from the chain; so is its error type, by the same rule.

- EA-1: the type is that span's, and the failure rules see it: an exception no rule names is a
  crash, one they name has its own kind. Which span is read is the rule the kind has.
- EA-2: the import and a run Prove swept of the same spans give the same span kind and failure (a
  swept row stores that a span failed, never its text), a failure the conversation went on past
  among them: its type is given and it is no crash.
- EA-3: a root's own type still comes first, and so does a failed step's: a step that failed with
  no type lends none from above it.
- EA-4: a span above the steps that failed with no type leaves the finish reason's word.
- EA-5: a conversation that passed has no error type.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from poisson_prove.store import EpisodeRecord, RunManifest, Store, config_hash
from poisson_prove.trace import from_otel

from otel_support import MS, batch, by_answer, exception, imported, request, sid, span, tid, write_json

T0 = 1_780_000_000_000 * MS
#: A span: its number, its parent's, its OpenInference kind, whether it failed, and with what type.
Shape = tuple[int, int, str, bool, str | None]

ROOT: Shape = (1, 0, "AGENT", False, None)
CHAIN: Shape = (2, 1, "CHAIN", True, "ChainError")
LLM: Shape = (3, 2, "LLM", False, None)


def _payload(shapes: list[Shape], finish: str | None = None, outcome: str = "fail") -> dict[str, Any]:
    spans = []
    for i, (n, parent, kind, failed, error) in enumerate(shapes):
        attrs: dict[str, Any] = {"openinference.span.kind": kind}
        if parent == 0:
            attrs |= {"case.id": "c01", "eval.outcome": outcome}
        if error is not None:
            attrs["error.type"] = error
        if kind == "LLM" and finish is not None:
            attrs["llm.finish_reason"] = finish
        start = T0 + i * 10 * MS
        end = T0 + (1_000 - i) * MS if i + 1 < len(shapes) else start + 5 * MS
        spans.append(span(tid(1), sid(1, n), f"step {n}", start, end, parent=sid(1, parent) if parent else None,
                          attrs=attrs, status="error" if failed else "ok",
                          events=[exception(start + MS, error)] if error else []))
    return request(batch(spans))


def _imported(tmp_path: Path, payload: dict[str, Any], result: str = "fail") -> Any:
    from poisson_trace.ingest.prove import read_rows

    imported(by_answer(write_json(tmp_path / "t.json", payload), tmp_path / "s", "r"))
    (row,) = read_rows(tmp_path / "s", "r", ("missed",))
    assert row.result == result
    return row


def _swept(tmp_path: Path, payload: dict[str, Any]) -> Any:
    """The same spans as a run Prove swept stores them, in a run of one failed try."""
    from poisson_trace.ingest.prove import read_rows

    store = Store(tmp_path / "swept")
    store.create_run(RunManifest(run_id="r", target_id="r", t_unit="steps", run_salt="s",
                                 axis_types={"row": "categorical"}, backend="local", environment={},
                                 created_at="2026-12-16T10:00:00Z", name="r"))
    config = {"row": "c01"}
    store.append("r", [EpisodeRecord(run_id="r", config_hash=config_hash(config), config=config, seed=0,
                                     replicate_index=0, outcome="unresolved", t=2.0, horizon=8.0, confidence=None,
                                     meta={"trace": from_otel(payload).to_dict()}, error=None, wall_time=1.0,
                                     backend_meta={})])
    store.mark_complete("r")
    (row,) = read_rows(tmp_path / "swept", "r", ("unresolved",))
    return row


@pytest.mark.parametrize(("error", "failure"), [
    ("ChainError", "crash"), ("RateLimitError", "rate_limit"), ("TimeoutError", "timeout")])
def test_ea_1_the_type_is_the_failed_span_s_above_the_steps(tmp_path: Path, error: str, failure: str) -> None:
    row = _imported(tmp_path, _payload([ROOT, (2, 1, "CHAIN", True, error), LLM]))
    assert (row.error_type, row.error_span_kind, row.failure_kind) == (error, "agent", failure)


def test_ea_1_of_two_spans_above_the_steps_the_one_the_kind_is_read_from(tmp_path: Path) -> None:
    row = _imported(tmp_path, _payload([ROOT, (2, 1, "CHAIN", True, "Outer"), (4, 2, "AGENT", True, "Inner"),
                                        (3, 4, "LLM", False, None)]))
    assert row.error_type == "Inner"


@pytest.mark.parametrize(("shapes", "failure"), [
    ([ROOT, CHAIN, LLM], "crash"),
    ([ROOT, CHAIN, LLM, (4, 1, "LLM", False, None)], "unclassified_error"),
], ids=["the conversation ended there", "it went on"])
def test_ea_2_as_a_run_prove_swept_reads_the_same_spans(tmp_path: Path, shapes: list[Shape], failure: str) -> None:
    payload = _payload(shapes)
    row, swept = _imported(tmp_path, payload), _swept(tmp_path, payload)
    assert (row.error_type, row.error_span_kind, row.failure_kind) == ("ChainError", "agent", failure)
    assert (swept.error_type, swept.error_span_kind, swept.failure_kind) == ("span_error", "agent", failure)


@pytest.mark.parametrize(("shapes", "error"), [
    ([(1, 0, "AGENT", True, "RootError"), CHAIN, LLM], "RootError"),
    ([ROOT, CHAIN, (3, 2, "TOOL", True, "ToolFailed")], "ToolFailed"),
    ([ROOT, CHAIN, (3, 2, "TOOL", True, None)], None),
    ([ROOT, (4, 1, "TOOL", True, None), CHAIN, LLM], None),
], ids=["the root's", "a failed step's", "a failed step with none", "one with none, and a chain after it"])
def test_ea_3_the_root_s_and_a_failed_step_s_come_first(tmp_path: Path, shapes: list[Shape], error: str | None) -> None:
    assert _imported(tmp_path, _payload(shapes)).error_type == error


@pytest.mark.parametrize(("typed", "error"), [("ChainError", "ChainError"), (None, "max_tokens")])
def test_ea_4_the_finish_reason_s_word_comes_last(tmp_path: Path, typed: str | None, error: str) -> None:
    row = _imported(tmp_path, _payload([ROOT, (2, 1, "CHAIN", True, typed), LLM], finish="length"))
    assert row.error_type == error


def test_ea_5_a_conversation_that_passed_has_none(tmp_path: Path) -> None:
    assert _imported(tmp_path, _payload([ROOT, CHAIN, LLM], outcome="pass"), "pass").error_type is None
