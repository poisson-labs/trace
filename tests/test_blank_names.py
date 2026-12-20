"""A name attribute that is empty or only spaces names nothing, in every reader.

``import otel`` and the Prove store reader give one span one name (``docs/integrations/otel.md``,
"Step names"), so a blank ``tool.name``, ``gen_ai.tool.name``, agent's name or graph node is
passed over by both. Prove stores a tool span under its ``gen_ai.tool.name`` wherever that is not
empty, spaces among them, so a span whose ``gen_ai.tool.name`` is only spaces is stored under no
name: its call is ``tool`` and its step takes the next name at or above it.

The readers of LangSmith's runs, Braintrust's spans and Weave's calls name a tool call that has no
name ``tool``; a name of only spaces is no name there either, and is stored blank.

Each case is held to the answer the table gives, not only to the other reader.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from poisson_prove.store import Store
from poisson_prove.trace import from_otel

import braintrust_support as bt
import langsmith_support as ls
import weave_support as wv
from conftest import CELL_A, CELL_B, Row, build_store, run_cli, where
from otel_support import MS, batch, jsonl, otel_argv, request, sid, span, tid, write

OI = "openinference.span.kind"
SPACES = ("  ", "\t ")
BLANK = ("", *SPACES)
T0 = 1_780_000_000_000 * MS

#: A span's kind, its own name and its name attributes; the names its tool calls have, and its
#: step's label under ``--by step``.
Case = tuple[str, str, dict[str, str], list[str], str]


def _cases() -> dict[str, Case]:
    out: dict[str, Case] = {}
    for blank in BLANK:
        said = repr(blank)
        out[f"tool.name {said}"] = ("TOOL", "search", {"tool.name": blank}, ["search"], "search")
        out[f"tool.name after gen_ai.tool.name {said}"] = (
            "TOOL", "span", {"gen_ai.tool.name": blank, "tool.name": "lookup"}, ["lookup"], "lookup")
        out[f"gen_ai.tool.name before tool.name {said}"] = (
            "TOOL", "span", {"gen_ai.tool.name": "lookup", "tool.name": blank}, ["lookup"], "lookup")
        for key in ("agent.name", "gen_ai.agent.name", "graph.node.id"):
            out[f"{key} {said}"] = ("AGENT", "step", {key: blank}, [], "unnamed")
        out[f"agent.name after two {said}"] = (
            "AGENT", "step", {"graph.node.id": blank, "gen_ai.agent.name": blank, "agent.name": "Ann"}, [], "Ann")
        for key in ("graph.node.name", "poisson_prove.step_name"):
            out[f"agent.name after {key} {said}"] = ("AGENT", "step", {key: blank, "agent.name": "Ann"}, [], "Ann")
        out[f"traceloop.entity.name {said}"] = (
            "TOOL", "search", {"traceloop.span.kind": "tool", "traceloop.entity.name": blank}, ["search"], "search")
    # an empty gen_ai.tool.name leaves the span its own name, a handoff's among them
    out["gen_ai.tool.name ''"] = ("TOOL", "search", {"gen_ai.tool.name": ""}, ["search"], "search")
    out["a handoff with gen_ai.tool.name ''"] = ("TOOL", "handoff to Bob", {"gen_ai.tool.name": ""}, [], "unnamed")
    # one of only spaces takes the place of the span's own name, and names nothing
    for blank in SPACES:
        out[f"gen_ai.tool.name {blank!r}"] = ("TOOL", "search", {"gen_ai.tool.name": blank}, ["tool"], "unnamed")
        out[f"gen_ai.tool.name {blank!r} and a model"] = (
            "TOOL", "search", {"gen_ai.tool.name": blank, "gen_ai.request.model": "gpt-5"}, ["tool"], "unnamed")
        out[f"a handoff's name with gen_ai.tool.name {blank!r}"] = (
            "TOOL", "handoff", {"gen_ai.tool.name": blank}, ["tool"], "unnamed")
    return out


CASES = _cases()


def _payload(case: Case, n: int, failed: bool) -> dict[str, Any]:
    kind, name, attrs, _, _ = case
    return request(batch([
        span(tid(n), sid(n, 1), name, T0 + n * MS, T0 + n * MS + 5, attrs={OI: kind, **attrs},
             status="error" if failed else "ok"),
    ]))


def _labels(root: Path, event: str) -> list[str]:
    found = where(root, "r", (event,), "--by", "step", "--json")
    assert found.code == 0, found.text
    return [c["cause"] for c in found.json()["causes"]]


def _imported(tmp_path: Path, case: Case) -> Path:
    """The span as ``import otel`` stores it: four conversations of it, two of them failed."""
    path = write(tmp_path / "otel.jsonl", jsonl(*(_payload(case, n, n % 2 == 1) for n in range(1, 5))))
    root = tmp_path / "imported"
    got = run_cli(["import", *otel_argv(path, root, "r", case="none", outcome="status")])
    assert got.code == 0, got.err
    return root


def _captured(tmp_path: Path, case: Case) -> Path:
    """The same span as Prove's capture stores it, in a run whose every try failed on it."""
    spans = list(from_otel(_payload(case, 1, True)).spans)
    root = tmp_path / "captured"
    build_store(root, "r", [Row(c, "fail", spans, replicate_index=i) for c in (CELL_A, CELL_B) for i in range(3)])
    return root


def _recorded(root: Path) -> list[list[str]]:
    """The tool calls' names as ``import otel`` recorded them in each row."""
    frame = Store(root).read("r", meta=True, trace="none")
    return [[c["name"] for c in meta["trace_signals"].get("tool_calls") or ()] for meta in frame["meta"]]


def _read(root: Path, event: str) -> list[list[str]]:
    """The tool calls' names as the Prove store reader gives them."""
    from poisson_trace.ingest.prove import read_rows

    return [[c.name for c in row.tool_calls or ()] for row in read_rows(root, "r", (event,))]


@pytest.mark.parametrize("label", list(CASES))
def test_import_otel_passes_over_a_blank_name(tmp_path: Path, label: str) -> None:
    case = CASES[label]
    root = _imported(tmp_path, case)
    assert _recorded(root) == [case[3]] * 4
    assert _read(root, "missed") == [case[3]] * 4
    assert _labels(root, "missed") == [case[4]]


@pytest.mark.parametrize("label", list(CASES))
def test_a_prove_run_passes_over_a_blank_name(tmp_path: Path, label: str) -> None:
    case = CASES[label]
    root = _captured(tmp_path, case)
    assert _read(root, "fail") == [case[3]] * 6
    assert _labels(root, "fail") == [case[4]]


@pytest.mark.parametrize("blank", BLANK)
@pytest.mark.parametrize("key", ["tool.name", "gen_ai.tool.name"])
def test_openllmetrys_entity_name_stands_for_a_blank_tool_name(tmp_path: Path, key: str, blank: str) -> None:
    """The row's tool call and the step's label are one name."""
    attrs = {key: blank, "traceloop.span.kind": "tool", "traceloop.entity.name": "lookup"}
    root = _imported(tmp_path, ("TOOL", "lookup.tool", attrs, [], ""))
    assert _recorded(root) == _read(root, "missed") == [["lookup"]] * 4
    assert _labels(root, "missed") == ["lookup"]


def test_no_digest_of_spaces_is_stored(tmp_path: Path) -> None:
    attrs = {"tool.name": "  ", "gen_ai.tool.name": " \n" * 60, "agent.name": "\t"}
    root = _imported(tmp_path, ("TOOL", "search", attrs, [], ""))
    frame = Store(root).read("r", meta=False, trace="envelope")
    for held in frame["trace"]:
        for one in held["spans"]:
            assert "sha256:" not in json.dumps([one["name"], one["attrs"]])
            assert len(one["name"]) <= 1


def test_a_name_with_spaces_around_letters_is_still_its_digest(tmp_path: Path) -> None:
    import hashlib

    digest = "sha256:" + hashlib.sha256(b" lookup ").hexdigest()[:16]
    for key in ("tool.name", "gen_ai.tool.name"):
        here = tmp_path / key
        here.mkdir()
        root = _imported(here, ("TOOL", "span", {key: " lookup "}, [], ""))
        assert _recorded(root) == [[digest]] * 4
        assert _labels(root, "missed") == [digest]


# ---------- LangSmith, Braintrust and Weave ----------


def _langsmith(tmp: Path, kind: str, blank: str) -> tuple[dict[str, Any], Path]:
    def edit(rows: list[dict[str, Any]]) -> None:
        for row in rows:
            if row.get("run_type") == "tool":
                row["name"] = blank

    source = ls.export("baseline", kind)[0]
    ls.imported(ls.by_status(ls.write_rows(tmp / f"edited{source.suffix}", source, edit), tmp / "st", "r"))
    return ls.recs(tmp / "st", "r"), tmp / "st"


def _braintrust(tmp: Path, kind: str, blank: str) -> tuple[dict[str, Any], Path]:
    def edit(rows: list[dict[str, Any]]) -> None:
        for row in rows:
            if row["span_attributes"].get("type") == "tool":
                row["span_attributes"]["name"] = blank

    source = bt.export("baseline", kind)[0]
    bt.imported(bt.by_error(bt.write_rows(tmp / "edited.json", source, edit), tmp / "st", "r"))
    return bt.recs(tmp / "st", "r"), tmp / "st"


def _weave(tmp: Path, kind: str, blank: str) -> tuple[dict[str, Any], Path]:
    def edit(calls: list[dict[str, Any]]) -> None:
        for call in calls:
            if wv.op(call) in ("check_stock", "find_policy"):
                head, _, digest = str(call["op_name"]).rpartition(":")
                call["op_name"] = f"{head.rsplit('/', 1)[0]}/{blank}:{digest}"
                call["attributes"] = {"weave": {"kind": "tool"}}

    path = wv.edited(tmp, "baseline", kind, edit)
    wv.imported(wv.by_status(path, tmp / "st", "r", *wv.picked("baseline", kind)))
    return wv.recs(tmp / "st", "r"), tmp / "st"


VENDORS: dict[str, tuple[Callable[[Path, str, str], tuple[dict[str, Any], Path]], str]] = {
    "langsmith v1": (_langsmith, "v1"),
    "langsmith v2": (_langsmith, "v2"),
    "langsmith cli-runs": (_langsmith, "cli-runs"),
    "braintrust": (_braintrust, "fetch"),
    "weave": (_weave, "pull"),
}


@pytest.mark.parametrize("blank", BLANK)
@pytest.mark.parametrize("vendor", list(VENDORS))
def test_a_tool_run_with_a_blank_name_is_named_tool(tmp_path: Path, vendor: str, blank: str) -> None:
    make, kind = VENDORS[vendor]
    recorded, root = make(tmp_path, kind, blank)
    names = [c["name"] for rec in recorded.values() for c in rec.get("tool_calls") or ()]
    assert names and set(names) == {"tool"}
    frame = Store(root).read("r", meta=False, trace="envelope")
    tools = [s["name"] for held in frame["trace"] for s in held["spans"] if s["kind"] == "tool"]
    assert tools and set(tools) == {""}
