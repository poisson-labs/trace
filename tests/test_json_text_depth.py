"""JSON text in an attribute is read to 64 levels, counted before it is decoded.

``import otel`` reads an attribute value nested at most 64 levels deep, and JSON text inside an
attribute (a model call's messages, MLflow's own input and output) to the same depth: the levels
of its arrays and objects are counted before the text is decoded, so text 65 or more levels deep is
text that is not JSON on every Python, and is counted among the values not read. Python's own
decoder is never what decides: it stops near 1,000 levels on 3.11, near 10,000 on 3.12 and 3.13,
and counts no levels on 3.14.

The levels here are counted by this module's own scan, and the decoder is the interpreter's own:
JSON text deeper than 64 levels never reaches it, whatever depth it would read to.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from otel_support import CASE_KEY, MS, batch, counts, imported, jsonl, otel_argv, request, rows, sid, span, tid, write

RUN = "r"
#: The most levels of arrays and objects JSON text in an attribute is read to.
LIMIT = 64
T0 = 1_780_000_000_000 * MS
#: The depths read and not read: at the limit, one past it, past where Python 3.11's decoder stops,
#: and past where every Python's decoder reads but 3.11's.
DEPTHS = [(LIMIT, 0), (LIMIT + 1, 1), (1_100, 1), (5_000, 1)]


def _levels(text: str) -> int:
    """How deep the arrays and objects of a JSON text nest, a bracket inside a string being text:
    a scan of its own, kept apart from the reader's."""
    depth = deepest = 0
    inside = escaped = False
    for char in text:
        if inside:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                inside = False
        elif char == '"':
            inside = True
        elif char in "[{":
            depth += 1
            deepest = max(deepest, depth)
        elif char in "]}":
            depth -= 1
    return deepest


def _nested(levels: int, inside: str = "") -> str:
    """Arrays ``levels`` deep, as text, the innermost holding ``inside``."""
    return "[" * levels + inside + "]" * levels


def _call(tmp_path: Path, messages: str) -> Path:
    """A file of one turn: a model call whose input messages are the text ``messages``."""
    held = {CASE_KEY: "D01"}
    root = span(tid(1), sid(1, 0), "turn", T0, T0 + 3 * MS, attrs=held)
    model = span(tid(1), sid(1, 1), "chat m", T0 + MS, T0 + 2 * MS, parent=sid(1, 0), attrs={
        **held, "gen_ai.operation.name": "chat", "gen_ai.request.model": "m", "gen_ai.input.messages": messages})
    return write(tmp_path / "call.jsonl", jsonl(request(batch([root, model]))))


def _mlflow(tmp_path: Path, inputs: str) -> Path:
    """A file of one MLflow ``AGENT`` span whose own input is the text ``inputs``."""
    held = {CASE_KEY: "D01", "mlflow.spanType": "AGENT", "mlflow.spanInputs": inputs, "mlflow.spanOutputs": '"ok"'}
    agent = span(tid(1), sid(1, 1), "agent", T0, T0 + 50 * MS, status="ok", attrs=held)
    return write(tmp_path / "mlflow.jsonl", jsonl(request(batch([agent], scope=("mlflow.tracing.provider", "")))))


@pytest.fixture
def decoded(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[int]]:
    """The levels of every text the interpreter's JSON decoder is given, by this module's scan;
    each text is then decoded by the decoder itself, unchanged."""
    real = json.loads
    seen: list[int] = []

    def loads(text: Any, **kwargs: Any) -> Any:
        if isinstance(text, str):
            seen.append(_levels(text))
        return real(text, **kwargs)

    monkeypatch.setattr(json, "loads", loads)
    yield seen


def test_the_scan_counts_levels_and_not_brackets_in_strings() -> None:
    assert _levels(_nested(LIMIT + 1)) == LIMIT + 1
    assert _levels('[{"a": "[[[[", "b": [1, "\\"]]]"]}]') == 3
    assert _levels("[[], {}, [[]]]") == 3


@pytest.mark.parametrize(("levels", "unread"), DEPTHS)
@pytest.mark.parametrize("beside", ["", "[],{},"], ids=["alone", "beside others"])
def test_model_call_messages_are_read_to_64_levels_and_no_further(
        tmp_path: Path, levels: int, unread: int, beside: str) -> None:
    doc = imported(otel_argv(_call(tmp_path, f"[{beside}{_nested(levels - 1)}]"), tmp_path / "s", RUN))
    assert counts(doc)["values not read"] == unread
    assert len(rows(tmp_path / "s", RUN)) == 1


@pytest.mark.parametrize(("levels", "unread"), DEPTHS)
def test_mlflow_input_is_read_to_64_levels_and_no_further(tmp_path: Path, levels: int, unread: int) -> None:
    doc = imported(otel_argv(_mlflow(tmp_path, _nested(levels)), tmp_path / "s", RUN))
    assert counts(doc)["values not read"] == unread


@pytest.mark.parametrize("levels", [LIMIT + 1, 1_100, 5_000])
def test_json_text_past_64_levels_never_reaches_the_decoder(
        tmp_path: Path, decoded: list[int], levels: int) -> None:
    """The depth is counted before decoding: the interpreter's decoder is given the file's lines
    and JSON text of at most 64 levels, so where it would stop is never what decides."""
    doc = imported(otel_argv(_call(tmp_path, _nested(levels - 1, '{"role": "user"}')), tmp_path / "s", RUN))
    assert counts(doc)["values not read"] == 1
    assert decoded, "the decoder was given nothing"
    assert max(decoded) <= LIMIT, f"the decoder was given JSON text {max(decoded)} levels deep"


def test_json_text_at_64_levels_reaches_the_decoder(tmp_path: Path, decoded: list[int]) -> None:
    doc = imported(otel_argv(_call(tmp_path, _nested(LIMIT - 1, '{"role": "user"}')), tmp_path / "s", RUN))
    assert counts(doc)["values not read"] == 0
    assert LIMIT in decoded
