"""OR-40 to OR-45: edge cases.

- OR-40: an end absent, ``null``, ``0`` or ``"0"`` is stored as no end (the span kept, ``end_ns``
  null); an end before the start is stored as no end and counted; neither orphans a child.
- OR-41: a span read twice is stored once and counted under ``duplicate spans``.
- OR-42: a Logfire pending span is not stored, not a step and not a root, and is counted under
  ``pending spans``; the Logfire capture holds none.
- OR-43: a child that starts before its parent is stored as recorded, and the ``timings``
  offsets are all at or above 0.
- OR-44: each pair of renamed spellings gives equal rows; the newer wins when both are on one
  span; ``declared`` records the files' schema URLs and instrumentation scopes.
- OR-45: two imports of the same files, in any file, line and span order, give byte-equal
  frames, and summary JSON equal but for the store's path and the order of the files block;
  duplicate copies resolve the same way in any order.
"""

from __future__ import annotations

import json
import random
from pathlib import Path
from typing import Any

import pytest

from otel_support import (
    CASE_KEY, EPOCH, MS, NO_END, NULL_END, OTEL, RUN, STARTED, TOOLS, VERSIONS, ZERO_END, ZERO_TEXT_END, batch, canonical,
    conversation, imported, otel_argv, otlp, primary, records, request, rows, sid, span, stored_spans, write_jsonl,
)
from signals_support import frame

PAIRS = [(tool, version) for tool in TOOLS for version in VERSIONS]


def _import(files: Any, root: Path, *extra: Any, **kw: Any) -> dict[str, Any]:
    return imported([*otel_argv(files, root, RUN, *extra, **kw), "--started", STARTED])


def _file(path: Path, spans: list[dict[str, Any]], **kw: Any) -> Path:
    return write_jsonl(path, request(batch(spans, kw.get("resource") or {"service.name": "app", "service.version": "1.0.0"},
                                           schema_url=kw.get("schema_url"))))


def _held(root: Path) -> dict[str, dict[str, Any]]:
    return {s["span_id"]: s for row in rows(root, RUN) for s in stored_spans(row)}


# ---------- OR-40 ----------


@pytest.mark.parametrize("end", [NO_END, NULL_END, ZERO_END, ZERO_TEXT_END])
def test_or_40_a_span_with_no_end_is_kept_with_none(tmp_path: Path, end: str) -> None:
    built = conversation(1, "c01")
    agent = built.by("agent")
    replaced = span(built.trace, agent["spanId"], agent["name"], int(agent["startTimeUnixNano"]), end, parent=built.ids["root"],
                    attrs={CASE_KEY: "c01", "gen_ai.operation.name": "invoke_agent"})
    spans = [replaced if s is agent else s for s in built.spans]
    data = _import(_file(tmp_path / "in" / "a.jsonl", spans), tmp_path / "s")
    held = _held(tmp_path / "s")
    assert held[built.ids["agent"]]["end_ns"] is None
    assert held[built.ids["llm1"]]["parent_id"] == built.ids["agent"], "its children are not orphaned"
    assert data["counts"]["spans with no end"] == 1 and data["counts"]["orphan spans"] == 0
    assert data["counts"]["spans Prove dropped"] == 0


def test_or_40_an_end_before_the_start_is_stored_as_no_end_and_counted(tmp_path: Path) -> None:
    built = conversation(1, "c01")
    built.by("agent")["endTimeUnixNano"] = str(int(built.by("agent")["startTimeUnixNano"]) - 5 * MS)
    data = _import(_file(tmp_path / "in" / "a.jsonl", built.spans), tmp_path / "s")
    held = _held(tmp_path / "s")
    assert held[built.ids["agent"]]["end_ns"] is None and held[built.ids["tool"]]["parent_id"] == built.ids["agent"]
    assert data["counts"]["spans with an end before their start"] == 1 and data["counts"]["spans Prove dropped"] == 0


def test_or_40_a_span_with_no_start_is_left_out_and_counted(tmp_path: Path) -> None:
    built = conversation(1, "c01")
    del built.by("llm2")["startTimeUnixNano"]
    data = _import(_file(tmp_path / "in" / "a.jsonl", built.spans), tmp_path / "s")
    assert built.ids["llm2"] not in _held(tmp_path / "s")
    assert data["counts"]["spans with no start"] == 1


# ---------- OR-41 ----------


@pytest.mark.parametrize("copies", [2, 3])
def test_or_41_a_span_read_more_than_once_is_stored_once(tmp_path: Path, copies: int) -> None:
    built = conversation(1, "c01")
    first = _file(tmp_path / "in" / "a.jsonl", built.spans)
    again = [_file(tmp_path / "in" / f"again-{k}.jsonl", [built.by("tool")]) for k in range(copies - 1)]
    data = _import([first, *again], tmp_path / "s")
    held = [s for row in rows(tmp_path / "s", RUN) for s in stored_spans(row)]
    assert len(held) == len(built.spans) and data["counts"]["duplicate spans"] == copies - 1
    assert data["counts"]["spans"] == len(built.spans)


# ---------- OR-42 ----------


def test_or_42_a_pending_span_is_not_stored_and_counted(tmp_path: Path) -> None:
    built = conversation(1, "c01")
    pending = span(built.trace, sid(1, 50), "agent run", EPOCH + 1 * 10_000 * MS + MS, NO_END, parent=built.ids["root"],
                   attrs={CASE_KEY: "c01", "logfire.span_type": "pending_span", "logfire.pending_parent_id": built.ids["root"]})
    data = _import(_file(tmp_path / "in" / "a.jsonl", [*built.spans, pending]), tmp_path / "s")
    assert sid(1, 50) not in _held(tmp_path / "s")
    assert data["counts"]["pending spans"] == 1 and data["counts"]["conversations"] == 1
    (rec,) = records(tmp_path / "s", RUN)
    assert rec["steps"] == 3


@pytest.mark.parametrize("version", list(VERSIONS))
def test_or_42_the_logfire_capture_holds_none(tmp_path_factory: Any, version: str) -> None:
    from otel_support import world

    assert not any(s.attrs.get("logfire.span_type") == "pending_span" for s in otlp(primary("logfire", version)))
    _, data = world(tmp_path_factory, "logfire", version)
    assert data["counts"]["pending spans"] == 0


# ---------- OR-43 ----------


def test_or_43_a_child_that_starts_before_its_parent(tmp_path: Path) -> None:
    from conftest import run_cli

    built = conversation(1, "c01")
    early = int(built.by("root")["startTimeUnixNano"]) - 7 * MS
    built.by("llm1")["startTimeUnixNano"] = str(early)
    _import(_file(tmp_path / "in" / "a.jsonl", built.spans), tmp_path / "s", "--failed", "pass", outcome="attr:eval.outcome")
    assert _held(tmp_path / "s")[built.ids["llm1"]]["start_ns"] == early
    ran = run_cli(["where", RUN, "--store", str(tmp_path / "s"), "--event", "missed", "--json", "--timings"])
    assert ran.code == 0, ran.err
    timings = json.loads(ran.out)["timings"]
    offsets = [item["offset_ns"] for c in timings["items"] for item in [*c["steps"], *(c["parents"] or [])]]
    assert offsets and min(offsets) == 0 and all(o >= 0 for o in offsets)


# ---------- OR-44 ----------

RENAMES: dict[str, tuple[dict[str, Any], dict[str, Any]]] = {
    "input and output tokens": ({"gen_ai.usage.prompt_tokens": 9, "gen_ai.usage.completion_tokens": 4},
                                {"gen_ai.usage.input_tokens": 9, "gen_ai.usage.output_tokens": 4}),
    "cache-write tokens": ({"gen_ai.usage.cache_creation.input_tokens": 3}, {"gen_ai.usage.cache_write.input_tokens": 3}),
    "cache-read tokens": ({"gen_ai.usage.cache_read_input_tokens": 2}, {"gen_ai.usage.cache_read.input_tokens": 2}),
    "reasoning tokens": ({"gen_ai.usage.reasoning_tokens": 5}, {"gen_ai.usage.reasoning.output_tokens": 5}),
    # with the call's own counts: a reasoning count is read beside them
    "OpenLLMetry reasoning tokens": ({"gen_ai.usage.output_tokens": 4, "llm.usage.reasoning_tokens": 3},
                                     {"gen_ai.usage.output_tokens": 4, "gen_ai.usage.reasoning.output_tokens": 3}),
    "provider": ({"gen_ai.system": "openai"}, {"gen_ai.provider.name": "openai"}),
    "openinference cost": ({"llm.cost.input": 0.1, "llm.cost.output": 0.2, "llm.cost.total": 0.3},
                           {"llm.cost.prompt_details.input": 0.1, "llm.cost.completion_details.output": 0.2, "llm.cost.total": 0.3}),
    "database": ({"db.system": "sqlite"}, {"db.system.name": "sqlite"}),
    "operation": ({"llm.request.type": "chat"}, {"gen_ai.operation.name": "chat"}),
}


def _signals(root: Path) -> list[dict[str, Any]]:
    out = []
    for row in rows(root, RUN):
        rec = dict(row["meta"]["trace_signals"])
        kinds = sorted((s["span_id"], s["kind"], s["tokens"] and dict(s["tokens"]), s["attrs"].get("db.system")) for s in stored_spans(row))
        out.append({**rec, "kinds": kinds})
    return out


@pytest.mark.parametrize("thing", list(RENAMES))
def test_or_44_each_renamed_spelling_gives_equal_rows(tmp_path: Path, thing: str) -> None:
    old, new = RENAMES[thing]

    def made(attrs: dict[str, Any]) -> list[dict[str, Any]]:
        built = conversation(1, "c01", tokens=None)
        for s in (built.by("llm1"), built.by("llm2")):
            keep = [a for a in s["attributes"] if a["key"] not in ("gen_ai.operation.name", "gen_ai.provider.name")]
            if thing != "operation":
                keep.append({"key": "gen_ai.operation.name", "value": {"stringValue": "chat"}})
            from otel_support import kv

            s["attributes"] = keep + kv(attrs)
        return built.spans

    _import(_file(tmp_path / "in" / "old.jsonl", made(old)), tmp_path / "old")
    _import(_file(tmp_path / "in" / "new.jsonl", made(new)), tmp_path / "new")
    assert _signals(tmp_path / "old") == _signals(tmp_path / "new")


def test_or_44_the_newer_spelling_wins_on_one_span(tmp_path: Path) -> None:
    built = conversation(1, "c01", tokens=None)
    from otel_support import kv

    for role in ("llm1", "llm2"):
        built.by(role)["attributes"] += kv({"gen_ai.usage.prompt_tokens": 50, "gen_ai.usage.completion_tokens": 50,
                                            "gen_ai.usage.input_tokens": 7, "gen_ai.usage.output_tokens": 3,
                                            "gen_ai.usage.reasoning_tokens": 40, "gen_ai.usage.reasoning.output_tokens": 1})
    _import(_file(tmp_path / "in" / "a.jsonl", built.spans), tmp_path / "s")
    (rec,) = records(tmp_path / "s", RUN)
    assert (rec["input_tokens"], rec["output_tokens"], rec["reasoning_tokens"]) == (14, 6, 2)


@pytest.mark.parametrize(("tool", "version"), PAIRS)
def test_or_44_declared_records_the_schema_urls_and_scopes(tmp_path_factory: Any, tool: str, version: str) -> None:
    from otel_support import CONVENTION, world

    _, data = world(tmp_path_factory, tool, version)
    urls, scopes = set(), set()
    for line in primary(tool, version).read_text(encoding="utf-8").splitlines():
        for rs in json.loads(line)["resourceSpans"]:
            if rs.get("schemaUrl"):
                urls.add(rs["schemaUrl"])
            for ss in rs.get("scopeSpans") or []:
                if ss.get("schemaUrl"):
                    urls.add(ss["schemaUrl"])
                scope = ss.get("scope") or {}
                scopes.add(f"{scope.get('name', '')} {scope.get('version', '')}".strip())
    declared = data["declared"]
    assert declared["schema_urls"] == sorted(urls)
    listed = sorted(scopes)
    want = listed if len(listed) <= 10 else [*listed[:10], f"and {len(listed) - 10} more"]
    assert declared["scopes"] == want
    assert CONVENTION[tool] in declared["conventions"]
    assert declared["conventions"] == [c for c in ("gen_ai", "openinference", "traceloop") if c in declared["conventions"]]


def test_or_44_a_built_file_s_schema_url_and_scope(tmp_path: Path) -> None:
    built = conversation(1, "c01")
    data = _import(_file(tmp_path / "in" / "a.jsonl", built.spans, schema_url="https://opentelemetry.io/schemas/1.37.0"), tmp_path / "s")
    assert data["declared"]["schema_urls"] == ["https://opentelemetry.io/schemas/1.37.0"]
    assert data["declared"]["scopes"] == ["app.instrumentation 1.0"]


# ---------- OR-45 ----------


def _frames(root: Path) -> bytes:
    df = frame(root, RUN)
    return b"\n".join(sorted(canonical([r["config"], r["config_hash"], r["seed"], r["replicate_index"], r["outcome"], r["t"], r["error"],
                                         r["meta"]]) for r in df.to_dict("records")))


def _said(data: dict[str, Any], root: Path) -> dict[str, Any]:
    out = json.loads(json.dumps(data).replace(str(root), "<STORE>"))
    out["files"] = sorted(out["files"], key=lambda f: f["name"])
    return out


@pytest.mark.parametrize("tool", ["datadog", "strands", "crewai"])
def test_or_45_two_imports_in_any_order_give_the_same_frames(tmp_path: Path, tool: str) -> None:
    files = [primary(tool, "old"), OTEL / tool / "old-logs.jsonl"] if (OTEL / tool / "old-logs.jsonl").is_file() else [primary(tool, "old")]
    a = _import(files, tmp_path / "a")
    lines = primary(tool, "old").read_text(encoding="utf-8").splitlines()
    rng = random.Random(3)
    docs = [json.loads(line) for line in lines]
    for doc in docs:
        for rs in doc["resourceSpans"]:
            for ss in rs["scopeSpans"]:
                rng.shuffle(ss["spans"])
    rng.shuffle(docs)
    moved = write_jsonl(tmp_path / "in" / "old.jsonl", *docs)
    b = _import([*files[1:], moved], tmp_path / "b")
    assert _frames(tmp_path / "a") == _frames(tmp_path / "b")
    sa, sb = _said(a, tmp_path / "a"), _said(b, tmp_path / "b")
    assert {k: v for k, v in sa.items() if k != "files"} == {k: v for k, v in sb.items() if k != "files"}
    assert sorted(f["sha256"] for f in sa["files"]) != [] and len(sa["files"]) == len(sb["files"])


def test_or_45_duplicates_resolve_the_same_way_in_any_order(tmp_path: Path) -> None:
    built = conversation(1, "c01")
    tool = built.by("tool")
    no_end = {**tool, "endTimeUnixNano": None}
    other = {**tool, "attributes": [*tool["attributes"], {"key": "gen_ai.tool.type", "value": {"stringValue": "function"}}]}
    rest = [s for s in built.spans if s is not tool]
    orders = [[tool, no_end, other], [other, no_end, tool], [no_end, other, tool]]
    held = []
    for k, order in enumerate(orders):
        path = write_jsonl(tmp_path / "in" / f"{k}.jsonl", *(request(batch([s], {"service.name": "app", "service.version": "1.0.0"}))
                                                           for s in [*rest, *order]))
        data = _import(path, tmp_path / f"s{k}")
        assert data["counts"]["duplicate spans"] == 2
        held.append(_frames(tmp_path / f"s{k}"))
        stored = _held(tmp_path / f"s{k}")[built.ids["tool"]]
        assert stored["end_ns"] is not None, "the copy with an end is kept over the one without"
    assert held[0] == held[1] == held[2]
