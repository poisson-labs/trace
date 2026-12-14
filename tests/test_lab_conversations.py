"""How a conversation with a simulated customer, handoffs between agents and named agents is read,
on both of Trace's paths: a run Prove swept, read from Prove's store (``where``, ``compare`` and
the rows ``compare``, ``fix-check`` and ``changes`` classify), and the same conversations read by
``import otel``.

- A simulated customer's turn (a span named ``simulated_user.turn`` marked by
  ``poisson.simulated_user``, or the older ``demo.simulated_user``, with the boolean true) and
  every span below it are not the conversation's steps, model calls, tool calls, tokens or
  errors.
- A handoff between agents is a step labelled ``handoff`` under ``--by kind``, of stored kind
  ``tool``, and not a tool call.
- Under ``--by step`` a step is named by the nearest name above it: a step name, a tool's, a
  graph node's or an agent's; on an import a name of three or more words is its digest.
- No error field holds a span's error text, and error fields are set only on a failed or errored
  row.

The fixtures are ``tests/fixtures/lab-conversations`` (its ``make.py`` says what each row is) and
``tests/fixtures/ingest/otel/lab-conversations/spans.jsonl``; ``lab_conversations_support`` holds
what is expected of each row, written by hand.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import statistics
import subprocess
import sys
from collections import Counter
from pathlib import Path
from typing import Any

import pytest
from api_support import PROVE_013, cli, cli_import
from conftest import CS, CS_EVENTS, CS_RECORD, CS_REPLAY, FIXTURES
from lab_conversations_support import (
    CANCEL,
    FAQ,
    CANARY,
    EVENT_ARGS,
    EVENTS,
    FIXTURE,
    IMPORT_ARGV,
    IMPORTED,
    KIND_STORES,
    KIND_WORDS,
    LINE_BREAK_NAME,
    LONG_NAME,
    NAMED,
    OTLP,
    PATHS,
    PLAIN,
    PLANTED_NAME,
    R1_HANDOFFS,
    R1_STEPS,
    R1_TOKENS,
    R1_TOOLS,
    R4_HANDOFFS,
    RUN_EVENTS,
    RUNS,
    STORE,
    TRIAGE,
    customer_ids,
    digest,
    digest_name,
    fresh,
    hashes,
    is_handoff,
    is_turn,
    items,
    kinds_of,
    lab_fingerprint,
    lab_is_handoff,
    pins,
    ran,
    rows,
    signals_of,
    store_and_run,
    stored_spans,
    where_doc,
    work,
)
from pin_support import RECORDED, installed

MS = 1_000_000


def _spans(path: str, row: str) -> list[dict[str, Any]]:
    root, _, run_id = store_and_run(path)
    return stored_spans(root, run_id)[row]


def _labels(item: dict[str, Any]) -> list[str]:
    return [step["label"] for step in item["steps"]]


def _kinds(item: dict[str, Any]) -> list[str]:
    return [step["kind"] for step in item["steps"]]


def _ids(item: dict[str, Any]) -> list[str]:
    return [step["span_id"] for step in item["steps"]]


def _by_kind(path: str, run: str | None = None) -> dict[str, dict[str, Any]]:
    return items(path, run=run)


def _by_step(path: str, run: str | None = None) -> dict[str, dict[str, Any]]:
    return items(path, "--by", "step", run=run)


# ---------- the simulated customer ----------


@pytest.mark.parametrize("path", PATHS)
def test_lc_1_r1_has_32_steps_none_the_customer_s(path: str) -> None:
    item = _by_kind(path)["R1"]
    assert len(item["steps"]) == 32
    theirs = customer_ids(_spans(path, "R1"))
    assert len(theirs) == 8  # four turns, each over its model call
    assert not set(_ids(item)) & theirs
    assert item["steps"][-1]["kind"] == "llm" and item["steps"][-1]["label"] == "llm"
    assert _by_step(path)["R1"]["steps"][-1]["label"] == CANCEL


@pytest.mark.parametrize("path", PATHS)
def test_lc_2_r2_died_at_the_tool_issue_compensation(path: str) -> None:
    assert _by_kind(path)["R2"]["cause"] == "tool"
    assert _by_step(path)["R2"]["cause"] == "issue_compensation"


@pytest.mark.parametrize("path", PATHS)
def test_lc_3_r1_s_model_calls_tool_calls_and_tokens_are_the_agent_s(path: str) -> None:
    row = rows(path)["R1"]
    assert row.llm_calls == 22
    assert tuple(call.name for call in row.tool_calls) == R1_TOOLS
    assert (row.input_tokens, row.output_tokens) == R1_TOKENS
    if path == "otlp":
        assert row.total_tokens == sum(R1_TOKENS)


@pytest.mark.parametrize("path", PATHS)
def test_lc_4_r6_is_a_failed_try_with_no_leaf_span(path: str) -> None:
    assert rows(path)["R6"].result == "fail"
    doc = where_doc(path)
    placement = doc["run"]["placement"]
    assert placement["excluded"]["no leaf span"] == 1
    assert placement["placed"] == 14
    assert "R6" not in _by_kind(path)
    assert doc["steps"][0]["reached"] == 14
    assert sum(cause["deaths"] for cause in doc["causes"]) == placement["died"]
    r6 = hashes(*store_and_run(path)[::2])["R6"]
    assert r6 not in json.dumps(doc["timings"])


@pytest.mark.parametrize("path", PATHS)
def test_lc_5_spans_that_are_not_the_marker_are_the_agent_s(path: str) -> None:
    spans = _spans(path, "R7")
    assert not any(is_turn(s) for s in spans)
    assert _kinds(_by_kind(path)["R7"]) == ["llm", "llm", "llm"]
    assert rows(path)["R7"].llm_calls == 3


@pytest.mark.parametrize("path", PATHS)
def test_lc_6_the_older_marker_reads_as_the_newer(path: str) -> None:
    turns = [s for s in _spans(path, "R8") if s["name"] == "simulated_user.turn"]
    assert len(turns) == 1 and "poisson.simulated_user" not in turns[0]["attrs"]
    assert turns[0]["attrs"]["demo.simulated_user"] is True
    for read in (_by_kind, _by_step):
        r0, r8 = read(path)["R0"], read(path)["R8"]
        same = ("step", "offset_ns", "duration_ns", "kind", "label")
        assert [[s[k] for k in same] for s in r8["steps"]] == [[s[k] for k in same] for s in r0["steps"]]
    assert rows(path)["R8"].llm_calls == rows(path)["R0"].llm_calls == 4
    assert [c.name for c in rows(path)["R8"].tool_calls] == [c.name for c in rows(path)["R0"].tool_calls]


@pytest.mark.parametrize("path", PATHS)
def test_lc_7_a_turn_s_parent_is_a_step_and_nothing_under_the_turn_is(path: str) -> None:
    spans = _spans(path, "R11")
    (turn,) = [s for s in spans if is_turn(s)]
    item = _by_step(path)["R11"]
    assert _ids(item)[0] == turn["parent_id"]
    assert not set(_ids(item)) & customer_ids(spans)
    assert _labels(item) == [TRIAGE, FAQ]


def test_lc_8_timings_list_the_agent_s_spans_only() -> None:
    every = stored_spans(STORE, RUNS["lc-a"])
    names = {h: n for n, h in hashes(STORE, RUNS["lc-a"]).items()}
    listed = where_doc("store")["timings"]["items"]
    assert len(listed) == 14
    for item in listed:
        theirs = customer_ids(every[names[item["config_hash"]]])
        parents = {p["span_id"] for p in item["parents"]}
        assert not ({s["span_id"] for s in item["steps"]} | parents) & theirs
        for entry in [*item["steps"], *item["parents"]]:
            assert entry["parent_id"] is None or entry["parent_id"] in parents
            assert entry["offset_ns"] >= 0
    r8 = _by_kind("store")["R8"]
    assert r8["steps"][0]["offset_ns"] == 0


def test_lc_9_the_import_keeps_the_marker_only_as_boolean_true() -> None:
    r1 = [s for s in _spans("otlp", "R1") if s["name"] == "simulated_user.turn"]
    assert len(r1) == 4
    for span in r1:
        assert span["attrs"]["poisson.simulated_user"] is True
        assert span["attrs"].get("demo.simulated_user", True) is True
    assert sum("demo.simulated_user" in s["attrs"] for s in r1) == 3  # the one false is not kept
    r7 = {s["name"]: s for s in _spans("otlp", "R7") if s["parent_id"] is None}
    assert "poisson.simulated_user" not in r7["simulated_user.turn"]["attrs"]
    assert r7["simulated_user.reply"]["attrs"]["poisson.simulated_user"] is True


def _files(root: Path) -> dict[str, str]:
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(root.rglob("*")) if p.is_file()}


def test_lc_10_reading_leaves_every_stored_span_as_it_was(tmp_path: Path) -> None:
    from poisson_trace.ingest.prove import read_rows

    folder = fresh(tmp_path)
    before = _files(folder / "lc")
    prints = {run: {row: lab_fingerprint(spans) for row, spans in stored_spans(folder / "lc", run_id).items()}
              for run, run_id in RUNS.items()}
    for argv in (["where", "lc-a", "--store", "lc", *EVENT_ARGS, "--timings"],
                 ["where", "lc-a", "--store", "lc", *EVENT_ARGS, "--by", "step", "--json", "--timings"],
                 ["compare", "lc-a", "lc-b", "--store", "lc", *RUN_EVENTS["lc-b"], "--max-mde-hr", "9", "--json"]):
        assert cli(folder, argv).code == 0, argv
    for run_id in RUNS.values():
        read_rows(folder / "lc", run_id, EVENTS)
    assert _files(folder / "lc") == before
    after = {run: {row: lab_fingerprint(spans) for row, spans in stored_spans(folder / "lc", run_id).items()}
             for run, run_id in RUNS.items()}
    assert after == prints


# ---------- handoffs ----------


@pytest.mark.parametrize("path", PATHS)
def test_lc_11_r1_s_six_handoffs_are_steps_labelled_handoff_of_kind_tool(path: str) -> None:
    item = _by_kind(path)["R1"]
    handoffs = {s["span_id"] for s in _spans(path, "R1") if is_handoff(s)}
    assert len(handoffs) == 6
    at = [n for n, step in enumerate(item["steps"]) if step["span_id"] in handoffs]
    assert at == [n for n, (kind, _) in enumerate(R1_STEPS) if kind == "handoff"]
    for n in at:
        assert item["steps"][n]["label"] == "handoff" and item["steps"][n]["kind"] == "tool"
    assert _labels(item) == [kind for kind, _ in R1_STEPS]
    assert _kinds(item) == ["tool" if kind == "handoff" else kind for kind, _ in R1_STEPS]


@pytest.mark.parametrize("path", PATHS)
def test_lc_12_no_handoff_is_a_tool_call(path: str) -> None:
    r1, r4 = rows(path)["R1"], rows(path)["R4"]
    assert len(r1.tool_calls) == 4 and not any(c.name.startswith("handoff") for c in r1.tool_calls)
    assert r4.tool_calls == ()
    if path == "otlp":
        assert signals_of("R4")["tool_call_count"] == 0 and signals_of("R4")["tool_calls"] == []
        assert signals_of("R1")["tool_call_count"] == 4


@pytest.mark.parametrize("path", PATHS)
def test_lc_13_an_errored_handoff_is_no_tool_error(path: str) -> None:
    r1 = rows(path)["R1"]
    assert r1.failure_kind != "tool_error" and r1.failure_kind == "unclassified_error"
    assert r1.error_span_kind == "agent"
    r5 = rows(path)["R5"]
    assert r5.failure_kind == "timeout"
    (failed,) = [c for c in r5.tool_calls if c.status == "error"]
    assert failed.name == "flight_status_tool"


def test_lc_14_the_handoffs_are_the_lab_s_on_both_reads() -> None:
    from poisson_trace.ingest.prove import read_rows

    full = stored_spans(STORE, RUNS["lc-a"])
    envelope = stored_spans(STORE, RUNS["lc-a"], envelope=True)
    labelled = {step["span_id"] for item in _by_kind("store").values() for step in item["steps"]
                if step["label"] == "handoff"}
    names = {h: n for n, h in hashes(STORE, RUNS["lc-a"]).items()}
    calls = {names[r.case]: r.tool_calls or () for r in read_rows(STORE, RUNS["lc-a"], EVENTS)}
    every: set[str] = set()
    for row, spans in full.items():
        agents = {s["name"] for s in spans if s["kind"] == "agent"}
        lab = {s["span_id"] for s in spans if lab_is_handoff(s, agents)}
        ours = {s["span_id"] for s in spans if is_handoff(s)}
        assert ours == lab, row
        assert {s["span_id"] for s in envelope[row] if is_handoff(s)} == ours, row
        assert not any("input.value" in s["attrs"] for s in envelope[row]), row
        theirs = customer_ids(spans)
        tools = [s for s in spans if s["kind"] == "tool" and s["span_id"] not in ours | theirs]
        assert len(calls[row]) == len(tools), row
        every |= ours
    assert len({s["span_id"] for s in full["R1"] if is_handoff(s)}) == 6
    assert len({s["span_id"] for s in full["R4"] if is_handoff(s)}) == 4
    assert labelled == every - {s["span_id"] for s in full["R6"]}
    r12 = [s for s in full["R12"] if s["kind"] == "tool"]
    assert {s["name"] for s in r12} == {"handoff to Triage Agent", "lookup"}
    assert not any(is_handoff(s) for s in r12)
    assert [c.name for c in calls["R12"]] == ["transfer_tool", "lookup"]


def _otlp_spans() -> list[dict[str, Any]]:
    out = []
    for line in OTLP.read_text(encoding="utf-8").splitlines():
        for resource in json.loads(line)["resourceSpans"]:
            for scope in resource["scopeSpans"]:
                out.extend(scope["spans"])
    return out


def test_lc_15_the_import_stores_a_handoff_as_the_word_handoff() -> None:
    raw = {s["spanId"]: s for s in _otlp_spans()}
    for row, pairs in (("R1", R1_HANDOFFS), ("R4", R4_HANDOFFS)):
        spans = _spans("otlp", row)
        written = [raw[s["span_id"]]["name"] for s in spans if raw[s["span_id"]]["name"].startswith("handoff to ")]
        assert written == [f"handoff to {handed}" for _, handed in pairs]
        stored = [s for s in spans if raw[s["span_id"]]["name"].startswith("handoff to ")]
        assert [s["name"] for s in stored] == ["handoff"] * len(pairs)
        assert not any(s["name"].startswith("sha256:") for s in stored)


def _prove_store(root: Path, conversations: list[tuple[str, list[Any]]]) -> str:
    """A run ``r`` of conversations written through Prove's own store: each an outcome and its
    spans."""
    from poisson_prove.store import EpisodeRecord, RunManifest, Store, config_hash
    from poisson_prove.trace import Trace

    store = Store(root)
    store.create_run(RunManifest(run_id="r", target_id="r", t_unit="turns", run_salt="s",
                                 axis_types={"row": "categorical"}, backend="local", environment={},
                                 created_at="2026-12-08T10:00:00Z", name="r"))
    records = []
    for n, (outcome, spans) in enumerate(conversations):
        config = {"row": f"c{n}"}
        records.append(EpisodeRecord(
            run_id="r", config_hash=config_hash(config), config=config, seed=n, replicate_index=0,
            outcome=outcome, t=1.0, horizon=20.0, confidence=None,
            meta={"trace": Trace(spans=tuple(spans), source="record").to_dict()}, error=None, wall_time=1.0,
            backend_meta={}))
    store.append("r", records)
    store.mark_complete("r")
    return "r"


def _span(span_id: str, parent: str | None, kind: str, name: str, at: int, **kw: Any) -> Any:
    from poisson_prove.trace import Span

    return Span(span_id=span_id, parent_id=parent, kind=kind, name=name, start_ns=at * MS,
                end_ns=at * MS + MS, input=None, output=None, **kw)


def _ending_at_a_handoff(n: int) -> list[Any]:
    base = f"{n:02x}"
    return [
        _span(f"{base}00000000000000", None, "agent", TRIAGE, 1, operation="agent",
              attrs={"agent.name": TRIAGE, "graph.node.id": TRIAGE}),
        _span(f"{base}00000000000001", f"{base}00000000000000", "agent", "turn", 1, operation="chain"),
        _span(f"{base}00000000000002", f"{base}00000000000001", "llm", "generation", 1, operation="llm"),
        _span(f"{base}00000000000003", f"{base}00000000000001", "tool", f"handoff to {CANCEL}", 3,
              operation="tool", attrs={"input.value": TRIAGE, "output.value": CANCEL}),
    ]


def test_lc_16_a_death_at_a_handoff_is_said_as_a_handoff(tmp_path: Path) -> None:
    _prove_store(tmp_path / "s", [("unresolved", _ending_at_a_handoff(n)) for n in range(3)]
                 + [("resolved", _ending_at_a_handoff(3)[:3])])
    out = cli(tmp_path, ["where", "r", "--store", "s", "--event", "unresolved", "--json"])
    assert out.code == 0, out.text
    sentence = json.loads(out.out)["sentence"]
    assert sentence.endswith("was a handoff (not necessarily the cause)"), sentence


def test_lc_17_timings_kinds_are_prove_s_and_unknown() -> None:
    for run in RUNS:
        for item in _by_kind("store", run=run).values():
            assert {s["kind"] for s in [*item["steps"], *item["parents"]]} <= set(KIND_WORDS), run
    for item in _by_kind("otlp").values():
        assert {s["kind"] for s in [*item["steps"], *item["parents"]]} <= set(KIND_WORDS)


# ---------- step names ----------


@pytest.mark.parametrize("path", PATHS)
@pytest.mark.parametrize("row", sorted(NAMED))
def test_lc_18_steps_are_named_by_the_nearest_name_above_them(path: str, row: str) -> None:
    item = _by_step(path)[row]
    assert _labels(item) == [name for _, name in NAMED[row]]
    assert "unnamed" not in _labels(item)


@pytest.mark.parametrize("path", PATHS)
def test_lc_19_the_order_of_the_names(path: str) -> None:
    tool = "book special assistance" if path == "store" else digest_name("book special assistance")
    assert _labels(_by_step(path)["R9"]) == ["Seat Agent", tool, "seat_lookup", TRIAGE]


def test_lc_20_a_name_not_written_as_it_is_is_its_digest() -> None:
    labels = _labels(_by_step("store")["R10"])
    assert labels == [digest_name(LONG_NAME), digest_name(LINE_BREAK_NAME), "Numbered Agent"]
    assert all(re.fullmatch(r"sha256:[0-9a-f]{16}", label) for label in labels[:2])


def test_lc_21_a_run_with_no_names_reads_unnamed() -> None:
    # Prove stores a tool span under its tool's name, here "tool": a tool step reads that name and
    # every other step, which nothing names, reads unnamed
    kinds, names = _labels(_by_kind("store")["R13"]), _labels(_by_step("store")["R13"])
    assert names == ["tool" if kind == "tool" else "unnamed" for kind in kinds]
    assert set(names) == {"tool", "unnamed"}
    for run in ("lc-plain", "lc-plain-b"):
        found = {label for item in _by_step("store", run=run).values() for label in _labels(item)}
        assert found == {"tool", "unnamed"}, run


def _counts(doc: dict[str, Any]) -> list[list[Any]]:
    return [[s["step"], s["reached"], s["ended_here"], s["ends"]] for s in doc["steps"]]


@pytest.mark.parametrize("reading", ["lc-a", "lc-b", "lc-plain", "lc-plain-b", "otlp", "cs record", "cs replay"])
def test_lc_22_by_moves_only_the_labels(reading: str) -> None:
    if reading.startswith("cs"):
        run = CS_RECORD if reading == "cs record" else CS_REPLAY
        argv = ["where", run, "--store", str(CS), *[a for e in CS_EVENTS for a in ("--event", e)], "--json"]
        kind, step = (json.loads(ran([*argv, "--by", by]).out) for by in ("kind", "step"))
    elif reading == "otlp":
        kind, step = where_doc("otlp"), where_doc("otlp", "--by", "step")
    else:
        argv = ["where", reading, "--store", "lc", *RUN_EVENTS[reading], "--json"]
        kind, step = (json.loads(ran([*argv, "--by", by]).out) for by in ("kind", "step"))
    assert _counts(kind) == _counts(step)
    assert kind["run"]["placement"] == step["run"]["placement"]
    curve = ("step", "at_risk", "died")
    assert [[p[k] for k in curve] for p in kind["curve"]] == [[p[k] for k in curve] for p in step["curve"]]
    # the share is summed over the causes, so it may differ in its last digit
    assert [p["survival"] for p in kind["curve"]] == pytest.approx([p["survival"] for p in step["curve"]], abs=1e-12)


# LC.23 is retired: an import keeps the two-word rule for names (LC.34 and LC.40 hold it).


@pytest.mark.parametrize("path", PATHS)
@pytest.mark.parametrize("row", ["R1", "R2", "R5", "R9", "R12"])
def test_lc_33_a_tool_call_s_name_is_its_step_s_name(path: str, row: str) -> None:
    kinds, names = _by_kind(path)[row], _by_step(path)[row]
    tool_steps = [n for n, label in enumerate(_labels(kinds)) if label == "tool"]
    calls = [c.name for c in rows(path)[row].tool_calls]
    if row == "R12":
        assert calls == ["transfer_tool", "lookup"]
        assert [_labels(names)[n] for n in tool_steps] == ["transfer_tool", "lookup"]
    else:
        assert calls == [_labels(names)[n] for n in tool_steps]
        assert len(calls) >= 1


def test_lc_33_a_long_tool_name_is_one_digest_in_the_row_and_the_label(tmp_path: Path) -> None:
    from poisson_trace.ingest.prove import read_rows

    long = "lookup_" + "x" * 74
    assert len(long) == 81
    spans = [
        _span("0100000000000000", None, "agent", TRIAGE, 1, operation="agent", attrs={"agent.name": TRIAGE}),
        _span("0100000000000001", "0100000000000000", "llm", "generation", 1, operation="llm"),
        _span("0100000000000002", "0100000000000000", "tool", long, 3, operation="tool",
              attrs={"tool.name": long}),
    ]
    _prove_store(tmp_path / "s", [("unresolved", spans)])
    (row,) = read_rows(tmp_path / "s", "r", ("unresolved",))
    out = cli(tmp_path, ["where", "r", "--store", "s", "--event", "unresolved", "--json", "--timings", "--by", "step"])
    assert out.code == 0, out.text
    (item,) = json.loads(out.out)["timings"]["items"]
    assert [c.name for c in row.tool_calls] == [digest_name(long)] == [_labels(item)[-1]]


@pytest.mark.parametrize("path", PATHS)
def test_lc_34_a_name_of_four_words(path: str) -> None:
    label = _labels(_by_step(path)["R14"])[-1]
    if path == "store":
        assert label == PLANTED_NAME
        return
    assert label == digest_name(PLANTED_NAME)
    (named,) = [s for s in _spans("otlp", "R14") if s["kind"] == "agent" and "agent.name" in s["attrs"]]
    assert named["attrs"]["agent.name"] == named["attrs"]["graph.node.id"] == digest_name(PLANTED_NAME)


# ---------- error fields ----------


def _row_names(label: str) -> dict[str, str]:
    """``HASH:0`` to the row name, for a run of the fixture."""
    if not label.startswith("lc-"):
        return {}
    return {f"{h}:0": n for n, h in hashes(STORE, RUNS[label]).items()}


def test_lc_24_failure_kinds_are_main_s_but_for_r1_and_r4() -> None:
    pinned = pins()["kinds"]
    changed: dict[str, dict[str, str | None]] = {}
    for label, folder, run_id, failed in KIND_STORES:
        got = kinds_of(FIXTURES / folder, run_id, failed)
        assert set(got) == set(pinned[label]), label
        names = _row_names(label)
        for key, kind in got.items():
            if names.get(key) in ("R1", "R4"):
                changed.setdefault(label, {})[names[key]] = kind
                continue
            assert kind == pinned[label][key], (label, names.get(key, key), kind, pinned[label][key])
    for run_dir in sorted(p for p in PROVE_013.iterdir() if p.is_dir() and not p.name.startswith(".")):
        label = f"prove-0.1.3 {run_dir.name}"
        assert kinds_of(PROVE_013, run_dir.name, ("violated", "timeout")) == pinned[label], label
    assert changed["lc-a"] == {"R1": "unclassified_error", "R4": "unclassified_error"}
    assert changed["lc-b"]["R4"] == "unclassified_error"
    counted = {label: Counter(str(k) for k in kinds_of(CS, run, CS_EVENTS).values())
               for label, run in (("record", CS_RECORD), ("replay", CS_REPLAY))}
    assert {k: counted["record"][k] for k in ("step_limit", "crash", "unclassified_error")} == {
        "step_limit": 3, "crash": 0, "unclassified_error": 4}
    assert {k: counted["replay"][k] for k in ("step_limit", "crash", "unclassified_error")} == {
        "step_limit": 3, "crash": 3, "unclassified_error": 4}


def _scan(text: str) -> None:
    assert CANARY not in text and "PLANTED-ERROR-TEXT" not in text and "req_PLANTED" not in text


def test_lc_25_no_span_error_text_reaches_a_row() -> None:
    from poisson_trace.ingest.prove import read_rows

    for run in ("lc-a", "lc-b"):
        for row in read_rows(STORE, RUNS[run], EVENTS):
            _scan(repr(row))


VERBS = {
    "where": ["where", "lc-a", "--store", "lc", *EVENT_ARGS],
    "where by step": ["where", "lc-a", "--store", "lc", *EVENT_ARGS, "--by", "step", "--timings"],
    "compare": ["compare", "lc-a", "lc-b", "--store", "lc", *RUN_EVENTS["lc-b"], "--max-mde-hr", "9"],
    "fix-check": ["fix-check", "lc-a", "lc-b", "--store", "lc", *RUN_EVENTS["lc-b"], "--max-mde", "0.5", "--inputs",
                  "all"],
    "changes": ["changes", "lc-a", "lc-b", "--store", "lc", *RUN_EVENTS["lc-b"]],
}


@pytest.mark.parametrize("verb", sorted(VERBS))
@pytest.mark.parametrize("as_json", [False, True], ids=["text", "json"])
def test_lc_25_no_span_error_text_is_printed(verb: str, as_json: bool) -> None:
    out = ran([*VERBS[verb], *(["--json"] if as_json else [])])
    assert out.code in (0, 3), out.text
    _scan(out.out)
    _scan(out.err)


@pytest.mark.parametrize("verb", sorted(VERBS))
def test_lc_25_no_span_error_text_is_saved(verb: str, tmp_path: Path) -> None:
    folder = fresh(tmp_path)
    before = _files(folder)
    out = cli(folder, [*VERBS[verb], "--save", "--out", "bundle"])
    assert out.code in (0, 3), out.text
    written = [p for p, d in _files(folder).items() if before.get(p) != d]
    assert any(p.startswith("bundle/") for p in written)
    for name in written:
        _scan((folder / name).read_bytes().decode("utf-8", "replace"))


def test_lc_25_the_fixed_word_matches_no_pattern() -> None:
    from poisson_trace.ingest import taxonomy

    for pattern in (taxonomy.TIMEOUT, taxonomy.RATE_LIMIT, taxonomy.CONTEXT, taxonomy.GUARDRAIL, taxonomy.FORMAT,
                    taxonomy.ASSERTION):
        assert pattern.search("span_error") is None, pattern.pattern
    assert not "span_error".startswith(taxonomy.INFRA)


@pytest.mark.parametrize("path", PATHS)
def test_lc_27_error_fields_are_set_on_a_failed_row_only(path: str) -> None:
    r3, r4 = rows(path)["R3"], rows(path)["R4"]
    assert r3.result == "pass" and (r3.error_type, r3.error_span_kind) == (None, None)
    assert r4.result == "fail" and (r4.error_type, r4.error_span_kind) == (None, None)


def _prove_stores() -> list[tuple[Path, str, tuple[str, ...]]]:
    out: list[tuple[Path, str, tuple[str, ...]]] = []
    for _label, folder, run_id, failed in KIND_STORES:
        out.append((FIXTURES / folder, run_id, failed))
    for root in (PROVE_013, FIXTURES / "prove-stores" / "prove-0.4.0", FIXTURES / "scenario-filter" / "store"):
        for run_dir in sorted(p for p in root.iterdir() if p.is_dir() and not p.name.startswith(".")):
            out.append((root, run_dir.name, ("violated", "timeout", "unresolved", "unsolved", "gave_up")))
    return out


def test_lc_27_no_passing_row_of_any_prove_store_has_an_error_field() -> None:
    from poisson_trace.ingest.prove import read_rows

    held = 0
    for root, run_id, failed in _prove_stores():
        for row in read_rows(root, run_id, failed):
            if row.result not in ("fail", "censored"):
                held += 1
                assert (row.error_type, row.error_span_kind) == (None, None), (root.name, run_id, row.case)
    assert held > 300


def test_lc_27_no_passing_or_unscored_imported_row_has_an_error_field(tmp_path: Path) -> None:
    from otel_support import TOOLS, by_answer, imported, primary
    from poisson_trace.ingest.prove import read_rows

    runs = [(work() / "imp", store_and_run("otlp")[2])]
    for tool in TOOLS:
        data = imported(by_answer(primary(tool, "new"), tmp_path / tool, tool))
        assert data["rows"] > 0
        (run_dir,) = [p for p in (tmp_path / tool).iterdir() if p.is_dir() and not p.name.startswith(".")]
        runs.append((tmp_path / tool, run_dir.name))
    held = 0
    for root, run_id in runs:
        for row in read_rows(root, run_id, ("missed",)):
            if row.result != "fail":
                held += 1
                assert (row.error_type, row.error_span_kind) == (None, None), (root.name, row.case)
    assert held > 10


def test_lc_36_the_customer_s_last_root_fills_no_error_field() -> None:
    raw = [s for s in _otlp_spans() if s["spanId"] in {x["span_id"] for x in _spans("otlp", "R4")}]
    last = max((s for s in raw if "parentSpanId" not in s), key=lambda s: int(s["startTimeUnixNano"]))
    assert last["name"] == "simulated_user.turn" and last["status"]["code"] == 2
    held = {a["key"]: a["value"] for a in last["attributes"]}
    assert held["error.type"] == {"stringValue": "PlantedTurnError"}
    assert last["events"][0]["name"] == "exception"
    r4 = rows("otlp")["R4"]
    assert r4.error_type not in ("PlantedTurnError", "PlantedTurnEventError", "PlantedCustomerCallError")
    assert (r4.error_type, r4.error_span_kind) == (None, None)
    r1 = rows("otlp")["R1"]
    assert (r1.error_type, r1.error_span_kind) == ("HandoffError", "agent")


# ---------- the whole ----------


@pytest.mark.parametrize("label", sorted(PLAIN))
def test_lc_28_a_run_with_none_of_it_prints_what_main_prints(label: str, tmp_path: Path) -> None:
    folder = fresh(tmp_path)
    got = cli(folder, PLAIN[label])
    assert [got.code, digest(got.out, folder), digest(got.err, folder)] == pins()["plain"][label]


@pytest.mark.parametrize("by", ["kind", "step"])
@pytest.mark.parametrize("scenario", ["flow1_seat_change", "on_time_complaint"])
def test_lc_29_a_scenario_s_rows_read_as_in_the_whole_run(scenario: str, by: str) -> None:
    whole = items("store", "--by", by)
    part = items("store", "--by", by, "--scenario", scenario)
    assert part
    for row, item in part.items():
        assert _labels(item) == _labels(whole[row]), row
        assert item["cause"] == whole[row]["cause"] and len(item["steps"]) == len(whole[row]["steps"]), row
    rows_of = {"flow1_seat_change": {"R0", "R1", "R2", "R3", "R4", "R5", "R7"},
               "on_time_complaint": {"R8", "R9", "R10", "R11", "R12", "R13", "R14"}}
    assert set(part) == rows_of[scenario]


def _value(value: Any) -> dict[str, Any]:
    if isinstance(value, bool):
        return {"boolValue": value}
    return {"stringValue": value}


def _otlp_span(span_id: str, parent: str | None, name: str, attrs: dict[str, Any]) -> dict[str, Any]:
    span: dict[str, Any] = {"traceId": "1c" * 16, "spanId": span_id, "name": name, "kind": 1,
                            "startTimeUnixNano": "1000000", "endTimeUnixNano": "2000000",
                            "attributes": [{"key": k, "value": _value(v)} for k, v in attrs.items()],
                            "status": {"code": 1}}
    if parent is not None:
        span["parentSpanId"] = parent
    return span


def test_lc_30_what_trace_reads_of_a_span_is_where_prove_puts_it(tmp_path: Path) -> None:
    from poisson_prove.store import EpisodeRecord, RunManifest, Store, config_hash
    from poisson_prove.trace import from_otel

    named = {"tool.name": "lookup_tool", "graph.node.id": "seat_node", "agent.name": "Seat Agent",
             "gen_ai.agent.name": "Seat Agent GenAI", "poisson.simulated_user": True,
             "openinference.span.kind": "AGENT"}
    payload = {"resourceSpans": [{"resource": {"attributes": []}, "scopeSpans": [{"scope": {"name": "t"}, "spans": [
        _otlp_span("1c00000000000001", None, "simulated_user.turn", named),
        _otlp_span("1c00000000000002", "1c00000000000001", "handoff to Triage Agent",
                   {"openinference.span.kind": "TOOL", "input.value": "Seat Agent", "output.value": TRIAGE}),
        _otlp_span("1c00000000000003", "1c00000000000001", "execute_tool lookup_tool",
                   {"gen_ai.operation.name": "execute_tool", "gen_ai.tool.name": "lookup_tool"}),
    ]}]}]}
    trace = from_otel(payload)
    store = Store(tmp_path / "s")
    store.create_run(RunManifest(run_id="r", target_id="r", t_unit="steps", run_salt="s",
                                 axis_types={"row": "categorical"}, backend="local", environment={},
                                 created_at="2026-12-08T10:00:00Z"))
    config = {"row": "c"}
    store.append("r", [EpisodeRecord(run_id="r", config_hash=config_hash(config), config=config, seed=0,
                                     replicate_index=0, outcome="unresolved", t=1.0, horizon=5.0, confidence=None,
                                     meta={"trace": trace.to_dict()}, error=None, wall_time=1.0, backend_meta={})])
    full = {s["span_id"]: s for s in store.read("r")["meta"].iloc[0]["trace"]["spans"]}
    envelope = {s["span_id"]: s for s in store.read("r", meta=False, trace="envelope")["trace"].iloc[0]["spans"]}
    fields = ("kind", "name", "parent_id", "span_id", "start_ns", "end_ns", "error", "operation", "step_name")
    for read in (full, envelope):
        assert set(read) == {"1c00000000000001", "1c00000000000002", "1c00000000000003"}
        for span in read.values():
            assert all(field in span for field in fields), sorted(span)
        turn = read["1c00000000000001"]
        for key in ("tool.name", "graph.node.id", "agent.name", "gen_ai.agent.name", "poisson.simulated_user"):
            assert turn["attrs"][key] == named[key], key
        handoff = read["1c00000000000002"]
        assert handoff["operation"] == "tool" and handoff["kind"] == "tool"
        assert "tool.name" not in handoff["attrs"]
        assert read["1c00000000000003"]["name"] == "lookup_tool"
    assert full["1c00000000000002"]["attrs"]["input.value"] == "Seat Agent"
    assert full["1c00000000000002"]["attrs"]["output.value"] == TRIAGE
    assert "input.value" not in envelope["1c00000000000002"]["attrs"]
    assert "output.value" not in envelope["1c00000000000002"]["attrs"]


@pytest.mark.skipif(installed() != RECORDED, reason=f"the fixtures' recipe needs Prove {RECORDED}")
def test_lc_31_the_recipe_writes_the_same_bytes_twice(tmp_path: Path) -> None:
    for n in (1, 2):
        dest = tmp_path / f"t{n}" / "fixtures" / "lab-conversations"
        dest.mkdir(parents=True)
        shutil.copy2(FIXTURE / "make.py", dest / "make.py")
        subprocess.run([sys.executable, str(dest / "make.py"), str(dest)], check=True, capture_output=True)
    first, second = (tmp_path / f"t{n}" / "fixtures" for n in (1, 2))
    made = _files(first)
    assert made == _files(second)
    # the committed files are the recipe's: a parquet file read as its table, since its bytes
    # name the pyarrow that wrote it
    import pyarrow.parquet as pq

    store = first / "lab-conversations" / "store"
    assert sorted(_files(store)) == sorted(_files(STORE))
    for name in _files(STORE):
        if name.endswith(".parquet"):
            assert pq.read_table(store / name).equals(pq.read_table(STORE / name)), name
        else:
            assert (store / name).read_bytes() == (STORE / name).read_bytes(), name
    assert made["ingest/otel/lab-conversations/spans.jsonl"] == _files(OTLP.parent)["spans.jsonl"]


def test_lc_31_each_command_prints_the_same_twice(tmp_path: Path) -> None:
    folder = fresh(tmp_path)
    for argv in (["where", "lc-a", "--store", "lc", *EVENT_ARGS, "--json", "--timings", "--by", "step"],
                 ["compare", "lc-a", "lc-b", "--store", "lc", *RUN_EVENTS["lc-b"], "--json", "--max-mde-hr", "9"]):
        first, second = cli(folder, argv), cli(folder, argv)
        assert first.code == 0 and (first.out, first.err) == (second.out, second.err)
    summaries = []
    for n in (1, 2):
        argv = [a.replace("imp", f"imp{n}") if a == "imp" else a for a in IMPORT_ARGV]
        got = cli_import(folder, [*argv, "--json"])
        assert got.code == 0, got.text
        summaries.append(got.out.replace(f"imp{n}", "imp"))
    assert summaries[0] == summaries[1]
    first, second = (folder / f"imp{n}" for n in (1, 2))
    assert {k: v for k, v in _files(first).items() if "/episodes/" in k} == {
        k: v for k, v in _files(second).items() if "/episodes/" in k}


def test_lc_32_a_bundle_of_named_steps_passes_the_handover_check(tmp_path: Path) -> None:
    folder = fresh(tmp_path)
    assert cli(folder, ["where", "lc-a", "--store", "lc", *EVENT_ARGS, "--by", "step", "--out", "b"]).code == 0
    checked = cli(folder, ["handover", "--check", "b"])
    assert checked.code == 0, checked.text
    assert PLANTED_NAME in (folder / "b" / "result.json").read_text(encoding="utf-8")


def _cut(trace: Any, limit: int) -> Any:
    from poisson_prove.trace import finalize

    return finalize(trace, declaration=None, limit=limit)


def test_lc_35_a_name_the_sweep_cut_gives_no_name(tmp_path: Path) -> None:
    from poisson_prove.trace import Trace
    from poisson_trace.ingest.prove import read_rows

    cut_name = "Seat and Special Services Agent"
    assert len(cut_name.encode("utf-8")) == 31
    alone = [
        _span("0200000000000000", None, "agent", "agent", 1, operation="agent", attrs={"agent.name": cut_name}),
        _span("0200000000000001", "0200000000000000", "llm", "generation", 1, operation="llm"),
    ]
    under = [
        _span("0300000000000000", None, "agent", "Triage", 1, operation="agent", attrs={"graph.node.id": "Triage"}),
        _span("0300000000000001", "0300000000000000", "agent", "agent", 1, operation="agent",
              attrs={"agent.name": cut_name}),
        _span("0300000000000002", "0300000000000001", "llm", "generation", 1, operation="llm"),
    ]
    handoff = [
        _span("0400000000000000", None, "agent", "Triage", 1, operation="agent", attrs={"graph.node.id": "Triage"}),
        _span("0400000000000001", "0400000000000000", "llm", "generation", 1, operation="llm"),
        _span("0400000000000002", "0400000000000000", "tool", "handoff to Triage Agent", 3, operation="tool",
              attrs={"tool.name": cut_name}),
    ]
    traces = [_cut(Trace(spans=tuple(s), source="record"), 16) for s in (alone, under, handoff)]
    held = traces[2].spans[2].attrs.get("tool.name")
    if isinstance(held, str):
        pytest.skip(f"Prove {installed()} does not cut a short attribute at its sweep's limit")
    _prove_store(tmp_path / "s", [("unresolved", list(t.spans)) for t in traces])
    out = cli(tmp_path, ["where", "r", "--store", "s", "--event", "unresolved", "--json", "--timings", "--by", "step"])
    assert out.code == 0, out.text
    labels = [_labels(i) for i in json.loads(out.out)["timings"]["items"]]
    assert sorted(labels) == sorted([["unnamed"], ["Triage"], ["Triage", "Triage"]])
    for label in (x for each in labels for x in each):
        assert not label.startswith("sha256:") and not cut_name.startswith(label) and "Seat" not in label
    kinds = cli(tmp_path, ["where", "r", "--store", "s", "--event", "unresolved", "--json", "--timings"])
    assert kinds.code == 0, kinds.text
    by_kind = [_labels(i) for i in json.loads(kinds.out)["timings"]["items"]]
    assert ["llm", "handoff"] in by_kind
    for row in read_rows(tmp_path / "s", "r", ("unresolved",)):
        assert not row.tool_calls


def test_lc_37_the_plain_words_rule_lets_the_label_through() -> None:
    from look_support import INTERNAL

    for passes in ("handoff", "a handoff", "handoffs", "handoff to Triage Agent"):
        assert INTERNAL.search(passes) is None, passes
    for caught in ("handoff file", "handoff notes", "the handoff prompt", "a handoff doc"):
        assert INTERNAL.search(caught) is not None, caught
    repo = Path(__file__).resolve().parent.parent
    for page in ("docs/handover.md", "docs/integrations/otel.md"):
        assert re.search(r"\bhandoff\b", (repo / page).read_text(encoding="utf-8")), page
    assert re.search(r"\bhandoff\b", ran([*VERBS["where"], "--json"]).out)


def _help(verb: str) -> str:
    out = ran([verb, "--help"])
    assert out.code == 0
    return " ".join(out.out.split())


@pytest.mark.parametrize("verb", ["where", "compare"])
def test_lc_38_the_by_help_names_the_names(verb: str) -> None:
    text = _help(verb)
    assert ("label the step an episode died at by the kind of its last step, or by the nearest name above it: a "
            "step name, a tool's, a graph node's or an agent's (default: kind)") in text
    assert "declared step name" not in text
    repo = Path(__file__).resolve().parent.parent
    assert "declared step name" not in (repo / "docs" / "commands.md").read_text(encoding="utf-8")


@pytest.mark.parametrize(
    ("run", "placed", "steps", "failed_at", "median", "listed"),
    [
        (CS_RECORD, 24, (12, 25, 52), [20, 25, 29, 32, 41, 46, 51], 32, (696, 1777)),
        (CS_REPLAY, 21, (12, 29, 52), [20, 25, 29, 32, 41, 46, 51], 32, (624, 1489)),
    ],
    ids=["record", "replay"],
)
def test_lc_39_trace_s_own_example_run(run: str, placed: int, steps: tuple[int, int, int], failed_at: list[int],
                                       median: int, listed: tuple[int, int]) -> None:
    argv = ["where", run, "--store", str(CS), *[a for e in CS_EVENTS for a in ("--event", e)], "--json", "--timings"]
    kind = json.loads(ran(argv).out)
    found = [len(i["steps"]) for i in kind["timings"]["items"]]
    assert kind["run"]["placement"]["placed"] == len(found) == placed
    assert (min(found), statistics.median(found), max(found)) == steps
    assert [p["step"] for p in kind["curve"] if p["died"]] == failed_at
    assert kind["median_step"] == median
    assert {c["cause"]: c["deaths"] for c in kind["causes"]} == {"llm": 4, "agent": 3}
    assert "handoff" in {label["label"] for s in kind["steps"] for label in s["labels"]}
    assert (sum(len(i["steps"]) for i in kind["timings"]["items"]),
            sum(len(i["parents"]) for i in kind["timings"]["items"])) == listed
    step = json.loads(ran([*argv, "--by", "step"]).out)
    assert "unnamed" not in {label["label"] for s in step["steps"] for label in s["labels"]}
    assert {c["cause"]: c["deaths"] for c in step["causes"]} == {
        "Jailbreak Guardrail": 4, "Booking and Cancellation Agent": 1, "Seat and Special Services Agent": 1,
        TRIAGE: 1}


def test_lc_40_no_planted_name_leaves_an_import(tmp_path: Path) -> None:
    text = cli_import(tmp_path, [a.replace("imp", "t") if a == "imp" else a for a in IMPORT_ARGV])
    as_json = cli_import(tmp_path, [*[a.replace("imp", "j") if a == "imp" else a for a in IMPORT_ARGV], "--json"])
    assert text.code == 0 and as_json.code == 0
    for out in (text, as_json):
        assert "PLANTED-NAME" not in out.out + out.err
    for store in ("t", "j"):
        for path in (tmp_path / store).rglob("*"):
            if path.is_file():
                assert b"PLANTED-NAME" not in path.read_bytes(), path
    where = cli(tmp_path, ["where", IMPORTED, "--store", "t", "--event", "missed", "--json", "--timings", "--by", "step"])
    assert where.code == 0 and "PLANTED-NAME" not in where.out
    import ast

    source = (Path(__file__).resolve().parent / "test_otel_content.py").read_text(encoding="utf-8")
    tests = [n for n in ast.parse(source).body if isinstance(n, ast.FunctionDef) and n.name.startswith(OR_37_55)]
    assert len(tests) == 5
    held = "\n\n".join(str(ast.get_source_segment(source, n)) for n in tests)
    assert hashlib.sha256(held.encode("utf-8")).hexdigest() == MAIN_OR_37_55


OR_37_55 = ("test_or_37", "test_or_55")
#: The digest of the source of ``tests/test_otel_content.py``'s OR-37 and OR-55 tests on main
#: (five functions, in file order, joined by a blank line), which hold here unchanged.
MAIN_OR_37_55 = "d0d1357af22b24f6bd33eda4e04b6763a074584d778ab1969050ef314896e8d2"
