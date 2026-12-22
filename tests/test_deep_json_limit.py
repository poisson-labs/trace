"""How deep the JSON ``import otel`` reads may nest is the reader's own limit, not the interpreter's.

Python's JSON decoder stops at a depth of its own: about 1,000 levels on Python 3.11 and 10,000 on
3.12 and 3.13, which count levels, and wherever the C stack runs out on 3.14, which counts none and
reads more than 100,000 levels on a stack of 16 MB. An import may not answer by which of them runs
it, so the reader stops a line or a document of the file at 512 levels on every one, below the
lowest of them, and JSON text inside an attribute at 64 levels, counted before it is decoded.

A decoder that counts no levels is stood in for here, so that these tests say the same on every
Python: where the real decoder stops, the stand-in reads on, as 3.14's does on a deep enough stack.
``test_reader_follow_up_import.py`` holds what the reader says of input 100,000 levels deep with the
interpreter's own decoder."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest
from otel_support import (
    CASE_KEY, MS, batch, counts, imported, jsonl, nothing_written, otel_argv, refused, request, rows, sid, span, tid,
    write,
)
from reader_follow_up_support import OTLP
from signals_support import run_import

RUN = "r"
#: The most levels of arrays and objects the reader decodes in a line or a document of a file.
LEVELS = 512
#: The most levels of arrays and objects the reader decodes in JSON text inside an attribute.
TEXT_LEVELS = 64
T0 = 1_780_000_000_000 * MS
#: A run of arrays nested past what any counting decoder is sure to read.
_RUN = re.compile(r"\[{900,}\]{900,}")


@pytest.fixture
def uncounted(monkeypatch: pytest.MonkeyPatch) -> None:
    """``json.loads`` as a decoder that counts no levels: JSON the real one finds too deep is read,
    the arrays nested inside one another standing as one."""
    real = json.loads

    def loads(text: Any, **kwargs: Any) -> Any:
        try:
            return real(text, **kwargs)
        except RecursionError:
            return real(_RUN.sub("[]", text), **kwargs)

    monkeypatch.setattr(json, "loads", loads)
    assert json.loads("[" * 200_000 + "]" * 200_000) is not None


def _nested(levels: int) -> str:
    """Arrays ``levels`` deep, as text."""
    return "[" * levels + "]" * levels


def _argv(root: Path, path: Path, episode: str = "trace") -> list[str]:
    return otel_argv(path, root, RUN, episode=episode)


def _call(tmp_path: Path, messages: str) -> Path:
    """A file of one turn: a model call whose input messages are the text ``messages``."""
    held = {CASE_KEY: "D01"}
    root = span(tid(1), sid(1, 0), "turn", T0, T0 + 3 * MS, attrs=held)
    model = span(tid(1), sid(1, 1), "chat m", T0 + MS, T0 + 2 * MS, parent=sid(1, 0), attrs={
        **held, "gen_ai.operation.name": "chat", "gen_ai.request.model": "m", "gen_ai.input.messages": messages})
    return write(tmp_path / "call.jsonl", jsonl(request(batch([root, model]))))


def _second_line(tmp_path: Path, levels: int) -> Path:
    """A turn, then a line that is a request nested ``levels`` deep: the object, and the arrays."""
    turn = jsonl(request(batch([span(tid(1), sid(1, 0), "turn", T0, attrs={CASE_KEY: "D02"})])))
    deep = '{"resourceSpans":' + _nested(levels - 1) + "}\n"
    return write(tmp_path / "lines.jsonl", turn + deep.encode("ascii"))


# ---------- a decoder that counts no levels ----------


@pytest.mark.usefixtures("uncounted")
def test_deep_json_in_a_string_attribute_is_counted_whatever_the_decoder_reads(tmp_path: Path) -> None:
    doc = imported(_argv(tmp_path / "s", OTLP / "deep-text.jsonl", "attr:poisson_prove.episode"))
    assert counts(doc)["values not read"] == 1
    assert len(rows(tmp_path / "s", RUN)) == 1


@pytest.mark.usefixtures("uncounted")
@pytest.mark.parametrize(("name", "where"), [("deepest-line.jsonl", "line 2"), ("deepest-document.json", "it"),
                                             ("deepest-batches.jsonl.zst", "batch 2")])
def test_deep_input_is_refused_whatever_the_decoder_reads(tmp_path: Path, name: str, where: str) -> None:
    if name.endswith(".zst"):
        pytest.importorskip("zstandard")
    root = tmp_path / "s"
    line = refused(run_import(_argv(root, OTLP / name, "attr:poisson_prove.episode")))
    assert str(OTLP / name) in line, line
    assert f"{where} is nested too deeply to read" in line, line
    assert nothing_written(root)


@pytest.mark.usefixtures("uncounted")
@pytest.mark.parametrize(("levels", "unread"), [(TEXT_LEVELS, 0), (TEXT_LEVELS + 1, 1)])
@pytest.mark.parametrize("beside", ["", "[],{},"], ids=["alone", "beside others"])
def test_a_string_attribute_is_read_to_the_limit_and_no_further(
        tmp_path: Path, levels: int, unread: int, beside: str) -> None:
    doc = imported(_argv(tmp_path / "s", _call(tmp_path, f"[{beside}{_nested(levels - 1)}]")))
    assert counts(doc)["values not read"] == unread


@pytest.mark.usefixtures("uncounted")
def test_a_line_is_read_to_the_limit_and_no_further(tmp_path: Path) -> None:
    at, over = _second_line(tmp_path / "at", LEVELS), _second_line(tmp_path / "over", LEVELS + 1)
    assert imported(_argv(tmp_path / "a", at))["rows"] == 1
    line = refused(run_import(_argv(tmp_path / "b", over)))
    assert "line 2 is nested too deeply to read" in line, line
    assert nothing_written(tmp_path / "b")


# ---------- what is not depth ----------


@pytest.mark.parametrize("messages", [
    json.dumps([{"role": "user", "content": "[{" * LEVELS}]),
    json.dumps([{"role": "user", "content": 'a quote " then ' + "[" * (2 * LEVELS)}]),
    json.dumps([{"role": "user", "content": "a backslash \\"}, {"role": "user", "content": "[" * (2 * LEVELS)}]),
    json.dumps([{"role": "user", "content": "hello"}] * (2 * LEVELS)),
], ids=["brackets in a text", "after an escaped quote", "after an escaped backslash", "many side by side"])
def test_brackets_that_nest_nothing_are_not_depth(tmp_path: Path, messages: str) -> None:
    """Brackets in a text, and arrays and objects beside one another, are read with the
    interpreter's own decoder: no value goes unread, and the input's length is counted."""
    doc = imported(_argv(tmp_path / "s", _call(tmp_path, messages)))
    assert counts(doc)["values not read"] == 0
    (row,) = rows(tmp_path / "s", RUN)
    said = [m["content"] for m in json.loads(messages)]
    assert row["meta"]["trace_signals"]["input_chars"] == len("\n".join(said))
