"""The first line printed again above ``next:`` holds each of its words once, however narrow the
window: where the verdict alone is wider than the window, it stays on one row, as it does at the top."""

from __future__ import annotations

from pathlib import Path

import pytest

from look_support import chdir, trace
from terminal_support import run, strip

FIRST = "no significant difference  neither version failed"


@pytest.fixture
def store(tmp_path: Path) -> Path:
    cases = "".join(f'<testcase classname="t" name="c{i}"/>' for i in range(40))
    for name, day in (("old", 21), ("new", 22)):
        (tmp_path / f"{name}.xml").write_text(
            f'<testsuites><testsuite name="s" timestamp="2026-12-{day}T10:00:00Z">{cases}</testsuite></testsuites>', encoding="utf-8")
        with chdir(tmp_path):
            assert trace(["import", "junit", f"{name}.xml", "--store", "st", "--run", name]).code == 0
    return tmp_path


@pytest.mark.parametrize(("cols", "plain"), [(20, False), (22, False), (25, False), (40, False), (22, True)])
def test_the_line_printed_again_holds_its_words_once(store: Path, cols: int, plain: bool) -> None:
    argv = ["fix-check", "old", "new", "--store", "st", "--event", "missed", "--inputs", "all", "--max-mde", "0.5"]
    ran = run([*argv, *(["--plain"] if plain else [])], cwd=store, home=store, cols=cols)
    lines = strip(ran.out).splitlines()
    assert lines[0] == FIRST
    last = max(i for i, line in enumerate(lines) if line.startswith("next: "))
    begins = max(i for i in range(last) if not lines[i].strip()) + 1
    rows = lines[begins:last]
    assert " ".join(" ".join(rows).split()) == " ".join(FIRST.split()), rows
    assert rows[0].startswith("no significant difference") and all(row == row.rstrip() for row in rows), rows
