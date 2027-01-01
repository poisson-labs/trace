"""``init`` finds a table whose outcome column is ``Result`` as it finds one named ``result``, and
names the files that may hold results and that it does not take: a CSV with no such column, and a
spreadsheet, with what to do about each."""

from __future__ import annotations

import shlex
from pathlib import Path

import pytest

from declared_support import run_of, store_of
from setup_support import config, here, init_yes, scratch_home, tty, work  # noqa: F401

NAMES = "outcome, passed, result or status, in capitals or not"


def _csv(path: Path, header: str, good: str = "Pass", bad: str = "Fail") -> None:
    path.write_text("\n".join([header, *(f"q{i},{bad if i < 5 else good}" for i in range(20))]) + "\n", encoding="utf-8")


@pytest.mark.parametrize("name", ["Result", "OUTCOME", "Status", "Passed"])
def test_a_column_in_capitals_is_found_offered_and_read(tmp_path: Path, name: str) -> None:
    folder = work(tmp_path)
    for file in ("before.csv", "after.csv"):
        _csv(folder / file, f"ID,{name}")
    ran = tty(["init"], ["", "ID", "", "Fail"], cwd=folder)
    assert ran.code == 0, ran.text
    assert f"a CSV table with the outcome column {name}\n" in ran.err and "not taken" not in ran.err
    assert f"Which column holds each row's outcome? [{name}]" in ran.err
    assert config(folder)["events"]["failed"] == ["missed"]


def test_the_import_line_names_the_columns_and_the_failure_as_the_file_does(tmp_path: Path) -> None:
    folder = work(tmp_path)
    _csv(folder / "before.csv", "ID,Result")
    ran = init_yes(folder, "--no-import")
    (line,) = [x.strip() for x in ran.out.splitlines() if "import table" in x]
    assert line == (
        "poisson-trace import table before.csv --store trace-store --run before --case-column ID "
        "--outcome-column Result --failed Fail")
    assert here(folder, shlex.split(line)[1:]).code == 0


def test_a_column_of_the_exact_name_is_taken_before_one_in_capitals(tmp_path: Path) -> None:
    folder = work(tmp_path)
    (folder / "a.csv").write_text("id,Status,result\nq1,200,pass\nq2,200,fail\n", encoding="utf-8")
    assert "with the outcome column result\n" in init_yes(folder, "--no-import").err


def test_blank_rows_at_a_sheet_s_end_are_no_value_of_the_column(tmp_path: Path) -> None:
    folder = work(tmp_path)
    (folder / "a.csv").write_text("case,Result\nq1,Pass\nq2,Fail\n , \n , \n", encoding="utf-8")
    ran = tty(["init"], ["", "case", "", "nope", "Fail"], cwd=folder)
    assert ran.code == 0, ran.text
    assert 'its values are "Pass" (1 row), "Fail" (1 row)\n' in ran.err


def test_a_csv_that_is_not_taken_is_named_with_the_columns_looked_for(tmp_path: Path) -> None:
    folder = work(tmp_path)
    _csv(folder / "scores.csv", "question,grade")
    ran = init_yes(folder)
    assert ran.code == 0, ran.text
    assert f"  not taken: scores.csv. init looks for a column named {NAMES};" in ran.err
    assert "poisson-trace import table --help" in ran.err


def test_many_are_named_by_the_first_few_and_a_count(tmp_path: Path) -> None:
    folder = work(tmp_path)
    for i in range(8):
        _csv(folder / f"s{i}.csv", "question,grade")
    assert "  not taken: s0.csv, s1.csv, s2.csv and 5 more. init looks for" in init_yes(folder).err


@pytest.mark.parametrize(("files", "said"), [
    (["r.xlsx"], "r.xlsx, an Excel file: save it as CSV, then run poisson-trace init --force"),
    (["r.XLSX", "s.xls"], "r.XLSX and s.xls, Excel files: save each as CSV, then run poisson-trace init --force"),
    (["r.ods"], "r.ods, a spreadsheet: save it as CSV, then run poisson-trace init --force")])
def test_a_spreadsheet_is_named_with_what_to_do(tmp_path: Path, files: list[str], said: str) -> None:
    folder = work(tmp_path)
    for name in (*files, "~$r.xlsx"):
        (folder / name).write_bytes(b"PK\x03\x04")
    ran = init_yes(folder)
    assert ran.code == 0 and f"  not taken: {said}\n" in ran.err, ran.text
    assert "~$" not in ran.err


def test_beside_a_store_no_file_is_called_not_taken(tmp_path: Path) -> None:
    folder = work(tmp_path)
    store_of(folder / "runs", [run_of("a", {"unpaid": 4, "ok": 11}, failures=["unpaid"])])
    _csv(folder / "scores.csv", "question,grade")
    (folder / "r.xlsx").write_bytes(b"PK\x03\x04")
    assert "not taken" not in init_yes(folder).err
