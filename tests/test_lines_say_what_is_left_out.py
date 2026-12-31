"""Lines that left something out now say it: the inputs a table cuts that still fail, the tries with
no outcome beside where's count, a start with no time zone; and where's next command runs."""

from __future__ import annotations

import json
import shlex
import shutil
from dataclasses import replace
from pathlib import Path

import pytest
from poisson_prove.store import EpisodeRecord, Store, config_hash

from conftest import Row, build_store, roots
from look_support import Ran, chdir, trace
from otel_support import EPOCH, sid, span, tid
from service_fields_support import group, request
from three_tools_support import IN_JSON, PF_JSON, in_argv, pf_argv

FIXTURES = Path(__file__).parent / "fixtures"
EVENT = ["--store", "st", "--event", "missed"]
SIZE = ["--inputs", "all", "--max-mde", "0.2"]


def _run(folder: Path, *argv: str) -> Ran:
    with chdir(folder):
        ran = trace(argv)
    assert ran.code == 0, ran.text
    return ran


def _junit(folder: Path, name: str, cases: dict[str, list[bool]], stamp: str) -> None:
    """One report for each try; ``cases`` holds, for each, whether it failed."""
    files = []
    for k in range(len(next(iter(cases.values())))):
        held = "".join(f'<testcase classname="t" name="{c}">{"<failure/>" if failed[k] else ""}</testcase>'
                       for c, failed in cases.items())
        (folder / f"{name}{k}.xml").write_text(
            f'<testsuites><testsuite name="s" timestamp="{stamp}">{held}</testsuite></testsuites>', encoding="utf-8")
        files.append(f"{name}{k}.xml")
    _run(folder, "import", "junit", *files, "--store", "st", "--run", name, "--case", "name")


# ---------- the inputs a table leaves out ----------


def _versions(folder: Path, still: int) -> None:
    """Twelve inputs, three tries each: ten change, and ``still`` of the other two fail throughout."""
    changed = [f"a{i:02}" for i in range(10)]
    same = {f"z{i}": [i < still] * 3 for i in range(2)}
    _junit(folder, "old", {**{c: [True] * 3 for c in changed}, **same}, "2026-12-20T10:00:00Z")
    _junit(folder, "new", {**{c: [False] * 3 for c in changed}, **same}, "2026-12-20T11:00:00Z")


@pytest.mark.parametrize(("argv", "second"), [
    (["changes", "old", "new", *EVENT], "B"), (["fix-check", "old", "new", *EVENT, *SIZE], "new")])
def test_the_cut_line_counts_those_that_still_fail_and_its_command_lists_them(
        tmp_path: Path, argv: list[str], second: str) -> None:
    _versions(tmp_path, 2)
    lines = _run(tmp_path, *argv).out.splitlines()
    (cut,) = [line for line in lines if "inputs shown" in line]
    command = "poisson-trace changes old new --store st --event missed --top 12"
    assert cut == ("10 of 12 inputs shown, by ascending p; --json lists all. Of the 2 left out, 2 failed at least once "
                   f"in {second}: `{command}` lists every input.")
    rows = [f'| {{"case":"{c}"}} |' for c in ("z0", "z1")]
    assert not [line for line in lines if line.startswith(tuple(rows))]
    whole = _run(tmp_path, *shlex.split(command)[1:]).out
    assert all(f"\n{row}" in whole for row in rows) and "inputs shown" not in whole


def test_only_those_that_fail_are_counted(tmp_path: Path) -> None:
    _versions(tmp_path, 1)
    assert "Of the 2 left out, 1 failed at least once in B" in _run(tmp_path, "changes", "old", "new", *EVENT).out


@pytest.mark.parametrize("argv", [["changes", "old", "new", *EVENT], ["fix-check", "old", "new", *EVENT, *SIZE]])
def test_where_none_left_out_fails_the_line_is_as_it_was(tmp_path: Path, argv: list[str]) -> None:
    _versions(tmp_path, 0)
    assert "10 of 12 inputs shown, by ascending p; --json lists all." in _run(tmp_path, *argv).out.splitlines()


def test_one_left_out_that_failed_only_in_the_old_version_is_not_counted(tmp_path: Path) -> None:
    fixed = {f"a{i:02}": [True] * 3 for i in range(12)}
    _junit(tmp_path, "old", fixed, "2026-12-20T10:00:00Z")
    _junit(tmp_path, "new", {c: [False] * 3 for c in fixed}, "2026-12-20T11:00:00Z")
    out = _run(tmp_path, "changes", "old", "new", *EVENT).out
    assert "10 of 12 inputs shown, by ascending p; --json lists all." in out.splitlines()


@pytest.mark.parametrize(("verdict", "carried"), [("c0,pass", ""), ("last,fail", "--verdicts v.csv ")])
def test_the_command_reads_the_verdicts_file_where_it_filled_an_outcome(
        tmp_path: Path, verdict: str, carried: str) -> None:
    """``last`` has no outcome in either run: with the file's it fails in both, and is an input more."""
    for run, day in (("old", "20"), ("new", "21")):
        rows = "".join(f"c{i},ok\n" for i in range(10)) + "d,bad\nlast,\n"
        (tmp_path / f"{run}.csv").write_text("case,out\n" + rows, encoding="utf-8")
        _run(tmp_path, "import", "table", f"{run}.csv", "--store", "st", "--run", run, "--case-column", "case",
             "--outcome-column", "out", "--failed", "bad", "--started", f"2026-12-{day}T10:00:00Z")
    (tmp_path / "v.csv").write_text(f"case,outcome\n{verdict}\n", encoding="utf-8")
    out = _run(tmp_path, "changes", "old", "new", *EVENT, "--top", "0", "--verdicts", "v.csv").out
    (command,) = [line.split("`")[1] for line in out.splitlines() if "inputs shown" in line]
    shared = 12 if carried else 11
    assert command == f"poisson-trace changes old new --store st --event missed {carried}--top {shared}"
    whole = _run(tmp_path, *shlex.split(command)[1:]).out
    assert "inputs shown" not in whole and ('{"case":"last"}' in whole) is bool(carried)


# ---------- where ----------


@pytest.fixture
def stored(tmp_path: Path) -> Path:
    shutil.copytree(FIXTURES / "cs", tmp_path / "prove-runs")
    _run(tmp_path, "init", "--yes")
    return tmp_path


def test_where_s_first_line_counts_the_tries_with_no_outcome(stored: Path) -> None:
    said = _run(stored, "where", "latest").out.splitlines()[0]
    assert said == ("ok  7 of 21 tries failed (3 more had no outcome); their last steps: 4 at a model call and 3 at an "
                    "agent step (not necessarily the cause)")


def test_where_counts_them_where_none_failed_too(tmp_path: Path) -> None:
    """The run declares the outcome ``wrong``, which none of its three tries has; one has none."""
    from poisson_prove.trace import Declaration

    rows = [Row({"input": f"i{k}"}, None if k == 2 else "right", roots(["agent", "llm"]), t=2.0,
                error="stopped" if k == 2 else None) for k in range(3)]
    build_store(tmp_path / "st", "r", rows, declared=Declaration(outcomes=["right", "wrong"]))
    said = _run(tmp_path, "where", "r", "--store", "st", "--event", "wrong").out.splitlines()[0]
    assert said == "ok  none of 2 tries failed (wrong); 1 more had no outcome"


def _traced(folder: Path, case: str) -> None:
    """A run of one failed try, with its trace."""
    line = request(group([span(tid(1), sid(1, 1), "root", EPOCH, EPOCH + 10**8, attrs={
        "gen_ai.operation.name": "invoke_agent", "case": case}, status="error")], {"service.name": "a"}))
    (folder / "t.jsonl").write_text(json.dumps(line) + "\n", encoding="utf-8")
    _run(folder, "import", "otel", "t.jsonl", "--store", "st", "--run", "traced", "--episode-from", "trace",
         "--case-from", "attr:case", "--outcome-from", "status", "--started", "2026-12-25T10:00:00Z")


def _next(ran: Ran) -> list[str]:
    return shlex.split(ran.out.splitlines()[-1].removeprefix("next: poisson-trace "))


def test_where_ends_on_a_command_that_runs_when_the_run_before_has_no_traces(tmp_path: Path) -> None:
    _traced(tmp_path, "c0")
    # the same import, an earlier start and no trace stored: two tools' imports are no pair
    store = Store(tmp_path / "st")
    store.create_run(replace(store.manifest("traced"), run_id="plain", name="plain", status="partial",
                             created_at="2026-12-20T10:00:00.000000Z"))
    config = {"case": "c0"}
    store.append("plain", [EpisodeRecord(
        run_id="plain", config_hash=config_hash(config), config=config, seed=k, replicate_index=k, outcome=outcome, t=1.0,
        horizon=10.0, confidence=None, meta={}, error=None, wall_time=1.0, backend_meta={})
        for k, outcome in enumerate(("met", "missed"))])
    store.mark_complete("plain")
    ran = _run(tmp_path, "where", "traced", *EVENT)
    assert _next(ran) == ["fix-check", "plain", "traced", *EVENT, *SIZE]
    assert ("- Next: The run before this one has no traces, so compare their failures alone: `poisson-trace fix-check "
            "plain traced --store st --event missed --inputs all --max-mde X`, choosing X before you look.") in ran.out
    _run(tmp_path, *_next(ran))


def test_where_does_not_name_a_run_before_that_shares_no_input(tmp_path: Path) -> None:
    _junit(tmp_path, "plain", {"other": [True]}, "2026-12-20T10:00:00Z")
    _traced(tmp_path, "c0")
    ran = _run(tmp_path, "where", "traced", *EVENT)
    assert "plain" not in ran.out
    assert _next(ran)[:3] == ["fix-check", "OLD", "NEW"]


# ---------- a start with no zone ----------


@pytest.mark.parametrize("argv", [["changes", "old", "new", *EVENT], ["fix-check", "old", "new", *EVENT, *SIZE]])
@pytest.mark.parametrize(("stamp", "apart"), [
    ("2026-12-20T06:00:00", "4 h 0 min"), ("2026-12-20T10:00:20", "20 s"), ("2026-12-24T06:00:00", "92 h 0 min")])
def test_how_far_apart_two_runs_started_is_not_said_of_a_start_with_no_zone(
        tmp_path: Path, argv: list[str], stamp: str, apart: str) -> None:
    _junit(tmp_path, "old", {"c0": [True], "c1": [False]}, "2026-12-20T10:00:00Z")
    _junit(tmp_path, "new", {"c0": [False], "c1": [False]}, stamp)
    out = _run(tmp_path, *argv).out
    why = "the start of new has no time zone and may be hours off"
    assert f"- Their recorded starts are {apart} apart, but {why}. Trace can't tell whether" in out
    assert f"- the two recorded starts are {apart} apart; {why}\n" in out
    assert "They started" not in out and "the two runs started" not in out and "within a minute" not in out


def test_two_starts_with_no_zone_are_both_named(tmp_path: Path) -> None:
    _junit(tmp_path, "old", {"c0": [True]}, "2026-12-20T10:00:00")
    _junit(tmp_path, "new", {"c0": [False]}, "2026-12-20T12:00:00")
    out = _run(tmp_path, "changes", "old", "new", *EVENT).out
    assert "- the two recorded starts are 2 h 0 min apart; the starts of old and new have no time zone and may be hours off\n" in out


def test_two_starts_with_a_zone_are_said_as_they_were(tmp_path: Path) -> None:
    _junit(tmp_path, "old", {"c0": [True]}, "2026-12-20T10:00:00Z")
    _junit(tmp_path, "new", {"c0": [False]}, "2026-12-20T12:00:00Z")
    out = _run(tmp_path, "changes", "old", "new", *EVENT).out
    assert "- They started 2 h 0 min apart. " in out and "- the two runs started 2 h 0 min apart\n" in out


@pytest.mark.parametrize(("tool", "note"), [
    ("inspect", "the log's eval.created carries no zone, so it was read as UTC"),
    ("promptfoo", "the file's timestamp carries no zone, so it was read as UTC")])
@pytest.mark.parametrize("zone", ["", "Z"])
def test_an_import_says_that_its_start_had_no_zone(tmp_path: Path, tool: str, note: str, zone: str) -> None:
    source, part, key, argv = {"inspect": (IN_JSON, "eval", "created", in_argv),
                               "promptfoo": (PF_JSON, "results", "timestamp", pf_argv)}[tool]
    held = json.loads(source.read_text(encoding="utf-8"))
    held[part][key] = f"2026-12-20T10:00:00{zone}"
    (tmp_path / "f.json").write_text(json.dumps(held), encoding="utf-8")
    out = _run(tmp_path, "import", *map(str, argv(tmp_path / "f.json", tmp_path / "st", "r"))).out
    said = "" if zone else f" ({note})"
    assert f"- Its start time is a time the tool wrote in the file{said}.\n" in out
    assert f"from: file{said}\n" in out
