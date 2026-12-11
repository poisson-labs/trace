"""DH.24, DH.25, DH.38 and DH.39: an OTLP time at or past the year 10000 is no time.

Every time the OpenTelemetry reader reads (a span's start and end, a span event's time, a log
record's time and observed time) is a time only when it is at least 0 and below
``253402300800000000000`` nanoseconds, 10000-01-01T00:00:00Z. Otherwise it is no time, as a
value the reader cannot read is no time: a span with no start is not read and is counted, a
span with no end has none and is counted, and an event or a log record with no time is read
as one with no time of its own. The rule is on the number read, however it was written.

- **DH.24** A file with one ordinary conversation and one more root span S. With S's start
  written as ``"253402300800000000000"``, as the JSON integer, as ``2.534023008e20``, as 25
  digits, or as ``-1``: exit 0, "spans with no start" is 1, and the ordinary conversation's row
  is written as without S. With S's start ``253402300799999999999`` (digits and integer) and
  its end equal, S is read. The single-span file with start and end ``253402300799999999999``
  imports, exit 0, one row, the run's start ``9999-12-31T23:59:59.999999Z``. A start of ``0``
  is read. Lane: PR.
- **DH.25** In the same file, S with an ordinary start and an end written as
  ``"253402300800000000000"``, as the JSON integer, or as ``-1``: exit 0, "spans with no end"
  is 1, and every row equals, field for field, the rows of the same file with S's end left
  out. Lane: PR.
- **DH.38** The one-span file whose start and end are both ``253402300800000000000`` ends with
  the exit code, stdout and stderr of the same file with the start written ``"abc"``, the
  folder's name apart. Beside an ordinary conversation such a span is counted once, under
  "spans with no start", and not under "spans with no end". Lane: PR.
- **DH.39** A span event's ``timeUnixNano``, and a log record's ``timeUnixNano`` and
  ``observedTimeUnixNano``, written at or past the limit or as ``-1``: the import's exit code,
  stdout and stored rows equal those of the same file with that time left out, each file's own
  SHA-256 apart. Lane: PR.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest

from otel_support import (
    CASE_KEY, EPOCH, EVALUATION, MS, RUN, STARTED, batch, conversation, evaluation_record, event, jsonl, logs_request,
    otel_argv, request, rows, run_import, sid, span, stored_spans, tid, write,
)
from setup_support import scratch_home  # noqa: F401

LIMIT = 253_402_300_800_000_000_000
LAST = LIMIT - 1
#: The spellings of a time at or past the limit, or below 0, as raw JSON.
PAST = {
    "digits": '"253402300800000000000"',
    "integer": "253402300800000000000",
    "exponent": "2.534023008e20",
    "25 digits": '"1000000000000000000000000"',
    "negative": "-1",
}
#: The spellings DH.25 and DH.39 name.
SOME = {k: PAST[k] for k in ("digits", "integer", "negative")}
MARK = "@@time@@"
S_AT = EPOCH + 50 * 10_000 * MS


def _s(start: Any, end: Any = None) -> dict[str, Any]:
    """The extra root span S, a conversation of its own (case ``c02``)."""
    out = span(tid(2), sid(2, 1), "stray", 0, attrs={CASE_KEY: "c02"})
    out["startTimeUnixNano"] = start
    if end is None:
        del out["endTimeUnixNano"]
    else:
        out["endTimeUnixNano"] = end
    return out


def _file(path: Path, payloads: list[dict[str, Any]], raw: str | None = None) -> Path:
    """The payloads as JSON Lines, with the marker string written as the raw JSON ``raw``."""
    data = jsonl(*payloads)
    if raw is not None:
        assert data.count(json.dumps(MARK).encode()) == 1
        data = data.replace(json.dumps(MARK).encode(), raw.encode())
    return write(path, data)


def _import(files: list[Path], store: Path, *extra: str, **kw: Any) -> Any:
    return run_import([*otel_argv(files, store, RUN, *extra, **kw), "--started", STARTED, "--json"])


def _rows(store: Path) -> str:
    return json.dumps(rows(store, RUN), sort_keys=True, default=str)


def _ok(ran: Any) -> dict[str, Any]:
    assert ran.code == 0 and "Traceback" not in ran.err, ran.out + ran.err
    data: dict[str, Any] = json.loads(ran.out)
    return data


# ---------- DH.24 ----------


@pytest.mark.parametrize("form", list(PAST))
def test_dh_24_a_start_at_or_past_the_limit_is_no_start(tmp_path: Path, form: str) -> None:
    built = conversation(1, "c01")
    with_s = _file(tmp_path / "a" / "in.jsonl", [request(batch([*built.spans, _s(MARK)]))], PAST[form])
    without = _file(tmp_path / "b" / "in.jsonl", [request(batch(built.spans))])
    data = _ok(_import([with_s], tmp_path / "a" / "s"))
    _ok(_import([without], tmp_path / "b" / "s"))
    assert data["counts"]["spans with no start"] == 1, data["counts"]
    assert _rows(tmp_path / "a" / "s") == _rows(tmp_path / "b" / "s")


@pytest.mark.parametrize("form", ["digits", "integer"])
def test_dh_24_a_start_just_below_the_limit_is_read(tmp_path: Path, form: str) -> None:
    raw = f'"{LAST}"' if form == "digits" else str(LAST)
    built = conversation(1, "c01")
    s = _s(MARK, str(LAST))
    data = _ok(_import([_file(tmp_path / "in.jsonl", [request(batch([*built.spans, s]))], raw)], tmp_path / "s"))
    assert data["counts"]["spans with no start"] == 0 and data["counts"]["spans with no end"] == 0, data["counts"]
    by_case = {r["config"]["case"]: r for r in rows(tmp_path / "s", RUN)}
    (held,) = stored_spans(by_case["c02"])
    assert held["start_ns"] == LAST and held["end_ns"] == LAST, held


def test_dh_24_the_last_instant_before_the_limit_is_the_runs_start(tmp_path: Path) -> None:
    one = span(tid(1), sid(1, 1), "root", LAST, LAST, attrs={CASE_KEY: "c01"})
    ran = run_import([*otel_argv([_file(tmp_path / "in.jsonl", [request(batch([one]))])], tmp_path / "s", RUN), "--json"])
    data = _ok(ran)
    assert data["rows"] == 1 and data["started"]["at"] == "9999-12-31T23:59:59.999999Z", data["started"]


def test_dh_24_a_start_of_0_is_read(tmp_path: Path) -> None:
    built = conversation(1, "c01")
    data = _ok(_import([_file(tmp_path / "in.jsonl", [request(batch([*built.spans, _s("0", str(MS))]))])], tmp_path / "s"))
    assert data["counts"]["spans with no start"] == 0, data["counts"]
    by_case = {r["config"]["case"]: r for r in rows(tmp_path / "s", RUN)}
    (held,) = stored_spans(by_case["c02"])
    assert held["start_ns"] == 0, held


# ---------- DH.25 ----------


@pytest.mark.parametrize("form", list(SOME))
def test_dh_25_an_end_at_or_past_the_limit_is_no_end(tmp_path: Path, form: str) -> None:
    built = conversation(1, "c01")
    with_end = _file(tmp_path / "a" / "in.jsonl", [request(batch([*built.spans, _s(str(S_AT), MARK)]))], SOME[form])
    left_out = _file(tmp_path / "b" / "in.jsonl", [request(batch([*built.spans, _s(str(S_AT))]))])
    data = _ok(_import([with_end], tmp_path / "a" / "s"))
    other = _ok(_import([left_out], tmp_path / "b" / "s"))
    assert data["counts"]["spans with no end"] == 1 == other["counts"]["spans with no end"], data["counts"]
    assert _rows(tmp_path / "a" / "s") == _rows(tmp_path / "b" / "s")


# ---------- DH.38 ----------


def test_dh_38_the_issues_file_ends_as_a_file_whose_start_cannot_be_read(tmp_path: Path) -> None:
    past = str(LIMIT)
    ends = {}
    for folder, start in (("a", past), ("b", "abc")):
        one = span(tid(1), sid(1, 1), "root", 0, attrs={CASE_KEY: "c01"})
        one["startTimeUnixNano"], one["endTimeUnixNano"] = start, past
        path = _file(tmp_path / folder / "in.jsonl", [request(batch([one]))])
        for json_too in (False, True):
            ran = run_import([*otel_argv([path], tmp_path / folder / "s", RUN), *(["--json"] if json_too else [])])
            here = str(tmp_path / folder)
            ends[(folder, json_too)] = (ran.code, ran.out.replace(here, "F"), ran.err.replace(here, "F"))
    for json_too in (False, True):
        assert ends[("a", json_too)] == ends[("b", json_too)], (ends[("a", json_too)], ends[("b", json_too)])
        assert "unexpected failure" not in ends[("a", json_too)][2], ends[("a", json_too)]


def test_dh_38_a_span_past_the_limit_at_both_ends_is_counted_once_as_no_start(tmp_path: Path) -> None:
    built = conversation(1, "c01")
    data = _ok(_import([_file(tmp_path / "in.jsonl", [request(batch([*built.spans, _s(str(LIMIT), str(LIMIT))]))])], tmp_path / "s"))
    assert data["counts"]["spans with no start"] == 1 and data["counts"]["spans with no end"] == 0, data["counts"]


# ---------- DH.39 ----------


def _plain(files: list[Path], store: Path, *extra: str, **kw: Any) -> tuple[int, str]:
    """The import's exit code and output, with the folder and each file's own SHA-256 written out:
    the two files differ in bytes, so in their digests."""
    ran = run_import([*otel_argv(files, store, RUN, *extra, **kw), "--started", STARTED])
    said = ran.out + ran.err
    for path in files:
        said = said.replace(hashlib.sha256(path.read_bytes()).hexdigest(), f"<sha256 of {path.name}>")
    return ran.code, said.replace(str(store.parent), "F")


def _judged(time: Any, label: str) -> dict[str, Any]:
    return event("gen_ai.evaluation.result", 0 if time is None else EPOCH, {
        "gen_ai.evaluation.name": EVALUATION, "gen_ai.evaluation.score.value": 1.0 if label == "pass" else 0.0,
        "gen_ai.evaluation.score.label": label, "gen_ai.evaluation.explanation": "PLANTED-OUTPUT why"})


# A conversation's evaluation results are read in time order, and the later of two results of
# one evaluation gives the outcome: the result whose time is tested says "fail", and another
# result of the same evaluation says "pass", at a time after the one a result with no time of its
# own takes (a span event its span's end, a log record 0). Read as no time, the tested result
# comes first, as it does with its time left out.


@pytest.mark.parametrize("form", list(SOME))
def test_dh_39_a_span_events_time_past_the_limit_is_no_time(tmp_path: Path, form: str) -> None:
    ends = {}
    for folder, time in (("a", MARK), ("b", None)):
        built = conversation(1, "c01")
        root = built.by("root")
        tested, other = _judged(time, "fail"), _judged(0, "pass")
        if time is None:
            del tested["timeUnixNano"]
        else:
            tested["timeUnixNano"] = time
        other["timeUnixNano"] = str(int(root["endTimeUnixNano"]) + 5 * MS)
        root["events"] = [tested, other]
        path = _file(tmp_path / folder / "in.jsonl", [request(batch(built.spans))], SOME[form] if time else None)
        store = tmp_path / folder / "s"
        ends[folder] = (*_plain([path], store, "--failed", "fail", outcome=f"evaluation:{EVALUATION}"), _rows(store))
    assert ends["a"][0] == 0 and ends["a"] == ends["b"], (ends["a"][:2], ends["b"][:2])


@pytest.mark.parametrize("field", ["timeUnixNano", "observedTimeUnixNano"])
@pytest.mark.parametrize("form", list(SOME))
def test_dh_39_a_log_records_time_past_the_limit_is_no_time(tmp_path: Path, form: str, field: str) -> None:
    ends = {}
    for folder, time in (("a", MARK), ("b", None)):
        built = conversation(1, "c01")
        tested = evaluation_record(built.trace, built.ids["root"], EVALUATION, score=0.0, label="fail")
        other = evaluation_record(built.trace, built.ids["root"], EVALUATION, score=1.0, label="pass", time=EPOCH + 5 * MS)
        if field == "observedTimeUnixNano":
            # the observed time is read where the record's own time is not
            del tested["timeUnixNano"]
        if time is None:
            del tested[field]
        else:
            tested[field] = time
        traces = _file(tmp_path / folder / "in.jsonl", [request(batch(built.spans))])
        logs = _file(tmp_path / folder / "in-logs.jsonl", [logs_request([tested, other])], SOME[form] if time else None)
        store = tmp_path / folder / "s"
        ends[folder] = (*_plain([traces, logs], store, "--failed", "fail", outcome=f"evaluation:{EVALUATION}"), _rows(store))
    assert ends["a"][0] == 0 and ends["a"] == ends["b"], (ends["a"][:2], ends["b"][:2])
