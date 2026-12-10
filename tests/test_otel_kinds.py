"""OR-27 to OR-30: span kinds and steps.

- OR-27: every stored span's kind is what Prove's ``from_otel`` gives the same span cut to the
  attributes that decide a kind, and what the conventions' own tables give it; every value of
  the table gives its kind; a span with both conventions disagreeing gets the GenAI kind and is
  counted; a word Prove does not map is ``other``, its word kept as the span's operation.
- OR-28: leaves are steps: the row's ``steps`` and the stored ``t`` equal the stored trace's leaf
  count; ``where`` on each capture exits 0 and places every conversation that has an outcome.
- OR-29: OpenInference token counts reach the stored span's ``tokens``; a span with both
  spellings keeps the GenAI one.
- OR-30: an OpenInference ``GUARDRAIL`` span that ended in error gives ``error_span_kind``
  ``gate`` and failure kind ``guardrail_blocked``; an ``EVALUATOR`` one gives ``grader``.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from otel_support import (
    CASE_KEY, EPOCH, GENAI_KINDS, MS, OPENINFERENCE_KINDS, OUTCOME_KEY, RUN, STARTED, TOOLS, TRACELOOP_KINDS, UNMAPPED,
    VERSIONS, batch, conversation, imported, kind_word, leaf_spans, otel_argv, otlp, primary, records, request, rows,
    sid, span, stored_spans, tid, world, write_jsonl,
)

PAIRS = [(tool, version) for tool in TOOLS for version in VERSIONS]
#: The attributes that decide a span's kind.
KIND_KEYS = ("gen_ai.operation.name", "openinference.span.kind", "traceloop.span.kind", "llm.request.type", "db.system",
             "db.system.name", "http.request.method", "url.full")
#: The older HTTP names, and the newer ones the reader reads them as when the newer is absent.
OLDER_HTTP = {"http.method": "http.request.method", "http.url": "url.full"}


def _import(files: Any, root: Path, *extra: Any, **kw: Any) -> dict[str, Any]:
    return imported([*otel_argv(files, root, RUN, *extra, **kw), "--started", STARTED])


def _with_leaves(path: Path, leaves: list[dict[str, Any]]) -> Path:
    """One conversation whose root holds ``leaves`` as its children."""
    t, at = tid(1), EPOCH
    root = span(t, sid(1, 1), "run_case", at, at + 900 * MS, attrs={CASE_KEY: "c01", OUTCOME_KEY: "fail"})
    for leaf in leaves:
        leaf["traceId"], leaf["parentSpanId"] = t, sid(1, 1)
    return write_jsonl(path, request(batch([root, *leaves], {"service.name": "app", "service.version": "1.0.0"})))


def _leaf(n: int, attrs: dict[str, Any], **kw: Any) -> dict[str, Any]:
    return span(tid(1), sid(1, 100 + n), f"leaf-{n}", EPOCH + (n + 1) * MS, EPOCH + (n + 1) * MS + MS // 2,
                attrs={CASE_KEY: "c01", **attrs}, **kw)


def _kinds(root: Path) -> dict[str, dict[str, Any]]:
    (row,) = rows(root, RUN)
    return {s["span_id"]: s for s in stored_spans(row)}


# ---------- OR-27 ----------


@pytest.mark.parametrize(("tool", "version"), PAIRS)
def test_or_27_every_stored_kind_is_prove_s_and_the_tables(tmp_path_factory: Any, tool: str, version: str) -> None:
    from poisson_prove.trace import from_otel

    root, _ = world(tmp_path_factory, tool, version)
    # keyed by span id alone: no capture has one span id in two traces (a span id two traces of a
    # conversation share is test_rf_24's, in test_reader_follow_up_import.py)
    source = {s.span_id: s for s in otlp(primary(tool, version))}
    raw = {}
    for line in primary(tool, version).read_text(encoding="utf-8").splitlines():
        for rs in json.loads(line)["resourceSpans"]:
            for ss in rs["scopeSpans"]:
                for s in ss["spans"]:
                    raw[s["spanId"].lower()] = s
    seen = 0
    for row in rows(root, "r"):
        for stored in stored_spans(row):
            original = raw[stored["span_id"]]
            held = [a for a in original.get("attributes", []) if a["key"] in KIND_KEYS or a["key"] in OLDER_HTTP]
            newer = {a["key"] for a in held}
            # renamed as the reader renames them before Prove sees the span
            held = [{**a, "key": OLDER_HTTP.get(a["key"], a["key"])} for a in held
                    if a["key"] not in OLDER_HTTP or OLDER_HTTP[a["key"]] not in newer]
            cut = {**original, "attributes": held, "parentSpanId": "", "events": [], "links": []}
            (prove,) = from_otel([cut]).spans
            assert stored["kind"] == prove.kind == kind_word(source[stored["span_id"]]), (stored["name"], stored["kind"])
            seen += 1
    assert seen == len(source)


TABLE: list[tuple[str, str, str]] = [
    *[("gen_ai.operation.name", word, kind) for word, kind in GENAI_KINDS.items() if word not in ("completion", "embedding")],
    *[("openinference.span.kind", word, kind) for word, kind in OPENINFERENCE_KINDS.items()],
    *[("openinference.span.kind", word.lower(), kind) for word, kind in OPENINFERENCE_KINDS.items()],
    *[("traceloop.span.kind", word, kind) for word, kind in TRACELOOP_KINDS.items()],
    ("llm.request.type", "chat", "llm"), ("llm.request.type", "completion", "llm"), ("llm.request.type", "embedding", "retrieval"),
    ("db.system", "postgresql", "db"), ("db.system.name", "postgresql", "db"), ("http.request.method", "GET", "http"),
    ("url.full", "https://api.example.com/v1/x?q=1", "http"),
]


def test_or_27_every_value_of_the_table_gives_its_kind(tmp_path: Path) -> None:
    leaves = [_leaf(n, {key: word}) for n, (key, word, _) in enumerate(TABLE)]
    leaves.append(_leaf(len(TABLE), {}))
    _import(_with_leaves(tmp_path / "in" / "a.jsonl", leaves), tmp_path / "s")
    held = _kinds(tmp_path / "s")
    for n, (key, word, kind) in enumerate(TABLE):
        assert held[sid(1, 100 + n)]["kind"] == kind, (key, word, held[sid(1, 100 + n)]["kind"])
    assert held[sid(1, 100 + len(TABLE))]["kind"] == "other"
    assert held[sid(1, 1)]["kind"] == "other"


def test_or_27_a_word_prove_does_not_map_is_other_and_kept(tmp_path: Path) -> None:
    leaves = [_leaf(n, {"gen_ai.operation.name": word}) for n, word in enumerate(UNMAPPED)]
    leaves.append(_leaf(len(UNMAPPED), {"openinference.span.kind": "DECISION"}))
    leaves.append(_leaf(len(UNMAPPED) + 1, {"gen_ai.operation.name": "Rerank", "traceloop.span.kind": "tool"}))
    _import(_with_leaves(tmp_path / "in" / "a.jsonl", leaves), tmp_path / "s")
    held = _kinds(tmp_path / "s")
    for n, word in enumerate(UNMAPPED):
        assert held[sid(1, 100 + n)]["kind"] == "other" and held[sid(1, 100 + n)]["operation"] == word, word
    assert held[sid(1, 100 + len(UNMAPPED))]["kind"] == "other"
    assert held[sid(1, 100 + len(UNMAPPED) + 1)]["kind"] == "tool" and held[sid(1, 100 + len(UNMAPPED) + 1)]["operation"] == "rerank"


def test_or_27_both_conventions_disagreeing_get_the_genai_kind_and_are_counted(tmp_path: Path) -> None:
    leaves = [
        _leaf(0, {"gen_ai.operation.name": "chat", "openinference.span.kind": "CHAIN"}),
        _leaf(1, {"openinference.span.kind": "TOOL", "traceloop.span.kind": "agent"}),
        _leaf(2, {"gen_ai.operation.name": "chat", "openinference.span.kind": "LLM"}),
    ]
    data = _import(_with_leaves(tmp_path / "in" / "a.jsonl", leaves), tmp_path / "s")
    held = _kinds(tmp_path / "s")
    assert held[sid(1, 100)]["kind"] == "llm" and held[sid(1, 101)]["kind"] == "tool" and held[sid(1, 102)]["kind"] == "llm"
    assert data["counts"]["spans whose conventions disagree on the kind"] == 2
    assert data["declared"]["conventions"] == ["gen_ai", "openinference", "traceloop"]


# ---------- OR-28 ----------


@pytest.mark.parametrize(("tool", "version"), PAIRS)
def test_or_28_leaves_are_steps_and_where_places_every_conversation(tmp_path_factory: Any, tool: str, version: str) -> None:
    from look_support import trace

    root, data = world(tmp_path_factory, tool, version, "answer")
    for row in rows(root, "r"):
        spans = stored_spans(row)
        assert row["meta"]["trace_signals"]["steps"] == len(leaf_spans(spans)) == row["t"], row["config"]
    ran = trace(["where", "r", "--store", str(root), "--event", "missed"])
    assert ran.code == 0, ran.err
    line = next(line for line in ran.out.splitlines() if line.startswith("- placement: "))
    assert f"placed {data['rows']} " in line and line.rstrip().endswith("excluded 0"), line


def test_or_28_an_agent_span_that_wraps_calls_is_no_step(tmp_path: Path) -> None:
    built = conversation(1, "c01")
    _import(write_jsonl(tmp_path / "in" / "a.jsonl", request(batch(built.spans))), tmp_path / "s")
    (rec,) = records(tmp_path / "s", RUN)
    assert rec["steps"] == 3, "two model calls and a tool call; the root and the agent wrap them"


# ---------- OR-29 ----------


@pytest.mark.parametrize("tool", ["phoenix", "crewai"])
def test_or_29_openinference_token_counts_reach_the_stored_span(tmp_path_factory: Any, tool: str) -> None:
    root, _ = world(tmp_path_factory, tool, "new")
    source = {s.span_id: s for s in otlp(primary(tool, "new"))}
    seen = 0
    for row in rows(root, "r"):
        for stored in stored_spans(row):
            a = source[stored["span_id"]].attrs
            if "llm.token_count.prompt" in a and "gen_ai.usage.input_tokens" not in a:
                assert stored["tokens"] == {"in": a["llm.token_count.prompt"], "out": a["llm.token_count.completion"]}, stored
                seen += 1
    assert seen >= 16


def test_or_29_a_span_with_both_spellings_keeps_the_genai_one(tmp_path: Path) -> None:
    leaves = [_leaf(0, {"openinference.span.kind": "LLM", "llm.token_count.prompt": 99, "llm.token_count.completion": 98,
                        "gen_ai.usage.input_tokens": 7, "gen_ai.usage.output_tokens": 6}),
              _leaf(1, {"openinference.span.kind": "LLM", "llm.token_count.prompt": 11, "llm.token_count.completion": 4})]
    _import(_with_leaves(tmp_path / "in" / "a.jsonl", leaves), tmp_path / "s")
    held = _kinds(tmp_path / "s")
    assert held[sid(1, 100)]["tokens"] == {"in": 7, "out": 6}
    assert held[sid(1, 101)]["tokens"] == {"in": 11, "out": 4}


# ---------- OR-30 ----------


@pytest.mark.parametrize(("word", "kind", "failure"), [("GUARDRAIL", "gate", "guardrail_blocked"), ("EVALUATOR", "grader", None)])
def test_or_30_a_failed_guardrail_is_a_gate_and_a_failed_evaluator_a_grader(tmp_path: Path, word: str, kind: str, failure: str | None) -> None:
    leaves = [_leaf(0, {"openinference.span.kind": "LLM", "llm.token_count.prompt": 3, "llm.token_count.completion": 2}),
              _leaf(1, {"openinference.span.kind": word}, status="error", message="PLANTED-ERROR blocked")]
    _import(_with_leaves(tmp_path / "in" / "a.jsonl", leaves), tmp_path / "s", "--failed", "fail", outcome=f"attr:{OUTCOME_KEY}")
    (rec,) = records(tmp_path / "s", RUN)
    assert rec["outcome"] == "fail" and rec["error_span_kind"] == kind, rec
    if failure:
        assert rec["failure_kind"] == failure, rec
    held = _kinds(tmp_path / "s")
    assert held[sid(1, 101)]["kind"] == "other"
