"""``init``'s questions about a folder of tables, at a terminal: an answer the files cannot be read
by shows what is there and is asked again, and each column question lists the file's columns, the
outcome column its listing named as the default. With ``--yes``, or no terminal, an answer that
does not fit ends the setup as before."""

from __future__ import annotations

from pathlib import Path

import pytest

from setup_support import config, here, init_yes, scratch_home, tty, work  # noqa: F401

COLUMNS = "  columns: question, result, seconds"
CASE = "Which column identifies a case across versions?"
OUTCOME = "Which column holds each row's outcome? [result]"
FAILED = "Which of its values mean a failure? Separate them with commas:"


def _table(path: Path, header: str = "question,result,seconds", passes: int = 40, fails: int = 20) -> None:
    rows = [f"q{i},{'pass' if i < passes else 'fail'},{i % 7}" for i in range(passes + fails)]
    path.write_text("\n".join([header, *rows]) + "\n", encoding="utf-8")


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    place = work(tmp_path)
    for name in ("after.csv", "before.csv"):
        _table(place / name)
    return place


def _asked(err: str, question: str) -> int:
    return err.count(question)


def test_a_wrong_failure_word_shows_the_values_and_asks_again(folder: Path) -> None:
    ran = tty(["init"], ["", "question", "result", "failed", "fail", ""], cwd=folder)
    assert ran.code == 0, ran.text
    assert '  no cell of the column result reads "failed"; its values are "pass" (80 rows), "fail" (40 rows)\n' in ran.err
    assert _asked(ran.err, FAILED) == 2
    assert config(folder)["events"]["failed"] == ["missed"]


def test_one_wrong_word_among_right_ones_asks_again(folder: Path) -> None:
    ran = tty(["init"], ["", "question", "result", "fail, broken", "fail", ""], cwd=folder)
    assert ran.code == 0, ran.text
    assert 'reads "broken"; its values are' in ran.err and _asked(ran.err, FAILED) == 2


def test_a_wrong_column_shows_the_columns_and_asks_again(folder: Path) -> None:
    ran = tty(["init"], ["", "quest", "question", "resul", "result", "fail", ""], cwd=folder)
    assert ran.code == 0, ran.text
    for wrong in ("quest", "resul"):
        assert f"  after.csv has no column named {wrong}; its columns are: question, result, seconds\n" in ran.err
    assert _asked(ran.err, CASE) == 2 and _asked(ran.err, OUTCOME) == 2


def test_the_case_s_column_is_not_the_outcome_s(folder: Path) -> None:
    ran = tty(["init"], ["", "question", "question", "result", "fail", ""], cwd=folder)
    assert ran.code == 0, ran.text
    assert "  the case is read from question; the outcome is another column\n" in ran.err


def test_the_outcome_column_it_found_is_the_default(folder: Path) -> None:
    ran = tty(["init"], ["", "question", "", "fail", ""], cwd=folder)
    assert ran.code == 0, ran.text
    assert ran.err.count(COLUMNS + "\n") == 2
    assert ran.err.index(COLUMNS) < ran.err.index(CASE) < ran.err.rindex(COLUMNS) < ran.err.index(OUTCOME)
    assert "--case-column question --outcome-column result --failed fail" in ran.out


def test_two_columns_named_as_an_outcome_give_no_default(folder: Path) -> None:
    for name in ("after.csv", "before.csv"):
        _table(folder / name, header="question,result,outcome")
    ran = tty(["init"], ["", "question", "", "result", "fail", ""], cwd=folder)
    assert ran.code == 0, ran.text
    assert "Which column holds each row's outcome? [" not in ran.err
    assert _asked(ran.err, "Which column holds each row's outcome?") == 2


@pytest.mark.parametrize(("flags", "said"), [
    (["--case-column", "question", "--outcome-column", "result", "--failed", "failed"], '--failed "failed" matches no cell of the column result'),
    (["--case-column", "quest", "--outcome-column", "result", "--failed", "fail"], "has no column named quest"),
])
def test_with_yes_a_wrong_answer_still_ends_the_setup(folder: Path, flags: list[str], said: str) -> None:
    ran = init_yes(folder, "--import", *flags)
    assert ran.code == 1 and said in ran.err, ran.text
    assert not (folder / "trace.toml").exists()


# ---------- the word pass ----------


def test_pass_is_a_word_for_success_in_the_lines_init_prints(folder: Path) -> None:
    (folder / "suite.xml").write_text(
        '<testsuites><testsuite name="s"><testcase classname="c" name="t"/></testsuite></testsuites>', encoding="utf-8")
    ran = here(folder, ["init", "--yes"])
    lines = [line for line in ran.text.splitlines() if "poisson-trace import table " in line]
    assert len(lines) == 2, ran.text
    assert all(line.endswith("--outcome-column result --failed fail") for line in lines), lines
