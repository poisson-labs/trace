"""A start that is a file's date is marked wherever Trace shows it, and no list is called newest
first where the starts cannot say so.

An import whose file holds no time takes the file's modification time for its start, which says
when the file was written or copied, not when the run ran. ``runs`` marks each such start ``(file)``
and says under the table what the mark means. The store's page and the app's tables carry the same
mark and the same sentence, and the page says ``Newest first`` only where ``runs`` does.
"""

from __future__ import annotations

import html
import os
import re
from pathlib import Path

import pytest
from app_support import SNAP, drive
from setup_support import deepeval_file, here, import_here, scratch_home, work  # noqa: F401

SENTENCE = "(file): the start is when the file was written or copied, not when the run ran"
OPEN_ORDER = "by start time, which leaves some of their order open"
SUITE = (
    '<?xml version="1.0"?><testsuites><testsuite name="s" tests="2" failures="1"{stamp}>'
    '<testcase classname="c" name="one" time="1"/>'
    '<testcase classname="c" name="two" time="1"><failure message="x">x</failure></testcase>'
    "</testsuite></testsuites>"
)
#: The day and the minute of every file's modification time here, as UTC.
AT, MINUTE = 1_766_463_999, "2025-12-23 04:26"


def _import(folder: Path, name: str, stamp: str | None = None) -> None:
    path = folder / f"{name}.xml"
    path.write_text(SUITE.format(stamp=f' timestamp="{stamp}"' if stamp else ""), encoding="utf-8")
    os.utime(path, (AT, AT))
    done = import_here(folder, ["junit", path.name, "--store", "st", "--run", name])
    assert done.code == 0, done.text


def _filed(tmp: Path, *names: str) -> Path:
    """A store of runs whose files hold no time, all of one date."""
    folder = work(tmp)
    for name in names or ("alpha", "beta"):
        _import(folder, name)
    return folder


def _told(tmp: Path) -> Path:
    """A store of runs whose suites say when they ran."""
    folder = work(tmp)
    _import(folder, "alpha", "2026-09-05T18:54:07Z")
    _import(folder, "beta", "2026-09-05T19:50:09Z")
    return folder


def _mixed(tmp: Path) -> Path:
    """One run whose suite says when it ran, and one whose file holds no time."""
    folder = work(tmp)
    _import(folder, "alpha", "2026-09-05T18:54:07Z")
    _import(folder, "beta")
    return folder


def _page(folder: Path) -> str:
    done = here(folder, ["ui", "--store", "st"])
    assert done.code == 0, done.text
    return (folder / "st" / ".poisson" / "ui" / "trace" / "index.html").read_text(encoding="utf-8")


def _starts(page: str) -> dict[str, str]:
    """The text of each run's start on the page, by the run's name."""
    table = page.split('<table id="runs"')[1].split("</table>")[0]
    rows = [re.findall(r"<td[^>]*>(.*?)</td>", row) for row in table.split("<tr>")[2:]]
    return {_text(row[1]): _text(row[7]) for row in rows}


def _text(part: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", part))


def _notes(page: str) -> list[str]:
    return [_text(note) for note in re.findall(r'<p class="note">(.*?)</p>', page)]


# ---------- the store's page ----------


def test_the_page_marks_a_start_that_is_a_file_s_date(tmp_path: Path) -> None:
    starts = _starts(_page(_filed(tmp_path)))
    assert starts == {"alpha": "2025-12-23T04:26:39Z (file)", "beta": "2025-12-23T04:26:39Z (file)"}


def test_the_page_says_what_the_mark_means_as_runs_says_it(tmp_path: Path) -> None:
    folder = _filed(tmp_path)
    assert SENTENCE in here(folder, ["runs", "--store", "st"]).out.splitlines()
    assert _notes(_page(folder)).count(SENTENCE) == 1


def test_the_page_marks_only_the_run_whose_start_is_its_file_s(tmp_path: Path) -> None:
    page = _page(_mixed(tmp_path))
    starts = _starts(page)
    assert starts["beta"].endswith(" (file)") and "(file)" not in starts["alpha"], starts
    assert SENTENCE in _notes(page)


def test_the_page_says_nothing_of_files_where_every_suite_says_when_it_ran(tmp_path: Path) -> None:
    page = _page(_told(tmp_path))
    assert "(file)" not in _text(page)


@pytest.mark.parametrize("store", [_filed, _mixed])
def test_the_page_does_not_say_newest_first_where_runs_does_not(tmp_path: Path, store) -> None:  # noqa: ANN001
    folder = store(tmp_path)
    assert f"({OPEN_ORDER})" in here(folder, ["runs", "--store", "st"]).out
    (note,) = [n for n in _notes(_page(folder)) if "A run with a saved where verdict" in n]
    assert note.startswith(f"B{OPEN_ORDER[1:]}. "), note
    assert "ewest first" not in note


def test_the_page_says_newest_first_where_runs_does(tmp_path: Path) -> None:
    folder = _told(tmp_path)
    assert "(newest first)" in here(folder, ["runs", "--store", "st"]).out
    (note,) = [n for n in _notes(_page(folder)) if "A run with a saved where verdict" in n]
    assert note.startswith("Newest first. "), note


def test_the_page_a_saved_verdict_rebuilds_says_the_same(tmp_path: Path) -> None:
    """``--save`` rebuilds the pages from inside the core, by another road than ``ui``."""
    folder = _filed(tmp_path)
    argv = ["changes", "alpha", "beta", "--store", "st", "--event", "missed", "--save"]
    assert here(folder, argv).code == 0
    page = (folder / "st" / ".poisson" / "ui" / "trace" / "index.html").read_text(encoding="utf-8")
    assert set(_starts(page).values()) == {"2025-12-23T04:26:39Z (file)"}
    assert SENTENCE in _notes(page)
    assert any(n.startswith(f"B{OPEN_ORDER[1:]}. ") for n in _notes(page))


# ---------- the app's tables ----------

#: The app's four tables that show a start, by the keys that reach them from home.
SCREENS = {"home": [], "runs": ["r"], "imports": ["i"], "picker": ["f"]}


def _screen(folder: Path, keys: list[str], size: tuple[int, int]) -> list[str]:
    return [row.rstrip() for row in drive(folder, [*keys, SNAP], size=size, store="st").grids[-1].rows]


def _row(rows: list[str], name: str) -> str:
    (row,) = [r for r in rows if re.search(rf"\s{name}\s", r) and "2026-" in r or re.search(rf"\s{name}\s", r) and "2025-" in r]
    return row


@pytest.mark.parametrize("size", [(120, 40), (80, 24)], ids=["wide", "narrow"])
@pytest.mark.parametrize("screen", SCREENS)
def test_the_app_marks_a_start_that_is_a_file_s_date(tmp_path: Path, screen: str, size: tuple[int, int]) -> None:
    rows = _screen(_mixed(tmp_path), SCREENS[screen], size)
    assert f"{MINUTE} (file)" in _row(rows, "beta"), rows
    assert "(file)" not in _row(rows, "alpha"), rows
    said = " ".join(" ".join(rows).split())
    assert said.count(SENTENCE) == 1, rows


@pytest.mark.parametrize("screen", SCREENS)
def test_the_app_says_nothing_of_files_where_every_suite_says_when_it_ran(tmp_path: Path, screen: str) -> None:
    rows = _screen(_told(tmp_path), SCREENS[screen], (80, 24))
    assert not [r for r in rows if "(file)" in r], rows


@pytest.mark.parametrize("screen", SCREENS)
def test_a_marked_table_fits_the_narrowest_window(tmp_path: Path, screen: str) -> None:
    """Long names and a long file name at 80 columns: the start keeps its mark and, where the table
    shows a status, the row ends on it whole."""
    folder = _filed(tmp_path, "nightly-evaluation-of-the-order-desk-one", "nightly-evaluation-of-the-order-desk-two")
    rows = [r for r in _screen(folder, SCREENS[screen], (80, 24)) if MINUTE in r]
    assert len(rows) == 2, rows
    for row in rows:
        assert f"{MINUTE} (file)" in row, row
        assert screen == "home" or row.endswith("complete"), row
        assert screen != "home" or "complete" in row, row


def test_the_imports_leave_the_tool_out_where_a_marked_row_would_be_cut(tmp_path: Path) -> None:
    """A tool's name of eight letters beside two long names: 80 columns cannot hold the row with the
    mark, so the tool goes, as the file's name says it, and the status stands whole. At 120 it is
    there."""
    folder = work(tmp_path)
    path = deepeval_file(folder / "nightly-evaluation-of-the-order-desk.json")
    os.utime(path, (AT, AT))
    argv = ["--store", "st", "--run", "nightly-evaluation-of-the-order-desk", "--metric", "Tests Passed", "--cut", "recorded"]
    done = import_here(folder, ["deepeval", path.name, *argv, "--case", "name"])
    assert done.code == 0, done.text
    (narrow,) = [r for r in _screen(folder, SCREENS["imports"], (80, 24)) if MINUTE in r]
    assert narrow.endswith(f"{MINUTE} (file)  complete") or narrow.endswith(f"{MINUTE} (file) complete"), narrow
    assert "deepeval" not in narrow, narrow
    (wide,) = [r for r in _screen(folder, SCREENS["imports"], (120, 40)) if MINUTE in r]
    assert " deepeval " in wide and wide.endswith("complete"), wide


def test_a_table_leaves_its_spare_column_out_only_where_it_does_not_fit() -> None:
    """The home's table at its widest: a fix check, its longest verdict and a run of 10,000 rows
    whose start is marked. 80 columns hold it without the rows."""
    from poisson_trace._app import Column, _lay_within

    names = ("kind", "name", "result", "rows", "id", "saved or started")
    columns = [Column(n, cut=n == "name", wide=n == "id", right=n == "rows") for n in names]

    def laid(rows: str) -> tuple[str, list[str]]:
        cells = [
            ["fix-check", "a-run-with-a-name and-another-name", "no significant difference", "", "i", MINUTE],
            ["run", "a-run-with-a-name", "complete", rows, "i", f"{MINUTE} (file)"],
        ]
        header, lines = _lay_within(columns, cells, 80, "rows")
        return header.text, [line.text for line in lines]

    for rows, kept in (("10", True), ("10,000", False)):
        header, lines = laid(rows)
        assert ("rows" in header.split()) is kept, (rows, header)
        assert all(len(line) <= 80 for line in lines) and lines[1].endswith(f"{MINUTE} (file)"), lines
