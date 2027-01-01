"""Every command Trace prints holds the command and nothing else.

zsh, the shell macOS opens, reads no comment at its prompt: the words after a ``#`` go to the
command, and its error is about them. So what stands for a word in capitals is said in the
sentence above the command, and no ``next:`` line and no command in a summary ends in a comment.
Each place that prints a form to fill in is run here: an import, ``runs``, ``where``, the app's
home and the refusals of ``fix-check``, ``compare`` and ``changes``; ``docs/`` shows no such line."""

from __future__ import annotations

import json
import re
import shlex
from pathlib import Path

import pytest

from app_support import drive
from declared_support import config_text, run_of, store_of
from look_support import Ran, chdir, trace

ROOT = Path(__file__).resolve().parents[1]
SIZE = {"fix-check": ["--inputs", "all", "--max-mde", "0.2"], "compare": ["--max-mde-hr", "1.5"], "changes": []}
IN_PLACE = "put them in place of OLDER and NEWER, the older one first."


def _run(folder: Path, *argv: str) -> Ran:
    with chdir(folder):
        return trace(argv)


def _table(folder: Path, name: str) -> list[str]:
    rows = "".join(f"q{i},{'bad' if i < 5 else 'good'}\n" for i in range(20))
    (folder / f"{name}.csv").write_text("case,result\n" + rows, encoding="utf-8")
    return ["import", "table", f"{name}.csv", "--store", "st", "--run", name, "--case-column", "case",
            "--outcome-column", "result", "--failed", "bad"]


def _commands(ran: Ran) -> list[str]:
    """The commands of an answer or a refusal: its next lines, and those a summary quotes."""
    nexts = [line.strip().removeprefix("next: ") for line in ran.text.splitlines() if line.strip().startswith("next: ")]
    return nexts + re.findall(r"`(poisson-[^`]+)`", ran.text)


def _bare(ran: Ran) -> None:
    commands = _commands(ran)
    assert commands, ran.text
    for command in commands:
        assert "#" not in command, command
        shlex.split(command)


@pytest.fixture
def unordered(tmp_path: Path) -> Path:
    """Two imports whose order is not known: a file's own time orders nothing."""
    for name in ("before", "after"):
        ran = _run(tmp_path, *_table(tmp_path, name))
        assert ran.code == 0, ran.text
    (tmp_path / "trace.toml").write_text(config_text(["missed"], "st"), encoding="utf-8")
    return tmp_path


def test_the_first_import_says_what_old_and_new_are_above_the_command(tmp_path: Path) -> None:
    ran = _run(tmp_path, *_table(tmp_path, "before"))
    _bare(ran)
    *_, said, _blank, line = ran.out.rstrip("\n").splitlines()
    assert line == "next: poisson-trace fix-check OLD NEW --store st --event missed --inputs all --max-mde X"
    assert said.startswith("In the command below, put before and the other version's run, imported into the same store, "
                           "in place of OLD and NEW, the older one first."), said


def test_the_second_import_and_runs_and_where_say_which_runs_they_are(tmp_path: Path) -> None:
    _run(tmp_path, *_table(tmp_path, "before"))
    event = ["--store", "st", "--event", "missed"]
    for argv in (_table(tmp_path, "after"), ["runs", *event], ["where", "after", *event], ["where", "before", *event]):
        ran = _run(tmp_path, *argv)
        assert ran.code == 0, ran.text
        _bare(ran)
        assert f"Trace can't tell which of after and before is older: {IN_PLACE}\n" in ran.out, ran.out
        told = _run(tmp_path, *argv, "--json") if argv[0] != "import" else None
        if told is not None:
            assert "#" not in json.loads(told.out)["next"] and IN_PLACE in told.err


def test_where_on_a_run_alone_says_what_the_form_s_words_are(tmp_path: Path) -> None:
    store_of(tmp_path / "st", [run_of("only", {"unpaid": 4, "ok": 11}, failures=["unpaid"])])
    ran = _run(tmp_path, "where", "only", "--store", "st", "--event", "unpaid")
    assert ran.code == 0, ran.text
    _bare(ran)
    *_, said, _blank, line = ran.out.rstrip("\n").splitlines()
    assert line.startswith("next: poisson-trace fix-check OLD NEW ")
    assert said.startswith(
        "In the command below, put only and the other version's run in place of OLD and NEW, the older one first."), said


@pytest.mark.parametrize("verb", SIZE)
@pytest.mark.parametrize(("words", "said"), [
    (("previous", "latest"), "put the two names in place of OLDER and NEWER, the older version first"),
    (("before", "latest"), "put the name of the one you mean in place of NEWER"),
    (("previous", "after"), "put the name of the one you mean in place of OLDER")])
def test_a_refusal_says_it_in_its_sentence(unordered: Path, verb: str, words: tuple[str, str], said: str) -> None:
    ran = _run(unordered, verb, *words, *SIZE[verb])
    assert ran.code == 1 and ran.out == "", ran.text
    _bare(ran)
    assert said in next(line for line in ran.err.splitlines() if line.startswith("error: ")), ran.err


def test_a_tasks_run_on_its_own(tmp_path: Path) -> None:
    (tmp_path / "h-2" / "episodes").mkdir(parents=True)
    (tmp_path / "h-2" / "tasks").mkdir()
    (tmp_path / "h-2" / "report.json").write_text('{"schema": "poisson-tasks.test-report/1"}', encoding="utf-8")
    ran = _run(tmp_path, "import", "h-2")
    assert ran.code == 1, ran.text
    _bare(ran)
    assert "(below, h-2 is BEFORE or AFTER)" in ran.err


def test_the_app_s_home_says_it_on_a_line_of_its_own(unordered: Path) -> None:
    rows = [" ".join(row.split()) for row in drive(unordered, []).last.rows]
    (at,) = [i for i, row in enumerate(rows) if "fix-check OLDER NEWER" in row]
    assert "#" not in rows[at]
    assert any(row.startswith("order") and "after and before" in row for row in rows[at:]), rows


def test_an_order_the_starts_tell_can_be_swapped(tmp_path: Path) -> None:
    for hour, name in enumerate(("before", "after")):
        cases = "".join(f'<testcase classname="t" name="c{i}"/>' for i in range(20))
        (tmp_path / f"{name}.xml").write_text(
            f'<testsuite name="s" tests="20" timestamp="2026-12-20T0{hour}:00:00Z">{cases}</testsuite>', encoding="utf-8")
        ran = _run(tmp_path, "import", "junit", f"{name}.xml", "--store", "st", "--run", name)
    assert ("The command below compares before with after, the version that ran later. If you know that order is wrong, "
            "swap the two names.\n") in ran.out


def test_no_page_shows_a_command_that_ends_in_a_comment() -> None:
    pages = [ROOT / "README.md", *(ROOT / "docs").rglob("*.md"), *(ROOT / "src").rglob("SKILL.md")]
    assert len(pages) > 20
    found = [
        f"{page.relative_to(ROOT)}:{n}" for page in pages
        for n, line in enumerate(page.read_text(encoding="utf-8").splitlines(), start=1)
        if re.search(r"(OLDER NEWER|OLD NEW|BEFORE AFTER)\b[^`]*\s#\s", line)]
    assert found == []
