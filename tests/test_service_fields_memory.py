"""The calls a conversation made to a memory store, as an imported row's record lists them.

- SF.14: each of the seven memory operations is one call, and MLflow's type ``MEMORY`` one named
  ``memory``; a retrieval, a tool whose name says memory and an operation in another case are none.
- SF.15: the list is in start order, then span id, with each call's status, its error's type and
  how long it took; a simulated user's calls are not in it.
- SF.16: a conversation with none has a count of 0 and an empty list, and no count of model calls,
  tool calls, steps or retries moves.
- SF.17: a memory span keeps its kind, and no verb prints a kind or a label ``memory``.
- SF.18: no store's id, record's id, query or record is stored.
- SF.24: a run Prove swept: the row's calls are read from the stored spans.
"""

from __future__ import annotations

import dataclasses
import json
import re
from pathlib import Path
from typing import Any

import pytest
from conversation_support import R_OTEL, Capture
from otel_support import stored_bytes
from service_fields_support import (
    CALL_KEYS,
    COUNTED,
    MEM,
    MEM_ENDS,
    MEMORY_ERROR,
    MEMORY_TEXT,
    SEVEN,
    SIMULATED,
    SWEPT_ERROR,
    by_name,
    by_place,
    captured,
    counted,
    held_view,
    marked_memory,
    mem_calls,
    mem_imported,
    p_mem,
    p_mem_source_type,
    p_swept,
    pins,
    sha,
    stored_rows,
    tid,
    viewed,
    written_rows,
)

@pytest.fixture(scope="module")
def work(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The planted file imported as the runs ``a`` and ``b`` of one store."""
    folder = tmp_path_factory.mktemp("memory")
    mem_imported(folder)
    return folder


@pytest.fixture(scope="module")
def held(work: Path) -> dict[int, tuple[dict[str, Any], list[dict[str, Any]]]]:
    """What the store holds of each planted conversation, by its number."""
    numbers = {tid(n): n for n in range(1, 9)}
    return {numbers[record["source_id"]]: (record, spans) for record, spans in stored_rows(work / "store", "a")}


# ---------- SF.14 ----------


def test_sf_14_each_operation_is_a_memory_call(held: Any) -> None:
    record, spans = held[1]
    words = [call["operation"] for call in record["memory_calls"]]
    assert words == [call["operation"] for call in mem_calls(1)]
    assert set(words) == {*SEVEN, "memory"}
    # the one with a space at each end counts, the one in capitals does not, though the stored
    # span holds the same operation for both
    stored = by_place(spans)
    assert (stored[8]["operation"], stored[9]["operation"]) == ("search_memory", "search_memory")
    assert words.count("search_memory") == len([m for m in MEM if m.operation == "search_memory"]) + 1
    # MLflow's type in either case, each one call
    assert words.count("memory") == 2


@pytest.mark.parametrize("n", list(MEM_ENDS))
def test_sf_14_the_other_conversations(held: Any, n: int) -> None:
    assert held[n][0]["memory_calls"] == mem_calls(n)


def test_sf_14_a_type_that_is_not_mlflow_s_is_no_memory_call(tmp_path: Path) -> None:
    ((record, spans),) = written_rows(tmp_path, p_mem_source_type(tmp_path / "in"))
    assert [span["attrs"].get("source.type") for span in spans] == ["MEMORY", "MEMORY"], "the named key is kept"
    assert (record["memory_call_count"], record["memory_calls"]) == (0, [])


# ---------- SF.15 ----------


def test_sf_15_the_calls_in_order_with_how_each_ended(held: Any) -> None:
    record, _ = held[1]
    assert record["memory_calls"] == mem_calls(1)
    assert all(set(call) == set(CALL_KEYS) for call in record["memory_calls"])
    failed = [call for call in record["memory_calls"] if call["status"] == "error"]
    assert [(call["operation"], call["error_type"]) for call in failed] == [("create_memory", MEMORY_ERROR)]
    assert [call["operation"] for call in record["memory_calls"] if call["duration_s"] is None] == ["update_memory"]


def test_sf_15_the_count_is_the_list_s_length(held: Any) -> None:
    for n, (record, _) in held.items():
        assert record["memory_call_count"] == len(record["memory_calls"]) == len(mem_calls(n)), n


def test_sf_15_a_simulated_user_s_call_is_not_the_conversation_s(held: Any) -> None:
    record, spans = held[1]
    theirs = [m for m in MEM if m.parent == SIMULATED]
    assert [by_place(spans)[m.at]["operation"] for m in theirs] == ["search_memory"], "it is stored"
    marked = [s for s in spans if s["operation"] in SEVEN]
    # the stored spans hold two more of the operations than the calls do: the simulated user's and
    # the one in capitals
    assert len(marked) == len([c for c in record["memory_calls"] if c["operation"] != "memory"]) + 2


# ---------- SF.16 ----------


@pytest.mark.parametrize("capture", R_OTEL, ids=by_name)
def test_sf_16_a_capture_with_none_marked_has_an_empty_list(tmp_path_factory: Any, capture: Capture) -> None:
    assert marked_memory(capture.files) == 0
    held = captured(tmp_path_factory, capture)
    assert held
    for record, _ in held:
        assert (record["memory_call_count"], record["memory_calls"]) == (0, [])


@pytest.mark.parametrize("capture", R_OTEL, ids=by_name)
def test_sf_16_no_capture_s_counts_move(tmp_path_factory: Any, capture: Capture) -> None:
    now = counted([record for record, _ in captured(tmp_path_factory, capture)])
    assert sha(json.dumps(now, sort_keys=True)) == pins()["counted"][capture.name], now


def test_sf_16_no_count_of_the_planted_run_moves(held: Any) -> None:
    want = pins()["memory"]["counted"]
    assert {record["source_id"]: {k: record[k] for k in COUNTED} for record, _ in held.values()} == want


def test_sf_16_a_call_that_is_a_tool_s_too_is_in_both_lists(held: Any) -> None:
    record, spans = held[1]
    tools = [m for m in MEM if m.kind == "tool" and m.operation is not None]
    assert len(tools) == 2 and [by_place(spans)[m.at]["kind"] for m in tools] == ["tool", "tool"]
    # those two and the tool whose name says memory; no plain memory span
    assert [call["name"] for call in record["tool_calls"]] == ["recall", "recall", "save_memory"]
    assert record["llm_calls"] == len([m for m in MEM if m.kind == "llm"])
    assert record["memory_call_count"] == len(mem_calls(1))


# ---------- SF.17 ----------


def test_sf_17_a_memory_span_keeps_its_kind(held: Any) -> None:
    kinds = {span["span_id"]: span["kind"] for _, spans in held.values() for span in spans}
    assert kinds == pins()["memory"]["kinds"]
    stored = by_place(held[1][1])
    assert {m.at: stored[m.at]["kind"] for m in MEM} == {m.at: m.kind for m in MEM}


def _said(value: Any) -> set[str]:
    """Every word of a document that stands alone: its keys and its texts."""
    if isinstance(value, dict):
        return {str(k) for k in value} | {word for held in value.values() for word in _said(held)}
    if isinstance(value, list):
        return {word for held in value for word in _said(held)}
    return {value} if isinstance(value, str) else set()


def test_sf_17_no_verb_prints_a_kind_or_a_label_memory(work: Path) -> None:
    seen = viewed(work, "a", "b")
    want = pins()["memory"]["views"]
    moved = {label: seen[label] for label in want if held_view(label, seen[label]) != want[label]}
    assert not moved
    for label, (_, text) in seen.items():
        if label.endswith(", json"):
            assert "memory" not in _said(json.loads(text)), label
        else:
            assert not re.search(r"(?m)^\|\s*memory\s*\|", text), label
    # the runs fail on memory calls, so a kind or a label for one would be printed
    assert "| other | 2 |" in seen["where by kind"][1] and "| recall | 1 |" in seen["where by step"][1]


# ---------- SF.18 ----------


def test_sf_18_no_id_no_query_and_no_record_is_stored(work: Path, held: Any) -> None:
    kept = sorted({k for _, spans in held.values() for span in spans for k in span["attrs"] if k.startswith("gen_ai.memory.")})
    assert kept == []
    stored = stored_bytes(work / "store")
    assert b"PLANTED" not in stored
    assert sum(len(record["memory_calls"]) for record, _ in held.values()) == sum(len(mem_calls(n)) for n in range(1, 9))


def test_sf_18_a_store_s_id_is_kept_only_where_it_is_named(tmp_path: Path) -> None:
    key = "gen_ai.memory.store.id"
    planted = dataclasses.replace(p_mem(tmp_path / "in"), case=f"attr:{key}")
    held = written_rows(tmp_path, planted)
    kept = {k: v for _, spans in held for span in spans for k, v in span["attrs"].items() if k.startswith("gen_ai.memory.")}
    assert kept == {key: MEMORY_TEXT[key]}
    stored = stored_bytes(tmp_path / "store")
    assert MEMORY_TEXT[key].encode() in stored
    for other, text in MEMORY_TEXT.items():
        if other != key:
            assert text.split()[0].encode() not in stored, other
    assert sorted(record["memory_call_count"] for record, _ in held) == sorted(len(mem_calls(n)) for n in range(1, 9))


# ---------- SF.24 ----------


def test_sf_24_a_run_prove_swept_lists_its_stored_calls(tmp_path: Path) -> None:
    from poisson_trace.ingest.prove import read_rows

    p_swept(tmp_path / "store")
    rows = {row.repeat: row for row in read_rows(tmp_path / "store", "swept", ("unsolved",))}
    assert set(rows) == {0, 1, 2}
    got = [dataclasses.asdict(call) for call in rows[0].memory_calls]
    assert got == [
        {"operation": "search_memory", "status": "ok", "duration_s": 0.005, "error_type": None},
        {"operation": "create_memory", "status": "error", "duration_s": 0.005, "error_type": "span_error"},
        {"operation": "delete_memory", "status": "ok", "duration_s": None, "error_type": None},
    ]
    assert [call.name for call in rows[0].tool_calls] == ["save_memory"]
    assert (rows[1].memory_calls, rows[1].tool_calls) == ((), ())
    assert (rows[2].memory_calls, rows[2].tool_calls) == (None, None)
    for row in rows.values():
        assert SWEPT_ERROR not in repr(row) and "PLANTED" not in repr(row)
        assert [row.service_name, row.service_namespace, row.service_version, row.deployment_environment] == [None] * 4
