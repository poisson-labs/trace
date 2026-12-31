"""``compare --save`` and ``--out`` where one of the two runs never failed.

compare takes a failure word either run carries. The chart a save draws is each run's own curve,
and a run that neither carries the word nor declares it was refused there, after the comparison had
been worked out. A word neither run has is still refused, and ``where`` on that run alone still is."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from look_support import trace
from names_support import R, make_runs, stamp

HALF, NONE = ("fail", "ok") * 6, ("ok",) * 12
SIZE = ["--max-mde-hr", "2"]


@pytest.fixture()
def store(tmp_path: Path) -> str:
    return str(make_runs(tmp_path / "st", [R("some", stamp(1, 10), rows=HALF), R("none", stamp(2, 10), rows=NONE)]))


@pytest.mark.parametrize("pair", [("some", "none"), ("none", "some")])
@pytest.mark.parametrize("how", ["--save", "--out"])
def test_the_pair_is_saved_in_either_order(tmp_path: Path, store: str, pair: tuple[str, str], how: str) -> None:
    line = ["compare", *pair, "--store", store, "--event", "fail", *SIZE]
    ran = trace([*line, "--save"] if how == "--save" else [*line, "--out", str(tmp_path / "b")])
    assert ran.code == 0, ran.text
    if how == "--save":
        return
    checked = trace(["handover", "--check", str(tmp_path / "b")])
    assert checked.code == 0, checked.text
    curves = json.loads((tmp_path / "b" / "charts" / "curves.json").read_text(encoding="utf-8"))
    died = {r["run_id"]: sum(row["died"] for row in r["curve"]) for r in curves["runs"]}
    assert died == {"some": 6, "none": 0}


def test_a_word_neither_run_has_is_still_refused(store: str) -> None:
    ran = trace(["compare", "some", "none", "--store", store, "--event", "nope", *SIZE, "--save"])
    assert ran.code == 1 and "unknown event nope; the runs carry the outcomes: fail, ok" in ran.err


def test_where_alone_still_refuses_a_word_the_run_does_not_have(store: str) -> None:
    ran = trace(["where", "none", "--store", store, "--event", "fail"])
    assert ran.code == 1 and "unknown event fail; the run carries the outcomes: ok" in ran.err
