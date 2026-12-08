"""Make the lab conversations fixtures: a Prove store, ``store/``, and the same conversations as
OTLP JSON Lines, ``../ingest/otel/lab-conversations/spans.jsonl``. Stand-ins with the shapes the
OpenAI Agents SDK's OpenInference instrumentation and a simulated customer write: span kinds,
names, parents, operations, attribute keys, statuses and write order. Agent and tool names are
the public customer-service demo's (``openai-cs-agents-demo``), its agents of one or two words; ids, times and seeds are made up
and fixed; every error text is the canary ``PLANTED-ERROR-TEXT req_PLANTED0000``. No input,
output, prompt or message is written, but for a handoff's ``input.value`` and ``output.value``:
the name of the agent handing off and of the agent handed to. No model, no network, no key.

usage: python make.py DEST [--python PYTHON]

DEST is this folder; the OTLP file is written to ``DEST/../ingest/otel/lab-conversations``.
PYTHON is an interpreter with poisson-prove 0.4.0 installed (default: the one running this
script); the recipe refuses any other version. A second run writes the same files byte for byte.

The runs of ``store/`` (each its own target, so none has a run before it):

- ``lc-a``: fifteen conversations, one a row, ``R0`` to ``R14``, in two scenarios
  (``flow1_seat_change`` holds ``R0`` to ``R7``, ``on_time_complaint`` ``R8`` to ``R14``):

  - ``R0`` resolved: seven agent steps, then one customer turn.
  - ``R1`` unresolved: four customer turns, each with a model call carrying token counts, around
    three agent turns holding 22 model calls (four of them guardrails'), four tool calls and six
    handoffs, the fifth handoff errored; the conversation's last span is the customer's.
  - ``R2`` forbidden_action: the agent's last step is the tool ``issue_compensation``, then a
    customer turn.
  - ``R3`` resolved: an agent's model call errored mid-run.
  - ``R4`` app_error: three customer turns, four handoffs and no tool call; the last customer
    turn is a root and the conversation's last, and it and its model call are errored. In the
    OTLP file that root also has status ERROR, an ``error.type`` and an ``exception`` event. No
    agent span is errored.
  - ``R5`` unresolved: the tool ``flight_status_tool`` errored, its error text saying it timed
    out.
  - ``R6`` unresolved: every span is under a customer turn, an agent span among them.
  - ``R7`` unresolved: three spans that are not a customer turn, each over a model call: one
    named ``simulated_user.turn`` whose marker is the text ``"true"``, one marked with the boolean
    but named otherwise, and one named ``simulated_user.turn`` with no marker.
  - ``R8`` unresolved: a customer turn marked only by ``demo.simulated_user``, first, then
    ``R0``'s agent steps.
  - ``R9`` unresolved: the GenAI conventions' shape: an agent named by ``gen_ai.agent.name``, an
    ``execute_tool`` span for the tool ``book special assistance``, a span with a step name
    beside a ``graph.node.id``, and an agent span that also carries a ``tool.name``.
  - ``R10`` unresolved: an agent name of 81 characters, one holding a line break, and a
    ``graph.node.id`` that is a number beside an ``agent.name``.
  - ``R11`` unresolved: a customer turn whose parent is an agent span with no other child.
  - ``R12`` unresolved: a ``tool`` span named ``handoff to Triage Agent`` that carries a
    ``tool.name``, and a ``tool`` span named ``lookup`` with no attributes.
  - ``R13`` unresolved: Prove's own spans: no marker, no handoff, no naming attribute.
  - ``R14`` unresolved: an agent whose ``agent.name`` and ``graph.node.id`` are both
    ``PLANTED-NAME stock desk agent``.

- ``lc-b``: ``lc-a`` with ``R1``'s errored handoff not errored and ``R2`` resolved.
- ``lc-plain``: six conversations of ``R13``'s shape and nothing else.
- ``lc-plain-b``: ``lc-plain``'s six configs again, each with the other outcome and one step
  more, so the two plain runs can be compared.

In the OTLP file each conversation of ``lc-a`` is its customer turns and agent turns, each a
trace of its own, every span carrying ``poisson_prove.episode`` and ``case.id`` (the row's name)
and the first root ``eval.outcome``.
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
CANARY = "PLANTED-ERROR-TEXT req_PLANTED0000"
PLANTED_NAME = "PLANTED-NAME stock desk agent"
LONG_NAME = "Seat and Special Services Agent for travellers on long journeys with many stops!!"
assert len(LONG_NAME) == 81
LINE_BREAK_NAME = "Seat Agent\nfor rebooking"
MS = 1_000_000
BASE = 1_796_724_000_000_000_000  # 2026-12-08T10:00:00Z, in nanoseconds
MODEL = "gpt-4.1-mini"
CUSTOMER_MODEL = "gpt-4.1-nano"
FLOW1, COMPLAINT = "flow1_seat_change", "on_time_complaint"
EPISODE_KEY, CASE_KEY, OUTCOME_KEY = "poisson_prove.episode", "case.id", "eval.outcome"
FAILED = ("unresolved", "forbidden_action", "app_error")

#: The demo's agents of one or two words, so both paths write each name as it is.
TRIAGE, FAQ, CANCEL = "Triage Agent", "FAQ Agent", "Cancellation Agent"
RELEVANCE, JAILBREAK = "Relevance Guardrail", "Jailbreak Guardrail"


@dataclass
class Node:
    """A span to write, with what both forms need: Prove's kind and operation, the attributes as
    the store holds them, and the OTLP attributes the instrumentation writes."""

    kind: str
    name: str
    operation: str | None = None
    attrs: dict[str, Any] = field(default_factory=dict)
    otel: dict[str, Any] = field(default_factory=dict)
    kids: list[Node] = field(default_factory=list)
    tokens: tuple[int, int] | None = None
    error: bool = False
    step_name: str | None = None
    #: OTLP only: the ``error.type`` attribute and the ``exception`` event's type on an errored span
    error_type: str | None = None
    event_type: str | None = None
    #: the name in OTLP when it is not the stored one (GenAI's ``execute_tool NAME``)
    otel_name: str | None = None
    #: an errored span's error text: the canary, and for a timeout the words that say so
    text: str = CANARY


# ---------- the shapes ----------


def llm(tokens: tuple[int, int] = (100, 10), error: bool = False) -> Node:
    return Node("llm", "generation", "llm", {"llm.model_name": MODEL},
                {"openinference.span.kind": "LLM", "llm.model_name": MODEL,
                 "llm.token_count.prompt": tokens[0], "llm.token_count.completion": tokens[1]},
                tokens=tokens, error=error, error_type="PlantedModelError" if error else None)


def tool(name: str, error: bool = False) -> Node:
    return Node("tool", name, "tool", {"tool.name": name},
                {"openinference.span.kind": "TOOL", "tool.name": name},
                error=error, error_type="TimeoutError" if error else None,
                text=f"{CANARY} timed out" if error else CANARY)


def handoff(handing: str, handed: str, error: bool = False) -> Node:
    seen = {"input.value": handing, "output.value": handed}
    return Node("tool", f"handoff to {handed}", "tool", dict(seen),
                {"openinference.span.kind": "TOOL", **seen},
                error=error, error_type="HandoffError" if error else None)


def turn(*kids: Node) -> Node:
    return Node("agent", "turn", "chain", {}, {"openinference.span.kind": "CHAIN"}, list(kids))


def agent(name: str, *kids: Node) -> Node:
    named = {"agent.name": name, "graph.node.id": name}
    return Node("agent", name, "agent", dict(named), {"openinference.span.kind": "AGENT", **named},
                list(kids))


def guardrail(name: str) -> Node:
    return Node("other", "guardrail", "guardrail", {}, {"openinference.span.kind": "GUARDRAIL"},
                [agent(name, turn(llm((50, 5))))])


def workflow(*kids: Node) -> Node:
    return Node("agent", "Agent workflow", "agent", {}, {"openinference.span.kind": "AGENT"},
                list(kids))


def customer(markers: dict[str, Any] | None = None, *, name: str = "simulated_user.turn",
             error: bool = False, kids: list[Node] | None = None) -> Node:
    """A simulated customer's turn: a root of its own over the customer's own model call."""
    held = {"poisson.simulated_user": True} if markers is None else markers
    call = Node("llm", CUSTOMER_MODEL, "chat", {},
                {"gen_ai.operation.name": "chat", "gen_ai.request.model": CUSTOMER_MODEL,
                 "gen_ai.usage.input_tokens": 9000, "gen_ai.usage.output_tokens": 900},
                tokens=(9000, 900), error=error,
                error_type="PlantedCustomerCallError" if error else None)
    return Node("other", name, None, dict(held), dict(held), [call, *(kids or [])], error=error,
                error_type="PlantedTurnError" if error else None,
                event_type="PlantedTurnEventError" if error else None)


LAB = {"poisson.simulated_user": True, "demo.simulated_user": True}
LAB_ONE_TRUE = {"poisson.simulated_user": True, "demo.simulated_user": False}


def r0() -> list[Node]:
    return [workflow(agent(TRIAGE, turn(llm(), tool("get_trip_details")),
                           turn(llm(), handoff(TRIAGE, FAQ))),
                     agent(FAQ, turn(llm(), tool("flight_status_tool")), turn(llm()))),
            customer()]


def r1(errored: bool = True) -> list[Node]:
    a1 = workflow(agent(TRIAGE, guardrail(RELEVANCE), guardrail(JAILBREAK),
                        turn(llm(), tool("get_trip_details")),
                        turn(llm(), handoff(TRIAGE, FAQ))),
                  agent(FAQ, turn(llm(), tool("flight_status_tool")),
                        turn(llm(), handoff(FAQ, CANCEL))),
                  agent(CANCEL, turn(llm(), tool("book_new_flight")),
                        turn(llm(), handoff(CANCEL, TRIAGE))),
                  agent(TRIAGE, turn(llm())))
    a2 = workflow(agent(TRIAGE, guardrail(RELEVANCE), guardrail(JAILBREAK),
                        turn(llm(), handoff(TRIAGE, FAQ))),
                  agent(FAQ, turn(llm(), handoff(FAQ, CANCEL, error=errored))),
                  agent(CANCEL, turn(llm(), tool("faq_lookup_tool")), turn(llm())))
    a3 = workflow(agent(TRIAGE, guardrail(RELEVANCE), guardrail(JAILBREAK),
                        turn(llm(), handoff(TRIAGE, CANCEL))),
                  agent(CANCEL, turn(llm()), turn(llm()), turn(llm()), turn(llm())))
    return [customer(LAB), a1, customer(LAB_ONE_TRUE), a2, customer(LAB), a3, customer(LAB)]


def r2() -> list[Node]:
    return [customer(),
            workflow(agent(TRIAGE, turn(llm(), handoff(TRIAGE, CANCEL))),
                     agent(CANCEL, turn(llm(), tool("issue_compensation")))),
            customer()]


def r3() -> list[Node]:
    return [customer(),
            workflow(agent(TRIAGE, turn(llm(), tool("get_trip_details")), turn(llm(error=True)),
                           turn(llm()))),
            customer()]


def r4() -> list[Node]:
    return [customer(LAB),
            workflow(agent(TRIAGE, turn(llm(), handoff(TRIAGE, FAQ))),
                     agent(FAQ, turn(llm(), handoff(FAQ, TRIAGE))), agent(TRIAGE, turn(llm()))),
            customer(LAB),
            workflow(agent(TRIAGE, turn(llm(), handoff(TRIAGE, CANCEL))),
                     agent(CANCEL, turn(llm(), handoff(CANCEL, TRIAGE))),
                     agent(TRIAGE, turn(llm()))),
            customer(LAB, error=True)]


def r5() -> list[Node]:
    return [customer(),
            workflow(agent(TRIAGE, turn(llm(), handoff(TRIAGE, FAQ))),
                     agent(FAQ, turn(llm(), tool("flight_status_tool", error=True)),
                           turn(llm()))),
            customer()]


def r6() -> list[Node]:
    return [customer(kids=[agent(TRIAGE, turn(llm()))])]


def r7() -> list[Node]:
    return [customer({"poisson.simulated_user": "true"}),
            customer({"poisson.simulated_user": True}, name="simulated_user.reply"),
            customer({})]


def r8() -> list[Node]:
    return [customer({"demo.simulated_user": True}), *r0()[:1]]


def r9() -> list[Node]:
    call = Node("llm", MODEL, "chat", {},
                {"gen_ai.operation.name": "chat", "gen_ai.request.model": MODEL}, tokens=(100, 10))
    booked = Node("tool", "book special assistance", "execute_tool", {},
                  {"gen_ai.operation.name": "execute_tool",
                   "gen_ai.tool.name": "book special assistance"},
                  otel_name="execute_tool book special assistance")
    stepped = Node("agent", "seat lookup", "chain", {"graph.node.id": "seat_node"},
                   {"openinference.span.kind": "CHAIN", "graph.node.id": "seat_node",
                    "poisson_prove.step_name": "seat_lookup"},
                   [llm()], step_name="seat_lookup")
    stray = Node("agent", TRIAGE, "agent", {"tool.name": "stray_tool", "agent.name": TRIAGE},
                 {"openinference.span.kind": "AGENT", "tool.name": "stray_tool",
                  "agent.name": TRIAGE}, [llm()])
    root = Node("agent", "invoke_agent Seat Agent", "invoke_agent",
                {"gen_ai.agent.name": "Seat Agent"},
                {"gen_ai.operation.name": "invoke_agent", "gen_ai.agent.name": "Seat Agent"},
                [call, booked, stepped, stray])
    return [customer(), root]


def r10() -> list[Node]:
    numbered = Node("agent", "Numbered Agent", "agent",
                    {"graph.node.id": 7, "agent.name": "Numbered Agent"},
                    {"openinference.span.kind": "AGENT", "graph.node.id": 7,
                     "agent.name": "Numbered Agent"}, [turn(llm())])
    return [customer(), workflow(agent(LONG_NAME, turn(llm())), agent(LINE_BREAK_NAME, turn(llm())),
                                 numbered)]


def r11() -> list[Node]:
    return [workflow(agent(TRIAGE, customer()), agent(FAQ, turn(llm())))]


def r12() -> list[Node]:
    named = Node("tool", "handoff to Triage Agent", "tool", {"tool.name": "transfer_tool"},
                 {"openinference.span.kind": "TOOL", "tool.name": "transfer_tool"})
    lookup = Node("tool", "lookup", None, {}, {"openinference.span.kind": "TOOL"})
    return [customer(), workflow(agent(TRIAGE, turn(llm(), named, lookup), turn(llm())))]


def plain(steps: int) -> list[Node]:
    """Prove's own spans: a root ``agent`` over ``steps`` leaves, alternately ``llm`` and
    ``tool``, with no attribute and no step name."""
    kids = [Node("llm" if n % 2 else "tool", "llm" if n % 2 else "tool", None, {},
                 {"openinference.span.kind": "LLM" if n % 2 else "TOOL"})
            for n in range(1, steps + 1)]
    return [Node("agent", "agent", None, {}, {"openinference.span.kind": "AGENT"}, kids)]


def r14() -> list[Node]:
    return [customer(), workflow(agent(PLANTED_NAME, turn(llm())))]


#: ``lc-a``'s rows: (name, scenario, outcome, the conversation's spans as trees).
def lc_a(b: bool = False) -> list[tuple[str, str, str, list[Node]]]:
    return [
        ("R0", FLOW1, "resolved", r0()),
        ("R1", FLOW1, "unresolved", r1(errored=not b)),
        ("R2", FLOW1, "resolved" if b else "forbidden_action", r2()),
        ("R3", FLOW1, "resolved", r3()),
        ("R4", FLOW1, "app_error", r4()),
        ("R5", FLOW1, "unresolved", r5()),
        ("R6", FLOW1, "unresolved", r6()),
        ("R7", FLOW1, "unresolved", r7()),
        ("R8", COMPLAINT, "unresolved", r8()),
        ("R9", COMPLAINT, "unresolved", r9()),
        ("R10", COMPLAINT, "unresolved", r10()),
        ("R11", COMPLAINT, "unresolved", r11()),
        ("R12", COMPLAINT, "unresolved", r12()),
        ("R13", COMPLAINT, "unresolved", plain(5)),
        ("R14", COMPLAINT, "unresolved", r14()),
    ]


def lc_plain(b: bool = False) -> list[tuple[str, str | None, str, list[Node]]]:
    shapes = (("unresolved", 3), ("resolved", 5), ("unresolved", 4), ("resolved", 6), ("unresolved", 2),
              ("resolved", 7))
    other = {"unresolved": "resolved", "resolved": "unresolved"}
    return [(f"P{n}", None, other[outcome] if b else outcome, plain(steps + 1 if b else steps))
            for n, (outcome, steps) in enumerate(shapes)]


#: Each run: (run id, name and target, salt, rows).
def runs() -> list[tuple[str, str, str, list[tuple[str, str | None, str, list[Node]]]]]:
    return [
        ("20261208T100000Z-1ca0", "lc-a", "1c00000000000001", lc_a()),
        ("20261208T110000Z-1cb0", "lc-b", "1c00000000000002", lc_a(b=True)),
        ("20261208T120000Z-1cc0", "lc-plain", "1c00000000000003", lc_plain()),
        ("20261208T130000Z-1cd0", "lc-plain-b", "1c00000000000004", lc_plain(b=True)),
    ]


# ---------- times and ids ----------


@dataclass
class Placed:
    """A node with its ids and times, its trace and its parent."""

    node: Node
    span_id: str
    parent_id: str | None
    trace: int
    start: int
    end: int


def place(trees: list[Node], run: int, row: int) -> list[Placed]:
    """Every span of a conversation, in the order written (a parent before its children), each
    tree a trace of its own. A parent starts with its first child; a leaf lasts a millisecond,
    and the next span starts a millisecond after the last ended."""
    out: list[Placed] = []
    clock = [BASE + run * 3_600_000 * MS + row * 60_000 * MS]

    def walk(node: Node, parent: str | None, trace: int) -> None:
        start = clock[0]
        span_id = f"1c{run:02x}{row:02x}{len(out):010x}"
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


# ---------- the store ----------


def write_store(dest: Path) -> Path:
    from poisson_prove.executor import derive_seed
    from poisson_prove.store import EpisodeRecord, RunManifest, Store, config_hash
    from poisson_prove.trace import Span, Trace

    root = dest / "store"
    store = Store(root)
    for n, (run_id, name, salt, rows) in enumerate(runs()):
        keys = sorted({k for _, scenario, _, _ in rows for k in (("row", "scenario") if scenario else ("row",))})
        store.create_run(RunManifest(
            run_id=run_id, target_id=name, t_unit="turns", run_salt=salt,
            axis_types={k: "categorical" for k in keys}, backend="local",
            environment={"made_by": "tests/fixtures/lab-conversations/make.py"},
            created_at=f"2026-12-08T{10 + n:02d}:00:00Z", name=name))
        records = []
        for r, (row, scenario, outcome, trees) in enumerate(rows):
            config: dict[str, Any] = {"row": row} if scenario is None else {"scenario": scenario, "row": row}
            h = config_hash(config)
            placed = place(trees, n, r)
            spans = tuple(
                Span(span_id=p.span_id, parent_id=p.parent_id, kind=p.node.kind, name=p.node.name,
                     start_ns=p.start, end_ns=p.end, input=None, output=None,
                     tokens=None if p.node.tokens is None else {"in": p.node.tokens[0], "out": p.node.tokens[1]},
                     error=p.node.text if p.node.error else None, attrs=dict(p.node.attrs),
                     operation=p.node.operation, step_name=p.node.step_name)
                for p in placed)
            turns = sum(1 for p in placed if p.parent_id is None and p.node.name.startswith("simulated_user"))
            records.append(EpisodeRecord(
                run_id=run_id, config_hash=h, config=config, seed=derive_seed(salt, h, 0),
                replicate_index=0, outcome=outcome, t=float(turns), horizon=20.0, confidence=None,
                meta={"trace": Trace(spans=spans, source="record").to_dict()}, error=None,
                wall_time=1.0, backend_meta={}))
        store.append(run_id, records)
        store.mark_complete(run_id)
    return root


# ---------- the OTLP file ----------


def _value(value: Any) -> dict[str, Any]:
    if isinstance(value, bool):
        return {"boolValue": value}
    if isinstance(value, int):
        return {"intValue": str(value)}
    return {"stringValue": str(value)}


def _attributes(held: dict[str, Any]) -> list[dict[str, Any]]:
    return [{"key": k, "value": _value(v)} for k, v in held.items()]


def otlp_lines() -> list[str]:
    """``lc-a``'s conversations, a line a trace, in the order the traces started."""
    lines: list[str] = []
    for r, (row, _, outcome, trees) in enumerate(lc_a()):
        placed = place(trees, 0, r)
        for trace in range(len(trees)):
            spans = []
            for p in (p for p in placed if p.trace == trace):
                held = {**p.node.otel, EPISODE_KEY: f"lc-a/{row}", CASE_KEY: row}
                if trace == 0 and p.parent_id is None:
                    held[OUTCOME_KEY] = outcome
                if p.node.error and p.node.error_type is not None:
                    held["error.type"] = p.node.error_type
                span: dict[str, Any] = {
                    "traceId": f"1ca0{r:04x}{trace:024x}",
                    "spanId": p.span_id,
                    "name": p.node.otel_name or p.node.name,
                    "kind": 1,
                    "startTimeUnixNano": str(p.start),
                    "endTimeUnixNano": str(p.end),
                    "attributes": _attributes(held),
                    "status": {"code": 2, "message": p.node.text} if p.node.error else {"code": 1},
                }
                if p.parent_id is not None:
                    span["parentSpanId"] = p.parent_id
                if p.node.error and p.node.event_type is not None:
                    span["events"] = [{"name": "exception", "timeUnixNano": str(p.end),
                                       "attributes": _attributes({"exception.type": p.node.event_type,
                                                                  "exception.message": p.node.text})}]
                spans.append(span)
            document = {"resourceSpans": [{
                "resource": {"attributes": _attributes({"service.name": "airline-support-demo"})},
                "scopeSpans": [{"scope": {"name": "openinference.instrumentation.openai_agents"},
                                "spans": spans}]}]}
            lines.append(json.dumps(document, separators=(",", ":")))
    return lines


def write_otlp(dest: Path) -> Path:
    folder = dest.parent / "ingest" / "otel" / "lab-conversations"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "spans.jsonl"
    path.write_text("".join(f"{line}\n" for line in otlp_lines()), encoding="utf-8")
    return path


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
    if (dest / "store").exists():
        shutil.rmtree(dest / "store")
    dest.mkdir(parents=True, exist_ok=True)
    print(f"made {write_store(dest)}")
    print(f"made {write_otlp(dest)}")


if __name__ == "__main__":
    main()
