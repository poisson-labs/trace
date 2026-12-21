"""MLflow's own input and output, measured as what they hold, never as the word ``null``.

In its own form MLflow writes a span's input and output as JSON text, in ``mlflow.spanInputs`` and
``mlflow.spanOutputs``. ``import otel`` measures the text a JSON text encodes, and any other JSON
value as its JSON. A value that is not JSON (plain text, an empty text, text cut short, or JSON
nested too deeply to decode) is measured as it was written: its length is the input's or the
output's length in characters, and ``--case-from input`` keys the input by it. It is never read as
JSON's ``null``, which would make every such input one case and every empty answer four
characters long. JSON nested too deeply to decode is still counted among the values not read.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from otel_support import MS, batch, counts, imported, jsonl, otel_argv, request, sid, span, tid, write

RUN = "r"
T0 = 1_780_000_000_000 * MS
SPAN_TYPE = "mlflow.spanType"
INPUTS = "mlflow.spanInputs"
OUTPUTS = "mlflow.spanOutputs"
OUTCOME = "eval.outcome"
#: More levels of arrays than the reader decodes in JSON text (it reads 64).
TOO_DEEP = "[" * 10_001 + "]" * 10_001


def _conversation(n: int, inputs: str, outputs: str, outcome: str = "pass") -> dict[str, Any]:
    """One conversation: an MLflow ``AGENT`` root span of its own, holding ``inputs`` and
    ``outputs`` as written."""
    start = T0 + n * 1_000 * MS
    return span(tid(n), sid(n, 1), "agent", start, start + 50 * MS, status="ok",
                attrs={SPAN_TYPE: "AGENT", INPUTS: inputs, OUTPUTS: outputs, OUTCOME: outcome})


def _rows(tmp_path: Path, *conversations: dict[str, Any], case: str = "input") -> tuple[dict[str, Any], list[Any]]:
    """The conversations imported as one run, ``--case-from input`` by default and the outcome
    read from ``eval.outcome``: the import's summary, and its rows by start."""
    from poisson_trace.ingest.prove import read_rows

    path = write(tmp_path / "mlflow.jsonl", jsonl(request(batch(list(conversations),
                                                                 scope=("mlflow.tracing.provider", "")))))
    root = tmp_path / "s"
    doc = imported(otel_argv(path, root, RUN, "--failed", "fail", case=case, outcome=f"attr:{OUTCOME}"))
    return doc, list(read_rows(root, RUN, ("missed",)))


def _key(text: str) -> str:
    from poisson_trace.ingest.verdicts import input_case

    return input_case(text)


# ---------- inputs ----------


def test_mt_1_two_plain_text_inputs_are_two_cases(tmp_path: Path) -> None:
    first, second = "Is widget-1 in stock?", "When does widget-2 ship?"
    doc, rows = _rows(tmp_path, _conversation(1, first, '"yes"'), _conversation(2, second, '"monday"'))
    assert sorted(row.case for row in rows) == sorted([_key(first), _key(second)])
    assert sorted(row.input_chars for row in rows) == sorted([len(first), len(second)])
    assert _key("null") not in {row.case for row in rows}
    assert counts(doc)["values not read"] == 0


def test_mt_2_plain_text_and_its_json_text_are_one_input(tmp_path: Path) -> None:
    text = "Is widget-1 in stock?"
    _, rows = _rows(tmp_path, _conversation(1, text, '"yes"'), _conversation(2, json.dumps(text), '"yes"'))
    assert [row.case for row in rows] == [_key(text), _key(text)]
    assert [row.input_chars for row in rows] == [len(text), len(text)]


@pytest.mark.parametrize("text", ['{"item": "widget-1", "note"', '["widget-1", ', "{", "'single quoted'"],
                         ids=["object cut short", "array cut short", "a brace", "not JSON"])
def test_mt_3_text_cut_short_is_measured_as_written(tmp_path: Path, text: str) -> None:
    doc, (row,) = _rows(tmp_path, _conversation(1, text, '"yes"'))
    assert (row.case, row.input_chars) == (_key(text), len(text))
    assert counts(doc)["values not read"] == 0


def test_mt_4_json_nested_too_deeply_is_measured_as_written_and_counted(tmp_path: Path) -> None:
    doc, (row,) = _rows(tmp_path, _conversation(1, TOO_DEEP, '"yes"'))
    assert (row.case, row.input_chars) == (_key(TOO_DEEP), len(TOO_DEEP))
    assert counts(doc)["values not read"] == 1


def test_mt_5_json_that_is_no_text_is_measured_as_its_json(tmp_path: Path) -> None:
    held = '{"item":   "widget-1", "qty": [1, 2]}'
    _, (row,) = _rows(tmp_path, _conversation(1, held, '"yes"'))
    written = json.dumps(json.loads(held))
    assert (row.case, row.input_chars) == (_key(written), len(written))


def test_mt_6_an_empty_input_is_an_empty_text(tmp_path: Path) -> None:
    _, (row,) = _rows(tmp_path, _conversation(1, "", '"yes"'))
    assert (row.case, row.input_chars) == (_key(""), 0)


# ---------- outputs ----------


@pytest.mark.parametrize("written", ["", '""'], ids=["empty text", "the JSON of an empty text"])
def test_mt_7_an_empty_answer_is_no_characters_and_abstained(tmp_path: Path, written: str) -> None:
    _, (row,) = _rows(tmp_path, _conversation(1, '"Is widget-1 in stock?"', written, "fail"), case="none")
    assert row.output_chars == 0
    assert row.failure_kind == "abstained"
    assert "gave_up" in row.signals


@pytest.mark.parametrize("text", ["7 in stock", '{"answer": "7 in', TOO_DEEP],
                         ids=["plain text", "cut short", "too deep"])
def test_mt_8_an_answer_that_is_not_json_is_measured_as_written(tmp_path: Path, text: str) -> None:
    _, (row,) = _rows(tmp_path, _conversation(1, '"Is widget-1 in stock?"', text), case="none")
    assert row.output_chars == len(text)
