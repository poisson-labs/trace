"""A command Trace prints to run next runs as printed: it names no failure its runs do not carry, no
scenario one of them lacks and no run by a word a command line reads as an option, and it keeps the
config file the user named."""

from __future__ import annotations

import json
import re
import shlex
import shutil
from pathlib import Path

import pytest

from conftest import CS, Row, build_store, roots
from fixcheck_support import Obs, build_run
from look_support import Ran, chdir, trace

SECOND, THIRD = "2026-01-02T00:00:00.000000Z", "2026-01-03T00:00:00.000000Z"


def _run(folder: Path, *argv: str) -> Ran:
    with chdir(folder):
        ran = trace(argv)
    assert ran.code == 0, ran.text
    return ran


def _next(ran: Ran) -> str:
    return ran.out.rstrip("\n").splitlines()[-1].removeprefix("next: ")


def _runs_as_printed(folder: Path, line: str) -> Ran:
    return _run(folder, *shlex.split(line)[1:])


# ---------- a failure neither run carries ----------


@pytest.fixture
def three(tmp_path: Path) -> Path:
    """Two runs of one set of inputs that fail ``unsolved``, and a newer one of another input that alone
    carries ``crashed``."""
    for run, failing, at in (("old", 3, "2026-01-01T00:00:00.000000Z"), ("new", 1, SECOND)):
        build_run(tmp_path / "st", run, [Obs(c, "unsolved" if i < failing else "ok") for i, c in enumerate("abcdef")], created_at=at)
    build_run(tmp_path / "st", "other", [Obs("z", "ok"), Obs("z", "crashed", replicate_index=1, seed=1)], created_at=THIRD)
    return tmp_path


def test_a_failure_given_that_neither_run_carries_is_left_out(three: Path) -> None:
    line = _next(_run(three, "runs", "--store", "st", "--event", "unsolved", "--event", "crashed"))
    assert " fix-check " in line and line.endswith(" --store st --event unsolved --inputs all --max-mde 0.2"), line
    _runs_as_printed(three, line)


def test_a_failure_of_the_config_that_neither_run_carries_is_left_out(three: Path) -> None:
    (three / "trace.toml").write_text(
        'version = 1\n[store]\npath = "st"\n[events]\nfailed = ["unsolved", "crashed"]\n', encoding="utf-8")
    line = _next(_run(three, "runs"))
    assert line.endswith(" --event unsolved --inputs all --max-mde 0.2") and "--store" not in line, line
    _runs_as_printed(three, line)


def test_with_none_of_the_failures_in_the_two_runs_no_line_names_them(three: Path) -> None:
    ran = _run(three, "runs", "--store", "st", "--event", "crashed")
    assert _next(ran) == "poisson-trace fix-check --help" and "older" not in ran.out


def test_two_runs_in_which_nothing_failed_keep_the_failure_given(tmp_path: Path) -> None:
    """``fix-check`` answers such a pair, so the line names the word though neither run carries it."""
    for run, at in (("old", "2026-01-01T00:00:00.000000Z"), ("new", SECOND)):
        build_run(tmp_path / "st", run, [Obs(c, "ok") for c in "abcdef"], created_at=at)
    build_run(tmp_path / "st", "other", [Obs("z", "missed")], created_at=THIRD)
    line = _next(_run(tmp_path, "runs", "--store", "st", "--event", "missed"))
    assert " fix-check " in line and " --event missed " in line, line
    assert "neither version failed" in _runs_as_printed(tmp_path, line).out


def _traced(store: Path, run: str, at: str, scenarios: list[str], failed: str = "unsolved") -> None:
    rows = [Row({"scenario": s, "case": f"c{i}"}, failed if i % 2 else "ok", roots(["llm", "tool", "llm"][: 1 + i % 3]))
            for s in scenarios for i in range(12)]
    build_store(store, run, rows, target_id="app/v1")
    held = json.loads((store / run / "manifest.json").read_text(encoding="utf-8"))
    held["created_at"] = at
    (store / run / "manifest.json").write_text(json.dumps(held), encoding="utf-8")


def test_the_where_line_names_only_failures_its_run_carries(tmp_path: Path) -> None:
    _traced(tmp_path / "st", "old", "2026-01-01T00:00:00Z", ["refund"], failed="crashed")
    _traced(tmp_path / "st", "new", SECOND, ["refund"])
    line = _next(_run(tmp_path, "runs", "--store", "st", "--event", "unsolved", "--event", "crashed"))
    assert line.startswith("poisson-trace where ") and line.endswith(" --store st --event unsolved"), line
    _runs_as_printed(tmp_path, line)
    line = _next(_run(tmp_path, "runs", "--store", "st", "--event", "crashed"))
    assert line == "poisson-trace where --help"


# ---------- a scenario the run before lacks ----------


@pytest.mark.parametrize(("scenario", "kept"), [("refund", True), ("billing", False)])
def test_where_compares_a_scenario_only_where_both_runs_hold_it(tmp_path: Path, scenario: str, kept: bool) -> None:
    _traced(tmp_path / "st", "old", "2026-01-01T00:00:00Z", ["refund"])
    _traced(tmp_path / "st", "new", SECOND, ["refund", "billing"])
    ran = _run(tmp_path, "where", "new", "--store", "st", "--event", "unsolved", "--scenario", scenario)
    line = _next(ran)
    assert line.startswith("poisson-trace compare ") and (f"--scenario {scenario}" in line) is kept, line
    assert ran.out.count(f"--event unsolved --scenario {scenario}") == (2 if kept else 0)
    _runs_as_printed(tmp_path, line)


# ---------- a name that opens with a dash ----------


def test_a_run_whose_name_opens_with_a_dash_is_given_by_its_number(tmp_path: Path) -> None:
    for run, failing, at in (("-v1", 3, "2026-01-01T00:00:00.000000Z"), ("-v2", 1, SECOND)):
        build_run(tmp_path / "st", run, [Obs(c, "fail" if i < failing else "ok") for i, c in enumerate("abcdef")],
                  target_id="-agent/m", created_at=at)
    listed = _run(tmp_path, "runs", "--store", "st", "--event", "fail")
    assert "  -v1 " in listed.out and "  -v2 " in listed.out
    assert _next(listed) == 'poisson-trace fix-check "#2" "#1" --store st --event fail --inputs all --max-mde 0.2'
    _runs_as_printed(tmp_path, _next(listed))


def test_a_folder_whose_name_opens_with_a_dash_is_given_as_a_path(tmp_path: Path) -> None:
    for name, run in (("-old", "20260925T234602Z-3ea0"), ("-new", "20260925T235434Z-af48")):
        shutil.copytree(CS / run, tmp_path / name)
    ran = _run(tmp_path, "compare", "--event", "unresolved", "--max-mde-hr", "1.5", "--", "-old", "-new")
    assert _next(ran).startswith("poisson-trace fix-check ./-old ./-new "), _next(ran)
    _runs_as_printed(tmp_path, _next(ran))


# ---------- the config file named by flag ----------


@pytest.mark.parametrize("argv", [["import", "mixed"], ["where", "mixed", "--event", "missed"]], ids=["import", "where"])
def test_the_lines_of_two_tools_files_keep_the_config_file(tmp_path: Path, argv: list[str]) -> None:
    (tmp_path / "mixed").mkdir()
    (tmp_path / "mixed" / "a.xml").write_text(
        '<testsuites><testsuite name="s"><testcase classname="a" name="t"/></testsuite></testsuites>', encoding="utf-8")
    (tmp_path / "mixed" / "b.csv").write_text("id,result\nq1,fail\nq2,ok\n", encoding="utf-8")
    (tmp_path / "other").mkdir()
    (tmp_path / "other" / "trace.toml").write_text(
        'version = 1\n[store]\npath = "main"\n[store.prod]\npath = "prod"\n', encoding="utf-8")
    with chdir(tmp_path):
        ran = trace([*argv, "--store", "prod", "--config", "other/trace.toml"])
    assert ran.code == 1, ran.text
    lines = re.findall(r"^  next: (poisson-trace import (?!--help).*)$", ran.err, re.M)
    assert len(lines) == 2 and all(line.endswith(" --config other/trace.toml") and " --store prod " in line for line in lines), lines
    for line in lines:
        _runs_as_printed(tmp_path, line)
    assert sorted(p.name for p in (tmp_path / "other" / "prod").iterdir() if p.name in ("a", "b")) == ["a", "b"]
    assert not (tmp_path / "prod").exists()
