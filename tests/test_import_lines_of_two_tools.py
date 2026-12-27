"""A folder that holds the files of two tools, given to ``import`` or to a verb with no tool named,
is refused with one import line for each file, as ``init`` prints them: each runs as printed once
the words in capitals are filled in."""

from __future__ import annotations

import re
import shlex
from pathlib import Path

import pytest

from look_support import chdir, trace

SUITE = '<testsuites><testsuite name="s"><testcase classname="a" name="t1"/><testcase classname="a" name="t2"><failure message="x"/></testcase></testsuite></testsuites>'
TABLE = "question,result\n" + "".join(f"q{i},{'pass' if i % 3 else 'fail'}\n" for i in range(9))


@pytest.fixture
def mixed(tmp_path: Path) -> Path:
    (tmp_path / "mixed").mkdir()
    (tmp_path / "mixed" / "before.xml").write_text(SUITE, encoding="utf-8")
    (tmp_path / "mixed" / "before.csv").write_text(TABLE, encoding="utf-8")
    (tmp_path / "other").mkdir()
    (tmp_path / "other" / "after.xml").write_text(SUITE, encoding="utf-8")
    return tmp_path


def _lines(text: str) -> list[str]:
    return re.findall(r"^  next: (poisson-trace import (?!--help).*)$", text, re.M)


def _run_each(folder: Path, lines: list[str]) -> None:
    for line in lines:
        words = ["question" if w == "CASE" else w for w in shlex.split(line)[1:]]
        with chdir(folder):
            ran = trace(words)
        assert ran.code == 0, (line, ran.text)


@pytest.mark.parametrize("argv", [["import", "mixed"], ["import", "mixed", "--store", "st"], ["fix-check", "mixed", "other", "--event", "missed", "--inputs", "all", "--max-mde", "0.2"], ["where", "mixed", "--event", "missed"]],
                         ids=["import", "import with a store", "fix-check", "where"])
def test_each_file_s_line_runs_as_printed(mixed: Path, argv: list[str]) -> None:
    with chdir(mixed):
        ran = trace(argv)
    assert ran.code == 1, ran.text
    assert ran.err.startswith("error: mixed holds the files of 2 tools, before.csv (table), before.xml (junit); one import reads one tool's: "
                              "import each file with its line below (a word in capitals is yours to fill in), or name the tool "
                              "before the folder to read its files as one run\n")
    store = "st" if "--store" in argv else "trace-store"
    assert _lines(ran.err) == [
        f"poisson-trace import table mixed/before.csv --store {store} --run before-table --case-column CASE --outcome-column result --failed fail",
        f"poisson-trace import junit mixed/before.xml --store {store} --run before-junit"]
    _run_each(mixed, _lines(ran.err))


def test_a_config_s_store_is_the_one_in_the_lines(mixed: Path) -> None:
    (mixed / "trace.toml").write_text('version = 1\n[store]\npath = "kept"\n[events]\nfailed = ["missed"]\n', encoding="utf-8")
    with chdir(mixed):
        ran = trace(["import", "mixed"])
    assert len(_lines(ran.err)) == 2 and all("--store kept " in line for line in _lines(ran.err)), ran.err


def test_the_lines_are_those_init_prints(mixed: Path) -> None:
    (mixed / "other" / "after.xml").unlink()
    with chdir(mixed):
        asked = trace(["import", "mixed"])
        setup = trace(["init", "--yes", "--import"])
    assert setup.code == 1 and _lines(setup.err) == _lines(asked.err), setup.err


def test_the_tool_named_before_the_folder_reads_its_files(mixed: Path) -> None:
    with chdir(mixed):
        ran = trace(["import", "junit", "mixed", "--store", "st"])
    assert ran.code == 0, ran.text
