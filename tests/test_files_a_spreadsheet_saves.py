"""``import table`` and ``import ragas`` on what a spreadsheet program leaves behind.

A CSV saved where the comma is the decimal sign has semicolons between its cells; the refusal
listed one column named ``Test case;Result``. Rows cleared at the end of a sheet are saved as rows
of nothing; the whole file was refused for the first. A workbook was refused with the list of
formats read, and not with the way to make one."""

from __future__ import annotations

from pathlib import Path

import pytest

from look_support import Ran, chdir, trace

ROWS = ["Test case,Result", "c1,pass", "c2,fail"]


def _import(folder: Path, name: str, *flags: str) -> Ran:
    said = flags or ("--case-column", "Test case", "--outcome-column", "Result", "--failed", "fail")
    with chdir(folder):
        return trace(["import", "table", name, "--store", "st", "--run", "r", *said])


@pytest.mark.parametrize(("mark", "said"), [(";", "semicolons"), ("\t", "tabs")])
def test_a_file_with_another_mark_says_which_and_what_to_do(tmp_path: Path, mark: str, said: str) -> None:
    (tmp_path / "f.csv").write_text("\n".join(row.replace(",", mark) for row in ROWS) + "\n", encoding="utf-8")
    ran = _import(tmp_path, "f.csv")
    assert ran.code == 1 and ran.err == (f"error: f.csv has {said} between its cells, and this reader takes commas: save it as "
                                         "CSV with commas, then import that file\n")
    assert not (tmp_path / "st").exists()


def test_a_semicolon_inside_a_file_of_commas_changes_nothing(tmp_path: Path) -> None:
    (tmp_path / "f.csv").write_text("Test case;x,Outcome\nc1,pass\n", encoding="utf-8")
    assert "f.csv has no column named Result; its columns are: Test case;x, Outcome" in _import(tmp_path, "f.csv").err
    (tmp_path / "g.csv").write_text("Test case;Result\nc1\n", encoding="utf-8")
    assert _import(tmp_path, "g.csv", "--case-column", "Test case;Result", "--outcome-column", "x", "--failed", "f").code == 1


@pytest.mark.parametrize("blank", [",", " , ", ",,"], ids=["empty", "spaces", "three cells"])
def test_blank_rows_at_the_end_are_passed_over_with_a_word(tmp_path: Path, blank: str) -> None:
    header = "Test case,Result,Notes" if blank == ",," else ROWS[0]
    (tmp_path / "f.csv").write_text("\n".join([header, *ROWS[1:], blank, blank]) + "\n", encoding="utf-8")
    ran = _import(tmp_path, "f.csv")
    assert ran.code == 0 and "wrote run r to st: 2 rows, 2 cases" in ran.out, ran.text
    assert "- blank rows at the end, passed over: 2\n" in ran.out


def test_a_score_column_says_it_as_well_and_a_file_without_them_does_not(tmp_path: Path) -> None:
    flags = ("--case-column", "id", "--score-column", "s", "--cut", "0.5", "--below")
    (tmp_path / "f.csv").write_text("id,s\nc1,0.9\nc2,0.1\n,\n", encoding="utf-8")
    assert "- blank rows at the end, passed over: 1\n" in _import(tmp_path, "f.csv", *flags).out
    (tmp_path / "g.csv").write_text("id,s\nc1,0.9\nc2,0.1\n", encoding="utf-8")
    with chdir(tmp_path):
        ran = trace(["import", "table", "g.csv", "--store", "st", "--run", "g", *flags, "--json"])
    assert ran.code == 0 and "blank" not in ran.text and "blank rows at the end, passed over" not in ran.json()["counts"]


def test_a_blank_row_between_two_others_is_still_refused(tmp_path: Path) -> None:
    (tmp_path / "f.csv").write_text("\n".join([*ROWS[:2], ",", ROWS[2]]) + "\n", encoding="utf-8")
    assert "row 2 of f.csv has no value in the column Test case" in _import(tmp_path, "f.csv").err


def test_a_file_of_blank_rows_alone_is_refused(tmp_path: Path) -> None:
    (tmp_path / "f.csv").write_text(f"{ROWS[0]}\n,\n,\n", encoding="utf-8")
    assert _import(tmp_path, "f.csv").err == "error: f.csv holds only blank rows, so there is nothing to read from it\n"


@pytest.mark.parametrize("name", ["book.xlsx", "old.XLS", "sheet.ods"])
def test_a_workbook_is_told_to_be_saved_as_csv(tmp_path: Path, name: str) -> None:
    (tmp_path / name).write_bytes(b"PK\x03\x04")
    ran = _import(tmp_path, name)
    assert ran.code == 1 and ran.err == (f"error: {name} is a spreadsheet, which this reader does not take: open it and save the "
                                         "sheet as CSV, then import that file\n")


def test_ragas_passes_over_blank_rows_too(tmp_path: Path) -> None:
    (tmp_path / "f.csv").write_text("id,faithfulness\nq1,0.9\nq2,0.1\n,\n", encoding="utf-8")
    with chdir(tmp_path):
        ran = trace(["import", "ragas", "f.csv", "--store", "st", "--run", "r", "--metric", "faithfulness", "--cut", "0.5",
                     "--below", "--case-column", "id"])
    assert ran.code == 0 and "2 rows, 2 cases" in ran.out and "- blank rows at the end, passed over: 1\n" in ran.out, ran.text
