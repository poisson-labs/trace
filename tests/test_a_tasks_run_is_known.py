"""A folder ``poisson-tasks test`` wrote, given to Trace, is known for what it is.

``where`` said the folder "holds no result file this install reads" and ``import`` that its
``report.json`` was an "unknown tool". Trace reads such a run from the store that ``poisson-tasks
export --to prove`` writes of two of them: the refusal says so and gives the line, filled in where
the run's neighbour is beside it. Tasks numbers an agent's runs in the order it makes them."""

from __future__ import annotations

import json
import shlex
from pathlib import Path

import pytest

from look_support import Ran, chdir, trace

SAID = "is a run of poisson-tasks test, which Trace reads from a store: "


def _report(folder: Path, schema: str = "poisson-tasks.test-report/1") -> None:
    (folder / "tasks").mkdir(parents=True)
    (folder / "episodes").mkdir()
    (folder / "report.json").write_text(json.dumps({"schema": schema, "agent": "python v1.py"}), encoding="utf-8")


def _run(folder: Path, *argv: str) -> Ran:
    with chdir(folder):
        return trace(argv)


def _line(ran: Ran) -> str:
    return ran.err.splitlines()[-1].strip().removeprefix("next: ")


@pytest.mark.parametrize("argv", [
    ["where", "runs/h-2", "--event", "failed"], ["import", "runs/h-2"], ["import", "runs/h-2/report.json"],
    ["import", "tasks", "runs/h-2/report.json"], ["fix-check", "runs/h-1", "runs/h-2", "--event", "failed", "--inputs", "all", "--max-mde", "0.2"]])
def test_each_way_in_gives_the_export_line(tmp_path: Path, argv: list[str]) -> None:
    for n in (1, 2):
        _report(tmp_path / "runs" / f"h-{n}")
    ran = _run(tmp_path, *argv)
    assert ran.code == 1 and SAID in ran.err, ran.text
    assert _line(ran) == "poisson-tasks export --to prove runs/h-1 runs/h-2 --store prove-runs"
    assert not (tmp_path / "prove-runs").exists()


@pytest.mark.parametrize(("asked", "pair"), [("h-1", ["h-1", "h-2"]), ("h-2", ["h-1", "h-2"]), ("h-10", ["h-2", "h-10"])])
def test_the_neighbour_is_the_one_numbered_next_and_the_lower_number_comes_first(tmp_path: Path, asked: str, pair: list[str]) -> None:
    for name in ("h-1", "h-2", "h-10", "other-3"):
        _report(tmp_path / name)
    (tmp_path / "h-9").mkdir()
    words = shlex.split(_line(_run(tmp_path, "import", asked)))
    assert words[4:6] == pair


def test_a_run_on_its_own_gets_the_form(tmp_path: Path) -> None:
    _report(tmp_path / "h-2")
    ran = _run(tmp_path, "import", "h-2")
    assert _line(ran) == "poisson-tasks export --to prove BEFORE AFTER --store prove-runs"
    assert "(below, h-2 is BEFORE or AFTER)" in ran.text


@pytest.mark.parametrize("text", ['{"schema": "someone.else/1"}', "[1]", "not json", ""])
def test_another_report_json_is_refused_as_before(tmp_path: Path, text: str) -> None:
    (tmp_path / "f").mkdir()
    (tmp_path / "f" / "report.json").write_text(text, encoding="utf-8")
    assert "f holds no result file this install reads" in _run(tmp_path, "import", "f").err
    assert "unknown tool f/report.json; this install reads: " in _run(tmp_path, "import", "f/report.json").err
