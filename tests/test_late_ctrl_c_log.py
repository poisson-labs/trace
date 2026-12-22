"""What ``events.jsonl`` says of an import that Ctrl-C stopped at its end.

The log ends as the run did. An import stopped once Prove has marked its run complete left a
complete run, and its log ends ``finished`` with the status ``complete``, as the manifest says;
before that the run is partial and the log ends ``interrupted``. Either way the closing progress
line counts the rows Prove holds as every progress line counts rows: a row with an outcome is
kept, a row with none is errored."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from poisson_prove.store import Store
from run_record_support import events, manifest_json
from signals_support import run_import

#: Five rows: three with an outcome, two with an empty outcome cell.
TABLE = "case,outcome\na,pass\nb,fail\nc,\nd,pass\ne,\n"
KEPT, ERRORED = 3, 2


def _argv(tmp: Path) -> list[Any]:
    (tmp / "t.csv").write_text(TABLE, encoding="utf-8")
    return ["table", tmp / "t.csv", "--store", tmp / "s", "--run", "r", "--case-column", "case",
            "--outcome-column", "outcome", "--failed", "fail"]


def _stop_after(monkeypatch: pytest.MonkeyPatch, name: str) -> None:
    """Ctrl-C right after Prove's ``Store.<name>`` has done its work."""
    real = getattr(Store, name)

    def stopped(self: Store, *args: Any, **kwargs: Any) -> None:
        real(self, *args, **kwargs)
        raise KeyboardInterrupt

    monkeypatch.setattr(Store, name, stopped)


def _ending(tmp: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    """The last two lines of the log: the closing progress line and the line that ends it."""
    log = events(tmp / "s", "r")
    assert [e["kind"] for e in log[:2]] == ["planned", "started"]
    closing, last = log[-2], log[-1]
    assert closing["kind"] == "progress", [e["kind"] for e in log]
    return closing["detail"], {"kind": last["kind"], **last["detail"]}


def test_stopped_right_after_the_run_is_complete_the_log_ends_finished(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _stop_after(monkeypatch, "mark_complete")
    ran = run_import(_argv(tmp_path))
    assert ran.code == 130, ran.out + ran.err
    assert f"the run r was written whole to {tmp_path / 's'}" in ran.out, ran.out
    assert manifest_json(tmp_path / "s", "r")["status"] == "complete"
    closing, last = _ending(tmp_path)
    assert last == {"kind": "finished", "status": "complete", "kept": KEPT}
    assert closing == {"done": KEPT + ERRORED, "kept": KEPT, "errored": ERRORED, "total": KEPT + ERRORED}


def test_the_log_of_a_run_stopped_at_its_end_is_the_log_of_one_that_was_not(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    whole = tmp_path / "whole"
    whole.mkdir()
    assert run_import(_argv(whole)).code == 0
    stopped = tmp_path / "stopped"
    stopped.mkdir()
    _stop_after(monkeypatch, "mark_complete")
    assert run_import(_argv(stopped)).code == 130

    def said(tmp: Path) -> list[tuple[str, Any]]:
        return [(e["kind"], e["detail"]) for e in events(tmp / "s", "r") if e["kind"] in ("progress", "finished", "interrupted")][-2:]

    assert said(stopped) == said(whole)


def test_no_log_calls_a_complete_run_partial(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _stop_after(monkeypatch, "mark_complete")
    run_import(_argv(tmp_path))
    status = manifest_json(tmp_path / "s", "r")["status"]
    said = [e["detail"].get("status") for e in events(tmp_path / "s", "r") if "status" in e["detail"]]
    assert said == [status] == ["complete"]


def test_stopped_before_the_run_is_complete_the_log_ends_interrupted_with_its_rows_split(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _stop_after(monkeypatch, "append")
    ran = run_import(_argv(tmp_path))
    assert ran.code == 130, ran.out + ran.err
    assert "the run r is partial" in ran.out, ran.out
    assert manifest_json(tmp_path / "s", "r")["status"] == "partial"
    closing, last = _ending(tmp_path)
    # Prove holds all five rows; two of them have no outcome
    assert closing == {"done": KEPT + ERRORED, "kept": KEPT, "errored": ERRORED, "total": KEPT + ERRORED}
    assert last == {"kind": "interrupted", "kept": KEPT, "status": "partial"}


def test_stopped_before_any_row_is_held_the_closing_count_is_zero(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def stop(self: Store, *args: Any, **kwargs: Any) -> None:
        raise KeyboardInterrupt

    monkeypatch.setattr(Store, "append", stop)
    assert run_import(_argv(tmp_path)).code == 130
    closing, last = _ending(tmp_path)
    assert closing == {"done": 0, "kept": 0, "errored": 0, "total": KEPT + ERRORED}
    assert last == {"kind": "interrupted", "kept": 0, "status": "partial"}
