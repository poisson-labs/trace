"""MLflow's JSON ``null`` is no text: not recorded, which is not zero characters.

MLflow writes a span's input and output as JSON text, and ``null`` for a function that was given or
returned nothing. An attribute may also hold no value at all. Neither is text the agent read or
wrote, so its length is not recorded, as the other readers have it, and no input is keyed by it. An
empty text is a text of no characters.

- MN-1: an input or output that is ``null``, however it is spaced, or an attribute with no value,
  has no length.
- MN-2: an empty text, plain or as JSON, is 0 characters.
- MN-3: only a whole ``null`` is one: a text, a list or an object that holds it is measured.
- MN-4: the text at the next place is read where MLflow's own is null.
- MN-5: ``--case-from input`` makes no case of a null input.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from otel_support import MS, batch, by_answer, imported, otel_argv, refused, request, sid, span, tid, write_json
from signals_support import run_import

T0 = 1_780_000_000_000 * MS
INPUTS, OUTPUTS = "mlflow.spanInputs", "mlflow.spanOutputs"
#: An attribute's OTLP value for each way of holding nothing.
NOTHING: dict[str, dict[str, Any]] = {
    "null": {"value": {"stringValue": "null"}}, "null, spaced": {"value": {"stringValue": " null\n"}},
    "an empty value": {"value": {}}, "no value": {}}


def _span(value: dict[str, Any], **attrs: Any) -> dict[str, Any]:
    held = span(tid(1), sid(1, 1), "agent", T0, T0 + MS, status="ok",
                attrs={"mlflow.spanType": "AGENT", "case.id": "c01", "eval.outcome": "fail", **attrs})
    held["attributes"] += [{"key": key, **value} for key in (INPUTS, OUTPUTS)]
    return held


def _row(tmp_path: Path, held: dict[str, Any]) -> Any:
    from poisson_trace.ingest.prove import read_rows

    imported(by_answer(write_json(tmp_path / "t.json", request(batch([held]))), tmp_path / "s", "r"))
    (row,) = read_rows(tmp_path / "s", "r", ("missed",))
    return row


@pytest.mark.parametrize("which", list(NOTHING))
def test_mn_1_null_has_no_length(tmp_path: Path, which: str) -> None:
    row = _row(tmp_path, _span(NOTHING[which]))
    assert (row.input_chars, row.output_chars) == (None, None)


@pytest.mark.parametrize("text", ["", '""'], ids=["plain", "as JSON"])
def test_mn_2_an_empty_text_is_no_characters(tmp_path: Path, text: str) -> None:
    row = _row(tmp_path, _span({"value": {"stringValue": text}}))
    assert (row.input_chars, row.output_chars) == (0, 0)


@pytest.mark.parametrize(("text", "chars"), [('"null"', 4), ("[null]", 6), ('{"a": null}', 11), ("nulls", 5), ("0", 1),
                                             ("false", 5)])
def test_mn_3_what_only_holds_null_is_measured(tmp_path: Path, text: str, chars: int) -> None:
    row = _row(tmp_path, _span({"value": {"stringValue": text}}))
    assert (row.input_chars, row.output_chars) == (chars, chars)


def test_mn_4_the_next_place_that_holds_a_text_is_read(tmp_path: Path) -> None:
    held = _span(NOTHING["null"], **{"gen_ai.prompt.0.role": "user", "gen_ai.prompt.0.content": "in stock?",
                                     "gen_ai.completion.0.role": "assistant", "gen_ai.completion.0.content": "yes"})
    row = _row(tmp_path, held)
    assert (row.input_chars, row.output_chars) == (len("in stock?"), len("yes"))


def test_mn_5_a_null_input_is_no_case(tmp_path: Path) -> None:
    path = write_json(tmp_path / "t.json", request(batch([_span(NOTHING["null"])])))
    line = refused(run_import(otel_argv(path, tmp_path / "s", "r", case="input")))
    assert line.startswith("error: --case-from input needs each conversation's input, and none holds one"), line
