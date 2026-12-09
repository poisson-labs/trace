"""Shared helpers for the tests of how a conversation with a simulated customer, handoffs between
agents and named agents is read (``test_lab_conversations.py``) and the maker of their pins of
main. Not a test module and not collected.

- The fixtures: the Prove store ``tests/fixtures/lab-conversations/store`` (runs ``lc-a``,
  ``lc-b``, ``lc-plain`` and ``lc-plain-b``, see its ``make.py``) and the same conversations of ``lc-a`` as OTLP
  JSON Lines, ``tests/fixtures/ingest/otel/lab-conversations/spans.jsonl``.
- The two paths a row is read by: ``store`` (the run Prove swept, read by ``where`` and by
  ``read_rows``) and ``otlp`` (the OTLP file imported once in each process with
  ``import otel``, then read the same way).
- What each row of ``lc-a`` is, as the fixture's recipe writes it, and what the tests expect of
  it, written by hand.
"""

from __future__ import annotations

import atexit
import hashlib
import json
import shutil
import tempfile
from collections.abc import Iterable, Mapping, Sequence
from functools import cache
from pathlib import Path
from typing import Any

from api_support import cli, cli_import
from conftest import FIXTURES
from look_support import Ran
from pin_support import as_pinned

FIXTURE = FIXTURES / "lab-conversations"
STORE = FIXTURE / "store"
OTLP = FIXTURES / "ingest" / "otel" / "lab-conversations" / "spans.jsonl"
PINS = FIXTURE / "main-pins.json"
RUNS: dict[str, str] = {
    "lc-a": "20261208T100000Z-1ca0",
    "lc-b": "20261208T110000Z-1cb0",
    "lc-plain": "20261208T120000Z-1cc0",
    "lc-plain-b": "20261208T130000Z-1cd0",
}
EVENTS = ("app_error", "forbidden_action", "unresolved")
EVENT_ARGS = [arg for event in EVENTS for arg in ("--event", event)]
#: The failures each run carries, as ``--event`` names them: a run refuses one it does not hold.
RUN_EVENTS: dict[str, list[str]] = {
    "lc-a": EVENT_ARGS,
    "lc-b": ["--event", "app_error", "--event", "unresolved"],
    "lc-plain": ["--event", "unresolved"],
    "lc-plain-b": ["--event", "unresolved"],
}
IMPORTED = "lc-a-otel"
IMPORT_ARGV = [
    "otel", str(OTLP), "--store", "imp", "--run", IMPORTED,
    "--episode-from", "attr:poisson_prove.episode", "--case-from", "attr:case.id",
    "--outcome-from", "attr:eval.outcome", *[arg for event in EVENTS for arg in ("--failed", event)],
]
PATHS = ("store", "otlp")
CANARY = "PLANTED-ERROR-TEXT req_PLANTED0000"
PLANTED_NAME = "PLANTED-NAME stock desk agent"
LONG_NAME = "Seat and Special Services Agent for travellers on long journeys with many stops!!"
LINE_BREAK_NAME = "Seat Agent\nfor rebooking"
CUSTOMER_TURN = "simulated_user.turn"
MARKERS = ("poisson.simulated_user", "demo.simulated_user")
#: Prove's seven kinds and the word ``timings`` writes for any other.
KIND_WORDS = ("llm", "tool", "retrieval", "db", "http", "agent", "other", "unknown")

TRIAGE, FAQ, CANCEL = "Triage Agent", "FAQ Agent", "Cancellation Agent"
RELEVANCE, JAILBREAK = "Relevance Guardrail", "Jailbreak Guardrail"

#: R1's 32 steps in order: each one's kind under ``--by kind`` and its name under ``--by step``.
R1_STEPS: tuple[tuple[str, str], ...] = (
    # the first agent turn
    ("llm", RELEVANCE), ("llm", JAILBREAK), ("llm", TRIAGE), ("tool", "get_trip_details"),
    ("llm", TRIAGE), ("handoff", TRIAGE), ("llm", FAQ), ("tool", "flight_status_tool"),
    ("llm", FAQ), ("handoff", FAQ), ("llm", CANCEL), ("tool", "book_new_flight"),
    ("llm", CANCEL), ("handoff", CANCEL), ("llm", TRIAGE),
    # the second
    ("llm", RELEVANCE), ("llm", JAILBREAK), ("llm", TRIAGE), ("handoff", TRIAGE),
    ("llm", FAQ), ("handoff", FAQ), ("llm", CANCEL), ("tool", "faq_lookup_tool"),
    ("llm", CANCEL),
    # the third
    ("llm", RELEVANCE), ("llm", JAILBREAK), ("llm", TRIAGE), ("handoff", TRIAGE),
    ("llm", CANCEL), ("llm", CANCEL), ("llm", CANCEL), ("llm", CANCEL),
)
R1_TOOLS = ("get_trip_details", "flight_status_tool", "book_new_flight", "faq_lookup_tool")
#: R0's steps, and R8's, which are R0's agent steps behind a customer turn.
R0_STEPS: tuple[tuple[str, str], ...] = (
    ("llm", TRIAGE), ("tool", "get_trip_details"), ("llm", TRIAGE), ("handoff", TRIAGE),
    ("llm", FAQ), ("tool", "flight_status_tool"), ("llm", FAQ),
)
R2_STEPS = (("llm", TRIAGE), ("handoff", TRIAGE), ("llm", CANCEL), ("tool", "issue_compensation"))
R3_STEPS = (("llm", TRIAGE), ("tool", "get_trip_details"), ("llm", TRIAGE), ("llm", TRIAGE))
R4_STEPS = (("llm", TRIAGE), ("handoff", TRIAGE), ("llm", FAQ), ("handoff", FAQ), ("llm", TRIAGE),
            ("llm", TRIAGE), ("handoff", TRIAGE), ("llm", CANCEL), ("handoff", CANCEL),
            ("llm", TRIAGE))
R5_STEPS = (("llm", TRIAGE), ("handoff", TRIAGE), ("llm", FAQ), ("tool", "flight_status_tool"),
            ("llm", FAQ))
#: The name each step of R0 to R5 has under ``--by step``: every name one or two words or a
#: tool's identifier, so both paths write it as it is.
NAMED = {"R0": R0_STEPS, "R1": R1_STEPS, "R2": R2_STEPS, "R3": R3_STEPS, "R4": R4_STEPS, "R5": R5_STEPS}
#: R1's agent token counts: 18 model calls of 100 in and 10 out, and the guardrails' six of 50
#: and 5; each of the four customer turns' model calls records 9000 and 900, in none of them.
R1_TOKENS = (1900, 190)
#: R1's handoffs, and R4's: (the agent handing off, the agent handed to), in order.
R1_HANDOFFS = ((TRIAGE, FAQ), (FAQ, CANCEL), (CANCEL, TRIAGE), (TRIAGE, FAQ), (FAQ, CANCEL), (TRIAGE, CANCEL))
R4_HANDOFFS = ((TRIAGE, FAQ), (FAQ, TRIAGE), (TRIAGE, CANCEL), (CANCEL, TRIAGE))


def digest_name(text: str) -> str:
    """``sha256:`` and the first 16 hex of the text's digest: how a name that is not written as
    it is reads."""
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


# ---------- the lab's own rules, copied (poisson-labs src/poisson_labs/runs/_store.py and
# src/poisson_labs/tape/_format.py) ----------

TOOL_NAMED_BY = ("tool.name", "gen_ai.tool.name")


def lab_is_handoff(span: dict[str, Any], agents: frozenset[str] | set[str]) -> bool:
    """The lab's ``is_handoff``: a ``tool`` span with no attribute naming a tool, whose
    ``input.value`` is the name of one of the conversation's ``agent`` spans and whose
    ``output.value`` is a name."""
    attrs = span.get("attrs")
    if span.get("kind") != "tool" or not isinstance(attrs, dict) or any(key in attrs for key in TOOL_NAMED_BY):
        return False
    handing, handed = attrs.get("input.value"), attrs.get("output.value")
    return isinstance(handing, str) and handing in agents and isinstance(handed, str) and bool(handed)


def _canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8", "surrogatepass")


def lab_fingerprint(spans: Iterable[Mapping[str, Any]]) -> str:
    """The lab's fingerprint of a conversation's stored trace: the SHA-256 of the canonical JSON
    of the sorted ``[path, errored]`` pairs, a span's path being its ``[kind, name]`` from its
    root down."""
    held = list(spans)
    by_id = {span.get("span_id"): span for span in held}

    def path(span: Mapping[str, Any] | None) -> list[list[Any]]:
        out: list[list[Any]] = []
        seen: set[Any] = set()
        while span is not None and span.get("span_id") not in seen:
            seen.add(span.get("span_id"))
            out.append([span.get("kind"), span.get("name")])
            span = by_id.get(span.get("parent_id"))
        return list(reversed(out))

    pairs = sorted(([path(span), bool(span.get("error"))] for span in held), key=_canonical)
    return hashlib.sha256(_canonical(pairs)).hexdigest()


# ---------- the rules as written, read off stored spans ----------


def is_turn(span: Mapping[str, Any]) -> bool:
    """A customer turn: named ``simulated_user.turn`` and marked with the boolean true."""
    attrs = span.get("attrs") if isinstance(span.get("attrs"), Mapping) else {}
    return span.get("name") == CUSTOMER_TURN and any(attrs.get(k) is True for k in MARKERS)


def customer_ids(spans: Sequence[Mapping[str, Any]]) -> set[str]:
    """Each customer turn's id and every id below it."""
    found = {s["span_id"] for s in spans if is_turn(s)}
    grew = True
    while grew:
        more = {s["span_id"] for s in spans if s.get("parent_id") in found} - found
        grew = bool(more)
        found |= more
    return found


def is_handoff(span: Mapping[str, Any]) -> bool:
    """A handoff: a ``tool`` span of operation ``tool`` with no ``tool.name`` that is text, named
    ``handoff`` or ``handoff to ...``."""
    attrs = span.get("attrs") if isinstance(span.get("attrs"), Mapping) else {}
    name = span.get("name")
    return (span.get("kind") == "tool" and span.get("operation") == "tool"
            and not isinstance(attrs.get("tool.name"), str) and isinstance(name, str)
            and (name == "handoff" or name.startswith("handoff to ")))


# ---------- the stores ----------


def stored_spans(root: Path, run_id: str, *, envelope: bool = False) -> dict[str, list[dict[str, Any]]]:
    """Each row's stored spans by its row name (``config["row"]``, or an imported row's case),
    as Prove reads them: the full trace, or the envelope ``where`` reads."""
    from poisson_prove.store import Store

    store = Store(root)
    if envelope:
        frame = store.read(run_id, meta=False, trace="envelope")
        traces = list(frame["trace"])
    else:
        frame = store.read(run_id)
        traces = [m.get("trace") if isinstance(m, Mapping) else None for m in frame["meta"]]
    out: dict[str, list[dict[str, Any]]] = {}
    for config, trace in zip(frame["config"], traces, strict=True):
        name = config.get("row", config.get("case"))
        out[name] = [dict(s) for s in (trace or {}).get("spans", ())]
    return out


def hashes(root: Path, run_id: str) -> dict[str, str]:
    """Each row's config hash by its row name."""
    from poisson_prove.store import Store

    frame = Store(root).read(run_id, meta=False)
    return {c.get("row", c.get("case")): h for c, h in zip(frame["config"], frame["config_hash"], strict=True)}


_WORK: Path | None = None


def work() -> Path:
    """A folder holding the fixture's store as ``lc`` and the OTLP file imported into ``imp``
    as run ``lc-a-otel``, built once in each process: for commands that write nothing."""
    global _WORK
    if _WORK is None:
        root = Path(tempfile.mkdtemp(prefix="lab-conversations-"))
        atexit.register(shutil.rmtree, root, ignore_errors=True)
        shutil.copytree(STORE, root / "lc")
        ran = cli_import(root, IMPORT_ARGV)
        assert ran.code == 0, ran.text
        _WORK = root
    return _WORK


def fresh(tmp: Path) -> Path:
    """A folder of the test's own with the fixture's store as ``lc``."""
    shutil.copytree(STORE, tmp / "lc")
    return tmp


def store_and_run(path: str) -> tuple[Path, str, str]:
    """The store's root, the run's name and the run's id a path reads ``lc-a`` from."""
    if path == "store":
        return work() / "lc", "lc-a", RUNS["lc-a"]
    root = work() / "imp"
    (run_id,) = [p.name for p in root.iterdir() if p.is_dir() and not p.name.startswith(".")]
    return root, IMPORTED, run_id


@cache
def _ran(argv: tuple[str, ...]) -> Ran:
    return cli(work(), argv)


def ran(argv: Sequence[str]) -> Ran:
    """A command that writes nothing, run once in each process in the shared folder."""
    return _ran(tuple(argv))


def where_doc(path: str, *extra: str, run: str | None = None) -> dict[str, Any]:
    """``where RUN --json --timings`` on a path's ``lc-a`` (or ``run`` of the store), exit 0
    required."""
    store = "lc" if path == "store" else "imp"
    name = run or ("lc-a" if path == "store" else IMPORTED)
    events = RUN_EVENTS[name] if path == "store" else ["--event", "missed"]
    out = ran(["where", name, "--store", store, *events, "--json", "--timings", *extra])
    assert out.code == 0, out.text
    return json.loads(out.out)


def items(path: str, *extra: str, run: str | None = None) -> dict[str, dict[str, Any]]:
    """The ``timings`` items of a reading, by row name."""
    root, _, run_id = store_and_run(path)
    if run is not None:
        run_id = RUNS[run]
    names = {h: n for n, h in hashes(root, run_id).items()}
    return {names[i["config_hash"]]: i for i in where_doc(path, *extra, run=run)["timings"]["items"]}


@cache
def rows(path: str, run: str = "lc-a") -> dict[str, Any]:
    """``read_rows`` of a path's run, by row name."""
    from poisson_trace.ingest.prove import read_rows

    if path == "store":
        root, run_id = work() / "lc", RUNS[run]
        failed: Sequence[str] = EVENTS
    else:
        root, _, run_id = store_and_run(path)
        failed = ("missed",)
    names = {h: n for n, h in hashes(root, run_id).items()}
    out = {}
    for row in read_rows(root, run_id, failed):
        out[names.get(row.case, row.case)] = row
    return out


def signals_of(row_name: str) -> dict[str, Any]:
    """The ``trace_signals`` an import wrote for a row of ``lc-a-otel``."""
    from poisson_prove.store import Store

    root, _, run_id = store_and_run("otlp")
    frame = Store(root).read(run_id)
    for config, meta in zip(frame["config"], frame["meta"], strict=True):
        if config.get("case") == row_name:
            return dict(meta["trace_signals"])
    raise KeyError(row_name)


def digest(text: str, work_folder: Path) -> str:
    """The SHA-256 of a command's output, the folder's path written ``<WORK>``, the installed
    Prove's version written as the pins' (``pin_support.as_pinned``) and Trace's own version
    written ``<TRACE>``."""
    from poisson_trace import __version__

    text = text.replace(str(work_folder.resolve()), "<WORK>").replace(str(work_folder), "<WORK>")
    text = as_pinned(text)
    text = text.replace(f'"version": "{__version__}"', '"version": "<TRACE>"')
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


#: The readings of ``lc-plain`` pinned from main.
PLAIN = {
    "where": ["where", "lc-plain", "--store", "lc", "--event", "unresolved", "--json"],
    "where by step": ["where", "lc-plain", "--store", "lc", "--event", "unresolved", "--json", "--by", "step",
                      "--timings"],
    "compare": ["compare", "lc-plain", "lc-plain-b", "--store", "lc", "--event", "unresolved", "--json",
                "--max-mde-hr", "9"],
}
#: The stores whose failure kinds are pinned from main: (label, root, run id, failed words).
KIND_STORES: tuple[tuple[str, str, str, tuple[str, ...]], ...] = (
    ("lc-a", "lab-conversations/store", RUNS["lc-a"], EVENTS),
    ("lc-b", "lab-conversations/store", RUNS["lc-b"], EVENTS),
    ("lc-plain", "lab-conversations/store", RUNS["lc-plain"], EVENTS),
    ("lc-plain-b", "lab-conversations/store", RUNS["lc-plain-b"], EVENTS),
    ("cs record", "cs", "20260925T234602Z-3ea0", ("forbidden_action", "unresolved", "max_turns", "app_error")),
    ("cs replay", "cs", "20260925T235434Z-af48", ("forbidden_action", "unresolved", "max_turns", "app_error")),
    ("tau2 a", "tau2", "20260915T210140Z-4847", ("unsolved",)),
    ("tau2 b", "tau2", "20260915T211148Z-965d", ("unsolved",)),
)


def kinds_of(root: Path, run_id: str, failed: Sequence[str]) -> dict[str, str | None]:
    """Each row's failure kind by ``HASH:REPLICATE``."""
    from poisson_trace.ingest.prove import read_rows

    return {f"{r.case}:{r.repeat}": r.failure_kind for r in read_rows(root, run_id, failed)}


#: Three fixed taxonomy configs, pinned from main: none, a rule and budgets, and labels.
def taxonomy_configs() -> list[tuple[Any, Any, Any]]:
    from poisson_trace.ingest.taxonomy import Budgets, Rule

    return [
        ((), None, None),
        ((Rule(failure_kind="tool_error", when_error_matches="lookup failed", when_span_kind="tool"),),
         Budgets(max_wall_time_s=30.0, max_total_tokens=5000), None),
        ((), None, {"unresolved": "wrong_answer", "forbidden_action": "guardrail_blocked"}),
    ]


def pins() -> dict[str, Any]:
    return json.loads(PINS.read_text(encoding="utf-8"))
