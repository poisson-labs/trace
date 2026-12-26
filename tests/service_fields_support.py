"""Shared helpers for the tests of the service fields and the memory calls an import records
(``test_service_fields_*.py``): the names, the planted files, the tests' own reading of a capture
and what main prints. Not a test module and not collected.

- **The names.** The six keys the record gains, the four attributes a stored span gains, and the
  seven memory operations, written here once, by hand.
- **The written form.** ``written`` is the rule for a service's name, namespace, version and
  environment, on the row and on the span.
- **The planted files.** ``svc_*`` each write one OpenTelemetry file about where a service's four
  values are found, ``p_mem`` the file of memory calls, ``p_mem_source_type`` the one of a span
  that only looks like MLflow's, and ``p_swept`` a run written through Prove's own store.
- **The extractor.** ``expected_rows`` and ``expected_spans`` read the four out of a capture by
  this module's own reading of the rules, sharing no code with ``src/``.
- **The pins.** ``pinned`` takes what a checkout prints and stores for the committed captures, the
  planted files and the store 0.6.0 wrote. ``tests/fixtures/service-fields/make_main_pins.py``
  takes it on main; the tests take it again and compare.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from conftest import FIXTURES
from conversation_support import (
    OTEL_DEFAULT,
    R_OTEL,
    Capture,
    Span,
    _traces,
    argv_of,
    conversations_of,
    installed_versions,
    lookup,
    read_files,
)
from look_support import Ran, chdir, trace, trace_import
from otel_support import (
    CASE_KEY,
    EPOCH,
    MS,
    NO_END,
    OTEL,
    OUTCOME_KEY,
    STARTED,
    beside,
    kv,
    otel_argv,
    sid,
    tid,
    write_json,
    write_jsonl,
)
from otel_support import span as otel_span
from pin_support import as_pinned

HERE = FIXTURES / "service-fields"
PINS = HERE / "main-pins.json"
S_060 = HERE / "store-0.6.0"
#: The commit whose package the pins were taken with: main before the service fields.
MAIN = "2e0cb86c7b870ea0c243f92bfa1c507c20175d0f"

# ---------- the names ----------

#: The record's keys as 0.6.0 writes them, in order.
KEYS_060 = (
    "schema", "case", "repeat", "outcome", "failure_kind", "error_type", "error_span_kind", "wall_time_s",
    "working_time_s", "ttft_s", "input_chars", "output_chars", "input_tokens", "output_tokens", "cached_tokens",
    "reasoning_tokens", "total_tokens", "cost_usd", "steps", "horizon", "llm_calls", "tool_call_count",
    "tool_error_count", "tool_calls", "retries", "score", "scores", "feedback", "signals", "source_id", "started_at",
    "ended",
)
#: The row's four, and the two of the memory calls: the six the record gains, in order.
FOUR = ("service_name", "service_namespace", "service_version", "deployment_environment")
MEMORY_KEYS = ("memory_call_count", "memory_calls")
SIX = (*FOUR, *MEMORY_KEYS)
#: The fields ``Row`` gains: the count is the length of the calls and no field.
ROW_FIELDS = (*FOUR, "memory_calls")
#: The four attributes a stored span gains, in the order of the row's four.
NAME, NAMESPACE, VERSION, ENVIRONMENT = (
    "service.name", "service.namespace", "service.version", "deployment.environment.name")
ATTRS = (NAME, NAMESPACE, VERSION, ENVIRONMENT)
#: The older name of the environment, read where the newer is on no level.
OLDER = "deployment.environment"
FIVE = (*ATTRS, OLDER)
CALL_KEYS = ("operation", "status", "duration_s", "error_type")
#: The memory operations the GenAI conventions list.
SEVEN = ("search_memory", "create_memory", "update_memory", "upsert_memory", "delete_memory", "create_memory_store",
         "delete_memory_store")
LEFT_OUT = "attribute keys left out"
#: The five things of a row that count its steps and calls, which no memory call moves.
COUNTED = ("llm_calls", "tool_call_count", "tool_calls", "steps", "retries")


def digest(text: str) -> str:
    """A text as its digest: ``sha256:`` and 16 hex of its bytes, a lone surrogate's among them."""
    return "sha256:" + hashlib.sha256(text.encode("utf-8", "surrogatepass")).hexdigest()[:16]


def written(value: Any) -> str | None:
    """One of the four as it is written: a value that is not text spelt as JSON first; a blank one
    None; printable text of at most 80 characters with no space at either end whole; the rest a
    digest."""
    text = value if isinstance(value, str) else json.dumps(value)
    if not text.strip():
        return None
    if len(text) <= 80 and text.isprintable() and text == text.strip():
        return text
    return digest(text)


# ---------- the planted files: where a service's four values are ----------

AGENT = {"gen_ai.operation.name": "invoke_agent", "gen_ai.agent.name": "helper"}
CHAT = {"gen_ai.operation.name": "chat", "gen_ai.request.model": "small-model"}
TOOL = {"gen_ai.operation.name": "execute_tool", "gen_ai.tool.name": "get_price"}


def group(spans: Sequence[dict[str, Any]], resource: Mapping[str, Any] | None = None,
          scope: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """One ``resourceSpans`` entry: ``spans`` under one scope and one resource, each with exactly
    the attributes given."""
    return {"resource": {"attributes": kv(resource)},
            "scopeSpans": [{"scope": {"name": "app.instrumentation", "version": "1.0", "attributes": kv(scope)},
                            "spans": list(spans)}]}


def request(*groups: dict[str, Any]) -> dict[str, Any]:
    return {"resourceSpans": list(groups)}


def at(n: int, ms: float = 0) -> int:
    """``ms`` milliseconds into the n-th planted conversation."""
    return EPOCH + n * 10_000 * MS + int(ms * MS)


def root(n: int, *, trace: int | None = None, start: float = 0, end: float | str = 1000, outcome: str | None = None,
         status: str | None = None, **attrs: Any) -> dict[str, Any]:
    """The root of the n-th conversation, an agent's span with its case and, where given, its outcome."""
    t = n if trace is None else trace
    held = {**AGENT, CASE_KEY: f"c{n:02d}", **({} if outcome is None else {OUTCOME_KEY: outcome}), **attrs}
    return otel_span(tid(t), sid(t, 0), "invoke_agent helper", at(n, start),
                     end if isinstance(end, str) else at(n, end), attrs=held, status=status)


def child(n: int, k: int, attrs: Mapping[str, Any], *, trace: int | None = None, start: float | None = None,
          end: float | str | None = None, parent: int = 0, name: str = "step", status: str | None = None,
          message: str | None = None) -> dict[str, Any]:
    """The k-th span under the root of the n-th conversation, 10 ms long, 20 ms after the last."""
    t = n if trace is None else trace
    began = 20 * k if start is None else start
    ended = began + 10 if end is None else end
    return otel_span(tid(t), sid(t, k), name, at(n, began), ended if isinstance(ended, str) else at(n, ended),
                     parent=sid(t, parent), attrs=attrs, status=status, message=message)


SHOP = {NAME: "agent", NAMESPACE: "shop", VERSION: "1.4.0", ENVIRONMENT: "production"}
PRICING = {NAME: "pricing", VERSION: "3.2.0"}
#: Resource attributes that are never stored, whatever sits beside them.
UNSTORED = {"host.name": "PLANTED-HOST", "deployment.note": "PLANTED-RES", "process.command_line": "PLANTED-CMD"}


@dataclass(frozen=True)
class Planted:
    """One planted file: where it is, the flags its import takes past the three declarations, and
    the declarations where they are not the defaults."""

    path: Path
    extra: tuple[str, ...] = ()
    episode: str = "trace"
    case: str = f"attr:{CASE_KEY}"
    outcome: str = "status"

    def argv(self, store: Path | str, run: str, *more: Any) -> list[str]:
        return otel_argv(self.path, store, run, "--started", STARTED, *self.extra, *more, episode=self.episode,
                         case=self.case, outcome=self.outcome)


def a_payload() -> dict[str, Any]:
    """The agent's service, with the tool's span in another and a span whose resource names none.
    The tool's service has a clock two milliseconds behind, so its span starts before the root."""
    return request(
        group([child(1, 1, TOOL, start=-2, end=30)], {**PRICING, **UNSTORED}),
        group([root(1), child(1, 2, CHAT)], {**SHOP, **UNSTORED}, {"scope.note": "PLANTED-SCOPE"}),
        group([child(1, 3, CHAT)], UNSTORED),
    )


def svc_a(folder: Path) -> Planted:
    return Planted(write_jsonl(folder / "a.jsonl", a_payload()))


#: Of ``svc_b``, each span's place and the value it is stored with: the span's own, its scope's,
#: its resource's, and the resource's under an empty value of its own.
B_WANT = {1: "own-1", 2: "scope-1", 3: "resource-1", 4: "resource-1", 5: "scope-1"}


def svc_b(folder: Path, key: str) -> Planted:
    """One key at each of its levels: on the span, the scope and the resource, all different; on
    the scope and the resource; on the resource alone; empty on the span over the resource; empty
    on the span over the scope."""
    resource, scope = {key: "resource-1"}, {key: "scope-1"}
    return Planted(write_jsonl(folder / "b.jsonl", request(
        group([root(1), child(1, 3, CHAT), child(1, 4, {**CHAT, key: ""})], resource),
        group([child(1, 1, {**CHAT, key: "own-1"}), child(1, 2, CHAT), child(1, 5, {**CHAT, key: ""})], resource, scope),
    )))


#: Of ``svc_c``, each span's place and the environment it is stored with.
C_WANT = {1: "newer-own", 2: "newer-scope", 3: "newer-resource", 4: "newer-resource", 5: "newer-scope", 6: "older-own",
          7: "older-scope", 8: "older-resource", 9: "older-resource", 10: "older-own"}


def svc_c(folder: Path) -> Planted:
    """Both names of the environment: together on the span (1), the scope (2) and the resource (3);
    the newer on the resource under the older on the span (4) and the newer on the scope under the
    older on the span (5); the older alone on the span (6), the scope (7) and the resource (8); the
    newer empty on every level over the older (9, 10)."""
    return Planted(write_jsonl(folder / "c.jsonl", request(
        group([root(1), child(1, 1, {**CHAT, OLDER: "older-own", ENVIRONMENT: "newer-own"}),
               child(1, 6, {**CHAT, OLDER: "older-own"})], {NAME: "agent"}),
        group([child(1, 2, CHAT)], {NAME: "agent"}, {OLDER: "older-scope", ENVIRONMENT: "newer-scope"}),
        group([child(1, 3, CHAT)], {OLDER: "older-resource", ENVIRONMENT: "newer-resource"}),
        group([child(1, 4, {**CHAT, OLDER: "older-own"})], {ENVIRONMENT: "newer-resource"}),
        group([child(1, 5, {**CHAT, OLDER: "older-own"})], {NAME: "agent"}, {ENVIRONMENT: "newer-scope"}),
        group([child(1, 7, CHAT)], {NAME: "agent"}, {OLDER: "older-scope"}),
        group([child(1, 8, CHAT), child(1, 9, {**CHAT, ENVIRONMENT: ""}),
               child(1, 10, {**CHAT, ENVIRONMENT: "", OLDER: "older-own"})], {ENVIRONMENT: "", OLDER: "older-resource"}),
    )))


EIGHTY, EIGHTY_ONE = "v" * 80, "w" * 81
TABBED = "PLANTED\tTAB"
#: Of ``svc_d``, ``svc_e`` and ``svc_m``: each value and how it is written, spelt out.
VALUES: dict[str, tuple[Any, str | None]] = {
    "80 characters": (EIGHTY, EIGHTY),
    "81 characters": (EIGHTY_ONE, digest(EIGHTY_ONE)),
    "a tab inside": (TABBED, digest(TABBED)),
    "a space at the end": ("1.1.0 ", digest("1.1.0 ")),
    "a space at the start": (" 1.1.0", digest(" 1.1.0")),
    "a space inside": ("price desk", "price desk"),
    "only spaces": ("   ", None),
    "the number 2": (2, "2"),
    "true": (True, "true"),
    "a list": (["a", "b"], '["a", "b"]'),
    "a long list": (["part-of-a-long-list"] * 6, digest(json.dumps(["part-of-a-long-list"] * 6))),
    "an unnamed service": ("unknown_service:python", "unknown_service:python"),
    "a lone surrogate": ("shop\ud800desk", digest("shop\ud800desk")),
}


def svc_value(folder: Path, value: Any) -> Planted:
    """``value`` as each of the four, on the resource of a whole conversation."""
    held = dict.fromkeys(ATTRS, value)
    return Planted(write_jsonl(folder / "d.jsonl", request(group([root(1), child(1, 1, CHAT)], held))))


def svc_f(folder: Path, *, own: bool) -> Planted:
    """``svc_a``'s spans as Phoenix's span export writes them, with no resource and no scope;
    ``own`` puts a name and an older environment on the root and a version on the tool's span."""
    spans = []
    for held in a_payload()["resourceSpans"]:
        for raw in held["scopeSpans"][0]["spans"]:
            attrs = list(raw["attributes"])
            if own and raw["spanId"] == sid(1, 0):
                attrs += kv({NAME: "agent", OLDER: "production"})
            if own and raw["spanId"] == sid(1, 1):
                attrs += kv({VERSION: "3.2.0"})
            spans.append({"trace_id": raw["traceId"], "span_id": raw["spanId"],
                          "parent_span_id": raw.get("parentSpanId"), "name": raw["name"],
                          "start_time_unix_nano": int(raw["startTimeUnixNano"]),
                          "end_time_unix_nano": int(raw["endTimeUnixNano"]), "status": {"code": 0},
                          "attributes": attrs, "events": []})
    return Planted(write_json(folder / "f.json", {"data": spans, "next_cursor": None}))


SESSION = "session.id"


def svc_g(folder: Path) -> Planted:
    """One conversation of two traces, the same service at 1.4.0 and then, after a deploy, at 1.5.0;
    the later trace is written first."""
    later = [root(1, trace=2, start=5000, end=6000, **{SESSION: "s-1"}), child(1, 1, CHAT, trace=2, start=5020)]
    first = [root(1, **{SESSION: "s-1"}), child(1, 1, CHAT)]
    return Planted(write_jsonl(folder / "g.jsonl", request(group(later, {**SHOP, VERSION: "1.5.0"})),
                               request(group(first, SHOP))), episode=f"attr:{SESSION}")


def svc_h(folder: Path) -> Planted:
    """A span whose own version is not its resource's."""
    return Planted(write_jsonl(folder / "h.jsonl", request(
        group([root(1), child(1, 1, {**CHAT, VERSION: "9.9.9"}), child(1, 2, CHAT)], SHOP))))


def svc_i(folder: Path, *, second: bool) -> Planted:
    """A root whose own version is three spaces, under a resource that says 1.1.0; ``second`` adds a
    conversation whose root holds 1.1.0."""
    groups = [group([root(1, **{VERSION: "   "}), child(1, 1, CHAT)], {NAME: "agent", VERSION: "1.1.0"})]
    if second:
        groups.append(group([root(2), child(2, 1, CHAT)], {NAME: "agent", VERSION: "1.1.0"}))
    return Planted(write_jsonl(folder / "i.jsonl", request(*groups)))


SPACED = "1.1.0 "


def svc_j(folder: Path, *select: str) -> Planted:
    """Two conversations, whose roots hold 1.1.0 and 1.1.0 with a space after it."""
    return Planted(write_jsonl(folder / "j.jsonl", request(
        group([root(1), child(1, 1, CHAT)], {NAME: "agent", VERSION: "1.1.0"}),
        group([root(2), child(2, 1, CHAT)], {NAME: "agent", VERSION: SPACED}))), extra=select)


def svc_k(folder: Path) -> Planted:
    """A conversation with no root: three spans whose parents are not in the file. The first holds a
    name and no version, the second another name and a version, the third all but a namespace, which
    none holds."""
    earlier = child(1, 1, {**CHAT, CASE_KEY: "c01"}, parent=90)
    later = child(1, 2, {**CHAT, CASE_KEY: "c01"}, parent=91)
    last = child(1, 3, {**CHAT, CASE_KEY: "c01"}, parent=92)
    return Planted(write_jsonl(folder / "k.jsonl", request(
        group([last], {NAME: "third", VERSION: "3.0.0", ENVIRONMENT: "staging"}),
        group([later], {NAME: "second", VERSION: "2.0.0"}), group([earlier], {NAME: "first"}))),
        extra=("--never-ended", "failed"))


#: Of ``svc_l``, the place of each span that carries an odd version, or the older environment, as
#: its own attribute, and the version it is stored with.
L_VERSIONS = {1: None, 2: digest(SPACED), 3: "2", 4: "1.1.0"}


def svc_l(folder: Path, *select: str) -> Planted:
    """Spans that carry, as their own attributes, a version of three spaces (1), one with a space at
    its end (2) and the number 2 (3), and the older environment (4, and the root) under a resource
    that holds the newer with another value. ``select`` names a key of the root."""
    spans = [root(1, **{OLDER: "older-own"}), child(1, 1, {**CHAT, VERSION: "   "}),
             child(1, 2, {**CHAT, VERSION: SPACED}), child(1, 3, {**CHAT, VERSION: 2}),
             child(1, 4, {**CHAT, OLDER: "older-own"})]
    return Planted(write_jsonl(folder / "l.jsonl", request(
        group(spans, {NAME: "agent", VERSION: "1.1.0", ENVIRONMENT: "newer-resource"}))), extra=select)


#: The planted files about where a conversation started.
SVC: dict[str, Callable[[Path], Planted]] = {"a": svc_a, "g": svc_g, "k": svc_k}

# ---------- the planted files: memory calls ----------

#: What a memory span can hold that is never stored: a store's id and a record's, the query and
#: the records.
MEMORY_TEXT = {"gen_ai.memory.store.id": "PLANTED-STOREID", "gen_ai.memory.record.id": "PLANTED-RECID",
               "gen_ai.memory.query.text": "PLANTED-QUERY what does the caller owe",
               "gen_ai.memory.records": "PLANTED-RECORDS the caller owes nothing"}
MEMORY_ERROR = "MemoryUnavailable"


@dataclass(frozen=True)
class Mem:
    """One span of ``p_mem``: its place, its attributes, the memory call it is (None where it is
    none) and the kind Prove stores it under."""

    at: int
    attrs: Mapping[str, Any]
    operation: str | None
    kind: str
    status: str | None = None
    error_type: str | None = None
    ended: bool = True
    parent: int = 0
    name: str = "recall"


def _op(word: str, **more: Any) -> dict[str, Any]:
    return {"gen_ai.operation.name": word, **MEMORY_TEXT, **{k.replace("__", "."): v for k, v in more.items()}}


SIMULATED = 20
#: The first conversation of ``p_mem``: every span under its root.
MEM: tuple[Mem, ...] = (
    Mem(1, _op("search_memory"), "search_memory", "other"),
    Mem(2, _op("create_memory", error__type=MEMORY_ERROR), "create_memory", "other", status="error",
        error_type=MEMORY_ERROR),
    Mem(3, _op("update_memory"), "update_memory", "other", ended=False),
    # an error's type on a call that did not fail
    Mem(4, _op("upsert_memory", error__type="Ignored"), "upsert_memory", "other"),
    Mem(5, _op("delete_memory"), "delete_memory", "other", status="ok"),
    Mem(6, _op("create_memory_store"), "create_memory_store", "other"),
    Mem(7, _op("delete_memory_store"), "delete_memory_store", "other"),
    Mem(8, _op(" search_memory "), "search_memory", "other"),
    Mem(9, _op("SEARCH_MEMORY"), None, "other"),
    Mem(10, {"mlflow.spanType": '"MEMORY"'}, "memory", "other"),
    Mem(11, {"mlflow.spanType": "memory"}, "memory", "other"),
    Mem(12, _op("search_memory", openinference__span__kind="TOOL"), "search_memory", "tool"),
    Mem(13, _op("search_memory", db__system="redis"), "search_memory", "db"),
    Mem(14, _op("search_memory", traceloop__span__kind="tool"), "search_memory", "tool"),
    Mem(15, {"gen_ai.operation.name": "retrieval", **MEMORY_TEXT}, None, "retrieval"),
    Mem(16, {"gen_ai.operation.name": "execute_tool", "gen_ai.tool.name": "save_memory"}, None, "tool",
        name="execute_tool save_memory"),
    Mem(17, CHAT, None, "llm"),
    Mem(SIMULATED, {"poisson.simulated_user": True}, None, "other", name="simulated_user.turn"),
    Mem(21, _op("search_memory"), None, "other", parent=SIMULATED),
)
#: Two more memory calls that start together, the one with the later id written first.
TOGETHER = (31, 30)
#: The other conversations of ``p_mem``: how each ends (its last step's attributes) and its memory
#: calls. The second holds none.
MEM_ENDS: dict[int, tuple[Mapping[str, Any], tuple[str, ...], str]] = {
    2: (CHAT, (), "pass"),
    3: (_op("search_memory"), ("search_memory",), "fail"),
    4: (_op("search_memory", openinference__span__kind="TOOL"), ("search_memory",), "fail"),
    5: (_op("search_memory", db__system="redis"), ("search_memory",), "fail"),
    6: ({"mlflow.spanType": '"MEMORY"'}, ("memory",), "fail"),
    7: ({"mlflow.spanType": '"TOOL"', "gen_ai.tool.name": "save_memory"}, (), "fail"),
    8: (CHAT, (), "pass"),
}
MEM_SERVICE = {NAME: "agent", VERSION: "1.0.0"}
MEM_FLAGS = ("--failed", "fail")


def mem_calls(n: int) -> list[dict[str, Any]]:
    """The memory calls of the n-th conversation of ``p_mem``, as its record holds them."""
    if n > 1:
        return [{"operation": word, "status": "ok", "duration_s": 0.01, "error_type": None}
                for word in MEM_ENDS[n][1]]
    out = [{"operation": m.operation, "status": "error" if m.status == "error" else "ok",
            "duration_s": 0.01 if m.ended else None, "error_type": m.error_type}
           for m in MEM if m.operation is not None]
    return out + [{"operation": word, "status": "ok", "duration_s": 0.01, "error_type": None}
                  for word in ("delete_memory", "search_memory")]


def p_mem(folder: Path, name: str = "mem.jsonl") -> Planted:
    """Eight conversations. The first holds one span of each memory operation and the odd ones
    beside them; the second and the eighth hold none; the rest end, failed, on a memory call or on
    a tool whose name says memory. The spans are written last first."""
    spans = [root(1, outcome="pass", **MEMORY_TEXT)]
    for m in MEM:
        spans.append(child(1, m.at, m.attrs, end=None if m.ended else NO_END, parent=m.parent, name=m.name,
                           status=m.status, message="PLANTED-MESSAGE" if m.status == "error" else None))
    # two that start together: the one with the earlier id is the delete
    for k, word in zip(TOGETHER, ("search_memory", "delete_memory"), strict=True):
        spans.append(child(1, k, _op(word), start=700))
    groups = [group(spans[::-1], MEM_SERVICE)]
    for n, (last, _, outcome) in MEM_ENDS.items():
        groups.append(group([root(n, outcome=outcome, **MEMORY_TEXT), child(n, 1, CHAT),
                             child(n, 2, last, name="recall")], MEM_SERVICE))
    return Planted(write_jsonl(folder / name, request(*groups)), extra=MEM_FLAGS, outcome=f"attr:{OUTCOME_KEY}")


def p_mem_source_type(folder: Path) -> Planted:
    """A conversation whose root and a step of it hold ``source.type`` ``MEMORY`` as their own
    attribute and are not MLflow's, imported with that key as the case."""
    held = {"source.type": "MEMORY"}
    return Planted(write_jsonl(folder / "typed.jsonl", request(
        group([root(1, **held), child(1, 1, held, name="recall")], MEM_SERVICE))), case="attr:source.type")


# ---------- a run Prove swept ----------

SWEPT_ERROR = "PLANTED-SPAN-ERROR the store did not answer"
T0 = 1_780_000_000_000_000_000


def _swept_span(n: int, operation: str | None, **over: Any) -> dict[str, Any]:
    return {"span_id": f"s{n:02d}", "parent_id": "s00", "kind": "other", "name": "step", "operation": operation,
            "start_ns": T0 + n * 10 * MS, "end_ns": T0 + n * 10 * MS + 5 * MS, **over}


def swept_spans() -> list[dict[str, Any]]:
    """The first try's spans, the last first."""
    turn = {"name": "simulated_user.turn", "attrs": {"poisson.simulated_user": True}}
    out = [
        _swept_span(0, "invoke_agent", kind="agent", parent_id=None, name="agent", end_ns=T0 + 500 * MS),
        _swept_span(1, "search_memory"),
        _swept_span(2, "create_memory", error=SWEPT_ERROR),
        _swept_span(3, "delete_memory", end_ns=None),
        _swept_span(4, None, **turn),
        _swept_span(5, "search_memory", parent_id="s04"),
        _swept_span(6, "retrieval", kind="retrieval"),
        _swept_span(7, "execute_tool", kind="tool", name="save_memory"),
    ]
    return out[::-1]


def p_swept(store: Path, run: str = "swept") -> None:
    """A run of three tries written through Prove's own store and not imported: one with memory
    calls, one with stored spans and none, one with no stored span."""
    from poisson_prove import trace as prove_trace
    from poisson_prove.store import EpisodeRecord, RunManifest, Store, config_hash

    held = Store(store)
    config = {"case": "c1"}
    held.create_run(RunManifest(run_id=run, target_id="agent", t_unit="steps", run_salt="t",
                                axis_types={"case": "categorical"}, backend="test", environment={},
                                created_at="2026-09-05T18:54:07Z"))
    plain = [_swept_span(0, "invoke_agent", kind="agent", parent_id=None, name="agent", end_ns=T0 + 500 * MS),
             _swept_span(1, "chat", kind="llm", name="small-model")]
    metas: list[dict[str, Any]] = [
        {"trace": {"schema": prove_trace.SCHEMA, "spans": spans}} for spans in (swept_spans(), plain)]
    held.append(run, [
        EpisodeRecord(run_id=run, config_hash=config_hash(config), config=config, seed=i, replicate_index=i,
                      outcome="unsolved" if i == 0 else "solved", t=1.0, horizon=1.0, confidence=None, meta=meta,
                      error=None, wall_time=1.0, backend_meta={})
        for i, meta in enumerate([*metas, {}])
    ])
    held.mark_complete(run)


# ---------- the extractor ----------


@dataclass(frozen=True)
class Started:
    """Where a conversation started, read from the files: its first root, or its first trace's top
    spans, the earliest first; and the four found there, each by itself."""

    id: str
    spans: tuple[Span, ...]
    four: dict[str, str | None]
    #: of each of the four, the span it was read from
    at: dict[str, str]


def environment(span: Span) -> Any:
    """A span's environment: the newer name on any level, else the older."""
    found = lookup(span, ENVIRONMENT)
    return lookup(span, OLDER) if found is None else found


def held_of(span: Span, attr: str) -> Any:
    return environment(span) if attr == ENVIRONMENT else lookup(span, attr)


def expected_rows(capture: Capture) -> dict[str, Started]:
    """Of each conversation of a capture, by its id, where it started and its four, by this
    module's own reading of the files."""
    traces = {t.id: t for t in _traces(read_files(list(capture.files)).spans)}
    out = {}
    for exp in conversations_of(capture):
        first = traces[exp.traces[0]]
        ids = {s.id for s in first.spans}
        tops = [s for s in first.spans if s.parent is None or s.parent not in ids]
        spans = (first.root,) if first.root is not None else tuple(sorted(tops, key=lambda s: (s.start or 0, s.id)))
        four: dict[str, str | None] = dict.fromkeys(FOUR)
        places: dict[str, str] = {}
        for field, attr in zip(FOUR, ATTRS, strict=True):
            for span in spans:
                value = held_of(span, attr)
                if value is not None:
                    four[field], places[field] = written(value), span.id
                    break
        out[exp.id] = Started(exp.id, spans, four, places)
    return out


def expected_spans(files: Sequence[Path]) -> dict[tuple[str, str], dict[str, str]]:
    """Of every span of the files, by its trace and its id, those of the four it is stored with."""
    out = {}
    for span in read_files(list(files)).spans:
        found = {attr: written(value) for attr in ATTRS if (value := held_of(span, attr)) is not None}
        out[(span.trace, span.id)] = {attr: text for attr, text in found.items() if text is not None}
    return out


def marked_memory(files: Sequence[Path]) -> int:
    """How many spans of the files a source marks as a memory call."""
    n = 0
    for span in read_files(list(files)).spans:
        operation = span.attrs.get("gen_ai.operation.name")
        own = str(span.attrs.get("mlflow.spanType", "")).strip('"').upper()
        n += (isinstance(operation, str) and operation.strip() in SEVEN) or own == "MEMORY"
    return n


# ---------- the imports the tests make ----------

R_PHOENIX_V1: tuple[Capture, ...] = tuple(
    Capture(f"phoenix/otlpv1-{v}.json", "otel", (beside("phoenix", f"otlpv1-{v}.json"),), OTEL_DEFAULT)
    for v in ("old", "new"))
R_OPENLIT: tuple[Capture, ...] = tuple(c for c in R_OTEL if c.name in ("openlit/old.jsonl", "openlit/new.jsonl"))
R_COLLECTOR = OTEL / "collector" / "traces.jsonl"


def by_name(capture: Capture) -> str:
    return capture.name


def capture_argv(capture: Capture, store: Path | str = "store", run: str = "r", *more: Any) -> list[str]:
    return [capture.reader, *[str(f) for f in capture.files], "--store", str(store), "--run", run, "--started", STARTED,
            *capture.declarations, *[str(m) for m in more]]


def run_in(work: Path, argv: Sequence[Any]) -> Ran:
    """One import from inside ``work``."""
    work.mkdir(parents=True, exist_ok=True)
    with chdir(work):
        return trace_import([str(a) for a in argv])


def stored_rows(store: Path, run: str = "r") -> list[tuple[dict[str, Any], list[dict[str, Any]]]]:
    """Every stored row's record and its stored spans, in the store's order."""
    from poisson_prove.store import Store

    out = []
    for meta in Store(store).read(run, meta=True, trace="full")["meta"]:
        held = meta.get("trace")
        held = json.loads(held) if isinstance(held, str) else held
        out.append((dict(meta["trace_signals"]), list((held or {}).get("spans") or [])))
    return out


def written_rows(work: Path, planted: Planted | Capture, *more: Any) -> list[tuple[dict[str, Any], list[dict[str, Any]]]]:
    """Import into a store under ``work`` and read back what it wrote."""
    argv = (planted.argv("store", "r", *more) if isinstance(planted, Planted) else capture_argv(planted, "store", "r", *more))
    ran = run_in(work, argv)
    assert ran.code == 0, ran.err[-3000:]
    return stored_rows(work / "store")


_CAPTURED: dict[str, list[tuple[dict[str, Any], list[dict[str, Any]]]]] = {}


def captured(factory: Any, capture: Capture) -> list[tuple[dict[str, Any], list[dict[str, Any]]]]:
    """What the import of a committed capture wrote, imported once in each process."""
    if capture.name not in _CAPTURED:
        _CAPTURED[capture.name] = written_rows(factory.mktemp("capture"), capture)
    return _CAPTURED[capture.name]


def as_capture(planted: Planted) -> Capture:
    """A planted file as the extractor reads one."""
    return Capture(planted.path.name, "otel", (planted.path,),
                   ("--episode-from", planted.episode, "--case-from", planted.case, "--outcome-from", planted.outcome,
                    *planted.extra))


def read_in_memory(argv: Sequence[Any]) -> Any:
    """The run an ``otel`` import reads, before anything of it is written."""
    from poisson_trace.ingest import otel
    from poisson_trace.ingest.cli import parsers

    return otel.read(parsers()[0].parse_args([str(a) for a in argv]))


def by_place(spans: Sequence[Mapping[str, Any]], n: int = 1) -> dict[int, dict[str, Any]]:
    """The stored spans of the n-th planted conversation by their place in it, the root at 0."""
    first = int(sid(n, 0), 16)
    return {int(s["span_id"], 16) - first: dict(s) for s in spans}


def four_of(span: Mapping[str, Any]) -> dict[str, Any]:
    """Those of the four, and of the older environment, a stored span holds."""
    return {attr: span["attrs"][attr] for attr in FIVE if attr in span["attrs"]}


# ---------- what main prints ----------


def sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", "surrogatepass")).hexdigest()


def left_out(text: str) -> int:
    """The count of attribute keys left out, in either form of an import's summary."""
    found = re.findall(rf'(?m)^(?:- {LEFT_OUT}: |\s+"{LEFT_OUT}": )(\d+)', text)
    assert len(found) == 1, text[-2000:]
    return int(found[0])


def with_left_out(text: str, n: int) -> str:
    """The summary with ``n`` as its count of attribute keys left out."""
    return re.sub(rf'(?m)^(- {LEFT_OUT}: |\s+"{LEFT_OUT}": )\d+', rf"\g<1>{n}", text)


def other_readers(work: Path) -> dict[str, tuple[list[str], Path]]:
    """Each reader's import of one committed export of its own, and the folder to run it from."""
    from test_conversation_rows import _reader_imports

    return _reader_imports(work)


def shown_import(work: Path, argv: Sequence[str], cwd: Path) -> tuple[str, str]:
    """What an import prints in both of its forms, each into a store of its own."""
    out = []
    at_store = list(argv).index("--store") + 1
    for form, more in (("text", ()), ("json", ("--json",))):
        words = [*argv, *more]
        words[at_store] = f"shown-{form}"
        with chdir(cwd):
            ran = trace_import(words)
        assert ran.code == 0, ran.err[-3000:]
        shutil.rmtree(cwd / f"shown-{form}")
        out.append(ran.out.replace(f"shown-{form}", "STORE").replace(str(work), "<WORK>"))
    return out[0], out[1]


def shown_capture(work: Path, capture: Capture) -> tuple[str, str]:
    work.mkdir(parents=True, exist_ok=True)
    return shown_import(work, capture_argv(capture), work)


def shown_conversations(work: Path, capture: Capture) -> dict[str, Any]:
    """How many conversations a capture holds, and the digest of what ``conversation`` prints of
    every one, the versions of the two packages aside."""
    work.mkdir(parents=True, exist_ok=True)
    held = []
    versions = json.dumps(installed_versions(), indent=2).replace("\n", "\n  ")
    ids = sorted(e.id for e in conversations_of(capture))
    for cid in ids:
        with chdir(work):
            ran = trace(["conversation", *argv_of(capture, cid)])
        assert ran.code == 0 and f'"versions": {versions}' in ran.out, ran.err
        held.append(ran.out.replace(f'"versions": {versions}', '"versions": {}', 1))
    return {"conversations": len(ids), "sha256": sha("\n".join(held))}


def counted(records: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Of each row, by its conversation, what counts its steps and calls."""
    return {str(r["source_id"]): {k: r[k] for k in COUNTED} for r in records}


def counted_capture(work: Path, capture: Capture) -> str:
    held = counted([record for record, _ in written_rows(work, capture)])
    return sha(json.dumps(held, sort_keys=True))


#: What is asked of the run of memory calls, imported twice, and of the store 0.6.0 wrote: each
#: in the form printed for a person and in JSON.
def views(a: str, b: str) -> dict[str, list[str]]:
    ask = ["--store", "store", "--event", "missed"]
    out = {
        "runs": ["runs", *ask],
        "where": ["where", a, *ask],
        "where by kind": ["where", a, *ask, "--by", "kind"],
        "where by step": ["where", a, *ask, "--by", "step"],
        "where timings": ["where", a, *ask, "--timings"],
        "compare": ["compare", a, b, *ask, "--max-mde-hr", "2"],
        "compare by kind": ["compare", a, b, *ask, "--by", "kind", "--max-mde-hr", "2"],
    }
    return {**out, **{f"{label}, json": [*argv, "--json"] for label, argv in out.items()}}


def viewed(work: Path, a: str, b: str) -> dict[str, tuple[int, str]]:
    """Each of ``views`` from inside ``work``, whose folder ``store`` holds the two runs: its exit
    code and what it printed."""
    out = {}
    for label, argv in views(a, b).items():
        with chdir(work):
            ran = trace(argv)
        assert "Traceback" not in ran.err, ran.err
        out[label] = (ran.code, as_pinned(ran.out))
    return out


def held_view(label: str, seen: tuple[int, str]) -> list[Any]:
    """A view as the pins hold it: the JSON forms, which are long, as their digest."""
    code, text = seen
    return [code, sha(text) if label.endswith(", json") else text]


def store_060(work: Path) -> Path:
    work.mkdir(parents=True, exist_ok=True)
    shutil.copytree(S_060, work / "store")
    return work


def mem_imported(work: Path) -> list[tuple[dict[str, Any], list[dict[str, Any]]]]:
    """``p_mem`` imported as the runs ``a`` and ``b`` of one store; what the first one holds."""
    planted = p_mem(work)
    for run in ("a", "b"):
        ran = run_in(work, planted.argv("store", run))
        assert ran.code == 0, ran.err[-3000:]
    return stored_rows(work / "store", "a")


def refusals(folder: Path) -> dict[str, Callable[[], list[str]]]:
    """The imports refused for the versions their roots hold, or for a version none does: each as
    the words of the import, its file under ``folder``."""
    collector = Capture("collector", "otel", (R_COLLECTOR,), OTEL_DEFAULT)
    return {
        "collector": lambda: capture_argv(collector),
        "only spaces beside a version": lambda: svc_i(folder, second=True).argv("store", "r"),
        "a space after a version": lambda: svc_j(folder).argv("store", "r"),
        "the digest of a version with a space": lambda: svc_j(folder, "--select", f"attr:{VERSION}={digest(SPACED)}").argv("store", "r"),
    }


def shown_refusal(work: Path, name: str) -> list[Any]:
    """An import refused: its exit code and both of its streams, with nothing written."""
    ran = run_in(work, refusals(work / "in")[name]())
    assert not (work / "store").exists(), "a refused import wrote a store"
    return [ran.code, *[t.replace(str(FIXTURES), "<FIXTURES>").replace(str(work), "<WORK>") for t in (ran.out, ran.err)]]


def pinned(work: Path) -> dict[str, Any]:
    """Everything this module compares with main, as the checkout it is run on gives it."""
    out: dict[str, Any] = {"import": {}, "left out": {}, "conversation": {}, "counted": {}, "refused": {}}
    for n, capture in enumerate((*R_OTEL, *R_PHOENIX_V1)):
        text, doc = shown_capture(work / f"i{n}", capture)
        out["import"][capture.name] = [sha(text), sha(doc)]
        out["left out"][capture.name] = left_out(text)
    others = work / "others"
    others.mkdir()
    for reader, (argv, cwd) in other_readers(others).items():
        text, doc = shown_import(others, argv, cwd)
        out["import"][reader] = [sha(text), sha(doc)]
    for n, capture in enumerate(R_OTEL):
        out["conversation"][capture.name] = shown_conversations(work / f"c{n}", capture)
        out["counted"][capture.name] = counted_capture(work / f"t{n}", capture)
    for name in refusals(work):
        out["refused"][name] = shown_refusal(work / f"r{len(out['refused'])}", name)
    held = mem_imported(work / "mem")
    out["memory"] = {
        "counted": counted([record for record, _ in held]),
        "kinds": {s["span_id"]: s["kind"] for _, spans in held for s in spans},
        "views": {k: held_view(k, v) for k, v in viewed(work / "mem", "a", "b").items()},
    }
    out["store-0.6.0"] = {k: held_view(k, v) for k, v in viewed(store_060(work / "s060"), "old", "new").items()}
    return out


def pins() -> dict[str, Any]:
    held: dict[str, Any] = json.loads(PINS.read_text(encoding="utf-8"))
    assert held["main"] == MAIN
    return held
