"""A tool span that names no tool is still a tool call, and no verb fails on it.

Prove stores a ``tool`` span with a blank ``name`` in two ways: an OpenTelemetry span with no
name and no tool attribute, read by ``from_otel``, and a span made with ``record("tool", "")``.
Such a span is no handoff, so the rows of its try carry it as a tool call. The call is counted
and named ``tool``, the word ``import otel`` already names a tool call with no name by, so the
Prove store reader and the OpenTelemetry reader give the same call the same name. Nothing else
moves:

- the step is still unnamed under ``--by step``: a blank name is no name;
- a tool span with a name gives its call that name, beside a nameless one too;
- a tool call record is still never made with a blank name.

Every store here is written through Prove's ``Store``, with spans Prove itself made: through
``record()`` inside ``collect()``, or through ``from_otel``.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import pytest
from poisson_prove.store import Store
from poisson_prove.trace import Span, collect, from_otel, record

from conftest import CELL_A, CELL_B, Row, build_store, compare, run_cli, where

EVENTS = ("fail",)
TRACE_ID = "6c310023b744fb518d15208c6b5ae34c"
START = 1_796_052_226_815_504_000


# ---------- spans, as Prove makes them ----------


def otel_raw(span_id: str, *, failed: bool, trace_id: str = TRACE_ID, at: int = 0) -> dict[str, Any]:
    """One OTLP/JSON OpenInference ``TOOL`` span with no name and no tool attribute."""
    return {
        "traceId": trace_id,
        "spanId": span_id,
        "startTimeUnixNano": str(START + at),
        "endTimeUnixNano": str(START + at + 1_000),
        "attributes": [{"key": "openinference.span.kind", "value": {"stringValue": "TOOL"}}],
        "status": {"code": 2 if failed else 1},
    }


def imported_nameless(failed: bool) -> list[Span]:
    """The nameless OpenTelemetry tool span, as Prove imports it."""
    return list(from_otel([otel_raw("c000000000000001", failed=failed)]).spans)


def recorded(*tools: str, failed: bool = False) -> list[Span]:
    """One span per tool made with ``record("tool", tool)``; the last one raises if ``failed``."""
    with collect() as got:
        for at, tool in enumerate(tools):
            try:
                with record("tool", tool):
                    if failed and at == len(tools) - 1:
                        raise RuntimeError("lookup failed")
            except RuntimeError:
                pass
    return list(got.trace.spans)


#: The two ways Prove stores a tool span whose name is blank.
NAMELESS: dict[str, Any] = {
    "from_otel": imported_nameless,
    "record": lambda failed: recorded("", failed=failed),
}


def two_runs(root: Path, make: Any) -> Path:
    """Run ``a``, whose every try failed, and run ``b``, whose tries pass in cell B, over two
    cells of three tries each; every try's trace is the spans ``make(failed)`` gives."""
    for run, passes in (("a", ()), ("b", (CELL_B,))):
        rows = []
        for cell in (CELL_A, CELL_B):
            failed = cell not in passes
            rows += [
                Row(cell, "fail" if failed else "pass", make(failed), replicate_index=i)
                for i in range(3)
            ]
        build_store(root, run, rows)
    return root


def stored(root: Path, run: str) -> list[Mapping[str, Any]]:
    """The first try's spans, as the verbs read them."""
    frame = Store(root).read(run, meta=False, trace="envelope")
    return list(frame["trace"].iloc[0]["spans"])


def call_names(root: Path, run: str) -> list[list[str]]:
    """The names of each row's tool calls, as the Prove store reader gives them."""
    from poisson_trace.ingest.prove import read_rows

    return [[c.name for c in r.tool_calls or ()] for r in read_rows(root, run, EVENTS)]


# ---------- the stored form ----------


@pytest.mark.parametrize("how", list(NAMELESS))
def test_prove_stores_the_nameless_tool_span_with_a_blank_name(tmp_path: Path, how: str) -> None:
    from poisson_trace.ingest.rows import is_handoff, tool_name

    root = two_runs(tmp_path / "st", NAMELESS[how])
    (span,) = stored(root, "a")
    assert span["kind"] == "tool"
    assert span["name"] == ""
    assert "tool.name" not in (span.get("attrs") or {})
    assert not is_handoff(span)
    assert tool_name(span) is None


# ---------- no verb fails on it ----------

#: Every verb that reads a Prove store's rows, with the arguments it needs here.
VERBS: dict[str, Sequence[str]] = {
    "compare by step json": ["compare", "a", "b", "--by", "step", "--json", "--max-mde-hr", "2.0"],
    "compare by step": ["compare", "a", "b", "--by", "step", "--max-mde-hr", "2.0"],
    "compare": ["compare", "a", "b", "--max-mde-hr", "2.0"],
    "compare json": ["compare", "a", "b", "--json", "--max-mde-hr", "2.0"],
    "where by step": ["where", "a", "--by", "step"],
    "where json": ["where", "a", "--json"],
    "fix-check": ["fix-check", "a", "b", "--inputs", "all", "--max-mde", "0.9"],
    "fix-check json": ["fix-check", "a", "b", "--inputs", "all", "--max-mde", "0.9", "--json"],
    "changes": ["changes", "a", "b"],
    "changes json": ["changes", "a", "b", "--json"],
}


@pytest.mark.parametrize("verb", list(VERBS))
@pytest.mark.parametrize("how", list(NAMELESS))
def test_no_verb_fails_on_a_tool_span_with_a_blank_name(tmp_path: Path, how: str, verb: str) -> None:
    root = two_runs(tmp_path / "st", NAMELESS[how])
    result = run_cli([*VERBS[verb], "--store", str(root), "--event", "fail"])
    assert result.code == 0, result.text
    assert "unexpected failure" not in result.err


# ---------- the call is counted, named tool ----------


@pytest.mark.parametrize("how", list(NAMELESS))
def test_the_nameless_tool_call_is_counted_and_named_tool(tmp_path: Path, how: str) -> None:
    from poisson_trace.ingest.prove import read_rows

    root = two_runs(tmp_path / "st", NAMELESS[how])
    assert call_names(root, "a") == [["tool"]] * 6
    rows = read_rows(root, "b", EVENTS)
    assert sorted(r.result or "" for r in rows) == ["fail"] * 3 + ["pass"] * 3
    for r in rows:
        status = "error" if r.result == "fail" else "ok"
        assert [(c.name, c.status) for c in r.tool_calls or ()] == [("tool", status)]


def test_the_two_readers_name_the_same_nameless_call_alike(tmp_path: Path) -> None:
    """The same OpenTelemetry span, read once through a Prove store and once by import otel."""
    from poisson_trace.ingest.prove import read_rows

    prove_root = two_runs(tmp_path / "prove", imported_nameless)
    from_prove = {name for row in call_names(prove_root, "a") for name in row}

    raw = [
        otel_raw(f"d00000000000000{i}", failed=i % 2 == 0, trace_id=f"{i + 1:032x}", at=i * 10_000)
        for i in range(4)
    ]
    otlp = tmp_path / "nameless.json"
    otlp.write_text(json.dumps({"resourceSpans": [{
        "resource": {"attributes": []},
        "scopeSpans": [{"scope": {"name": "agent"}, "spans": raw}],
    }]}))
    otel_root = tmp_path / "otel"
    result = run_cli([
        "import", "otel", str(otlp), "--store", str(otel_root), "--run", "nameless",
        "--episode-from", "trace", "--case-from", "none", "--outcome-from", "status",
    ])
    assert result.code == 0, result.text
    (run_dir,) = [p for p in otel_root.iterdir() if (p / "manifest.json").is_file()]
    rows = read_rows(otel_root, run_dir.name, EVENTS)
    from_otel_reader = {c.name for r in rows for c in r.tool_calls or ()}
    assert [len(r.tool_calls or ()) for r in rows] == [1] * 4

    assert from_otel_reader == {"tool"}
    assert from_prove == from_otel_reader


# ---------- the step is still unnamed ----------


@pytest.mark.parametrize("how", list(NAMELESS))
def test_the_nameless_step_is_still_unnamed_by_step(tmp_path: Path, how: str) -> None:
    root = two_runs(tmp_path / "st", NAMELESS[how])
    found = where(root, "a", EVENTS, "--by", "step", "--json")
    assert found.code == 0, found.text
    assert [c["cause"] for c in found.json()["causes"]] == ["unnamed"]
    result = compare(root, "a", "b", EVENTS, 2.0, "--by", "step", "--json")
    assert result.code == 0, result.text
    assert [c["cause"] for c in result.json()["per_cause"]] == ["unnamed"]
    text = compare(root, "a", "b", EVENTS, 2.0, "--by", "step")
    assert text.code == 0, text.text
    assert "| unnamed |" in text.out


@pytest.mark.parametrize("how", list(NAMELESS))
def test_by_kind_the_nameless_step_is_a_tool(tmp_path: Path, how: str) -> None:
    root = two_runs(tmp_path / "st", NAMELESS[how])
    result = compare(root, "a", "b", EVENTS, 2.0, "--by", "kind", "--json")
    assert result.code == 0, result.text
    assert [c["cause"] for c in result.json()["per_cause"]] == ["tool"]


# ---------- a tool span with a name is unchanged ----------


def test_a_named_tool_call_keeps_its_name(tmp_path: Path) -> None:
    root = two_runs(tmp_path / "st", lambda failed: recorded("lookup_order", failed=failed))
    assert call_names(root, "a") == [["lookup_order"]] * 6
    result = compare(root, "a", "b", EVENTS, 2.0, "--by", "step", "--json")
    assert result.code == 0, result.text
    assert [c["cause"] for c in result.json()["per_cause"]] == ["lookup_order"]


def test_a_named_call_beside_a_nameless_one_keeps_its_name(tmp_path: Path) -> None:
    root = two_runs(tmp_path / "st", lambda failed: recorded("lookup_order", "", failed=failed))
    assert call_names(root, "a") == [["lookup_order", "tool"]] * 6
    result = compare(root, "a", "b", EVENTS, 2.0, "--by", "step", "--json")
    assert result.code == 0, result.text
    assert [c["cause"] for c in result.json()["per_cause"]] == ["unnamed"]


# ---------- the record's own check ----------


@pytest.mark.parametrize("blank", ["", None])
def test_a_tool_call_record_is_never_made_with_a_blank_name(blank: Any) -> None:
    from poisson_trace.ingest.rows import ToolCallRecord

    with pytest.raises(ValueError, match="a tool call is named by text"):
        ToolCallRecord(name=blank, status="ok")
