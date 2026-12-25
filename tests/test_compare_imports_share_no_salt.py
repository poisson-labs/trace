"""``compare`` does not say that two imports share a ``run_salt``.

Two sweeps of Prove's that share one ran the same draws, which the report says beside "unpaired". An
import is written with one fixed ``run_salt``, so any two imports share it and it says nothing."""

from __future__ import annotations

from pathlib import Path

from conftest import CS, CS_EVENTS, CS_RECORD, CS_REPLAY, compare
from otel_support import CASE_KEY, EPOCH, MS, OUTCOME_KEY, STARTED, batch, imported, otel_argv, request, sid, span, tid, write_jsonl

SHARED = "though the runs share a run_salt"


def _import(tmp_path: Path, run: str, failing: int) -> Path:
    """Forty conversations of one step each and more, ``failing`` of every five failed."""
    documents = []
    for i in range(40):
        t = tid(i + 1)
        steps = [span(t, sid(i + 1, 2 + k), "step", EPOCH + (1 + k) * MS, EPOCH + (2 + k) * MS, parent=sid(i + 1, 1),
                      attrs={"openinference.span.kind": "LLM"}) for k in range(2 + i % 4)]
        outcome = "fail" if i % 5 < failing else "ok"
        root = span(t, sid(i + 1, 1), "run_case", EPOCH, EPOCH + 90 * MS, attrs={CASE_KEY: f"c{i % 4}", OUTCOME_KEY: outcome})
        documents.append(request(batch([root, *steps], {"service.name": "app", "service.version": "1"})))
    argv = otel_argv(write_jsonl(tmp_path / f"{run}.jsonl", *documents), tmp_path / "st", run, "--failed", "fail",
                     outcome=f"attr:{OUTCOME_KEY}")
    imported([*argv, "--started", STARTED])
    return tmp_path / "st"


def test_two_imports_are_unpaired_and_no_more_is_said(tmp_path: Path) -> None:
    _import(tmp_path, "one", 1)
    out = compare(_import(tmp_path, "two", 3), "one", "two", ("missed",), 1.5).out
    assert "unpaired; α = 0.05." in out and "run_salt" not in out


def test_two_sweeps_that_share_one_still_say_so() -> None:
    assert SHARED in compare(CS, CS_RECORD, CS_REPLAY, CS_EVENTS, 1.5).out
