"""The service a conversation ran in, as an imported row's record holds it.

- SF.1: the record's keys are the 32 of 0.6.0 and then the six, in order; ``Row`` has the five new
  fields by keyword, each None by default.
- SF.2: every reader's imported rows carry all 38 keys, the six null for every reader but ``otel``.
- SF.3: a store 0.6.0 wrote reads as it did: ``where``, ``compare`` and ``runs`` print the same
  bytes, and its rows read back with the six None.
- SF.4: a row read back from the store holds the six the reader's row held.
- SF.5: a row's four are the values where the conversation started: on its first root, else, each
  key by itself, on the earliest top span of its first trace that holds it.
- SF.6: files that hold two versions are refused as they were, and a row's version is the version
  the import was checked on.
"""

from __future__ import annotations

import dataclasses
import re
import shlex
from pathlib import Path
from typing import Any

import pytest
from conversation_support import OTEL_DEFAULT, R_OTEL, Capture
from otel_support import OTEL, roots
from service_fields_support import (
    FOUR,
    KEYS_060,
    R_COLLECTOR,
    R_PHOENIX_V1,
    ROW_FIELDS,
    S_060,
    SHOP,
    SIX,
    SPACED,
    SVC,
    VERSION,
    as_capture,
    by_name,
    capture_argv,
    captured,
    digest,
    expected_rows,
    held_view,
    mem_calls,
    p_mem,
    pins,
    read_in_memory,
    refusals,
    run_in,
    shown_refusal,
    store_060,
    stored_rows,
    svc_i,
    svc_j,
    viewed,
    views,
    written_rows,
)
from test_conversation_rows import READERS_ALL, _reader_imports, _store_and_run

NONE = dict.fromkeys(SIX)


def _six(record: dict[str, Any]) -> dict[str, Any]:
    return {key: record[key] for key in SIX}


def _four(record: dict[str, Any]) -> dict[str, Any]:
    return {key: record[key] for key in FOUR}


# ---------- SF.1 ----------


def test_sf_1_the_record_s_keys_are_the_32_and_then_the_six() -> None:
    from poisson_trace.ingest.rows import Row
    from poisson_trace.ingest.writer import RECORD_KEYS, trace_signals

    assert tuple(RECORD_KEYS) == (*KEYS_060, *SIX)
    record = trace_signals(Row("c1", "met", None), 0)
    assert tuple(record) == (*KEYS_060, *SIX)
    assert _six(record) == NONE


def test_sf_1_a_row_has_the_five_as_keyword_fields_defaulting_to_none() -> None:
    from poisson_trace.ingest.rows import Row

    fields = {f.name: f for f in dataclasses.fields(Row)}
    for name in ROW_FIELDS:
        assert name in fields, name
        assert fields[name].kw_only and fields[name].default is None, name
    assert "memory_call_count" not in fields, "the count is the length of the calls"


# ---------- SF.2 ----------


@pytest.mark.parametrize("reader", READERS_ALL)
def test_sf_2_every_reader_s_rows_carry_all_38(tmp_path: Path, reader: str) -> None:
    argv, cwd = _reader_imports(tmp_path)[reader]
    ran = run_in(cwd, argv)
    assert ran.code == 0, ran.err
    held = stored_rows(*_store_and_run(argv, cwd))
    assert held
    for record, _ in held:
        assert set(record) == {*KEYS_060, *SIX}, sorted(set(record) ^ {*KEYS_060, *SIX})
        if reader == "otel":
            assert (record["service_name"], record["memory_call_count"], record["memory_calls"]) == ("stock-desk", 0, [])
        else:
            assert _six(record) == NONE


@pytest.mark.parametrize("capture", R_OTEL, ids=by_name)
def test_sf_2_every_capture_s_rows_carry_all_38(tmp_path_factory: Any, capture: Capture) -> None:
    held = captured(tmp_path_factory, capture)
    assert held
    for record, _ in held:
        assert set(record) == {*KEYS_060, *SIX}, sorted(set(record) ^ {*KEYS_060, *SIX})


# ---------- SF.3 ----------


def test_sf_3_a_store_0_6_0_wrote_prints_what_it_did(tmp_path: Path) -> None:
    seen = viewed(store_060(tmp_path), "old", "new")
    want = pins()["store-0.6.0"]
    assert set(want) == set(views("old", "new"))
    moved = {label: seen[label] for label in want if held_view(label, seen[label]) != want[label]}
    assert not moved


@pytest.mark.parametrize("run", ["old", "new"])
def test_sf_3_its_rows_read_back_with_the_six_none(run: str) -> None:
    from poisson_trace.ingest.prove import read_rows

    held = stored_rows(S_060, run)
    assert len(held) == 16 and all(set(record) == set(KEYS_060) for record, _ in held)
    rows = read_rows(S_060, run, ("missed",))
    assert len(rows) == 16
    for row in rows:
        assert [getattr(row, name) for name in ROW_FIELDS] == [None] * 5
        assert row.source_id is not None and row.ended is True, "what 0.6.0 wrote is read as it was"


# ---------- SF.4 ----------


def _reads_back(tmp_path: Path, argv: list[str], failed: tuple[str, ...] = ("missed",)) -> dict[str, Any]:
    """The reader's rows by their conversation, each checked against the row read back of it."""
    from poisson_trace.ingest.prove import read_rows

    made = {row.source_id: row for row in read_in_memory(argv).rows}
    ran = run_in(tmp_path, argv)
    assert ran.code == 0, ran.err
    back = {row.source_id: row for row in read_rows(tmp_path / "store", "r", failed)}
    assert made and set(back) == set(made)
    for cid, row in back.items():
        assert {n: getattr(row, n) for n in ROW_FIELDS} == {n: getattr(made[cid], n) for n in ROW_FIELDS}, cid
        assert isinstance(row.memory_calls, tuple)
    return back


@pytest.mark.parametrize("name", ["a", "g", "k"])
def test_sf_4_a_planted_service_reads_back(tmp_path: Path, name: str) -> None:
    back = _reads_back(tmp_path, SVC[name](tmp_path / "in").argv("store", "r"))
    assert all(row.service_name for row in back.values())


def test_sf_4_the_memory_calls_read_back(tmp_path: Path) -> None:
    back = _reads_back(tmp_path, p_mem(tmp_path).argv("store", "r"))
    assert sorted(len(row.memory_calls) for row in back.values()) == sorted(len(mem_calls(n)) for n in range(1, 9))


@pytest.mark.parametrize("capture", R_OTEL, ids=by_name)
def test_sf_4_every_capture_reads_back(tmp_path: Path, capture: Capture) -> None:
    _reads_back(tmp_path, capture_argv(capture))


# ---------- SF.5 ----------


def _said(capture: Capture) -> tuple[str, str | None]:
    """The name and the version a committed capture's resource holds, as they were set when it was
    recorded."""
    if capture.name.startswith("lab-conversations/"):
        return "airline-support-demo", None
    if capture.name.startswith("collector/"):
        return "stock-desk", capture.name.rpartition("@")[2]
    if capture.name in ("crash/crash.jsonl", "strands/session.jsonl"):
        return "stock-desk", "1.0.0" if "crash" in capture.name else "1.1.0"
    old = re.search(r"old(?=[-.])", capture.name) is not None
    assert old != (re.search(r"new(?=[-.])", capture.name) is not None), capture.name
    return "stock-desk", "1.0.0" if old else "1.1.0"


@pytest.mark.parametrize("capture", R_OTEL, ids=by_name)
def test_sf_5_every_capture_s_rows_hold_what_its_file_does(tmp_path_factory: Any, capture: Capture) -> None:
    held = captured(tmp_path_factory, capture)
    want = expected_rows(capture)
    assert sorted(record["source_id"] for record, _ in held) == sorted(want)
    name, version = _said(capture)
    for record, _ in held:
        assert _four(record) == want[record["source_id"]].four, record["source_id"]
        assert _four(record) == {"service_name": name, "service_namespace": None, "service_version": version,
                                 "deployment_environment": None}, record["source_id"]


def test_sf_5_the_conversation_with_no_root_holds_its_top_spans(tmp_path_factory: Any) -> None:
    (crash,) = [c for c in R_OTEL if c.name == "crash/crash.jsonl"]
    ended = {root.trace_id for root in roots(OTEL / "crash" / "crash.jsonl")}
    rootless = [record for record, _ in captured(tmp_path_factory, crash) if record["source_id"] not in ended]
    assert rootless and {record["case"] for record in rootless} == {"c03"}
    for record in rootless:
        assert (record["service_name"], record["service_version"]) == ("stock-desk", "1.0.0")


@pytest.mark.parametrize("capture", R_PHOENIX_V1, ids=by_name)
def test_sf_5_a_phoenix_span_export_s_rows_hold_none(tmp_path_factory: Any, capture: Capture) -> None:
    held = captured(tmp_path_factory, capture)
    assert held
    for record, _ in held:
        assert _four(record) == dict.fromkeys(FOUR)


#: Of each planted conversation, the four its row holds.
PLANTED_ROWS = {
    # the root's, though a span of another service starts before it
    "a": dict(zip(FOUR, SHOP.values(), strict=True)),
    # the first trace's, though the last was made by a later version
    "g": dict(zip(FOUR, SHOP.values(), strict=True)),
    # with no root: each from the earliest top span that holds it
    "k": {"service_name": "first", "service_namespace": None, "service_version": "2.0.0",
          "deployment_environment": "staging"},
}


@pytest.mark.parametrize("name", list(PLANTED_ROWS))
def test_sf_5_a_planted_row_holds_where_it_started(tmp_path: Path, name: str) -> None:
    planted = SVC[name](tmp_path)
    ((record, _),) = written_rows(tmp_path, planted)
    assert _four(record) == PLANTED_ROWS[name]
    (started,) = expected_rows(as_capture(planted)).values()
    assert started.four == PLANTED_ROWS[name], "the extractor reads the file as the test says it"


# ---------- SF.6 ----------


@pytest.mark.parametrize("name", list(refusals(Path())))
def test_sf_6_a_refusal_for_two_versions_is_as_it_was(tmp_path: Path, name: str) -> None:
    assert shown_refusal(tmp_path, name) == pins()["refused"][name]


@pytest.mark.parametrize("version", ["1.0.0", "1.1.0"])
def test_sf_6_the_selected_version_is_every_row_s(tmp_path: Path, version: str) -> None:
    capture = Capture("collector", "otel", (R_COLLECTOR,), (*OTEL_DEFAULT, "--select", f"attr:{VERSION}={version}"))
    held = written_rows(tmp_path, capture)
    assert held and {record["service_version"] for record, _ in held} == {version}


@pytest.mark.parametrize("capture", R_OTEL, ids=by_name)
def test_sf_6_one_import_s_rows_hold_one_version(tmp_path_factory: Any, capture: Capture) -> None:
    versions = {record["service_version"] for record, _ in captured(tmp_path_factory, capture)}
    assert len(versions - {None}) == (0 if capture.name.startswith("lab-conversations/") else 1)


def test_sf_6_a_version_of_only_spaces_alone_imports_and_is_none(tmp_path: Path) -> None:
    ((record, _),) = written_rows(tmp_path, svc_i(tmp_path / "in", second=False))
    assert _four(record) == {**dict.fromkeys(FOUR), "service_name": "agent"}


def test_sf_6_a_version_with_a_space_is_selected_as_written_and_held_as_a_digest(tmp_path: Path) -> None:
    ran = run_in(tmp_path, svc_j(tmp_path / "in").argv("store", "r"))
    nexts = [shlex.split(line.removeprefix("  next: ")) for line in ran.err.splitlines() if line.startswith("  next: ")]
    assert len(nexts) == 2, ran.err
    held = {}
    for n, words in enumerate(nexts):
        assert words[:2] == ["poisson-trace", "import"]
        argv = [f"store-{n}" if w == "store" else "r" if w == "NAME" else w for w in words[2:]]
        done = run_in(tmp_path, argv)
        assert done.code == 0, done.err
        ((record, _),) = stored_rows(tmp_path / f"store-{n}")
        held[words[-1].rpartition("=")[2]] = record["service_version"]
    assert held == {"1.1.0": "1.1.0", SPACED: digest(SPACED)}
