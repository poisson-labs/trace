"""One depth limit for the JSON a file is made of, the same on every Python.

A line or a document of an OpenTelemetry file, a row of a JSON or JSON Lines table and a line of a
verdicts file are read to 512 levels of arrays and objects, counted before the text is decoded.
Python's own decoder stops at about 1,000 levels on 3.11, about 10,000 on 3.12 and 3.13 and
wherever the C stack runs out on 3.14, so a limit of its own below all of them is what makes one
file read the same way on each.

Nothing here depends on the running Python's decoder: 512 levels is read by every one, and past
the limit the decoder is stood in for by one that counts no levels and reads on, as 3.14's does."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest
from otel_support import CASE_KEY, MS, batch, imported, jsonl, nothing_written, otel_argv, refused, request, sid, span, tid, write
from signals_support import run_import

from poisson_trace.ingest import otel_files

LIMIT = 512
T0 = 1_780_000_000_000 * MS
_RUN = re.compile(r"\[{400,}\]{400,}")
#: Depths past the limit: one over, past 3.11's decoder, past 3.12's and 3.13's.
OVER = (LIMIT + 1, 1_100, 20_000)


@pytest.fixture
def uncounted(monkeypatch: pytest.MonkeyPatch) -> None:
    """``json.loads`` as a decoder that counts no levels: what the real one finds too deep is
    read, the arrays nested inside one another standing as one."""
    real = json.loads

    def loads(text: Any, **kwargs: Any) -> Any:
        try:
            return real(text, **kwargs)
        except RecursionError:
            return real(_RUN.sub("[]", text), **kwargs)

    monkeypatch.setattr(json, "loads", loads)
    assert json.loads("[" * 200_000 + "]" * 200_000) is not None


def _arrays(levels: int) -> str:
    return "[" * levels + "]" * levels


def _turn() -> bytes:
    return jsonl(request(batch([span(tid(1), sid(1, 0), "turn", T0, attrs={CASE_KEY: "D01"})])))


def _otel_lines(tmp: Path, levels: int) -> Path:
    """A turn, then a line that is a request nested ``levels`` deep."""
    deep = '{"resourceSpans":' + _arrays(levels - 1) + "}\n"
    return write(tmp / "lines.jsonl", _turn() + deep.encode("ascii"))


def _otel_document(tmp: Path, levels: int) -> Path:
    """One document: a request whose first span holds an attribute that makes the document
    ``levels`` deep. The span and its attribute sit 8 levels in."""
    doc = json.loads(_turn())
    held = "@DEEP@"
    doc["resourceSpans"][0]["scopeSpans"][0]["spans"][0]["attributes"].append(
        {"key": "deep", "value": {"arrayValue": {"values": held}}})
    text = json.dumps(doc)
    at = text.index(f'"{held}"')
    before = otel_files._levels(text[:at] + "0" + text[at + len(held) + 2:])
    opened = text[:at].count("{") + text[:at].count("[") - text[:at].count("}") - text[:at].count("]")
    assert before <= opened + 1
    return write(tmp / "document.json", text.replace(f'"{held}"', _arrays(levels - opened)).encode("ascii"))


def _table_argv(path: Path, root: Path, *extra: Any) -> list[Any]:
    return ["table", path, "--store", root, "--run", "r", "--case-column", "case", "--outcome-column", "outcome",
            "--failed", "fail", *extra]


def _table_lines(tmp: Path, levels: int) -> Path:
    """Two rows, the second holding a column nested so that the row is ``levels`` deep."""
    deep = '{"case": "b", "outcome": "pass", "extra": ' + _arrays(levels - 1) + "}\n"
    return write(tmp / "table.jsonl", ('{"case": "a", "outcome": "pass"}\n' + deep).encode("ascii"))


def _table_list(tmp: Path, levels: int) -> Path:
    deep = '{"case": "b", "outcome": "pass", "extra": ' + _arrays(levels - 2) + "}"
    return write(tmp / "table.json", ('[{"case": "a", "outcome": "pass"}, ' + deep + "]\n").encode("ascii"))


def _verdicts(tmp: Path, levels: int) -> Path:
    """Verdicts for the table's two cases, the second's scores nested ``levels`` deep in all."""
    deep = '{"case": "b", "outcome": "pass", "scores": ' + _arrays(levels - 1) + "}\n"
    return write(tmp / "verdicts.jsonl", ('{"case": "a", "outcome": "fail"}\n' + deep).encode("ascii"))


# ---------- the limit itself ----------


def test_the_limit_is_512_levels_and_below_every_decoder() -> None:
    assert otel_files.LEVELS == LIMIT
    # the lowest decoder of a Python the package declares stops near 1,000
    assert json.loads(_arrays(LIMIT)) is not None
    assert otel_files.loads(_arrays(LIMIT)) is not None
    with pytest.raises(RecursionError):
        otel_files.loads(_arrays(LIMIT + 1))


# ---------- a line and a document of an OpenTelemetry file ----------


def test_an_otel_line_at_the_limit_is_read(tmp_path: Path) -> None:
    assert imported(otel_argv(_otel_lines(tmp_path, LIMIT), tmp_path / "s", "r"))["rows"] == 1


@pytest.mark.usefixtures("uncounted")
@pytest.mark.parametrize("levels", OVER)
def test_an_otel_line_past_the_limit_is_refused_whatever_the_decoder_reads(tmp_path: Path, levels: int) -> None:
    line = refused(run_import(otel_argv(_otel_lines(tmp_path, levels), tmp_path / "s", "r")))
    assert "line 2 is nested too deeply to read" in line, line
    assert nothing_written(tmp_path / "s")


def test_an_otel_document_at_the_limit_is_read(tmp_path: Path) -> None:
    path = _otel_document(tmp_path, LIMIT)
    assert otel_files._levels(path.read_text(encoding="ascii")) == LIMIT
    assert imported(otel_argv(path, tmp_path / "s", "r"))["rows"] == 1


@pytest.mark.usefixtures("uncounted")
@pytest.mark.parametrize("levels", OVER)
def test_an_otel_document_past_the_limit_is_refused_whatever_the_decoder_reads(tmp_path: Path, levels: int) -> None:
    path = _otel_document(tmp_path, levels)
    assert otel_files._levels(path.read_text(encoding="ascii")) == levels
    line = refused(run_import(otel_argv(path, tmp_path / "s", "r")))
    assert "it is nested too deeply to read" in line, line
    assert nothing_written(tmp_path / "s")


# ---------- a table ----------


@pytest.mark.parametrize("made", [_table_lines, _table_list], ids=["jsonl", "json"])
def test_a_table_row_at_the_limit_is_read(tmp_path: Path, made: Any) -> None:
    ran = run_import([*_table_argv(made(tmp_path, LIMIT), tmp_path / "s"), "--json"])
    assert ran.code == 0, ran.out + ran.err
    assert ran.json()["rows"] == 2


@pytest.mark.usefixtures("uncounted")
@pytest.mark.parametrize("levels", OVER)
@pytest.mark.parametrize(("made", "where"), [(_table_lines, "line 2"), (_table_list, "it")], ids=["jsonl", "json"])
def test_a_table_row_past_the_limit_is_refused_whatever_the_decoder_reads(
        tmp_path: Path, made: Any, where: str, levels: int) -> None:
    path = made(tmp_path, levels)
    line = refused(run_import(_table_argv(path, tmp_path / "s")))
    assert str(path) in line and f"{where} is nested too deeply to read" in line, line
    assert nothing_written(tmp_path / "s")


def test_a_table_line_that_is_not_json_is_still_named_as_that(tmp_path: Path) -> None:
    path = write(tmp_path / "table.jsonl", b'{"case": "a", "outcome": "pass"}\n{"case": \n')
    line = refused(run_import(_table_argv(path, tmp_path / "s")))
    assert "line 2 is not JSON" in line, line


# ---------- a verdicts file ----------


def test_a_verdicts_line_at_the_limit_is_decoded(tmp_path: Path) -> None:
    table = _table_lines(tmp_path, 2)
    line = refused(run_import(_table_argv(table, tmp_path / "s", "--verdicts", _verdicts(tmp_path, LIMIT))))
    # decoded, and then refused for what it holds: scores are numbers by name
    assert "line 2 of the verdicts file" in line and "nested too deeply" not in line and "is not JSON" not in line, line


@pytest.mark.usefixtures("uncounted")
@pytest.mark.parametrize("levels", OVER)
def test_a_verdicts_line_past_the_limit_is_refused_whatever_the_decoder_reads(tmp_path: Path, levels: int) -> None:
    table = _table_lines(tmp_path, 2)
    path = _verdicts(tmp_path, levels)
    line = refused(run_import(_table_argv(table, tmp_path / "s", "--verdicts", path)))
    assert f"line 2 of the verdicts file {path} is nested too deeply to read; nothing was written" in line, line
    assert nothing_written(tmp_path / "s")
