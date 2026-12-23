"""Every reader that sums a conversation's tokens over its model calls sums them by one rule.

A call's total is the one it recorded, else its own tokens in and out added. Each of in, out and
total is known for the conversation only when every call that records tokens has it, and is never
zero for one left out. ``import otel`` counted so; LangSmith, Braintrust and Weave dropped the
total a call's own two sides give, and Inspect summed the calls that recorded a count and stored
the part as the whole.

One conversation of the same calls is written as each tool writes it, and read by its reader."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import weave_support as wv
from conversation_support import imported_records
from three_tools_support import in_argv, sample_of, write_in
from three_tools_support import imported as three_imported
from three_tools_support import recs as three_recs

from poisson_trace.ingest.rows import summed_tokens

NOT = None
SIDES = ("input_tokens", "output_tokens", "total_tokens")
Call = tuple[int | None, int | None, int | None]
#: The calls of one conversation, each (in, out, total), and the conversation's three figures.
CASES: dict[str, tuple[list[Call], Call]] = {
    "a total alone, and two sides": ([(NOT, NOT, 89), (100, 5, NOT)], (NOT, NOT, 194)),
    "a total of its own, and two sides": ([(86, 3, 95), (100, 5, NOT)], (186, 8, 200)),
    "two sides, and a total of its own": ([(100, 5, NOT), (86, 3, 95)], (186, 8, 200)),
    "two sides each": ([(86, 3, NOT), (100, 5, NOT)], (186, 8, 194)),
    "a side left out": ([(80, 10, 90), (40, NOT, NOT)], (120, NOT, NOT)),
    "a side left out beside a total": ([(80, 10, 90), (40, NOT, 47)], (120, NOT, 137)),
    "every count": ([(80, 10, 90), (40, 5, 45)], (120, 15, 135)),
    "a call that records none": ([(80, 10, NOT), (NOT, NOT, NOT)], (80, 10, 90)),
    "none at all": ([(NOT, NOT, NOT), (NOT, NOT, NOT)], (NOT, NOT, NOT)),
    "zeros": ([(0, 0, NOT), (7, 0, 7)], (7, 0, 7)),
}


def _named(call: Call, names: tuple[str, str, str]) -> dict[str, int]:
    return {name: n for name, n in zip(names, call, strict=True) if n is not None}


def _lines(path: Path, rows: list[dict[str, Any]]) -> Path:
    path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    return path


def _three(rec: dict[str, Any]) -> Call:
    return rec["input_tokens"], rec["output_tokens"], rec["total_tokens"]


def _otel(tmp: Path, calls: list[Call]) -> dict[str, Any]:
    def span(at: int, parent: int | None, attrs: dict[str, Any]) -> dict[str, Any]:
        held = [{"key": k, "value": {"intValue": str(v)} if isinstance(v, int) else {"stringValue": v}}
                for k, v in attrs.items()]
        return {"traceId": "a" * 32, "spanId": f"{at + 1:016x}", "name": "span", "attributes": held,
                **({} if parent is None else {"parentSpanId": f"{parent + 1:016x}"}),
                "startTimeUnixNano": str(1000 + at), "endTimeUnixNano": str(9000 + at)}

    names = ("gen_ai.usage.input_tokens", "gen_ai.usage.output_tokens", "gen_ai.usage.total_tokens")
    spans = [span(0, None, {}), *(span(i, 0, {"gen_ai.operation.name": "chat", **_named(call, names)})
                                  for i, call in enumerate(calls, 1))]
    path = tmp / "otel.json"
    path.write_text(json.dumps({"resourceSpans": [{"scopeSpans": [{"spans": spans}]}]}), encoding="utf-8")
    (rec,) = imported_records(tmp / "otel", "otel", [path],
                              ["--episode-from", "trace", "--case-from", "none", "--outcome-from", "status"])
    return rec


def _langsmith(tmp: Path, calls: list[Call]) -> dict[str, Any]:
    def run(at: int, **more: Any) -> dict[str, Any]:
        return {"id": f"r{at}", "trace_id": "r0", "parent_run_id": "r0" if at else None, "dotted_order": f"r{at}",
                "name": "run", "run_type": "llm" if at else "chain", "status": "success", "error": None,
                "start_time": f"2026-09-01T00:00:0{at}", "end_time": "2026-09-01T00:00:09", "inputs": {},
                "outputs": {}, "extra": {"metadata": {}}, **more}

    names = ("prompt_tokens", "completion_tokens", "total_tokens")
    path = _lines(tmp / "ls.jsonl", [run(0), *(run(i, **_named(call, names)) for i, call in enumerate(calls, 1))])
    (rec,) = imported_records(tmp / "ls", "langsmith", [path], ["--case-from", "none", "--outcome-from", "status"])
    return rec


def _braintrust(tmp: Path, calls: list[Call]) -> dict[str, Any]:
    def event(at: int, metrics: dict[str, Any]) -> dict[str, Any]:
        return {"id": f"e{at}", "span_id": f"e{at}", "root_span_id": "e0", "is_root": not at,
                "span_parents": ["e0"] if at else None, "created": "2026-09-01T00:00:00Z", "experiment_id": "e",
                "input": None if at else {"q": 1}, "output": None, "error": None, "metadata": {}, "scores": {},
                "metrics": {"start": 1.0 + at, "end": 9.0, **metrics},
                "span_attributes": {"name": "span", "type": "llm" if at else "eval"}}

    names = ("prompt_tokens", "completion_tokens", "tokens")
    path = _lines(tmp / "bt.jsonl", [event(0, {}), *(event(i, _named(call, names)) for i, call in enumerate(calls, 1))])
    (rec,) = imported_records(tmp / "bt", "braintrust", [path], ["--case-from", "input", "--outcome-from", "error"])
    return rec


def _weave(tmp: Path, calls: list[Call]) -> dict[str, Any]:
    names = ("prompt_tokens", "completion_tokens", "total_tokens")

    def edit(rows: list[dict[str, Any]]) -> None:
        row = wv.rows_by_case(rows, "candidate")["c02"]
        row["summary"]["usage"] = {f"model-{i}": {"requests": 1, **_named(call, names)} for i, call in enumerate(calls)}

    path = wv.edited(tmp, "candidate", "pull", edit)
    wv.imported(wv.by_status(path, tmp / "wv", "r"))
    return wv.recs(tmp / "wv", "r")["c02"]


def _inspect(tmp: Path, calls: list[Call]) -> dict[str, Any]:
    def edit(doc: dict[str, Any]) -> None:
        sample_of(doc, "q1", 1)["model_usage"] = {f"model/{i}": _named(call, SIDES) for i, call in enumerate(calls)}  # type: ignore[arg-type]

    path = write_in(tmp / "inspect.json", edit)
    three_imported(in_argv(path, tmp / "in", "r"))
    return next(r for r in three_recs(tmp / "in", "r") if (r["case"], r["repeat"]) == ("q1", 0))


READERS: dict[str, Callable[[Path, list[Call]], dict[str, Any]]] = {
    "otel": _otel, "langsmith": _langsmith, "braintrust": _braintrust, "weave": _weave, "inspect": _inspect}


@pytest.mark.parametrize("case", list(CASES))
@pytest.mark.parametrize("reader", list(READERS))
def test_the_same_calls_give_the_same_tokens(tmp_path: Path, reader: str, case: str) -> None:
    calls, wanted = CASES[case]
    assert _three(READERS[reader](tmp_path, calls)) == wanted


@pytest.mark.parametrize("reader", ["otel", "weave", "inspect"])
def test_cached_tokens_are_read_from_the_calls_read_for_tokens(tmp_path: Path, reader: str) -> None:
    """Cached tokens are a part of the tokens in that some calls do not break out: they are summed
    over the calls that record in, out or total, and a call with cached tokens alone is not read
    for tokens."""
    if reader == "weave":
        def edit(rows: list[dict[str, Any]]) -> None:
            wv.rows_by_case(rows, "candidate")["c02"]["summary"]["usage"] = {
                "a": {"prompt_tokens": 80, "completion_tokens": 10, "prompt_tokens_details": {"cached_tokens": 3}},
                "b": {"prompt_tokens_details": {"cached_tokens": 4}}}

        path = wv.edited(tmp_path, "candidate", "pull", edit)
        wv.imported(wv.by_status(path, tmp_path / "st", "r"))
        rec = wv.recs(tmp_path / "st", "r")["c02"]
    elif reader == "inspect":
        def change(doc: dict[str, Any]) -> None:
            sample_of(doc, "q1", 1)["model_usage"] = {
                "a": {"input_tokens": 80, "output_tokens": 10, "input_tokens_cache_read": 3},
                "b": {"input_tokens_cache_read": 4}}

        three_imported(in_argv(write_in(tmp_path / "i.json", change), tmp_path / "st", "r"))
        rec = next(r for r in three_recs(tmp_path / "st", "r") if (r["case"], r["repeat"]) == ("q1", 0))
    else:
        def attr(key: str, value: Any) -> dict[str, Any]:
            return {"key": key, "value": {"intValue": str(value)} if isinstance(value, int) else {"stringValue": value}}

        calls = [[("gen_ai.usage.input_tokens", 80), ("gen_ai.usage.output_tokens", 10),
                  ("gen_ai.usage.cache_read.input_tokens", 3)], [("gen_ai.usage.cache_read.input_tokens", 4)]]
        spans = [{"traceId": "a" * 32, "spanId": "0" * 15 + "1", "name": "root", "startTimeUnixNano": "1000",
                  "endTimeUnixNano": "9000", "attributes": []}]
        spans += [{"traceId": "a" * 32, "spanId": "0" * 15 + str(i), "parentSpanId": "0" * 15 + "1", "name": "chat",
                   "startTimeUnixNano": str(1000 + i), "endTimeUnixNano": "8000",
                   "attributes": [attr("gen_ai.operation.name", "chat"), *(attr(*pair) for pair in call)]}
                  for i, call in enumerate(calls, 2)]
        path = tmp_path / "o.json"
        path.write_text(json.dumps({"resourceSpans": [{"scopeSpans": [{"spans": spans}]}]}), encoding="utf-8")
        (rec,) = imported_records(tmp_path / "o", "otel", [path],
                                  ["--episode-from", "trace", "--case-from", "none", "--outcome-from", "status"])
    assert (*_three(rec), rec["cached_tokens"]) == (80, 10, 90, 3)


@pytest.mark.parametrize("case", list(CASES))
def test_the_rule_itself(case: str) -> None:
    calls, wanted = CASES[case]
    summed = summed_tokens(dict(zip(SIDES, call, strict=True)) for call in calls)
    assert summed == (None if wanted == (NOT, NOT, NOT) else dict(zip(SIDES, wanted, strict=True)))
