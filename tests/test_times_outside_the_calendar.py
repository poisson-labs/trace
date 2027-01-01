"""A time that falls outside the years 1 to 9999 once it is read as UTC is no time.

``0001-01-01T00:00:00+01:00`` is an hour before the calendar Python keeps, and a number of seconds can
be past its end. Each importer below ended in an internal error on one. An importer that refuses a
start it cannot read refuses it in the same words, and one that passes over such a time passes over
it. JUnit's has a sentence of its own."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from look_support import trace
from otel_support import nothing_written, refused
from poisson_trace.ingest import braintrust, langsmith, weave
from run_record_support import manifest_json
from signals_support import run_import
from test_import_refusals_say_why import FILES

OUTSIDE = ["0001-01-01T00:00:00+01:00", "9999-12-31T23:59:59-01:00"]
ENDS = ["before the year 1", "after the year 9999"]


@pytest.mark.parametrize("stamp", OUTSIDE, ids=ENDS)
@pytest.mark.parametrize("tool", list(FILES))
def test_an_importer_that_refuses_a_start_refuses_it(tmp_path: Path, tool: str, stamp: str) -> None:
    argv, held = FILES[tool](tmp_path, stamp)
    said = (f'that falls outside the years 1 to 9999 in UTC: "{stamp}"' if tool == "junit"
            else "that is not a time: a value of 25 characters")
    assert refused(run_import(argv)) == f"error: {held} {said}"
    assert nothing_written(tmp_path / "s")


@pytest.mark.parametrize("stamp", OUTSIDE, ids=ENDS)
@pytest.mark.parametrize("reader", [langsmith, weave], ids=["langsmith", "weave"])
def test_a_reader_that_passes_over_what_is_no_time_passes_over_it(reader: Any, stamp: str) -> None:
    assert reader.nanoseconds(stamp) is None
    assert reader.nanoseconds("2026-12-01T00:00:00Z") == 1_796_083_200_000_000_000
    assert reader.nanoseconds("9999-12-31T23:59:59Z") == 253_402_300_799_000_000_000


def test_braintrust_s_seconds_past_the_calendar_are_no_time() -> None:
    assert braintrust.nanoseconds(253_402_300_800) is None and braintrust.nanoseconds(9e300) is None
    assert braintrust.nanoseconds(253_402_300_799) == 253_402_300_799_000_000_000


def _langsmith(stamp: str) -> tuple[dict[str, Any], list[str]]:
    return {"id": "u", "trace_id": "u", "name": "run", "parent_run_id": None, "run_type": "chain", "status": "success",
            "start_time": stamp, "end_time": "2026-12-24T14:00:00Z", "inputs": {}}, ["--case-from", "none", "--outcome-from", "status"]


def _braintrust(stamp: str) -> tuple[dict[str, Any], list[str]]:
    return {"id": "1", "root_span_id": "1", "span_id": "1", "is_root": True, "span_parents": None,
            "span_attributes": {"name": "eval", "type": "eval"}, "input": "a", "output": "x", "expected": "x", "scores": {"m": 1.0},
            "created": stamp, "experiment_id": "e", "project_id": "p", "metrics": {"start": 9e11, "end": 9e11}}, [
                "--case-from", "none", "--outcome-from", "score:m", "--cut", "0.5", "--below"]


@pytest.mark.parametrize("stamp", OUTSIDE, ids=ENDS)
@pytest.mark.parametrize("tool, made", [("braintrust", _braintrust), ("langsmith", _langsmith)], ids=["braintrust", "langsmith"])
def test_the_import_of_such_a_file_starts_at_the_file_s_time(tmp_path: Path, tool: str, made: Any, stamp: str) -> None:
    record, flags = made(stamp)
    path = tmp_path / "e.jsonl"
    path.write_text(json.dumps(record) + "\n", encoding="utf-8")
    got = run_import([tool, path, "--store", tmp_path / "s", "--run", "r", *flags])
    assert got.code == 0, got.err
    assert manifest_json(tmp_path / "s", "r")["environment"]["import"]["started_from"] == "file time"
    assert trace(["runs", "--store", tmp_path / "s"]).code == 0


@pytest.mark.parametrize("zone", ["Etc/GMT-3", "Etc/GMT+3"])
@pytest.mark.parametrize("named", ["00010101_000000", "99991231_235959"], ids=ENDS)
def test_a_deepeval_file_named_for_such_a_time_starts_at_the_file_s(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, named: str, zone: str) -> None:
    import time

    path = tmp_path / f"test_run_{named}.json"
    path.write_text(json.dumps({"testCases": [{"name": "t", "input": "i", "actualOutput": "o", "success": True, "order": 0, "metricsData": [
        {"name": "M", "score": 1.0, "threshold": 0.5, "success": True}]}]}), encoding="utf-8")
    monkeypatch.setenv("TZ", zone)
    time.tzset()
    try:
        got = run_import(["deepeval", path, "--case", "name", "--metric", "M", "--cut", "recorded", "--store", tmp_path / "s", "--run", "r"])
    finally:
        monkeypatch.undo()
        time.tzset()
    assert got.code == 0, got.err
