"""Every question ``init`` asks about a folder of tables has an answer it takes. Where the files leave
none, and where a flag given does not fit them, the setup ends before the first question and says why."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from look_support import Ran, trace
from setup_support import config, scratch_home, tty, work  # noqa: F401

IMPORT = "Import them as runs Trace can read? [Y/n]"
CASE = "Which column identifies a case across versions?"
OUTCOME = "Which column holds each row's outcome?"
FAILED = "Which of its values mean a failure? Separate them with commas:"


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    return work(tmp_path)


def _init(folder: Path, answers: list[str], *flags: str) -> Ran:
    return tty(["init", *flags], answers, cwd=folder, interrupt=True)


def _ends_unasked(folder: Path, said: str, *flags: str) -> Ran:
    ran = _init(folder, [""] * 3, *flags)
    assert ran.code == 1 and f"error: {said}" in ran.err, ran.text
    assert IMPORT not in ran.err and CASE not in ran.err and OUTCOME not in ran.err and FAILED not in ran.err
    assert not (folder / "trace.toml").exists() and not (folder / "trace-store").exists()
    return ran


# ---------- files that leave no answer ----------


def test_tables_that_share_only_one_column_are_not_asked_about(folder: Path) -> None:
    (folder / "a.csv").write_text("id,result\nc1,fail\nc2,ok\n", encoding="utf-8")
    (folder / "b.csv").write_text("id,status\nc1,fail\nc2,ok\n", encoding="utf-8")
    ran = _ends_unasked(folder, "the 2 tables found share only the column id, and an import needs two, one for the case and one "
                                "for the outcome, so init asked nothing and imported none; ")
    lines = re.findall(r"^  next: (poisson-trace import table .*)$", ran.err, re.M)
    assert lines == [
        "poisson-trace import table a.csv --store trace-store --run a --case-column id --outcome-column result --failed fail",
        "poisson-trace import table b.csv --store trace-store --run b --case-column id --outcome-column status --failed fail"]
    assert "then run poisson-trace init --force --store trace-store; or give --no-import" in ran.err


def test_tables_that_share_no_column_are_not_asked_about(folder: Path) -> None:
    (folder / "a.csv").write_text("id,result\nc1,fail\nc2,ok\n", encoding="utf-8")
    (folder / "b.csv").write_text("question,status\nc1,fail\nc2,ok\n", encoding="utf-8")
    _ends_unasked(folder, "the 2 tables found share no column, and an import needs two, ")


def test_one_table_of_one_column_is_not_asked_about(folder: Path) -> None:
    (folder / "a.csv").write_text("result\nfail\nok\n", encoding="utf-8")
    _ends_unasked(folder, "a.csv has only the column result, and an import needs two, ")


def test_a_ragas_table_of_one_column_is_not_asked_about(folder: Path) -> None:
    (folder / "a.csv").write_text("faithfulness\n0.5\n0.9\n", encoding="utf-8")
    _ends_unasked(folder, "a.csv has only the column faithfulness, and an import needs two, one for the case and one for the score, ")


def test_the_case_is_not_read_from_the_only_column_left_for_the_outcome(folder: Path) -> None:
    """With ``--failed fail``, only ``result`` can hold the outcome."""
    (folder / "a.csv").write_text("id,result\nc1,fail\nc2,ok\n", encoding="utf-8")
    ran = _init(folder, ["", "result", "id", "id", "", ""], "--failed", "fail")
    assert ran.code == 0, ran.text
    assert "  the outcome is read from result; the case is another column\n" in ran.err
    assert "  the case is read from id; the outcome is another column\n" in ran.err
    assert "--case-column id --outcome-column result --failed fail" in ran.out


# ---------- values that hold a comma, or a space at an end ----------


@pytest.mark.parametrize(("answer", "flags"), [
    ("fail, timeout", '--failed "fail, timeout"'),
    ("fail, timeout, error", '--failed "fail, timeout" --failed error'),
    ("error, fail, timeout", '--failed error --failed "fail, timeout"'),
    ("error", "--failed error")])
def test_a_value_that_holds_a_comma_can_be_answered(folder: Path, answer: str, flags: str) -> None:
    (folder / "a.csv").write_text('id,result\nc1,"fail, timeout"\nc2,ok\nc3,error\n', encoding="utf-8")
    ran = _init(folder, ["", "id", "", answer, ""])
    assert ran.code == 0, ran.text
    assert f"--outcome-column result {flags}\n" in ran.out.replace(" \\\n     ", ""), ran.out
    assert config(folder)["events"]["failed"] == ["missed"]


def test_a_comma_still_parts_two_values_that_hold_none(folder: Path) -> None:
    (folder / "a.csv").write_text("id,result\nc1,fail\nc2,ok\nc3,error\n", encoding="utf-8")
    ran = _init(folder, ["", "id", "", "fail,error", ""])
    assert ran.code == 0 and "--failed fail --failed error" in ran.out.replace(" \\\n     ", ""), ran.text


def test_a_column_and_a_value_with_a_space_before_them_can_be_answered(folder: Path) -> None:
    """A table written with a space after each comma; an answer is read without its outer spaces."""
    (folder / "a.csv").write_text("id, verdict,result\nc1, fail,x\nc2, ok,y\n", encoding="utf-8")
    ran = _init(folder, ["", "id", "verdict", "fail", ""])
    assert ran.code == 0, ran.text
    assert '--outcome-column " verdict" --failed " fail"' in ran.out.replace(" \\\n     ", ""), ran.out


def test_a_column_whose_values_cannot_be_typed_is_not_the_outcome_s(folder: Path) -> None:
    (folder / "a.csv").write_text('id,note,result\nc1,"a\nb",fail\nc2," ",ok\n', encoding="utf-8")
    ran = _init(folder, ["", "id", "note", "result", "fail", ""])
    assert ran.code == 0, ran.text
    assert "  the column note holds no value that can be typed, so give --failed\n" in ran.err


# ---------- flags and doubled columns ----------


@pytest.mark.parametrize(("flags", "said"), [
    (["--outcome-column", "resul"], "a.csv has no column named resul; its columns are: question, result\n"),
    (["--case-column", "quest"], "a.csv has no column named quest; its columns are: question, result\n"),
    (["--case-column", "result", "--outcome-column", "result"],
     "--outcome-column and --case-column both name the column result; the result and the case are two columns\n"),
    (["--outcome-column", "result", "--failed", "failed"], '--failed "failed" matches no cell of the column result in the file found'),
    (["--failed", "failed"], 'no column of the tables found reads "failed", so none can hold the outcome; '),
], ids=["outcome", "case", "both", "value", "value alone"])
def test_a_flag_the_tables_cannot_be_read_by_ends_the_setup_before_it_asks(folder: Path, flags: list[str], said: str) -> None:
    (folder / "a.csv").write_text("question,result\nq1,fail\nq2,ok\n", encoding="utf-8")
    assert _ends_unasked(folder, said, *flags).err.endswith("\n  next: poisson-trace init --help\n")


def test_an_outcome_column_that_stands_twice_ends_the_setup_before_it_asks(folder: Path) -> None:
    (folder / "a.csv").write_text("question,result,result\nq1,fail,fail\nq2,ok,ok\n", encoding="utf-8")
    ran = _ends_unasked(folder, "a.csv has 2 columns named result, so which one is meant cannot be told\n")
    assert ran.err.endswith("\n  next: poisson-trace init --help\n")


def test_another_column_that_stands_twice_is_not_offered_and_is_asked_again(folder: Path) -> None:
    (folder / "a.csv").write_text("question,note,note,result\nq1,x,x,fail\nq2,y,y,ok\n", encoding="utf-8")
    ran = _init(folder, ["", "note", "question", "", "fail", ""])
    assert ran.code == 0, ran.text
    assert "  columns: question, result\n" in ran.err
    assert "  a.csv has 2 columns named note, so which one is meant cannot be told\n" in ran.err


def test_the_case_s_question_refuses_the_outcome_column_given(folder: Path) -> None:
    (folder / "a.csv").write_text("question,result\nq1,fail\nq2,ok\n", encoding="utf-8")
    ran = _init(folder, ["", "result", "question", "fail", ""], "--outcome-column", "result")
    assert ran.code == 0, ran.text
    assert "  the outcome is read from result; the case is another column\n" in ran.err and ran.err.count(CASE) == 2


def test_the_import_s_own_refusals_say_the_same(folder: Path) -> None:
    (folder / "a.csv").write_text("question,result,result\nq1,fail,fail\n", encoding="utf-8")
    argv = ["import", "table", str(folder / "a.csv"), "--store", str(folder / "st"), "--run", "r", "--case-column", "question", "--failed", "fail"]
    assert "a.csv has 2 columns named result, so which one is meant cannot be told" in trace([*argv, "--outcome-column", "result"]).err
    assert "a.csv has no column named x; its columns are: question, result, result" in trace([*argv, "--outcome-column", "x"]).err
