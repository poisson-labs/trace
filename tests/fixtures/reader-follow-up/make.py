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

``import_files`` writes 64 more files to ``otlp/``, for how ``import otel`` reads a conversation
of several traces, a file with no conversation id, input it cannot take as written, and each
instrumentation's own attributes. Each is one conversation unless it says otherwise:

- ``ending-*.jsonl``: the agent's trace, then a simulated customer's. ``customer-errored``: the
  customer's root errored. ``agent-errored``: the agent's root errored and the customer's root has
  no end. ``agent-open``: the agent's root has no end. ``agent-rootless``: the agent's trace has
  two spans whose parent is not in the file, and no root. ``agent-unset``: the agent's root set no
  status. ``customer-only``: two customer traces, the last errored.
- ``ids-*.jsonl``: twelve turns, a trace each, with no ``poisson_prove.episode``. ``session``:
  every span carries one ``session.id``. ``none``: no id. ``distinct``: a ``session.id`` of its own
  on each trace. ``two-keys``: one ``session.id`` on every trace, and ``gen_ai.conversation.id`` on
  the first three, two values among them.
- ``surrogate-<place>.jsonl``: one text ending in a lone surrogate, at one of 23 places (a span,
  tool, model or agent name, ``error.type``, the case, episode and outcome, ``input.value``,
  ``output.value``, a finish reason, the scope's name and version, ``service.version``,
  ``graph.node.id``, ``gen_ai.agent.name``, ``poisson_prove.step_name``, a URL's host, the
  resource's and the scope's ``schemaUrl``, an evaluation's name and label; ``failed-word``: the
  outcome word a test gives to ``--failed``). ``surrogate-two-cases.jsonl``: two traces whose cases
  differ in their lone surrogate only.
- ``digits-<place>.jsonl``: one number written in 5,000 digits, zeros in front: a span's start or
  end, the root's status code, or the index in a message, message-part or evaluation key.
- ``shared-*.jsonl``: one ``spanId`` in two traces. ``later-start``: the first line's copy starts
  later. ``equal-start``: equal starts, the first line's trace id the higher. ``root``: the id is
  the later trace's root, errored, over a tool call. ``two-conversations``: the traces are two
  conversations.
- ``deep-<place>-<depth>.jsonl``: an attribute value 64 or 65 levels deep (a string is one level,
  each array around it one more) on the root span, the resource (over two spans), the scope, or an
  evaluation result's log record. ``deep-text.jsonl``: a model call whose ``gen_ai.input.messages``
  is JSON text nested 100,000 deep.
- ``deepest-line.jsonl``, ``deepest-document.json``, ``deepest-batches.jsonl.zst``: a request
  nested 100,000 deep as the second line, as a document over several lines, and as the second of
  two framed batches.
- ``no-model-call.jsonl``: an agent's root over one tool call. ``http-method.jsonl``: an HTTP call
  written with ``http.method`` and ``http.url`` only; ``http-both.jsonl``: with the newer names
  too, holding other values. ``reasoning.jsonl``: an OpenLLMetry 0.47 model call with
  ``llm.usage.reasoning_tokens``. ``entity-*.jsonl``: OpenLLMetry 0.47 tool spans named by
  ``traceloop.entity.name`` alone, beside a ``tool.name`` or ``gen_ai.tool.name`` of another name,
  and holding a control character. ``mlflow-tokens.jsonl``: MLflow's own model call with
  ``mlflow.chat.tokenUsage`` and the quoted ``mlflow.llm.model``, then a failed call with neither.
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


# ---------- the OTLP files of import otel's ids, endings and malformed input ----------

#: 2026-12-11T10:00:00Z, in nanoseconds: these files' clock, a minute a file.
LATER = BASE + 48 * 3_600_000 * MS
#: A lone surrogate: text that no UTF-8 encoder takes.
LONE = "\ud800"
#: More digits than Python turns into a number.
MANY_DIGITS = 5_000
#: JSON nested past the decoder, inside a string attribute and as a whole input. Python 3.12 and
#: 3.13 decode JSON 3,000 deep and refuse it 10,000 deep; 3.11 refuses it 1,000 deep.
DEEP_TEXT = DEEPEST = 100_000
SCOPE = ("openinference.instrumentation.openai_agents", "1.0.0")
SCHEMA = "https://opentelemetry.io/schemas/1.26.0"
#: The surrogate files, by where the surrogate is; ``failed-word`` is the outcome word an
#: import names in ``--failed``.
SURROGATE_PLACES = (
    "span-name", "tool-name", "error-type", "case", "episode", "outcome", "model-name", "input-value",
    "finish-reason", "scope-name", "service-version", "graph-node-id", "gen-ai-agent-name",
    "scope-version", "step-name", "output-value", "agent-name", "url-host", "resource-schema-url",
    "scope-schema-url", "evaluation-name", "evaluation-label", "failed-word",
)
DIGIT_PLACES = ("start", "end", "status", "message-index", "part-index", "evaluation-index")
DEEP_PLACES = ("span", "resource", "scope", "log")


def _tid(f: int, t: int) -> str:
    return f"7e{f:02x}{t:028x}"


def _sid(f: int, t: int, n: int) -> str:
    return f"7e{f:02x}{t:02x}{n:010x}"


def _at(f: int, ms: int) -> int:
    return LATER + f * 60_000 * MS + ms * MS


def _held(attrs: dict[str, Any]) -> list[dict[str, Any]]:
    """OTLP attributes; a value given as a mapping is an ``AnyValue`` already."""
    return [{"key": k, "value": v if isinstance(v, dict) else _value(v)} for k, v in attrs.items()]


def _nested(depth: int) -> dict[str, Any]:
    """An ``AnyValue`` ``depth`` levels deep: a string is one level, and each array of one
    value around it one more."""
    value: dict[str, Any] = {"stringValue": "deep"}
    for _ in range(depth - 1):
        value = {"arrayValue": {"values": [value]}}
    return value


def _span(f: int, t: int, n: int, name: str, start: int, end: int | None, attrs: dict[str, Any], *,
          parent: str | None = None, status: int | str | None = 1, message: str | None = None,
          events: list[dict[str, Any]] | None = None, span_id: str | None = None,
          start_text: str | None = None, end_text: str | None = None) -> dict[str, Any]:
    """One span. ``end`` None writes no end; ``status`` None writes it unset; ``start_text`` and
    ``end_text`` write a time as given."""
    out: dict[str, Any] = {"traceId": _tid(f, t), "spanId": span_id or _sid(f, t, n)}
    if parent is not None:
        out["parentSpanId"] = parent
    out["name"] = name
    out["kind"] = 1
    out["startTimeUnixNano"] = start_text if start_text is not None else str(start)
    if end_text is not None:
        out["endTimeUnixNano"] = end_text
    elif end is not None:
        out["endTimeUnixNano"] = str(end)
    out["attributes"] = _held(attrs)
    if events:
        out["events"] = events
    out["status"] = {} if status is None else {"code": status, **({"message": message} if message else {})}
    return out


def _agent_span(f: int, t: int, start: int, end: int | None, held: dict[str, Any], **kw: Any) -> dict[str, Any]:
    return _span(f, t, 0, "Agent workflow", start, end, {"openinference.span.kind": "AGENT", **held}, **kw)


def _model_span(f: int, t: int, n: int, start: int, parent: str | None, held: dict[str, Any], *,
                counts: tuple[int, int] = (120, 12), **kw: Any) -> dict[str, Any]:
    attrs = {"openinference.span.kind": "LLM", "llm.model_name": MODEL,
             "llm.token_count.prompt": counts[0], "llm.token_count.completion": counts[1], **held}
    return _span(f, t, n, "generation", start, start + MS, attrs, parent=parent, **kw)


def _customer_spans(f: int, t: int, start: int, end: int | None, held: dict[str, Any], **kw: Any) -> list[dict[str, Any]]:
    """A simulated customer's turn over the customer's own model call."""
    root = _span(f, t, 0, "simulated_user.turn", start, end, {"poisson.simulated_user": True, **held}, **kw)
    return [root, _model_span(f, t, 1, start + MS, root["spanId"], held)]


def _plain(f: int, t: int, start: int, held: dict[str, Any]) -> list[dict[str, Any]]:
    """An agent's turn: its root over one model call, both ok."""
    root = _agent_span(f, t, start, start + 3 * MS, held)
    return [root, _model_span(f, t, 1, start + MS, root["spanId"], held)]


def _request(spans: list[dict[str, Any]], *, resource: dict[str, Any] | None = None,
             scope: tuple[str, str] = SCOPE, scope_attrs: dict[str, Any] | None = None,
             schema_url: str | None = None, scope_schema_url: str | None = None) -> dict[str, Any]:
    held_scope: dict[str, Any] = {"name": scope[0], "version": scope[1]}
    if scope_attrs is not None:
        held_scope["attributes"] = _held(scope_attrs)
    scope_spans: dict[str, Any] = {"scope": held_scope, "spans": spans}
    if scope_schema_url is not None:
        scope_spans["schemaUrl"] = scope_schema_url
    batch: dict[str, Any] = {"resource": {"attributes": _held(resource or {"service.name": "stock-desk-demo"})},
                             "scopeSpans": [scope_spans]}
    if schema_url is not None:
        batch["schemaUrl"] = schema_url
    return {"resourceSpans": [batch]}


def _jsonl(*docs: dict[str, Any]) -> str:
    """JSON Lines; a lone surrogate is written as its ``\\u`` escape, so every file is ASCII."""
    return "".join(json.dumps(d, separators=(",", ":")) + "\n" for d in docs)


def _ending(row: str, *, agent: str = "ok", customer: str = "ok", customers_only: bool = False) -> Any:
    """One conversation of two traces, the agent's then the customer's. ``agent``: ``ok``,
    ``error``, ``unset`` (no status), ``open`` (no end) or ``rootless`` (two spans whose parent is
    not in the file); ``customer``: ``ok``, ``error`` or ``open``. ``customers_only``: two customer
    traces, the last errored."""
    def build(f: int) -> str:
        held = {EPISODE_KEY: f"rf/{row}", CASE_KEY: row}
        s = _at(f, 0)
        if customers_only:
            return _jsonl(_request(_customer_spans(f, 0, s, s + 3 * MS, held)),
                          _request(_customer_spans(f, 1, s + 4 * MS, s + 7 * MS, held, status=2,
                                                   message="the customer stopped answering")))
        if agent == "rootless":
            away = _sid(f, 0, 9)
            spans = [_model_span(f, 0, 1, s, away, held), _model_span(f, 0, 2, s + 2 * MS, away, held)]
        else:
            status = {"ok": 1, "error": 2, "unset": None, "open": 1}[agent]
            root = _agent_span(f, 0, s, None if agent == "open" else s + 3 * MS, held, status=status,
                               message=NO_RULE if agent == "error" else None)
            spans = [root, _model_span(f, 0, 1, s + MS, root["spanId"], held)]
        theirs = _customer_spans(f, 1, s + 4 * MS, None if customer == "open" else s + 7 * MS, held,
                                 status=2 if customer == "error" else 1,
                                 message="the customer's model refused" if customer == "error" else None)
        return _jsonl(_request(spans), _request(theirs))
    return build


def _twelve(row: str, ids: Any) -> Any:
    """Twelve turns, a trace each, every span of trace ``t`` carrying ``ids(t)``."""
    def build(f: int) -> str:
        return _jsonl(*(_request(_plain(f, t, _at(f, 10 * t), {CASE_KEY: row, **ids(t)})) for t in range(12)))
    return build


def _surrogate(place: str) -> Any:
    """One conversation whose text at ``place`` ends in a lone surrogate; every other text is
    as the other surrogate files have it."""
    def build(f: int) -> str:
        def x(text: str, *places: str) -> str:
            return text + LONE if place in places else text

        held = {CASE_KEY: x("U01", "case"), EPISODE_KEY: x("rf/U01", "episode")}
        s = _at(f, 0)
        # a label and no score: the label is what the import keeps of the result
        judged = {"gen_ai.evaluation.name": x("judge", "evaluation-name"),
                  "gen_ai.evaluation.score.label": x("good", "evaluation-label")}
        root = _agent_span(f, 0, s, s + 6 * MS, {
            **held, OUTCOME_KEY: x("unresolved" if place == "failed-word" else "resolved", "outcome", "failed-word"),
            "agent.name": x(DESK, "agent-name"), "gen_ai.agent.name": x(DESK, "gen-ai-agent-name"),
            "input.value": x("is widget-7 in stock", "input-value"),
            "output.value": x("it ships today", "output-value")},
            events=[{"timeUnixNano": str(s + 5 * MS), "name": "gen_ai.evaluation.result",
                     "attributes": _held(judged)}])
        model = _span(f, 0, 1, x("generation", "span-name"), s + MS, s + 2 * MS, {
            "openinference.span.kind": "LLM", **held, "llm.model_name": x(MODEL, "model-name"),
            "llm.token_count.prompt": 120, "llm.token_count.completion": 12,
            "llm.finish_reason": x("stop", "finish-reason"), "graph.node.id": x("answer", "graph-node-id"),
            "poisson_prove.step_name": x("answer", "step-name")}, parent=root["spanId"])
        failed = _span(f, 0, 2, "check_stock", s + 3 * MS, s + 4 * MS, {
            "openinference.span.kind": "TOOL", **held, "tool.name": x("check_stock", "tool-name"),
            "error.type": x("StockServiceError", "error-type")}, parent=root["spanId"], status=2, message=TOOL_TEXT)
        fetched = _span(f, 0, 3, "GET", s + 4 * MS, s + 5 * MS, {
            **held, "http.request.method": "GET", "url.full": f"https://{x('stock', 'url-host')}.example.test/items"},
            parent=root["spanId"])
        return _jsonl(_request(
            [root, model, failed, fetched],
            resource={"service.name": "stock-desk-demo", "service.version": x("1.0.0", "service-version")},
            scope=(x(SCOPE[0], "scope-name"), x(SCOPE[1], "scope-version")),
            schema_url=x(SCHEMA, "resource-schema-url"), scope_schema_url=x(SCHEMA, "scope-schema-url")))
    return build


def _two_cases(f: int) -> str:
    """Two traces whose cases differ in their lone surrogate only."""
    return _jsonl(*(_request(_plain(f, t, _at(f, 10 * t), {CASE_KEY: "U02" + odd}))
                    for t, odd in enumerate((LONE, "\ud801"))))


def _digits(place: str, width: int = MANY_DIGITS) -> Any:
    """One conversation with one number written in ``width`` digits, zeros in front: a time, the
    root's status code (an error), or the index inside a message, message-part or evaluation
    key; the evaluation file holds two results of the evaluation ``check``, the second at index
    1. With a small ``width`` the same file reads every one of them."""
    def build(f: int) -> str:
        def long(n: int) -> str:
            return str(n).zfill(width)

        held = {CASE_KEY: "D01", EPISODE_KEY: "rf/D01"}
        s = _at(f, 0)
        on_root: dict[str, Any] = dict(held)
        on_model: dict[str, Any] = dict(held)
        if place == "message-index":
            on_model |= {f"llm.input_messages.{long(0)}.message.role": "user",
                         f"llm.input_messages.{long(0)}.message.content": "is widget-7 in stock"}
        elif place == "part-index":
            on_model |= {"llm.input_messages.0.message.role": "user",
                         f"llm.input_messages.0.message.contents.{long(0)}.message_content.type": "text",
                         f"llm.input_messages.0.message.contents.{long(0)}.message_content.text": "is widget-7 in stock"}
        elif place == "evaluation-index":
            on_root |= {f"evaluations.{long(0)}.evaluation.name": "check",
                        f"evaluations.{long(0)}.evaluation.label": "fail",
                        f"evaluations.{long(0)}.evaluation.score": 0.0,
                        "evaluations.1.evaluation.name": "check", "evaluations.1.evaluation.label": "pass",
                        "evaluations.1.evaluation.score": 1.0}
        root = _agent_span(f, 0, s, s + 3 * MS, on_root, status=long(2) if place == "status" else 1)
        model = _model_span(f, 0, 1, s + MS, root["spanId"], on_model,
                            start_text=long(s + MS) if place == "start" else None,
                            end_text=long(s + 2 * MS) if place == "end" else None)
        return _jsonl(_request([root, model]))
    return build


def _shared(shape: str) -> Any:
    """One ``spanId`` in two traces. ``later-start``: the first line's copy starts later;
    ``equal-start``: equal starts, the first line's trace id the higher; ``root``: the id is the
    later trace's root, errored, over a tool call; ``two-conversations``: the two traces are two
    conversations."""
    def build(f: int) -> str:
        shared = _sid(f, 0, 7)
        s = _at(f, 0)

        def held(row: str) -> dict[str, Any]:
            return {CASE_KEY: row, EPISODE_KEY: f"rf/{row}"}

        if shape == "later-start":
            return _jsonl(_request([_model_span(f, 0, 0, s + 5 * MS, None, held("H1"), counts=(100, 10), span_id=shared)]),
                          _request([_model_span(f, 1, 0, s + MS, None, held("H1"), counts=(200, 20), span_id=shared)]))
        if shape == "equal-start":
            return _jsonl(_request([_model_span(f, 2, 0, s, None, held("H2"), counts=(100, 10), span_id=shared)]),
                          _request([_model_span(f, 1, 0, s, None, held("H2"), counts=(200, 20), span_id=shared)]))
        if shape == "root":
            first = _agent_span(f, 0, s, s + 4 * MS, held("H3"))
            kept = _model_span(f, 0, 1, s + MS, first["spanId"], held("H3"), counts=(100, 10), span_id=shared)
            later = _span(f, 1, 0, "Agent workflow", s + 5 * MS, s + 8 * MS,
                          {"openinference.span.kind": "AGENT", **held("H3")}, status=2, message=NO_RULE,
                          span_id=shared)
            under = _span(f, 1, 1, "check_stock", s + 6 * MS, s + 7 * MS,
                          {"openinference.span.kind": "TOOL", "tool.name": "check_stock", **held("H3")},
                          parent=shared)
            return _jsonl(_request([first, kept]), _request([later, under]))
        return _jsonl(_request([_model_span(f, 0, 0, s, None, held("H4"), counts=(100, 10), span_id=shared)]),
                      _request([_model_span(f, 1, 0, s + MS, None, held("H5"), counts=(200, 20), span_id=shared)]))
    return build


def _deep(place: str, depth: int) -> Any:
    """An attribute value ``depth`` levels deep on the root span, the resource, the scope, or an
    evaluation result's log record; the resource holds two spans."""
    def build(f: int) -> str:
        held = {CASE_KEY: "N01", EPISODE_KEY: "rf/N01"}
        deep = {"rf.nested": _nested(depth)}
        s = _at(f, 0)
        root = _agent_span(f, 0, s, s + 3 * MS, {**held, **(deep if place == "span" else {})})
        docs = [_request([root, _model_span(f, 0, 1, s + MS, root["spanId"], held)],
                         resource={"service.name": "stock-desk-demo", **(deep if place == "resource" else {})},
                         scope_attrs=deep if place == "scope" else None)]
        if place == "log":
            record = {"timeUnixNano": str(s + 4 * MS), "observedTimeUnixNano": str(s + 4 * MS),
                      "traceId": root["traceId"], "spanId": root["spanId"], "eventName": "gen_ai.evaluation.result",
                      "attributes": _held({"gen_ai.evaluation.name": "judge", "gen_ai.evaluation.score.label": "pass",
                                           **deep})}
            docs.append({"resourceLogs": [{"resource": {"attributes": _held({"service.name": "stock-desk-demo"})},
                                           "scopeLogs": [{"scope": {"name": "app.evaluation"},
                                                          "logRecords": [record]}]}]})
        return _jsonl(*docs)
    return build


def _deep_text(f: int) -> str:
    """A GenAI model call whose input messages are JSON text nested ``DEEP_TEXT`` deep."""
    held = {CASE_KEY: "N02", EPISODE_KEY: "rf/N02"}
    s = _at(f, 0)
    root = _agent_span(f, 0, s, s + 3 * MS, held)
    model = _span(f, 0, 1, "chat gpt-4o-mini", s + MS, s + 2 * MS, {
        **held, "gen_ai.operation.name": "chat", "gen_ai.request.model": MODEL,
        "gen_ai.usage.input_tokens": 120, "gen_ai.usage.output_tokens": 12,
        "gen_ai.input.messages": "[" * DEEP_TEXT + "]" * DEEP_TEXT}, parent=root["spanId"])
    return _jsonl(_request([root, model]))


def _deepest() -> str:
    """A request whose ``resourceSpans`` is arrays nested ``DEEPEST`` deep, written as text."""
    return '{"resourceSpans":' + "[" * DEEPEST + "]" * DEEPEST + "}"


def _deepest_line(f: int) -> str:
    return _jsonl(_request(_plain(f, 0, _at(f, 0), {CASE_KEY: "N03"}))) + _deepest() + "\n"


def _deepest_document(f: int) -> str:
    return '{\n  "resourceSpans": ' + "[" * DEEPEST + "]" * DEEPEST + "\n}\n"


def _raw_frame(data: bytes) -> bytes:
    """One Zstandard frame holding ``data`` in raw (stored) blocks of at most 128 KiB, with its
    content size: the same bytes whatever builds it."""
    out = bytearray(b"\x28\xb5\x2f\xfd")  # the frame's magic number
    out.append(0xA0)  # a four-byte content size, one segment, no checksum, no dictionary
    out += len(data).to_bytes(4, "little")
    blocks = [data[i:i + 131_072] for i in range(0, len(data), 131_072)] or [b""]
    for n, block in enumerate(blocks):
        out += ((len(block) << 3) | (n == len(blocks) - 1)).to_bytes(3, "little")
        out += block
    return bytes(out)


def _deepest_batches(f: int) -> bytes:
    """The Collector's framed batches: each after its four-byte big-endian length; the first a
    request of one turn, the second the deep request."""
    batches = (_jsonl(_request(_plain(f, 0, _at(f, 0), {CASE_KEY: "N04"}))).encode("ascii"),
               (_deepest() + "\n").encode("ascii"))
    return b"".join(len(frame).to_bytes(4, "big") + frame for frame in map(_raw_frame, batches))


def _no_model_call(f: int) -> str:
    held = {CASE_KEY: "M01", EPISODE_KEY: "rf/M01"}
    s = _at(f, 0)
    root = _agent_span(f, 0, s, s + 3 * MS, held)
    called = _span(f, 0, 1, "check_stock", s + MS, s + 2 * MS,
                   {"openinference.span.kind": "TOOL", "tool.name": "check_stock", **held}, parent=root["spanId"])
    return _jsonl(_request([root, called]))


def _http(both: bool) -> Any:
    """An HTTP call under the agent's root, written with the older names ``http.method`` and
    ``http.url``; with ``both``, the newer names too, holding other values."""
    def build(f: int) -> str:
        row = "M03" if both else "M02"
        held = {CASE_KEY: row, EPISODE_KEY: f"rf/{row}"}
        s = _at(f, 0)
        root = _agent_span(f, 0, s, s + 4 * MS, held)
        fetched = {**held, "http.method": "GET", "http.url": "https://stock.example.test/items?item=widget-7"}
        if both:
            fetched |= {"http.request.method": "POST", "url.full": "https://orders.example.test/orders"}
        return _jsonl(_request([root, _model_span(f, 0, 1, s + MS, root["spanId"], held),
                                _span(f, 0, 2, "GET", s + 2 * MS, s + 3 * MS, fetched, parent=root["spanId"])]))
    return build


def _reasoning(f: int) -> str:
    """An OpenLLMetry 0.47 model call with ``llm.usage.reasoning_tokens``."""
    held = {CASE_KEY: "M04", EPISODE_KEY: "rf/M04"}
    s = _at(f, 0)
    root = _span(f, 0, 0, "run_case.workflow", s, s + 3 * MS,
                 {"traceloop.span.kind": "workflow", "traceloop.entity.name": "run_case", **held})
    model = _span(f, 0, 1, "openai.chat", s + MS, s + 2 * MS, {
        **held, "llm.request.type": "chat", "gen_ai.system": "openai", "gen_ai.request.model": MODEL,
        "gen_ai.response.model": MODEL, "gen_ai.usage.prompt_tokens": 67, "gen_ai.usage.completion_tokens": 18,
        "llm.usage.total_tokens": 85, "llm.usage.reasoning_tokens": 7}, parent=root["spanId"])
    return _jsonl(_request([root, model], scope=("opentelemetry.instrumentation.openai.v1", "0.47.5")))


def _entity(shape: str) -> Any:
    """OpenLLMetry 0.47 tool spans named by ``traceloop.entity.name``. ``alone``: no other tool
    name; ``beside``: one span also carrying ``tool.name`` and one ``gen_ai.tool.name``, each
    another name; ``unprintable``: the entity name holds a control character."""
    def build(f: int) -> str:
        row = {"alone": "M05", "beside": "M06", "unprintable": "M07"}[shape]
        held = {CASE_KEY: row, EPISODE_KEY: f"rf/{row}"}
        s = _at(f, 0)
        root = _span(f, 0, 0, "run_case.workflow", s, s + 5 * MS,
                     {"traceloop.span.kind": "workflow", "traceloop.entity.name": "run_case", **held})
        entity = "check\u0007stock" if shape == "unprintable" else "check_stock"
        named: list[dict[str, Any]] = [{}]
        if shape == "beside":
            named = [{"tool.name": "lookup_stock"}, {"gen_ai.tool.name": "lookup_stock"}]
        tools = [_span(f, 0, 1 + n, f"{entity}.tool", s + (1 + n) * MS, s + (2 + n) * MS,
                       {"traceloop.span.kind": "tool", "traceloop.entity.name": entity, **own, **held},
                       parent=root["spanId"]) for n, own in enumerate(named)]
        return _jsonl(_request([root, *tools], scope=("traceloop.tracer", "0.47.5")))
    return build


def _mlflow(f: int) -> str:
    """MLflow's own spans: a model call with ``mlflow.chat.tokenUsage`` and the quoted
    ``mlflow.llm.model``, then a failed model call carrying neither."""
    held = {CASE_KEY: "M08", EPISODE_KEY: "rf/M08"}
    s = _at(f, 0)
    request_id = '"tr-7e00000000000000000000000000000a"'
    root = _span(f, 0, 0, "run_case", s, s + 4 * MS, {
        "mlflow.traceRequestId": request_id, "mlflow.spanType": '"UNKNOWN"', **held})
    usage = json.dumps({"input_tokens": 31, "output_tokens": 7, "total_tokens": 38})
    called = _span(f, 0, 1, "Completions", s + MS, s + 2 * MS, {
        "mlflow.traceRequestId": request_id, "mlflow.spanType": '"CHAT_MODEL"', "model": f'"{MODEL}"',
        "mlflow.llm.model": f'"{MODEL}"', "mlflow.chat.tokenUsage": usage, **held}, parent=root["spanId"])
    failed = _span(f, 0, 2, "Completions", s + 2 * MS, s + 3 * MS, {
        "mlflow.traceRequestId": request_id, "mlflow.spanType": '"CHAT_MODEL"', "model": f'"{MODEL}"', **held},
        parent=root["spanId"], status=2, message="RateLimitError")
    return _jsonl(_request([root, called, failed], scope=("mlflow.tracing.provider", "")))


#: Each file: its name, and what writes it given its number.
def import_files() -> list[tuple[str, Any]]:
    return [
        ("ending-customer-errored.jsonl", _ending("E1", customer="error")),
        ("ending-agent-errored.jsonl", _ending("E2", agent="error", customer="open")),
        ("ending-agent-open.jsonl", _ending("E3", agent="open")),
        ("ending-agent-rootless.jsonl", _ending("E4", agent="rootless")),
        ("ending-customer-only.jsonl", _ending("E5", customers_only=True)),
        ("ending-agent-unset.jsonl", _ending("E6", agent="unset")),
        ("ids-session.jsonl", _twelve("S01", lambda t: {"session.id": "desk-session-7e01"})),
        ("ids-none.jsonl", _twelve("S02", lambda t: {})),
        ("ids-distinct.jsonl", _twelve("S03", lambda t: {"session.id": f"desk-session-{t:02d}"})),
        ("ids-two-keys.jsonl", _twelve("S04", lambda t: {
            "session.id": "desk-session-7e04",
            **({"gen_ai.conversation.id": "desk-chat-a" if t < 2 else "desk-chat-b"} if t < 3 else {})})),
        *((f"surrogate-{place}.jsonl", _surrogate(place)) for place in SURROGATE_PLACES),
        ("surrogate-two-cases.jsonl", _two_cases),
        *((f"digits-{place}.jsonl", _digits(place)) for place in DIGIT_PLACES),
        *((f"shared-{shape}.jsonl", _shared(shape)) for shape in ("later-start", "equal-start", "root", "two-conversations")),
        *((f"deep-{place}-{depth}.jsonl", _deep(place, depth)) for place in DEEP_PLACES for depth in (64, 65)),
        ("deep-text.jsonl", _deep_text),
        ("deepest-line.jsonl", _deepest_line),
        ("deepest-document.json", _deepest_document),
        ("deepest-batches.jsonl.zst", _deepest_batches),
        ("no-model-call.jsonl", _no_model_call),
        ("http-method.jsonl", _http(False)),
        ("http-both.jsonl", _http(True)),
        ("reasoning.jsonl", _reasoning),
        ("entity-alone.jsonl", _entity("alone")),
        ("entity-beside.jsonl", _entity("beside")),
        ("entity-unprintable.jsonl", _entity("unprintable")),
        ("mlflow-tokens.jsonl", _mlflow),
    ]


def write_import_files(dest: Path) -> Path:
    """Beside ``write_otlp``'s files, in the same folder; none of theirs is touched."""
    folder = dest / "otlp"
    folder.mkdir(parents=True, exist_ok=True)
    for f, (name, build) in enumerate(import_files()):
        made = build(f)
        (folder / name).write_bytes(made if isinstance(made, bytes) else made.encode("ascii"))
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
    print(f"made {write_import_files(dest)} (the import files)")


if __name__ == "__main__":
    main()
