"""A tool span is named by its tool, from the fields Prove keeps for every stored span.

Prove stores a tool span with ``kind`` "tool" and the tool's name as its ``name``: a span made
with ``record("tool", "<name>")`` has that name and no operation, and a span Prove imports from
OpenTelemetry has its ``gen_ai.tool.name`` as its name, which is then not in ``attrs``, and the
operation its convention gives (``execute_tool``, or ``tool`` for an OpenInference or Traceloop
tool span). ``where --by step`` and ``compare --by step`` label a step by the nearest name at or
above it, and a tool span's own name is its ``tool.name`` when it has one, else that stored
name. Nothing else moves:

- a handoff between agents (a ``tool`` span of operation ``tool`` with no ``tool.name``, named
  ``handoff`` or ``handoff to ...``, as OpenInference's OpenAI Agents instrumentation writes one
  and ``import otel`` stores one) is still a handoff, labelled ``handoff`` by kind, labelled by
  the name above it by step, and is still no tool call;
- a tool span whose stored name is blank still names no tool, and its step is unnamed when
  nothing above it is named.

Every store here is written through Prove's ``Store``, with spans Prove itself made: through
``record()`` inside ``collect()``, or through ``from_otel``.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import pytest
from poisson_prove.store import Store
from poisson_prove.trace import Span, collect, from_otel, record

from conftest import CELL_A, CELL_B, Row, build_store, compare, where

EVENTS = ("fail",)
TRACE_ID = "6c310023b744fb518d15208c6b5ae34c"
START = 1_796_052_226_815_504_000


# ---------- spans, as Prove makes them ----------


def recorded(tool: str) -> list[Span]:
    """One span made with ``record("tool", tool)``, as an agent's own code records one."""
    with collect() as got:
        with record("tool", tool):
            pass
    return list(got.trace.spans)


def _value(value: Any) -> dict[str, Any]:
    return {"stringValue": value}


def otel_span(span_id: str, name: str | None, attrs: Mapping[str, str], *, parent: str | None = None,
              at: int = 0) -> dict[str, Any]:
    """One OTLP/JSON span; ``name=None`` leaves the span's own name out."""
    raw: dict[str, Any] = {
        "traceId": TRACE_ID,
        "spanId": span_id,
        "startTimeUnixNano": str(START + at),
        "endTimeUnixNano": str(START + at + 1_000),
        "attributes": [{"key": k, "value": _value(v)} for k, v in attrs.items()],
        "status": {"code": 1},
    }
    if name is not None:
        raw["name"] = name
    if parent is not None:
        raw["parentSpanId"] = parent
    return raw


def imported(*raw: Mapping[str, Any]) -> list[Span]:
    """Spans as Prove imports them from OpenTelemetry."""
    return list(from_otel(list(raw)).spans)


#: The tool spans that carry their tool's name, each as Prove stores it.
NAMED: dict[str, Any] = {
    "record": lambda: recorded("lookup_order"),
    "openinference gen_ai.tool.name": lambda: imported(otel_span(
        "a000000000000001", "ToolCall",
        {"openinference.span.kind": "TOOL", "gen_ai.tool.name": "lookup_order"})),
    "traceloop gen_ai.tool.name": lambda: imported(otel_span(
        "a000000000000002", "lookup_order.tool",
        {"traceloop.span.kind": "tool", "gen_ai.tool.name": "lookup_order"})),
    "openinference tool.name": lambda: imported(otel_span(
        "a000000000000003", "lookup_order",
        {"openinference.span.kind": "TOOL", "tool.name": "lookup_order"})),
    "execute_tool": lambda: imported(otel_span(
        "a000000000000004", "execute_tool lookup_order",
        {"gen_ai.operation.name": "execute_tool", "gen_ai.tool.name": "lookup_order"})),
}


def one_run(root: Path, run: str, spans: Sequence[Span]) -> Path:
    """A run whose every try failed with ``spans`` as its trace, over two cells."""
    rows = [Row(cell, "fail", spans, replicate_index=i) for cell in (CELL_A, CELL_B) for i in range(3)]
    build_store(root, run, rows)
    return root


def causes(result: Any) -> list[str]:
    assert result.code == 0, result.text
    return [c["cause"] for c in result.json()["causes"]]


def stored(root: Path, run: str) -> list[Mapping[str, Any]]:
    """The first try's spans, as ``where`` and ``compare`` read them."""
    frame = Store(root).read(run, meta=False, trace="envelope")
    return list(frame["trace"].iloc[0]["spans"])


# ---------- a named tool step ----------


def test_prove_stores_each_tool_span_with_its_tool_as_its_name(tmp_path: Path) -> None:
    for how, make in NAMED.items():
        root = one_run(tmp_path / how, "a", make())
        (span,) = stored(root, "a")
        assert span["kind"] == "tool", how
        assert span["name"] == "lookup_order", how


@pytest.mark.parametrize("how", list(NAMED))
def test_where_by_step_labels_a_tool_step_by_its_tool(tmp_path: Path, how: str) -> None:
    root = one_run(tmp_path / "st", "a", NAMED[how]())
    assert causes(where(root, "a", EVENTS, "--by", "step", "--json")) == ["lookup_order"]
    text = where(root, "a", EVENTS, "--by", "step")
    assert text.code == 0, text.text
    assert "| lookup_order |" in text.out
    assert "unnamed" not in text.out


@pytest.mark.parametrize("how", list(NAMED))
def test_compare_by_step_labels_a_tool_step_by_its_tool(tmp_path: Path, how: str) -> None:
    root = tmp_path / "st"
    one_run(root, "a", NAMED[how]())
    one_run(root, "b", NAMED[how]())
    result = compare(root, "a", "b", EVENTS, 2.0, "--by", "step", "--json")
    assert result.code == 0, result.text
    assert [c["cause"] for c in result.json()["per_cause"]] == ["lookup_order"]
    text = compare(root, "a", "b", EVENTS, 2.0, "--by", "step")
    assert "| lookup_order |" in text.out
    assert "unnamed" not in text.out


def test_by_kind_a_named_tool_step_is_a_tool(tmp_path: Path) -> None:
    for how, make in NAMED.items():
        root = one_run(tmp_path / how, "a", make())
        assert causes(where(root, "a", EVENTS, "--by", "kind", "--json")) == ["tool"], how


def test_a_named_tool_span_is_a_tool_call(tmp_path: Path) -> None:
    from poisson_trace.ingest.rows import is_handoff, own_name, tool_name

    for how, make in NAMED.items():
        root = one_run(tmp_path / how, "a", make())
        (span,) = stored(root, "a")
        assert not is_handoff(span), how
        assert tool_name(span) == "lookup_order", how
        assert own_name(span) == "lookup_order", how


# ---------- a handoff between agents ----------

#: A handoff as OpenInference's OpenAI Agents instrumentation writes one, under the agent
#: handing off; and the one word ``import otel`` stores a handoff under.
HANDOFF_NAMES = ("handoff to Returns Desk", "handoff")


def handed_off(name: str) -> list[Span]:
    return imported(
        otel_span("b000000000000001", "Triage Agent",
                  {"openinference.span.kind": "AGENT", "graph.node.id": "Triage Agent"}),
        otel_span("b000000000000002", name, {"openinference.span.kind": "TOOL"},
                  parent="b000000000000001", at=10),
    )


@pytest.mark.parametrize("name", HANDOFF_NAMES)
def test_a_handoff_is_still_a_handoff_and_no_tool_call(tmp_path: Path, name: str) -> None:
    from poisson_trace.ingest.rows import is_handoff, own_name, tool_name

    root = one_run(tmp_path / "st", "a", handed_off(name))
    span = next(s for s in stored(root, "a") if s["kind"] == "tool")
    assert span["name"] == name and span["operation"] == "tool"
    assert is_handoff(span)
    assert tool_name(span) is None
    assert own_name(span) is None
    assert causes(where(root, "a", EVENTS, "--by", "kind", "--json")) == ["handoff"]
    assert causes(where(root, "a", EVENTS, "--by", "step", "--json")) == ["Triage Agent"]


@pytest.mark.parametrize("name", HANDOFF_NAMES)
def test_compare_by_step_labels_a_handoff_by_the_agent_above_it(tmp_path: Path, name: str) -> None:
    root = tmp_path / "st"
    one_run(root, "a", handed_off(name))
    one_run(root, "b", handed_off(name))
    result = compare(root, "a", "b", EVENTS, 2.0, "--by", "step", "--json")
    assert result.code == 0, result.text
    assert [c["cause"] for c in result.json()["per_cause"]] == ["Triage Agent"]


# ---------- a tool span that names no tool ----------


def nameless() -> list[Span]:
    return imported(otel_span("c000000000000001", None, {"openinference.span.kind": "TOOL"}))


def test_a_tool_span_that_names_no_tool_is_still_unnamed(tmp_path: Path) -> None:
    from poisson_trace.ingest.rows import own_name, tool_name

    root = one_run(tmp_path / "st", "a", nameless())
    (span,) = stored(root, "a")
    assert span["kind"] == "tool" and span["name"] == ""
    assert tool_name(span) is None
    assert own_name(span) is None
    assert causes(where(root, "a", EVENTS, "--by", "step", "--json")) == ["unnamed"]
