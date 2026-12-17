"""OR-31 to OR-36: tokens, cost, tool calls, errors, times and lengths.

- OR-31: a model call is an innermost ``llm``-kind span; its tokens are its own, else its nearest
  ``llm``-kind ancestor's, each ancestor counted once, so a framework's model-call span over the
  client library's is one call and one set of counts whichever carries them; with no model call
  carrying tokens, the root's own; ``tokens_from`` says which; every spelling gives the same
  counts.
- OR-32: cost is read only from a cost attribute or ``[signals] cost_field``; a capture with
  none has cost not recorded, never 0; ``cost_from`` says where it came from.
- OR-33: tool calls are the tool-kind spans in start order, each with its name, status,
  duration, error type and try; a call after a failed call of the same name made from the same
  place (the nearest agent span, else the root) is the next try and one retry;
  ``poisson_prove.attempt`` on a span wins.
- OR-34: the row's error type is the root's ``error.type``, else its ``exception`` event's
  ``exception.type``, else the last failed leaf's, else, for a failed conversation, its last
  model call's finish reason's word; ``error_span_kind`` is that leaf's kind; no error text
  reaches the record.
- OR-35: wall time is the root's end minus its start (under ``attr:KEY``, the last root's end
  minus the first root's start); time to first token is the first model call's start plus its
  ``gen_ai.response.time_to_first_chunk``, from the conversation's start, else not recorded (the
  server's time to first token is not read: tools write it in other units and from other points).
- OR-36: ``input_chars`` and ``output_chars`` are the characters of the conversation's input and
  output texts; not recorded (None) when no text was captured, never 0.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from otel_support import (
    CASE_KEY, EPOCH, MS, OTEL, OUTCOME_KEY, PLANTED, RUN, STARTED, TOOLS, VERSIONS, Flat, ancestors, batch, by_start,
    conversation, cost, detail, error_type, imported, input_text, kind_word, last_failed_leaf, leaves, model_calls,
    otel_argv, otlp, output_text, primary, records, request, root_of, rows, sid, span, stored_name, summary, tokens,
    tool_calls, traces_of, world, write, write_jsonl,
)

PAIRS = [(tool, version) for tool in TOOLS for version in VERSIONS]


def _import(files: Any, root: Path, *extra: Any, **kw: Any) -> dict[str, Any]:
    return imported([*otel_argv(files, root, RUN, *extra, **kw), "--started", STARTED])


def _world_rows(factory: Any, tool: str, version: str, mode: str = "answer") -> list[tuple[list[Any], dict[str, Any], dict[str, Any]]]:
    """(the capture's spans, the stored record, the reader's detail) of every conversation."""
    root, _ = world(factory, tool, version, mode)
    stored = {}
    for row in rows(root, "r"):
        trace = row["meta"]["trace"]
        spans = (trace if isinstance(trace, dict) else json.loads(trace))["spans"]
        stored[spans[0]["attrs"]["otel.trace_id"]] = row
    out = []
    for trace_id, spans in traces_of(otlp(primary(tool, version))).items():
        row = stored[trace_id]
        out.append((spans, row["meta"]["trace_signals"], detail(row)))
    return out


def _one(path: Path, *built: Any, resource: dict[str, Any] | None = None) -> Path:
    spans = [s for b in built for s in (b.spans if hasattr(b, "spans") else b)]
    return write_jsonl(path, request(batch(spans, resource or {"service.name": "app", "service.version": "1.0.0"})))


def _attr(built: Any, role: str, key: str, value: Any) -> None:
    from otel_support import value as any_value

    s = built.by(role)
    s["attributes"] = [a for a in s["attributes"] if a["key"] != key] + [{"key": key, "value": any_value(value)}]


def _drop(built: Any, role: str, *keys: str) -> None:
    s = built.by(role)
    s["attributes"] = [a for a in s["attributes"] if a["key"] not in keys]


# ---------- OR-31 ----------


@pytest.mark.parametrize(("tool", "version"), PAIRS)
def test_or_31_tokens_and_model_calls_on_every_capture(tmp_path_factory: Any, tool: str, version: str) -> None:
    for spans, rec, said in _world_rows(tmp_path_factory, tool, version):
        ins, outs, source = tokens(spans)
        assert (rec["input_tokens"], rec["output_tokens"]) == (ins, outs), (tool, rec["case"])
        assert said.get("tokens_from") == source, (tool, rec["case"], said)
        assert rec["llm_calls"] == len(model_calls(spans)), (tool, rec["case"])


def test_or_31_logfire_s_openai_span_under_pydantic_ai_s_is_one_call(tmp_path_factory: Any) -> None:
    for spans, rec, _ in _world_rows(tmp_path_factory, "logfire", "new"):
        llms = [s for s in spans if kind_word(s) == "llm"]
        assert len(llms) == 2 * rec["llm_calls"], "every model call is two nested llm spans"


def test_or_31_nested_calls_count_once_whichever_carries_the_counts(tmp_path: Path) -> None:
    outer_only = conversation(1, "c01", tokens=None)
    inner = span(outer_only.trace, sid(1, 30), "openai chat", EPOCH + 1 * 10_000 * MS + 3 * MS, parent=outer_only.ids["llm1"],
                 attrs={CASE_KEY: "c01", "gen_ai.operation.name": "chat"})
    _attr(outer_only, "llm1", "gen_ai.usage.input_tokens", 40)
    _attr(outer_only, "llm1", "gen_ai.usage.output_tokens", 4)
    inner_only = conversation(2, "c02", tokens=None)
    inner2 = span(inner_only.trace, sid(2, 30), "openai chat", EPOCH + 2 * 10_000 * MS + 3 * MS, parent=inner_only.ids["llm1"],
                  attrs={CASE_KEY: "c02", "gen_ai.operation.name": "chat", "gen_ai.usage.input_tokens": 40, "gen_ai.usage.output_tokens": 4})
    _import(_one(tmp_path / "in" / "a.jsonl", outer_only, [inner], inner_only, [inner2]), tmp_path / "s")
    got = {r["case"]: (r["input_tokens"], r["output_tokens"], r["llm_calls"]) for r in records(tmp_path / "s", RUN)}
    assert got == {"c01": (40, 4, 2), "c02": (40, 4, 2)}


def test_or_31_with_no_model_call_carrying_tokens_the_root_s_own(tmp_path: Path) -> None:
    built = conversation(1, "c01", tokens=None, root_attrs={"gen_ai.usage.input_tokens": 120, "gen_ai.usage.output_tokens": 30})
    none = conversation(2, "c02", tokens=None)
    _import(_one(tmp_path / "in" / "a.jsonl", built, none), tmp_path / "s")
    by_case = {r["config"]["case"]: r for r in rows(tmp_path / "s", RUN)}
    rec = by_case["c01"]["meta"]["trace_signals"]
    assert (rec["input_tokens"], rec["output_tokens"]) == (120, 30) and detail(by_case["c01"])["tokens_from"] == "root span"
    rec = by_case["c02"]["meta"]["trace_signals"]
    assert rec["input_tokens"] is None and rec["output_tokens"] is None and rec["total_tokens"] is None


SPELLINGS = {
    "current": {"gen_ai.usage.input_tokens": 10, "gen_ai.usage.output_tokens": 5},
    "older": {"gen_ai.usage.prompt_tokens": 10, "gen_ai.usage.completion_tokens": 5},
    "openinference": {"llm.token_count.prompt": 10, "llm.token_count.completion": 5},
    "openllmetry": {"llm.usage.prompt_tokens": 10, "llm.usage.completion_tokens": 5},
    "both, the current wins": {"gen_ai.usage.input_tokens": 10, "gen_ai.usage.output_tokens": 5, "gen_ai.usage.prompt_tokens": 70,
                               "gen_ai.usage.completion_tokens": 70, "llm.token_count.prompt": 80, "llm.token_count.completion": 80},
}


@pytest.mark.parametrize("spelling", list(SPELLINGS))
def test_or_31_every_spelling_gives_the_same_counts(tmp_path: Path, spelling: str) -> None:
    built = conversation(1, "c01", tokens=None)
    for role in ("llm1", "llm2"):
        for key, count in SPELLINGS[spelling].items():
            _attr(built, role, key, count)
    _import(_one(tmp_path / "in" / "a.jsonl", built), tmp_path / "s")
    (rec,) = records(tmp_path / "s", RUN)
    assert (rec["input_tokens"], rec["output_tokens"], rec["total_tokens"]) == (20, 10, 30)


# ---------- OR-32 ----------


@pytest.mark.parametrize("tool", ["openlit", "logfire"])
def test_or_32_cost_is_read_from_the_cost_attribute(tmp_path_factory: Any, tool: str) -> None:
    seen = 0
    for spans, rec, said in _world_rows(tmp_path_factory, tool, "new"):
        want = cost(spans)
        if want is None:
            assert rec["cost_usd"] is None
            continue
        assert rec["cost_usd"] == pytest.approx(want, rel=1e-12) and said.get("cost_from"), (rec["case"], said)
        seen += 1
    assert seen == 16


@pytest.mark.parametrize("tool", ["datadog", "phoenix", "strands", "agent-framework"])
def test_or_32_a_capture_with_no_cost_has_none_never_zero(tmp_path_factory: Any, tool: str) -> None:
    for spans, rec, said in _world_rows(tmp_path_factory, tool, "old"):
        assert cost(spans) is None and rec["cost_usd"] is None and not said.get("cost_from"), (tool, rec["case"])


COSTS = {
    "llm.cost.total": 0.25, "gen_ai.usage.cost": 0.25, "operation.cost": 0.25, "gen_ai.cost.total_cost": 0.25,
}


@pytest.mark.parametrize("key", [*COSTS, "gen_ai.usage.cost.amount", "mlflow.llm.cost"])
def test_or_32_each_cost_key_is_read(tmp_path: Path, key: str) -> None:
    built = conversation(1, "c01")
    for role in ("llm1", "llm2"):
        if key == "gen_ai.usage.cost.amount":
            _attr(built, role, key, 0.25)
            _attr(built, role, "gen_ai.usage.cost.currency", "USD")
        elif key == "mlflow.llm.cost":
            _attr(built, role, key, json.dumps({"input_cost": 0.2, "output_cost": 0.05, "total_cost": 0.25}))
        else:
            _attr(built, role, key, COSTS[key])
    _import(_one(tmp_path / "in" / "a.jsonl", built), tmp_path / "s")
    (row,) = rows(tmp_path / "s", RUN)
    assert row["meta"]["trace_signals"]["cost_usd"] == pytest.approx(0.5) and detail(row).get("cost_from")


def test_or_32_cost_field_names_another_attribute_and_tokens_are_never_priced(tmp_path: Path) -> None:
    built = conversation(1, "c01")
    for role in ("llm1", "llm2"):
        _attr(built, role, "team.cost", 0.125)
    path = _one(tmp_path / "in" / "a.jsonl", built)
    _import(path, tmp_path / "plain")
    (rec,) = records(tmp_path / "plain", RUN)
    assert rec["cost_usd"] is None and rec["input_tokens"] == 20, "tokens are never turned into dollars"
    config = write(tmp_path / "trace.toml", 'version = 1\n\n[signals]\ncost_field = "team.cost"\n')
    _import(path, tmp_path / "named", "--config", config)
    (rec,) = records(tmp_path / "named", RUN)
    assert rec["cost_usd"] == pytest.approx(0.25)


# ---------- OR-33 ----------


@pytest.mark.parametrize(("tool", "version"), PAIRS)
def test_or_33_tool_calls_in_start_order_with_their_tries(tmp_path_factory: Any, tool: str, version: str) -> None:
    for spans, rec, _ in _world_rows(tmp_path_factory, tool, version):
        want = tool_calls(spans)
        got = rec["tool_calls"]
        assert [(c["name"], c["status"], c["attempt"]) for c in got] == [(stored_name(c["name"]), c["status"], c["attempt"]) for c in want], rec["case"]
        assert [c["error_type"] for c in got] == [c["error_type"] for c in want]
        assert rec["retries"] == sum(1 for c in want if c["attempt"] > 1)
        assert rec["tool_call_count"] == len(want) and rec["tool_error_count"] == sum(1 for c in want if c["status"] == "error")
        assert all(c["duration_s"] is not None and c["duration_s"] >= 0 for c in got)
        if rec["case"] == "c06":
            assert rec["retries"] == 1, (tool, rec)


def test_or_33_durations_and_a_stamped_attempt(tmp_path: Path) -> None:
    built = conversation(1, "c01", retried=True)
    _attr(built, "tool", "poisson_prove.attempt", 5)
    other = conversation(2, "c02", tool_error=True)
    _import(_one(tmp_path / "in" / "a.jsonl", built, other), tmp_path / "s")
    by_case = {r["case"]: r for r in records(tmp_path / "s", RUN)}
    calls = by_case["c01"]["tool_calls"]
    assert [(c["status"], c["attempt"], c["error_type"]) for c in calls] == [("error", 1, "ConnectionError"), ("ok", 5, None)]
    assert calls[0]["duration_s"] == pytest.approx(0.005) and by_case["c01"]["retries"] == 1
    assert by_case["c02"]["retries"] == 0 and by_case["c02"]["tool_calls"][0]["status"] == "error"


def test_or_33_model_calls_are_never_retries(tmp_path: Path) -> None:
    built = conversation(1, "c01")
    _attr(built, "llm1", "error.type", "RateLimitError")
    built.by("llm1")["status"] = {"code": 2, "message": "PLANTED-ERROR slow down"}
    _import(_one(tmp_path / "in" / "a.jsonl", built), tmp_path / "s")
    (rec,) = records(tmp_path / "s", RUN)
    assert rec["retries"] == 0 and rec["llm_calls"] == 2


# ---------- OR-34 ----------


def _read_for_the_limit(spans: list[Flat]) -> Flat | None:
    """Where no step failed: the last span on the ending (the last leaf and its ancestors) that
    ended in error, else the first that did."""
    ordered = by_start(spans)
    last = by_start(leaves(spans))[-1]
    ending = {last.span_id, *(a.span_id for a in ancestors(last, spans))}
    errored = [s for s in ordered if s.status == 2]
    on_ending = [s for s in errored if s.span_id in ending]
    return on_ending[-1] if on_ending else errored[0] if errored else None


@pytest.mark.parametrize(("tool", "version"), PAIRS)
def test_or_34_the_error_type_and_the_kind_of_the_step_that_failed(tmp_path_factory: Any, tool: str, version: str) -> None:
    for spans, rec, _ in _world_rows(tmp_path_factory, tool, version):
        failed = rec["outcome"] == "fail"
        assert rec["error_type"] == error_type(spans, failed), (tool, rec["case"], rec["error_type"])
        step = last_failed_leaf(spans) or _read_for_the_limit(spans)
        assert rec["error_span_kind"] == (kind_word(step) if step is not None and failed else None), (tool, rec["case"])
        assert rec["error_type"] is None or not PLANTED.search(rec["error_type"].encode()), rec
    by_case = {}
    for _spans, rec, _ in _world_rows(tmp_path_factory, tool, version):
        by_case.setdefault(rec["case"], []).append(rec)
    for rec in by_case["c07"]:
        assert rec["error_type"] == "TimeoutError"
    if version == "old":
        for rec in by_case["c03"]:
            assert rec["error_type"] == "ConnectionError"


def test_or_34_the_order_of_the_sources(tmp_path: Path) -> None:
    root_attr = conversation(1, "c01", outcome="fail", root_error="KeyError", tool_error=True)
    _attr(root_attr, "root", "error.type", "timeout")
    root_event = conversation(2, "c02", outcome="fail", root_error="KeyError", tool_error=True)
    leaf = conversation(3, "c03", outcome="fail", tool_error=True)
    finish = conversation(4, "c04", outcome="fail", finish="content_filter")
    other = conversation(5, "c05", outcome="fail", root_error="_OTHER")
    _drop(other, "root")
    _import(_one(tmp_path / "in" / "a.jsonl", root_attr, root_event, leaf, finish, other), tmp_path / "s", "--failed", "fail",
            outcome=f"attr:{OUTCOME_KEY}")
    got = {r["case"]: (r["error_type"], r["error_span_kind"]) for r in records(tmp_path / "s", RUN)}
    assert got["c01"] == ("timeout", "tool") and got["c02"] == ("KeyError", "tool") and got["c03"] == ("ConnectionError", "tool")
    assert got["c04"] == ("content_filter", None) and got["c05"][0] == "_OTHER"
    stored = b"".join(p.read_bytes() for p in (tmp_path / "s").rglob("*") if p.is_file())
    assert not PLANTED.search(stored)


# ---------- OR-35 ----------


@pytest.mark.parametrize(("tool", "version"), PAIRS)
def test_or_35_wall_time_is_the_root_s_and_no_capture_records_a_first_chunk(tmp_path_factory: Any, tool: str, version: str) -> None:
    for spans, rec, _ in _world_rows(tmp_path_factory, tool, version):
        root = root_of(spans)
        assert root is not None and root.start is not None and root.end is not None
        assert rec["wall_time_s"] == pytest.approx((root.end - root.start) / 1e9, abs=1e-9)
        assert rec["working_time_s"] is None and rec["horizon"] is None
        assert not any("gen_ai.response.time_to_first_chunk" in s.attrs for s in spans)
        assert rec["ttft_s"] is None, (tool, rec["case"], "the server's time to first token is not read")


def test_or_35_time_to_first_chunk_from_the_conversation_s_start(tmp_path: Path) -> None:
    built = conversation(1, "c01", start=EPOCH)
    _attr(built, "llm1", "gen_ai.response.time_to_first_chunk", 0.25)
    _attr(built, "llm2", "gen_ai.response.time_to_first_chunk", 0.75)
    server = conversation(2, "c02", start=EPOCH + 10_000 * MS)
    _attr(server, "llm1", "gen_ai.server.time_to_first_token", 75)
    _import(_one(tmp_path / "in" / "a.jsonl", built, server), tmp_path / "s")
    by_case = {r["case"]: r for r in records(tmp_path / "s", RUN)}
    assert by_case["c01"]["ttft_s"] == pytest.approx(0.002 + 0.25), "the first model call starts 2 ms in"
    assert by_case["c02"]["ttft_s"] is None
    assert by_case["c01"]["wall_time_s"] == pytest.approx(0.1)


def test_or_35_under_attr_the_first_root_s_start_to_the_last_root_s_end(tmp_path: Path) -> None:
    first = conversation(1, "c01", start=EPOCH, every_span={"session.id": "s"})
    last = conversation(2, "c02", start=EPOCH + 3000 * MS, every_span={"session.id": "s"})
    _import(_one(tmp_path / "in" / "a.jsonl", first, last), tmp_path / "s", episode="attr:session.id")
    (rec,) = records(tmp_path / "s", RUN)
    assert rec["wall_time_s"] == pytest.approx(3.1)


# ---------- OR-36 ----------


@pytest.mark.parametrize(("tool", "version"), PAIRS)
def test_or_36_the_lengths_are_the_texts_characters(tmp_path_factory: Any, tool: str, version: str) -> None:
    for spans, rec, _ in _world_rows(tmp_path_factory, tool, version):
        text_in, text_out = input_text(spans), output_text(spans)
        assert rec["input_chars"] == (None if text_in is None else len(text_in)), (tool, rec["case"])
        assert rec["output_chars"] == (None if text_out is None else len(text_out)), (tool, rec["case"])


@pytest.mark.parametrize("version", list(VERSIONS))
def test_or_36_no_content_captured_is_not_recorded(tmp_path: Path, version: str) -> None:
    path = OTEL / "datadog" / f"content-off-{version}.jsonl"
    _, text = summary([*otel_argv(path, tmp_path / "s", RUN), "--started", STARTED])
    for rec in records(tmp_path / "s", RUN):
        assert rec["input_chars"] is None and rec["output_chars"] is None, rec
    assert "no input or output" in text and "lengths are not recorded" in text, text

