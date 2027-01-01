"""Trace says which of two runs is older only where their starts tell. A start read with no zone, or
from a file's name, may be hours off, a file's own time says nothing of when a run ran, and one
moment is no order: there ``runs``, ``import``, ``where`` and ``fix-check`` say so or say nothing."""

from __future__ import annotations

import json
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from poisson_prove.store import Store

from look_support import Ran, chdir, trace
from poisson_trace import names
from signals_support import run_import
from three_tools_support import IN_JSON, PF_JSON, in_argv, pf_argv

LATER = "the version that ran later. If you know that order is wrong, swap the two names."
ASKED = ["--event", "missed", "--inputs", "all", "--max-mde", "0.2"]
TABLE = ["--case-column", "id", "--outcome-column", "result", "--failed", "fail"]


def _cannot_tell(a: str, b: str) -> str:
    return f"Trace can't tell which of {a} and {b} is older: put them in place of OLDER and NEWER, the older one first."


def _junit(folder: Path, name: str, failing: int, stamp: str, *more: str) -> Ran:
    cases = "".join(
        f'<testcase classname="t" name="c{i}">{"<failure message=" + chr(34) * 2 + "/>" if i < failing else ""}</testcase>'
        for i in range(30))
    (folder / f"{name}.xml").write_text(
        f'<testsuites><testsuite name="s" timestamp="{stamp}">{cases}</testsuite></testsuites>', encoding="utf-8")
    return _run(folder, "import", "junit", f"{name}.xml", "--store", "st", "--run", name, *more)


def _table(folder: Path, name: str, failing: int, modified: int, *more: str) -> Ran:
    rows = "".join(f"c{i},{'fail' if i < failing else 'ok'}\n" for i in range(30))
    (folder / f"{name}.csv").write_text("id,result\n" + rows, encoding="utf-8")
    os.utime(folder / f"{name}.csv", (modified, modified))
    return _run(folder, "import", "table", f"{name}.csv", "--store", "st", "--run", name, *TABLE, *more)


def _run(folder: Path, *argv: str) -> Ran:
    with chdir(folder):
        ran = trace(argv)
    assert ran.code == 0, ran.text
    return ran


def _recorded(folder: Path, run: str) -> dict[str, Any]:
    held = Store(folder / "st").manifest(run).environment["import"]
    assert isinstance(held, dict)
    return held


# ---------- what is recorded, and what it says ----------


@pytest.mark.parametrize(("stamp", "zoned"), [
    ("2026-12-20T10:00:00Z", True), ("2026-12-20T10:00:00+05:30", True), ("2026-12-20T10:00:00", False)])
def test_the_run_keeps_whether_its_start_had_a_zone(tmp_path: Path, stamp: str, zoned: bool) -> None:
    _junit(tmp_path, "r", 5, stamp)
    assert _recorded(tmp_path, "r")["zoned"] is zoned
    assert "zone" not in _recorded(tmp_path, "r")


def test_a_start_that_was_given_or_is_the_file_s_keeps_no_such_mark(tmp_path: Path) -> None:
    _table(tmp_path, "filed", 5, 1_766_311_200)
    _junit(tmp_path, "given", 5, "2026-12-20T10:00:00", "--started", "2026-12-20T10:00:00Z")
    assert "zoned" not in _recorded(tmp_path, "filed") and "zoned" not in _recorded(tmp_path, "given")


class _Held:
    """A store that holds runs only by when each started and what its import recorded."""

    def __init__(self, runs: dict[str, tuple[datetime, dict[str, Any] | None]]) -> None:
        self.runs = runs

    def manifest(self, run: str) -> SimpleNamespace:
        at, recorded = self.runs[run]
        return SimpleNamespace(
            environment={} if recorded is None else {"import": recorded}, created_at=at.isoformat(),
            status="complete", target_id="import/junit", backend="import:junit")


def _pair(folder: Path, first: dict[str, Any] | None, second: dict[str, Any] | None,
          apart: timedelta) -> tuple[names.Index, names.Named, names.Named]:
    """The runs a and b as Trace lists them, b recorded as started ``apart`` after a."""
    held = _Held({"a": (AT, first), "b": (AT + apart, second)})
    index = names.index(held, ["a", "b"], str(folder))
    by_id = {r.run_id: r for r in index.runs}
    return index, by_id["a"], by_id["b"]


AT = datetime(2026, 12, 20, 12, tzinfo=UTC)
ZONED = {"started_from": "file", "zoned": True}
BARE = {"started_from": "file", "zoned": False}
LONDON = {"started_from": "file name", "zone": {"name": "GMT", "offset": "UTC+00:00"}}
TOKYO = {"started_from": "file name", "zone": {"name": "JST", "offset": "UTC+09:00"}}


@pytest.mark.parametrize(("older", "newer", "hours"), [
    (None, None, 0), (ZONED, None, 0), ({"started_from": "given"}, {"started_from": "earliest span"}, 0),
    # a clock read as UTC names a moment from 14 hours before it to 12 hours after
    (BARE, ZONED, 12), (ZONED, BARE, 14), (BARE, BARE, 26),
    # a mark an earlier version did not write is a zone not known
    ({"started_from": "file"}, ZONED, 12),
    # a name's clock was read in the zone kept beside it, which need not be the writer's
    (LONDON, ZONED, 12), (TOKYO, ZONED, 21), (ZONED, TOKYO, 5), (TOKYO, TOKYO, 26),
    ({"started_from": "file name"}, ZONED, 26)])
def test_an_order_is_known_past_what_the_two_starts_may_be_off(
        tmp_path: Path, older: dict[str, Any] | None, newer: dict[str, Any] | None, hours: int) -> None:
    for seconds, said in ((0, _cannot_tell("a", "b")), (1, None)):
        index, a, b = _pair(tmp_path, older, newer, timedelta(hours=hours, seconds=seconds))
        assert index.order_words(a, b) == said, seconds
        assert (a.before(b), b.before(a)) == ((None, None) if said else (True, False))


@pytest.mark.parametrize("recorded", [{"started_from": "file time"}, {"started_from": None}, {}])
def test_a_file_s_own_time_is_never_an_order(tmp_path: Path, recorded: dict[str, Any]) -> None:
    index, filed, other = _pair(tmp_path, recorded, None, timedelta(days=900))
    assert index.order_words(filed, other) == _cannot_tell("a", "b")
    assert filed.before(other) is None and other.before(filed) is None


# ---------- runs and import ----------


def test_a_start_with_no_zone_is_not_put_before_one_an_hour_away(tmp_path: Path) -> None:
    """``old`` ran at 10:00 in UTC; ``new`` an hour later on a machine at UTC-05:00, whose clock read
    06:00 and wrote no zone. Read as UTC, the newer one starts four hours earlier."""
    _junit(tmp_path, "old", 15, "2026-12-20T10:00:00Z")
    second = _junit(tmp_path, "new", 5, "2026-12-20T06:00:00")
    said = _cannot_tell("new", "old")
    assert second.out.splitlines()[-3] == said and LATER not in second.out
    assert _run(tmp_path, "runs", "--store", "st").out.splitlines()[-3] == said


def test_starts_days_apart_have_an_order_with_no_zone(tmp_path: Path) -> None:
    _junit(tmp_path, "old", 15, "2026-12-20T10:00:00")
    second = _junit(tmp_path, "new", 5, "2026-12-22T10:00:00")
    assert second.out.splitlines()[-3] == f"The command below compares old with new, {LATER}"
    assert "can't tell which" not in _run(tmp_path, "runs", "--store", "st").text


def test_the_import_s_json_says_it_on_stderr_as_runs_does(tmp_path: Path) -> None:
    _table(tmp_path, "old", 15, 1_766_311_200)
    ran = _table(tmp_path, "new", 5, 1_766_224_800, "--json")
    said = f"note: {_cannot_tell('new', 'old')}\n"
    assert ran.err == said and json.loads(ran.out)["next"].startswith("poisson-trace fix-check OLDER NEWER ")
    assert _run(tmp_path, "runs", "--store", "st", "--event", "missed", "--json").err == said


def test_an_import_whose_order_is_known_adds_no_note(tmp_path: Path) -> None:
    _junit(tmp_path, "old", 15, "2026-12-20T10:00:00Z")
    assert _junit(tmp_path, "new", 5, "2026-12-20T10:00:01Z", "--json").err == ""


# ---------- where and fix-check ----------


def test_where_says_that_it_does_not_know_which_run_is_the_older(tmp_path: Path) -> None:
    _table(tmp_path, "x", 15, 1_766_311_200)
    _table(tmp_path, "y", 5, 1_766_224_800)
    ran = _run(tmp_path, "where", "x", "--store", "st", "--event", "missed")
    said = _cannot_tell("x", "y")
    assert ran.out.splitlines()[-3] == said and ran.text.count(said) == 1
    assert ran.out.splitlines()[-1].startswith("next: poisson-trace fix-check OLDER NEWER ")
    doc = _run(tmp_path, "where", "x", "--store", "st", "--event", "missed", "--json")
    assert doc.err == f"note: {said}\n" and said not in doc.out


def test_where_says_nothing_of_an_order_that_is_known(tmp_path: Path) -> None:
    _junit(tmp_path, "old", 15, "2026-12-20T10:00:00Z")
    _junit(tmp_path, "new", 5, "2026-12-20T11:00:00Z")
    assert "older" not in _run(tmp_path, "where", "new", "--store", "st", "--event", "missed").text


@pytest.mark.parametrize("known", [True, False])
def test_fix_check_says_the_new_run_started_first_only_where_it_did(tmp_path: Path, known: bool) -> None:
    if known:
        _junit(tmp_path, "old", 15, "2026-12-20T10:00:00Z")
        _junit(tmp_path, "new", 5, "2026-12-20T09:00:00Z")
    else:
        _table(tmp_path, "old", 15, 1_766_311_200)
        _table(tmp_path, "new", 5, 1_766_224_800)
    ran = _run(tmp_path, "fix-check", "old", "new", "--store", "st", *ASKED)
    for said in ("the one you gave as new started first", "Check the order", "Check which run is newer", "if the order is right"):
        assert (said in ran.out) is known, said
    assert ran.out.startswith("different  the new version failed less often")


# ---------- the earliest of several times ----------


def _evals(folder: Path, name: str, stamps: list[str]) -> Ran:
    files = []
    for k, stamp in enumerate(stamps):
        run = f"{name}{k}"
        docs: list[dict[str, Any]] = [{"spec": {"completion_fns": ["m"], "eval_name": "e.v0", "created_at": stamp, "run_id": run}}]
        docs += [{"run_id": run, "event_id": i, "sample_id": f"c{k}.{i}", "type": "match", "created_by": "", "created_at": stamp,
                  "data": {"correct": i % 3 != 0, "expected": "a", "picked": "a", "sampled": "a"}} for i in range(12)]
        (folder / f"{run}.jsonl").write_text("".join(json.dumps(d) + "\n" for d in docs), encoding="utf-8")
        files.append(f"{run}.jsonl")
    return _run(folder, "import", "openai-evals", *files, "--store", "st", "--run", name)


def test_the_earliest_start_is_the_earliest_time_not_the_first_text(tmp_path: Path) -> None:
    """``10:00:00Z`` is before ``10:00:00.900000Z``, and as text it is after it."""
    _evals(tmp_path, "old", ["2026-12-20T10:00:00.900000Z", "2026-12-20T10:00:00Z"])
    assert Store(tmp_path / "st").manifest("old").created_at.startswith("2026-12-20T10:00:00Z")
    second = _evals(tmp_path, "new", ["2026-12-20T10:00:00.500000Z"])
    assert second.out.splitlines()[-1].startswith("next: poisson-trace fix-check old new ")
    assert _recorded(tmp_path, "old")["zoned"] is True


def test_one_time_with_no_zone_among_several_is_a_start_with_none(tmp_path: Path) -> None:
    _evals(tmp_path, "r", ["2026-12-20T10:00:00Z", "2026-12-20T11:00:00"])
    assert _recorded(tmp_path, "r")["zoned"] is False


@pytest.mark.parametrize(("second", "zoned"), [("2026-12-20T10:00:00Z", True), ("2026-12-20T10:00:00", False)])
@pytest.mark.parametrize("tool", ["inspect", "promptfoo"])
def test_the_other_readers_of_a_written_start_read_it_the_same_way(
        tmp_path: Path, tool: str, second: str, zoned: bool) -> None:
    source, part, key, argv = {"inspect": (IN_JSON, "eval", "created", in_argv),
                               "promptfoo": (PF_JSON, "results", "timestamp", pf_argv)}[tool]
    held = json.loads(source.read_text(encoding="utf-8"))
    files = [tmp_path / "a.json", tmp_path / "b.json"]
    for file, stamp in zip(files, ("2026-12-20T10:00:00.900000Z", second), strict=True):
        held[part][key] = stamp
        file.write_text(json.dumps(held), encoding="utf-8")
    ran = run_import(argv(files, tmp_path / "st", "r"))
    assert ran.code == 0, ran.err
    assert Store(tmp_path / "st").manifest("r").created_at.startswith("2026-12-20T10:00:00Z")
    assert _recorded(tmp_path, "r")["zoned"] is zoned
