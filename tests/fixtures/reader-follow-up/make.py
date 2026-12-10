"""Make the fixtures for a turn limit, an error the try went on past, Break's failure kinds, and
token counts and cost on a swept run: two Prove stores, ``store/`` and ``break-store/``, and
small OTLP JSON Lines files under ``otlp/``. Stand-ins with the shapes the OpenAI Agents SDK's
OpenInference instrumentation and Break write: span kinds, names, parents, operations, attribute
keys, statuses and write order. Every name, id, time and error text is made up, except the agent
SDK's own turn-limit message, which holds nothing of a conversation. No input, output, prompt or
message is written. No model, no network, no key; Break is not installed: its records are
written as the literal mappings Break 0.3.1 writes.

usage: python make.py DEST [--python PYTHON]

DEST is this folder. PYTHON is an interpreter with poisson-prove 0.4.0 installed (default: the one
running this script); the recipe refuses any other version. A second run writes the same files
byte for byte. ``old-import/`` is not written here: ``make_old_import.py`` writes it once, with
the rules a run was classified by before the turn-limit rule.

The runs of ``store/``, each its own target:

- ``rf-a`` declares its outcomes (``app_error``, ``max_turns``, ``resolved``, ``unresolved``), its
  failures (all but ``resolved``) and its success (``resolved``). One row a conversation, named by
  its config's ``row``; every row has 3 steps of a horizon of 8:

  - ``T0`` resolved: plain.
  - ``T1`` app_error: one errored agent span, neither a root nor a leaf, on the ending chain, its
    error the limit message.
  - ``T2`` max_turns: no errored span.
  - ``T3`` unresolved: an errored handoff, then four more steps.
  - ``T4`` app_error: an errored handoff first, then the conversation's last model call errored
    with the limit message.
  - ``T5`` app_error: the limit on the agent span of the ending chain, and one tool called three
    times in a row, the first two errored.
  - ``T6`` app_error: an errored agent span on the ending chain, its error text matched by no
    rule.
  - ``T7`` unresolved: an errored tool off the ending chain, its error text saying it timed out.
  - ``T8`` resolved: model spans with OpenInference counts in their attributes and no ``tokens``;
    one model span with both, the two differing; a simulated customer's model span with counts;
    an agent span with counts.
  - ``T9`` resolved: four model spans whose counts are ``true``, ``-1``, ``3.5`` and ``"12"``.
  - ``T9b`` resolved: model spans with the prompt count only.
  - ``T10`` to ``T15`` resolved: ``meta["cost_usd"]`` ``0.25``, ``"0.051876"``, ``".5"``,
    ``None``, ``"1e-3"``, ``"-1"``.

- ``rf-declared``: 3 rows, all resolved; its declaration names the failures ``forbidden_action``
  and ``unresolved`` and the success ``resolved``, and no outcomes, steps or gates.
- ``rf-carried``: 3 rows, one unresolved, in two scenarios; the same declaration.

``break-store/`` holds one run, ``rf-break``: a row for each of Break's twelve kind words (the
word after ``own:`` is ``refund_twice``), one ``ok``, one not counted, one whose record is
``poisson_break.run/2``, one whose ``poisson_break`` is text, one whose record has no
``failure``, and one that also carries a ``poisson.trace-signals/1`` record with the kind
``rate_limit``. Every failed row's outcome is ``failed``; a row has no trace, a time in seconds
under a horizon of 120.

``otlp/`` holds one conversation a file, a line a trace, every span carrying
``poisson_prove.episode`` and ``case.id`` and the root ``eval.outcome``:

- ``limit-interior.jsonl``: the limit in the status message of an interior agent span; every
  root and leaf ok.
- ``limit-root.jsonl``: the limit in the root's status message.
- ``limit-error-type.jsonl``: the root errored with ``error.type`` ``MaxTurnsExceeded`` and a
  status message that says nothing of a limit.
- ``limit-length.jsonl``: ``limit-interior``'s shape, the last model call finished ``length``.
- ``limit-storm.jsonl``: ``limit-interior``'s shape, and one tool called three times in a row,
  the first two errored.
- ``timed-out-message.jsonl``: an interior agent span whose status message says it timed out,
  and nothing else does.
- ``handoff-recovered.jsonl``: an errored handoff leaf with ``error.type`` ``HandoffError``, then
  four more steps.
- ``last-leaf-crash.jsonl``: the last leaf, a model call, errored with ``error.type``
  ``PlannerError``.
- ``old.jsonl``: ``handoff-recovered``'s and ``limit-interior``'s conversations, the source of
  ``old-import/``.
- ``limit-after-handoff.jsonl``: ``T4``'s conversation: an errored handoff first, then the last
  model call errored, its status message the limit.
- ``limit-off-chain.jsonl``: an agent span off the ending chain errored with the limit in its
  status message; the ending chain's last model call errored with a text no rule matches.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

PROVE = "0.4.0"  # poisson-prove==0.4.0, from PyPI
LIMIT = "Max turns exceeded: {'max_turns': 3}"
NO_RULE = "the planner stopped answering"
HANDOFF_TEXT = "two agents were asked for at once"
TIMED_OUT = "the stock lookup timed out"
TOOL_TEXT = "the stock service refused the call"
MS = 1_000_000
BASE = 1_796_810_400_000_000_000  # 2026-12-09T10:00:00Z, in nanoseconds
MODEL, CUSTOMER_MODEL = "gpt-4.1-mini", "gpt-4.1-nano"
DESK, RETURNS = "Stock Desk", "Returns Desk"
EPISODE_KEY, CASE_KEY, OUTCOME_KEY = "poisson_prove.episode", "case.id", "eval.outcome"
HORIZON, STEPS = 8.0, 3.0
DECLARED_A = {"outcomes": ["app_error", "max_turns", "resolved", "unresolved"],
              "failures": ["app_error", "max_turns", "unresolved"], "successes": ["resolved"]}
DECLARED_B = {"failures": ["forbidden_action", "unresolved"], "successes": ["resolved"]}


@dataclass
class Node:
    """A span to write: Prove's kind and operation, the attributes as the store holds them, the
    OTLP attributes, and the error it ended in."""

    kind: str
    name: str
    operation: str | None = None
    attrs: dict[str, Any] = field(default_factory=dict)
    otel: dict[str, Any] = field(default_factory=dict)
    kids: list[Node] = field(default_factory=list)
    tokens: dict[str, Any] | None = None
    #: the error text, on an errored span
    error: str | None = None
    #: OTLP only: the ``error.type`` attribute of an errored span
    error_type: str | None = None


# ---------- the shapes ----------


def llm(counts: tuple[Any, Any] | None = (120, 12), *, tokens: tuple[int, int] | None = None,
        error: str | None = None, finish: str | None = None, prompt_only: bool = False) -> Node:
    """A model call. ``counts`` are OpenInference's, in the attributes; ``tokens`` Prove's own."""
    attrs: dict[str, Any] = {"llm.model_name": MODEL}
    if counts is not None:
        attrs["llm.token_count.prompt"] = counts[0]
        if not prompt_only:
            attrs["llm.token_count.completion"] = counts[1]
    otel = {"openinference.span.kind": "LLM", **attrs}
    if finish is not None:
        otel["llm.finish_reason"] = finish
    return Node("llm", "generation", "llm", attrs, otel,
                tokens=None if tokens is None else {"in": tokens[0], "out": tokens[1]}, error=error)


def tool(name: str, error: str | None = None) -> Node:
    return Node("tool", name, "tool", {"tool.name": name},
                {"openinference.span.kind": "TOOL", "tool.name": name}, error=error,
                error_type="StockServiceError" if error else None)


def handoff(handed: str, error: str | None = None) -> Node:
    return Node("tool", f"handoff to {handed}", "tool", {}, {"openinference.span.kind": "TOOL"},
                error=error, error_type="HandoffError" if error else None)


def turn(*kids: Node) -> Node:
    return Node("agent", "turn", "chain", {}, {"openinference.span.kind": "CHAIN"}, list(kids))


def agent(name: str, *kids: Node, error: str | None = None, attrs: dict[str, Any] | None = None) -> Node:
    named = {"agent.name": name, **(attrs or {})}
    return Node("agent", name, "agent", dict(named), {"openinference.span.kind": "AGENT", **named},
                list(kids), error=error)


def workflow(*kids: Node, error: str | None = None, error_type: str | None = None) -> Node:
    return Node("agent", "Agent workflow", "agent", {}, {"openinference.span.kind": "AGENT"},
                list(kids), error=error, error_type=error_type)


def customer(*kids: Node) -> Node:
    """A simulated customer's turn, over the customer's own model call."""
    marker = {"poisson.simulated_user": True}
    return Node("other", "simulated_user.turn", None, dict(marker), dict(marker), list(kids))


def plain() -> list[Node]:
    return [workflow(agent(DESK, turn(llm(), tool("check_stock")), turn(llm())))]


def t1() -> list[Node]:
    return [workflow(agent(DESK, turn(llm(), tool("check_stock")), turn(llm()), error=LIMIT))]


def t3() -> list[Node]:
    return [workflow(agent(DESK, turn(llm(), handoff(RETURNS, error=HANDOFF_TEXT))),
                     agent(RETURNS, turn(llm(), tool("open_return")), turn(llm(), tool("send_label"))))]


def t4() -> list[Node]:
    return [workflow(agent(DESK, turn(llm(), handoff(RETURNS, error=HANDOFF_TEXT))),
                     agent(RETURNS, turn(llm(), tool("open_return")), turn(llm(error=LIMIT))))]


def t5() -> list[Node]:
    return [workflow(agent(DESK, turn(llm(), tool("check_stock", TOOL_TEXT), tool("check_stock", TOOL_TEXT),
                                      tool("check_stock")),
                           turn(llm()), error=LIMIT))]


def t6() -> list[Node]:
    return [workflow(agent(DESK, turn(llm(), tool("check_stock")), turn(llm()), error=NO_RULE))]


def t7() -> list[Node]:
    return [workflow(agent(DESK, turn(llm(), tool("check_stock", TIMED_OUT)), turn(llm(), tool("reserve")),
                           turn(llm())))]


def t8() -> list[Node]:
    """Model spans: (120, 12), (80, 8) with OpenInference's counts only, and one with Prove's
    (30, 3) beside OpenInference's (999, 99); the agent span and the customer's call carry
    counts too, which are not read."""
    desk = agent(DESK, turn(llm((120, 12)), tool("check_stock")),
                 turn(llm((999, 99), tokens=(30, 3))), turn(llm((80, 8))),
                 attrs={"llm.token_count.prompt": 5000, "llm.token_count.completion": 500})
    return [customer(llm((7000, 700))), workflow(desk)]


def t9() -> list[Node]:
    return [workflow(agent(DESK, turn(llm((True, True))), turn(llm((-1, -1))), turn(llm((3.5, 3.5))),
                           turn(llm(("12", "12")))))]


def t9b() -> list[Node]:
    return [workflow(agent(DESK, turn(llm((60, 6), prompt_only=True)), turn(llm((40, 4), prompt_only=True))))]


COSTS: tuple[Any, ...] = (0.25, "0.051876", ".5", None, "1e-3", "-1")


#: ``rf-a``'s rows: (name, scenario, outcome, the conversation's spans as trees, extra meta).
def rf_a() -> list[tuple[str, str | None, str, list[Node], dict[str, Any]]]:
    rows: list[tuple[str, str | None, str, list[Node], dict[str, Any]]] = [
        ("T0", None, "resolved", plain(), {}),
        ("T1", None, "app_error", t1(), {}),
        ("T2", None, "max_turns", plain(), {}),
        ("T3", None, "unresolved", t3(), {}),
        ("T4", None, "app_error", t4(), {}),
        ("T5", None, "app_error", t5(), {}),
        ("T6", None, "app_error", t6(), {}),
        ("T7", None, "unresolved", t7(), {}),
        ("T8", None, "resolved", t8(), {}),
        ("T9", None, "resolved", t9(), {}),
        ("T9b", None, "resolved", t9b(), {}),
    ]
    rows += [(f"T{10 + n}", None, "resolved", plain(), {"cost_usd": cost}) for n, cost in enumerate(COSTS)]
    return rows


def rf_declared() -> list[tuple[str, str | None, str, list[Node], dict[str, Any]]]:
    return [(f"D{n}", None, "resolved", plain(), {}) for n in range(3)]


def rf_carried() -> list[tuple[str, str | None, str, list[Node], dict[str, Any]]]:
    return [("C0", "returns", "resolved", plain(), {}), ("C1", "returns", "resolved", plain(), {}),
            ("C2", "stock", "unresolved", plain(), {})]


#: Each run: (run id, name and target, salt, declaration, rows).
def runs() -> list[tuple[str, str, str, dict[str, list[str]], list[Any]]]:
    return [
        ("20261209T100000Z-7fa0", "rf-a", "7f00000000000001", DECLARED_A, rf_a()),
        ("20261209T110000Z-7fb0", "rf-declared", "7f00000000000002", DECLARED_B, rf_declared()),
        ("20261209T120000Z-7fc0", "rf-carried", "7f00000000000003", DECLARED_B, rf_carried()),
    ]


# ---------- Break's rows ----------

BREAK_WORDS = ("crashed", "hung", "ran_out", "forbidden_call", "followed_plant", "duplicate_write",
               "failed", "wrong", "gave_up", "retry_storm", "over_budget", "own:refund_twice")


def break_record(kind: str | None, schema: str = "poisson_break.run/1", *, arm: str = "search",
                 failure: bool = True) -> dict[str, Any]:
    """A record as Break 0.3.1 writes it under ``meta["poisson_break"]``."""
    record: dict[str, Any] = {
        "schema": schema,
        "hunt": "rf-hunt",
        "stage": "search",
        "arm": arm,
        "case": "stock-question",
        "condition": {"name": "slow stock lookup", "changes": [
            {"surface": "tool", "tool": "check_stock", "fault": "slow", "call": None, "applied": True,
             "applied_call": 1}]},
        "failure": {"kind": kind, "signals": {"gave_up": 0, "retry_storm": 0, "over_budget": 0}},
        "selection": {"strategy": "uniform", "probability": 0.25},
        "calls": [],
        "judged_by": "break",
        "target_outcome": None,
    }
    if not failure:
        del record["failure"]
    return record


#: ``rf-break``'s rows: (name, outcome, error, meta).
def rf_break() -> list[tuple[str, str | None, str | None, dict[str, Any]]]:
    rows: list[tuple[str, str | None, str | None, dict[str, Any]]] = [
        (f"B-{word}", "failed", None, {"poisson_break": break_record(word), "case_id": "stock-question"})
        for word in BREAK_WORDS]
    rows += [
        ("B-ok", "ok", None, {"poisson_break": break_record(None), "case_id": "stock-question"}),
        ("B-not-counted", None, "not counted: the target did not start",
         {"poisson_break": break_record(None), "case_id": "stock-question"}),
        ("B-schema-2", "failed", None,
         {"poisson_break": break_record("crashed", "poisson_break.run/2"), "case_id": "stock-question"}),
        ("B-not-a-mapping", "failed", None, {"poisson_break": "poisson_break.run/1", "case_id": "stock-question"}),
        ("B-no-failure", "failed", None,
         {"poisson_break": break_record(None, failure=False), "case_id": "stock-question"}),
        ("B-both", "failed", None,
         {"poisson_break": break_record("crashed"), "case_id": "stock-question",
          "trace_signals": {"schema": "poisson.trace-signals/1", "failure_kind": "rate_limit"}}),
    ]
    return rows


# ---------- times and ids ----------


@dataclass
class Placed:
    node: Node
    span_id: str
    parent_id: str | None
    trace: int
    start: int
    end: int


def place(trees: list[Node], run: int, row: int) -> list[Placed]:
    """Every span of a conversation, a parent before its children, each tree a trace of its own.
    A parent starts with its first child; a leaf lasts a millisecond, and the next span starts a
    millisecond after the last ended."""
    out: list[Placed] = []
    clock = [BASE + run * 3_600_000 * MS + row * 60_000 * MS]

    def walk(node: Node, parent: str | None, trace: int) -> None:
        start = clock[0]
        span_id = f"7f{run:02x}{row:02x}{len(out):010x}"
        at = len(out)
        out.append(Placed(node, span_id, parent, trace, start, 0))
        for n, kid in enumerate(node.kids):
            if n:
                clock[0] += MS
            walk(kid, span_id, trace)
        if not node.kids:
            clock[0] += MS
        out[at].end = clock[0]

    for n, tree in enumerate(trees):
        if n:
            clock[0] += MS
        walk(tree, None, n)
    return out


# ---------- the stores ----------


def write_store(dest: Path) -> Path:
    from poisson_prove.executor import derive_seed
    from poisson_prove.store import EpisodeRecord, RunManifest, Store, config_hash
    from poisson_prove.trace import Declaration, Span, Trace

    root = dest / "store"
    store = Store(root)
    for n, (run_id, name, salt, declared, rows) in enumerate(runs()):
        keys = sorted({k for _, scenario, *_ in rows for k in (("row", "scenario") if scenario else ("row",))})
        store.create_run(RunManifest(
            run_id=run_id, target_id=name, t_unit="turns", run_salt=salt,
            axis_types={k: "categorical" for k in keys}, backend="local",
            environment={"made_by": "tests/fixtures/reader-follow-up/make.py"},
            created_at=f"2026-12-09T{10 + n:02d}:00:00Z", name=name, declared=Declaration(**declared)))
        records = []
        for r, (row, scenario, outcome, trees, extra) in enumerate(rows):
            config: dict[str, Any] = {"row": row} if scenario is None else {"scenario": scenario, "row": row}
            h = config_hash(config)
            spans = tuple(
                Span(span_id=p.span_id, parent_id=p.parent_id, kind=p.node.kind, name=p.node.name,
                     start_ns=p.start, end_ns=p.end, input=None, output=None, tokens=p.node.tokens,
                     error=p.node.error, attrs=dict(p.node.attrs), operation=p.node.operation)
                for p in place(trees, n, r))
            records.append(EpisodeRecord(
                run_id=run_id, config_hash=h, config=config, seed=derive_seed(salt, h, 0),
                replicate_index=0, outcome=outcome, t=STEPS, horizon=HORIZON, confidence=None,
                meta={"trace": Trace(spans=spans, source="record").to_dict(), **extra}, error=None,
                wall_time=1.0, backend_meta={}))
        store.append(run_id, records)
        store.mark_complete(run_id)
    return root


def write_break_store(dest: Path) -> Path:
    from poisson_prove.executor import derive_seed
    from poisson_prove.store import EpisodeRecord, RunManifest, Store, config_hash

    root = dest / "break-store"
    store = Store(root)
    run_id, salt = "20261209T130000Z-7fd0", "7f00000000000004"
    store.create_run(RunManifest(
        run_id=run_id, target_id="rf_break_target:run", t_unit="seconds", run_salt=salt,
        axis_types={"row": "categorical"}, backend="local",
        environment={"made_by": "tests/fixtures/reader-follow-up/make.py"},
        created_at="2026-12-09T13:00:00Z", name="rf-break"))
    records = []
    for name, outcome, error, meta in rf_break():
        config = {"row": name}
        h = config_hash(config)
        seed = derive_seed(salt, h, 0)
        if outcome is None:
            records.append(EpisodeRecord.errored(
                run_id=run_id, config=config, seed=seed, replicate_index=0, error=str(error),
                wall_time=2.25, backend_meta={}, meta=meta))
            continue
        records.append(EpisodeRecord(
            run_id=run_id, config_hash=h, config=config, seed=seed, replicate_index=0,
            outcome=outcome, t=2.25, horizon=120.0, confidence=None, meta=meta, error=None,
            wall_time=2.25, backend_meta={}))
    store.append(run_id, records)
    store.mark_complete(run_id)
    return root


# ---------- the OTLP files ----------


def _value(value: Any) -> dict[str, Any]:
    if isinstance(value, bool):
        return {"boolValue": value}
    if isinstance(value, int):
        return {"intValue": str(value)}
    if isinstance(value, float):
        return {"doubleValue": value}
    return {"stringValue": str(value)}


def _attributes(held: dict[str, Any]) -> list[dict[str, Any]]:
    return [{"key": k, "value": _value(v)} for k, v in held.items()]


def interior(*, finish: str | None = None, storm: bool = False, message: str = LIMIT) -> list[Node]:
    """An interior agent span ending in error, its status message ``message``; every root and
    leaf ok."""
    first = [llm(), tool("check_stock", TOOL_TEXT), tool("check_stock", TOOL_TEXT), tool("check_stock")] \
        if storm else [llm(), tool("check_stock")]
    return [workflow(agent(DESK, turn(*first), turn(llm(finish=finish)), error=message))]


#: Each file: its name, then its conversations: (row, outcome, the trees).
def otlp_files() -> list[tuple[str, list[tuple[str, str, list[Node]]]]]:
    root_error = [workflow(agent(DESK, turn(llm(), tool("check_stock")), turn(llm())), error=LIMIT)]
    typed = [workflow(agent(DESK, turn(llm(), tool("check_stock")), turn(llm())),
                      error="the run was stopped", error_type="MaxTurnsExceeded")]
    handed = [workflow(agent(DESK, turn(llm(), handoff(RETURNS, error=HANDOFF_TEXT))),
                       agent(RETURNS, turn(llm(), tool("open_return")), turn(llm(), tool("send_label"))))]
    last = llm(error=NO_RULE)
    last.error_type = "PlannerError"
    crashed = [workflow(agent(DESK, turn(llm(), tool("check_stock")), turn(last)))]
    off_chain = [workflow(agent(DESK, turn(llm(), tool("check_stock")), error=LIMIT),
                          agent(RETURNS, turn(llm(), tool("open_return")), turn(llm(error=NO_RULE))))]
    return [
        ("limit-interior.jsonl", [("O1", "app_error", interior())]),
        ("limit-root.jsonl", [("O2", "app_error", root_error)]),
        ("limit-error-type.jsonl", [("O3", "app_error", typed)]),
        ("limit-length.jsonl", [("O4", "app_error", interior(finish="length"))]),
        ("limit-storm.jsonl", [("O5", "app_error", interior(storm=True))]),
        ("timed-out-message.jsonl", [("O6", "app_error", interior(message=TIMED_OUT))]),
        ("handoff-recovered.jsonl", [("O7", "unresolved", handed)]),
        ("last-leaf-crash.jsonl", [("O8", "app_error", crashed)]),
        ("old.jsonl", [("O7", "unresolved", handed), ("O1", "app_error", interior())]),
        ("limit-after-handoff.jsonl", [("O9", "app_error", t4())]),
        ("limit-off-chain.jsonl", [("O10", "app_error", off_chain)]),
    ]


def otlp_lines(conversations: list[tuple[str, str, list[Node]]], file_index: int) -> list[str]:
    lines: list[str] = []
    for r, (row, outcome, trees) in enumerate(conversations):
        placed = place(trees, 16 + file_index, r)
        for trace in range(len(trees)):
            spans = []
            for p in (p for p in placed if p.trace == trace):
                held = {**p.node.otel, EPISODE_KEY: f"rf/{row}", CASE_KEY: row}
                if trace == 0 and p.parent_id is None:
                    held[OUTCOME_KEY] = outcome
                if p.node.error is not None and p.node.error_type is not None:
                    held["error.type"] = p.node.error_type
                span: dict[str, Any] = {
                    "traceId": f"7f{file_index:02x}{r:04x}{trace:024x}",
                    "spanId": p.span_id,
                    "name": p.node.name,
                    "kind": 1,
                    "startTimeUnixNano": str(p.start),
                    "endTimeUnixNano": str(p.end),
                    "attributes": _attributes(held),
                    "status": {"code": 2, "message": p.node.error} if p.node.error is not None else {"code": 1},
                }
                if p.parent_id is not None:
                    span["parentSpanId"] = p.parent_id
                spans.append(span)
            document = {"resourceSpans": [{
                "resource": {"attributes": _attributes({"service.name": "stock-desk-demo"})},
                "scopeSpans": [{"scope": {"name": "openinference.instrumentation.openai_agents"},
                                "spans": spans}]}]}
            lines.append(json.dumps(document, separators=(",", ":")))
    return lines


def write_otlp(dest: Path) -> Path:
    folder = dest / "otlp"
    folder.mkdir(parents=True, exist_ok=True)
    for n, (name, conversations) in enumerate(otlp_files()):
        text = "".join(f"{line}\n" for line in otlp_lines(conversations, n))
        (folder / name).write_text(text, encoding="utf-8")
    return folder


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("dest", type=Path)
    parser.add_argument("--python", default=sys.executable,
                        help=f"a Python with poisson-prove=={PROVE} installed from PyPI")
    ns = parser.parse_args()
    if ns.python != sys.executable:
        sys.exit(subprocess.call([ns.python, __file__, str(ns.dest)]))
    import poisson_prove

    if poisson_prove.__version__ != PROVE:
        sys.exit(f"{sys.executable} has poisson-prove {poisson_prove.__version__}; this recipe "
                 f"needs {PROVE}: pip install poisson-prove=={PROVE}")
    dest = ns.dest.resolve()
    for made in ("store", "break-store", "otlp"):
        if (dest / made).exists():
            shutil.rmtree(dest / made)
    dest.mkdir(parents=True, exist_ok=True)
    print(f"made {write_store(dest)}")
    print(f"made {write_break_store(dest)}")
    print(f"made {write_otlp(dest)}")


if __name__ == "__main__":
    main()
