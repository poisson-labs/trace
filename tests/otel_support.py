"""Shared helpers for the OpenTelemetry reader's tests, OR-1 to OR-55. Not collected.

What these tests hold, in one place (each test file's docstring says which invariants it holds):

``poisson_trace.ingest.otel``
    A reader module of the shape ``ingest/cli.py`` documents (``add_arguments``, ``read``,
    ``usage``, ``DESCRIPTION``, ``EXAMPLE``, ``looks_like``). It imports nothing from
    ``poisson_prove`` and nothing from ``opentelemetry`` or ``zstandard`` at its top: the
    protobuf and Zstandard decoders are the ``otel`` extra's, loaded only when such a file is read.
the command
    ``poisson-trace import otel (FILE [FILE ...] | FOLDER) --store ROOT --run NAME
    --episode-from (trace | attr:KEY) --case-from (attr:KEY | input | none) --outcome-from
    (status | attr:KEY | evaluation:NAME | verdicts) [--failed VALUE ...] [--cut X (--below |
    --above)] [--never-ended (no-outcome | failed)] [--select attr:KEY=VALUE ...]``.
the files
    OTLP JSON (one ``ExportTraceServiceRequest``, compact or pretty-printed), OTLP JSON Lines
    (one a line, as the Collector's file exporter and the SDK's JSON file exporter write them),
    OTLP protobuf (one body, or the Collector's stream of length-prefixed messages), each also
    under gzip or Zstandard, a folder of them, and Phoenix's ``spans/otlpv1`` answer. The form is
    told by the content; ``.json`` may hold JSON Lines.
a conversation
    The spans of one trace (``--episode-from trace``), or of the traces whose spans share a value
    of KEY (``attr:KEY``). Its root is its parentless span, else the top span its flags mark as
    continuing a remote parent, else (no flags) the one ended top span; with none it never ended.
what is kept
    Only the attributes that say what a span is, its model and tool names, its numbers, its error
    type, what it talked to (``url.full`` cut to scheme, host and port) and the keys the command
    line names. Never a prompt, message, argument, result, document, error message or note.

Two kinds of input. **Lane H**: OTLP built here, as dictionaries and bytes (``span``,
``batch``, ``request``, ``conversation`` and the writers), for the shapes and corner cases no
tool writes on purpose. **Lane F**: the captures under ``tests/fixtures/ingest/otel/``, each a
tool's own instrumentation recording one small agent task (eight cases, two versions, two
repeats) around a stand-in model, read as a user's files.

The lane F expectations are computed here from the captures by a reading of OTLP that is this
module's own (``otlp``, ``traces_of``, ``root_of``), never by the reader under test.
"""

from __future__ import annotations

import base64
import contextlib
import copy
import gzip
import hashlib
import json
import re
import struct
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from signals_support import INGEST, Result, canonical, frame, records, run_import

TOOL = "otel"
OTEL = INGEST / "otel"

# ---------- the captures ----------

#: The tool folders, in the order the page names the tools; each holds a primary pair,
#: ``old.jsonl`` and ``new.jsonl``, one version each.
TOOLS: tuple[str, ...] = (
    "phoenix", "datadog", "logfire", "openllmetry", "openlit", "mlflow", "crewai", "agent-framework", "strands",
)
#: Every capture folder: the tools', the Collector's files and the run killed mid-conversation.
FOLDERS: tuple[str, ...] = (*TOOLS, "collector", "crash")
#: The page's heading for each tool folder.
HEADINGS: dict[str, str] = {
    "phoenix": "Arize Phoenix",
    "datadog": "Datadog LLM Observability",
    "logfire": "Logfire",
    "openllmetry": "OpenLLMetry",
    "openlit": "OpenLIT",
    "mlflow": "MLflow",
    "crewai": "CrewAI",
    "agent-framework": "Microsoft Agent Framework",
    "strands": "Strands Agents",
}
#: The convention each primary pair is written in.
CONVENTION: dict[str, str] = {
    "phoenix": "openinference", "datadog": "gen_ai", "logfire": "gen_ai", "openllmetry": "gen_ai",
    "openlit": "gen_ai", "mlflow": "gen_ai", "crewai": "openinference", "agent-framework": "gen_ai",
    "strands": "gen_ai",
}
VERSIONS: dict[str, str] = {"old": "1.0.0", "new": "1.1.0"}
CASES: tuple[str, ...] = tuple(f"c{n:02d}" for n in range(1, 9))
REPEATS = 2
CASE_KEY = "case.id"
OUTCOME_KEY = "eval.outcome"
SCORE_KEY = "eval.score"
EVALUATION = "exact"
#: What each case ends as, whatever tool traced it (the task's answer key).
ANSWER_KEY: dict[str, dict[str, str]] = {
    "1.0.0": {"c01": "pass", "c02": "pass", "c03": "fail", "c04": "fail",
              "c05": "fail", "c06": "pass", "c07": "fail", "c08": "fail"},
    "1.1.0": {"c01": "pass", "c02": "pass", "c03": "pass", "c04": "pass",
              "c05": "pass", "c06": "pass", "c07": "fail", "c08": "fail"},
}
#: The cases whose root ends in error in every capture: the tool's exception raised at the root.
ROOT_RAISES: dict[str, dict[str, str]] = {
    "1.0.0": {"c03": "ConnectionError", "c07": "TimeoutError"},
    "1.1.0": {"c07": "TimeoutError"},
}
#: The frameworks that raise their own exception when the model answers nothing (c08): their
#: c08 root ends in error with that exception's type, so the finish reason is not what names it.
C08_RAISES: tuple[str, ...] = ("logfire", "crewai")
#: c06: the tool that fails once and then succeeds, under the same parent.
RETRIED_TOOL = "check_stock"

SENTINELS: tuple[str, ...] = (
    "PLANTED-SYSTEM", *(f"PLANTED-PROMPT-{c}" for c in CASES), "PLANTED-ARG", "PLANTED-RESULT",
    "PLANTED-DOC", "PLANTED-OUTPUT", "PLANTED-ERROR",
)
CREWAI_SENTINELS: tuple[str, ...] = ("PLANTED-ROLE", "PLANTED-GOAL", "PLANTED-BACKSTORY", "PLANTED-TASK")
#: Any planted text, whole or in part: no byte of the store or of any document may hold it.
PLANTED = re.compile(rb"PLANTED")


def primary(folder: str, version: str) -> Path:
    """A tool folder's primary file for ``version`` (``old`` or ``new``)."""
    return OTEL / folder / f"{version}.jsonl"


def beside(folder: str, name: str) -> Path:
    return OTEL / folder / name


def logs_of(folder: str, version: str, prefix: str = "") -> Path | None:
    """The logs file written beside a capture's traces (``old-logs.jsonl``), or None."""
    path = OTEL / folder / f"{prefix}{version}-logs.jsonl"
    return path if path.is_file() else None


def data_files() -> list[Path]:
    """Every capture file a reader reads: the traces and logs files under ``ingest/otel/``, not
    the scripts, their requirements or the pricing file a capture read."""
    out = []
    for path in sorted(OTEL.rglob("*")):
        if not path.is_file() or "__pycache__" in path.parts:
            continue
        if path.suffix in (".py", ".txt", ".yaml") or path.name == "pricing.json":
            continue
        out.append(path)
    return out


def trace_files() -> list[Path]:
    """The capture files that hold spans (every data file but the logs files)."""
    return [p for p in data_files() if "-logs" not in p.name]


# ---------- lane F: this module's own reading of OTLP JSON ----------


def any_value(value: Any) -> Any:
    """An OTLP ``AnyValue`` in either key spelling, explicit nulls skipped (Phoenix writes every
    member, all but one null)."""
    if not isinstance(value, Mapping):
        return None
    for key in ("stringValue", "string_value"):
        if value.get(key) is not None:
            return value[key]
    for key in ("intValue", "int_value"):
        if value.get(key) is not None:
            return int(value[key])
    for key in ("doubleValue", "double_value"):
        if value.get(key) is not None:
            return float(value[key])
    for key in ("boolValue", "bool_value"):
        if value.get(key) is not None:
            return bool(value[key])
    for key in ("arrayValue", "array_value"):
        if value.get(key) is not None:
            return [any_value(v) for v in value[key].get("values") or []]
    for key in ("kvlistValue", "kvlist_value"):
        if value.get(key) is not None:
            return {kv["key"]: any_value(kv.get("value")) for kv in value[key].get("values") or []}
    for key in ("bytesValue", "bytes_value"):
        if value.get(key) is not None:
            return value[key]
    return None


def attributes(items: Any) -> dict[str, Any]:
    return {kv["key"]: any_value(kv.get("value")) for kv in items or []}


def _get(raw: Mapping[str, Any], *keys: str) -> Any:
    for key in keys:
        if raw.get(key) is not None:
            return raw[key]
    return None


@dataclass
class Flat:
    """One span as this module reads it: ids as lower-case hex, times as integers."""

    trace_id: str
    span_id: str
    parent: str | None
    name: str
    start: int | None
    end: int | None
    attrs: dict[str, Any]
    status: int
    events: list[tuple[str, dict[str, Any]]]
    links: list[tuple[str, str]]
    flags: int | None
    resource: dict[str, Any] = field(default_factory=dict)
    scope: tuple[str, str] = ("", "")

    def get(self, key: str) -> Any:
        """``key`` on the span, then its resource (``attr:KEY``'s lookup, scope attributes being
        empty in every capture)."""
        if key in self.attrs:
            return self.attrs[key]
        return self.resource.get(key)


def _hexid(value: Any, width: int) -> str | None:
    if not value:
        return None
    text = str(value)
    if re.fullmatch(r"[0-9a-fA-F]+", text) and len(text) == width:
        out = text.lower()
    else:
        out = base64.b64decode(text + "=" * (-len(text) % 4)).hex()
    return None if set(out) == {"0"} else out


def _status(raw: Mapping[str, Any]) -> int:
    code = (raw.get("status") or {}).get("code")
    if isinstance(code, str):
        return {"STATUS_CODE_UNSET": 0, "STATUS_CODE_OK": 1, "STATUS_CODE_ERROR": 2}.get(code, 0)
    return int(code or 0)


def _flat(raw: Mapping[str, Any], resource: dict[str, Any], scope: Mapping[str, Any]) -> Flat:
    end = _get(raw, "endTimeUnixNano", "end_time_unix_nano", "end_time")
    start = _get(raw, "startTimeUnixNano", "start_time_unix_nano", "start_time")
    return Flat(
        trace_id=_hexid(_get(raw, "traceId", "trace_id"), 32) or "",
        span_id=_hexid(_get(raw, "spanId", "span_id"), 16) or "",
        parent=_hexid(_get(raw, "parentSpanId", "parent_span_id", "parent_id"), 16),
        name=str(raw.get("name") or ""),
        start=None if start is None else _nanos(start),
        end=None if end in (None, 0, "0") else _nanos(end),
        attrs=attributes(raw.get("attributes")),
        status=_status(raw),
        events=[(str(e.get("name")), attributes(e.get("attributes"))) for e in raw.get("events") or []],
        links=[(_hexid(_get(lk, "traceId", "trace_id"), 32) or "", _hexid(_get(lk, "spanId", "span_id"), 16) or "")
               for lk in raw.get("links") or []],
        flags=raw.get("flags"),
        resource=resource,
        scope=(str((scope or {}).get("name") or ""), str((scope or {}).get("version") or "")),
    )


def _nanos(value: Any) -> int:
    if isinstance(value, str) and not value.isdigit():
        from datetime import datetime

        stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return int(stamp.timestamp()) * 1_000_000_000 + stamp.microsecond * 1000
    return int(value)


def documents(path: Path) -> list[dict[str, Any]]:
    """The JSON documents of a capture file: one a line, or the one document."""
    text = path.read_text(encoding="utf-8")
    first = text.lstrip().split("\n", 1)[0]
    try:
        json.loads(first)
    except ValueError:
        return [json.loads(text)]
    return [json.loads(line) for line in text.splitlines() if line.strip()]


def otlp(path: Path) -> list[Flat]:
    """Every span of a JSON or JSON Lines capture file, in file order (duplicates kept)."""
    out = []
    for doc in documents(path):
        if "data" in doc:
            out += [_flat(raw, {}, {}) for raw in doc["data"]]
            continue
        for rs in _get(doc, "resourceSpans", "resource_spans") or []:
            resource = attributes((rs.get("resource") or {}).get("attributes"))
            for ss in _get(rs, "scopeSpans", "scope_spans", "instrumentationLibrarySpans") or []:
                scope = _get(ss, "scope", "instrumentationLibrary") or {}
                out += [_flat(raw, resource, scope) for raw in ss.get("spans") or []]
    return out


def log_records(path: Path) -> list[dict[str, Any]]:
    """Every log record of a logs file, with its attributes read."""
    out = []
    for doc in documents(path):
        for rl in _get(doc, "resourceLogs", "resource_logs") or []:
            for sl in _get(rl, "scopeLogs", "scope_logs") or []:
                for rec in _get(sl, "logRecords", "log_records") or []:
                    out.append({**rec, "attrs": attributes(rec.get("attributes"))})
    return out


def traces_of(spans: Iterable[Flat]) -> dict[str, list[Flat]]:
    out: dict[str, list[Flat]] = {}
    seen: set[tuple[str, str]] = set()
    for s in spans:
        if (s.trace_id, s.span_id) in seen:
            continue
        seen.add((s.trace_id, s.span_id))
        out.setdefault(s.trace_id, []).append(s)
    return out


def root_of(spans: Sequence[Flat]) -> Flat | None:
    """The trace's parentless span, when it has exactly one."""
    tops = [s for s in spans if s.parent is None]
    return tops[0] if len(tops) == 1 else None


def roots(path: Path) -> list[Flat]:
    """Each trace's root, in the order the roots started, then by trace id."""
    out = [r for r in (root_of(t) for t in traces_of(otlp(path)).values()) if r is not None]
    return sorted(out, key=lambda r: (r.start or 0, r.trace_id))


def answers(path: Path) -> list[tuple[str, str]]:
    """(case, outcome) of every root of a capture file, sorted."""
    return sorted((str(r.attrs[CASE_KEY]), str(r.attrs[OUTCOME_KEY])) for r in roots(path))


def exception_type(span: Flat) -> str | None:
    """``error.type``, else the last ``exception`` event's ``exception.type``."""
    if span.attrs.get("error.type") is not None:
        return str(span.attrs["error.type"])
    found = [a.get("exception.type") for name, a in span.events if name == "exception"]
    return str(found[-1]) if found and found[-1] is not None else None


def leaves(spans: Sequence[Flat]) -> list[Flat]:
    named = {s.parent for s in spans}
    return [s for s in spans if s.span_id not in named]


def kind_word(span: Flat) -> str:
    """The span's kind by the table its conventions define, decided here without Prove: a GenAI
    operation Prove knows, else OpenInference's kind, else OpenLLMetry's, else ``db``, ``http``
    or ``other``."""
    a = span.attrs
    op = a.get("gen_ai.operation.name", a.get("llm.request.type"))
    if isinstance(op, str) and op.lower() in GENAI_KINDS:
        return GENAI_KINDS[op.lower()]
    oi = a.get("openinference.span.kind")
    if isinstance(oi, str) and oi.upper() in OPENINFERENCE_KINDS:
        return OPENINFERENCE_KINDS[oi.upper()]
    if isinstance(oi, str):
        return "other"
    tl = a.get("traceloop.span.kind")
    if isinstance(tl, str):
        return TRACELOOP_KINDS.get(tl.lower(), "other")
    if "db.system" in a or "db.system.name" in a:
        return "db"
    # the older HTTP names count as the newer ones, as the reader reads them
    if any(key in a for key in ("http.request.method", "url.full", "http.method", "http.url")):
        return "http"
    return "other"


def task_module() -> Any:
    """The capture's ``task.py``, loaded by its path under a name of its own (the folders beside it
    are named like the tools' packages, so it is never put on ``sys.path``)."""
    import importlib.util
    import sys

    name = "otel_capture_task"
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, OTEL / "task.py")
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    return sys.modules[name]


def by_start(spans: Iterable[Flat]) -> list[Flat]:
    return sorted(spans, key=lambda s: (s.start or 0, s.span_id))


def ancestors(span: Flat, spans: Sequence[Flat]) -> list[Flat]:
    """The span's ancestors in the files, nearest first."""
    index = {s.span_id: s for s in spans}
    out, at = [], span.parent
    while at is not None and at in index and len(out) < len(spans):
        out.append(index[at])
        at = index[at].parent
    return out


def model_calls(spans: Sequence[Flat]) -> list[Flat]:
    """The innermost ``llm``-kind spans (no ``llm``-kind span under them), by start."""
    llms = [s for s in spans if kind_word(s) == "llm"]
    under = {a.span_id for s in llms for a in ancestors(s, spans) if kind_word(a) == "llm"}
    return by_start(s for s in llms if s.span_id not in under)


def _count(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None


def _json(value: Any) -> Any:
    if isinstance(value, str):
        try:
            return json.loads(value)
        except ValueError:
            return None
    return value


def tokens_of(span: Flat) -> tuple[int | None, int | None]:
    """(input, output) tokens a span carries, the first spelling that holds a count: GenAI's
    current, GenAI's older, OpenInference's, OpenLLMetry's, then the vendors' own."""
    a = span.attrs
    usage = _json(a.get("mlflow.chat.tokenUsage")) or {}
    ins = [a.get("gen_ai.usage.input_tokens"), a.get("gen_ai.usage.prompt_tokens"), a.get("llm.token_count.prompt"),
           a.get("llm.usage.prompt_tokens"), a.get("gen_ai.aggregated_usage.input_tokens"),
           usage.get("input_tokens") if isinstance(usage, dict) else None]
    outs = [a.get("gen_ai.usage.output_tokens"), a.get("gen_ai.usage.completion_tokens"),
            a.get("llm.token_count.completion"), a.get("llm.usage.completion_tokens"),
            a.get("gen_ai.aggregated_usage.output_tokens"), usage.get("output_tokens") if isinstance(usage, dict) else None]
    first = lambda xs: next((c for c in map(_count, xs) if c is not None), None)  # noqa: E731
    return first(ins), first(outs)


def tokens(spans: Sequence[Flat]) -> tuple[int | None, int | None, str | None]:
    """(input, output, ``tokens_from``) of a conversation: summed over its model calls (each
    call's own counts, else its nearest ``llm``-kind ancestor's, each ancestor counted once),
    else the root's own."""
    taken: set[str] = set()
    ins: list[int] = []
    outs: list[int] = []
    for call in model_calls(spans):
        holder = None
        for s in [call, *[a for a in ancestors(call, spans) if kind_word(a) == "llm"]]:
            if any(v is not None for v in tokens_of(s)):
                holder = s
                break
        if holder is None or holder.span_id in taken:
            continue
        taken.add(holder.span_id)
        i, o = tokens_of(holder)
        if i is not None:
            ins.append(i)
        if o is not None:
            outs.append(o)
    if ins or outs:
        return (sum(ins) if ins else None), (sum(outs) if outs else None), "model calls"
    root = root_of(spans)
    if root is not None and any(v is not None for v in tokens_of(root)):
        i, o = tokens_of(root)
        return i, o, "root span"
    return None, None, None


COST_KEYS: tuple[str, ...] = ("llm.cost.total", "gen_ai.usage.cost", "operation.cost", "gen_ai.usage.cost.amount",
                              "gen_ai.cost.total_cost")


def cost_of(span: Flat) -> float | None:
    for key in COST_KEYS:
        v = span.attrs.get(key)
        if isinstance(v, (int, float)) and not isinstance(v, bool) and v >= 0:
            return float(v)
    usage = _json(span.attrs.get("mlflow.llm.cost"))
    if isinstance(usage, dict) and isinstance(usage.get("total_cost"), (int, float)):
        return float(usage["total_cost"])
    return None


def cost(spans: Sequence[Flat]) -> float | None:
    """The conversation's cost: summed over its model calls as tokens are, else the root's own;
    None when nothing holds one."""
    found = []
    taken: set[str] = set()
    for call in model_calls(spans):
        for s in [call, *[a for a in ancestors(call, spans) if kind_word(a) == "llm"]]:
            if cost_of(s) is not None:
                if s.span_id not in taken:
                    taken.add(s.span_id)
                    found.append(cost_of(s))
                break
    if found:
        return math_fsum(found)
    root = root_of(spans)
    return cost_of(root) if root is not None else None


def math_fsum(values: Iterable[float]) -> float:
    import math

    return math.fsum(values)


def finish_reason(span: Flat) -> str | None:
    """The first finish reason a model call gives: ``gen_ai.response.finish_reasons`` (a list,
    or the JSON text of one), ``llm.finish_reason``, else the ``finish_reason`` of its
    ``gen_ai.choice`` span events (``content_filtered`` there is ``content_filter``)."""
    for key in ("gen_ai.response.finish_reasons", "llm.finish_reason"):
        v = _json(span.attrs.get(key)) if key == "gen_ai.response.finish_reasons" else span.attrs.get(key)
        if isinstance(v, list) and v and isinstance(v[0], str):
            return v[0]
        if isinstance(v, str) and v:
            return v
    for name, attrs in span.events:
        if name == "gen_ai.choice" and isinstance(attrs.get("finish_reason"), str):
            word = attrs["finish_reason"]
            return "content_filter" if word == "content_filtered" else word
    return None


def finish_word(spans: Sequence[Flat]) -> str | None:
    """The error type a failed conversation with none gets from its last model call's finish
    reason: ``content_filter``, or ``max_tokens`` for ``length``; any other reason gives none."""
    calls = model_calls(spans)
    if not calls:
        return None
    reason = finish_reason(calls[-1])
    return {"content_filter": "content_filter", "length": "max_tokens"}.get(reason or "")


def last_failed_leaf(spans: Sequence[Flat]) -> Flat | None:
    failed = [s for s in leaves(spans) if s.status == 2]
    return by_start(failed)[-1] if failed else None


def error_type(spans: Sequence[Flat], failed: bool) -> str | None:
    """The row's error type, on a failed conversation only: the root's, else the last failed
    leaf's, else its last model call's finish reason's word."""
    if not failed:
        return None
    root = root_of(spans)
    if root is not None and exception_type(root) is not None:
        return exception_type(root)
    leaf = last_failed_leaf(spans)
    if leaf is not None and exception_type(leaf) is not None:
        return exception_type(leaf)
    return finish_word(spans)


def tool_name(span: Flat) -> str:
    a = span.attrs
    for key in ("gen_ai.tool.name", "tool.name"):
        if isinstance(a.get(key), str):
            return str(a[key])
    if isinstance(a.get("traceloop.entity.name"), str) and str(a.get("traceloop.span.kind", "")).lower() == "tool":
        return str(a["traceloop.entity.name"])
    return span.name


def call_parent(span: Flat, spans: Sequence[Flat]) -> str | None:
    """Where a tool call is made from, for its tries: its nearest ``agent``-kind ancestor, else
    the root."""
    up = ancestors(span, spans)
    for a in up:
        if kind_word(a) == "agent":
            return a.span_id
    return up[-1].span_id if up else None


def tool_calls(spans: Sequence[Flat]) -> list[dict[str, Any]]:
    """Each tool-kind span, by start then id: its name, status and try (a call after a failed
    call of the same name from the same place is the next try)."""
    out: list[dict[str, Any]] = []
    last: dict[tuple[str, str | None], dict[str, Any]] = {}
    for s in sorted((s for s in spans if kind_word(s) == "tool"), key=lambda s: (s.start or 0, s.span_id)):
        name = tool_name(s)
        where = (name, call_parent(s, spans))
        before = last.get(where)
        attempt = before["attempt"] + 1 if before and before["status"] == "error" else 1
        call = {"name": name, "status": "error" if s.status == 2 else "ok", "attempt": attempt,
                "error_type": exception_type(s) if s.status == 2 else None}
        out.append(call)
        last[where] = call
    return out


def _parts(value: Any, roles: tuple[str, ...] | None) -> list[str] | None:
    """The text parts of the messages of ``value`` (a JSON string or a structured value) whose role
    is one of ``roles`` (any when None), or None when it is not a list of messages."""
    msgs = _json(value)
    if isinstance(msgs, dict):
        msgs = [msgs]
    if not isinstance(msgs, list):
        return None
    out: list[str] = []
    for m in msgs:
        if not isinstance(m, dict):
            continue
        if roles is not None and m.get("role") not in roles:
            continue
        parts = m.get("parts")
        if isinstance(parts, list):
            out += [str(p["content"]) for p in parts if isinstance(p, dict) and p.get("type", "text") == "text"
                    and isinstance(p.get("content"), str)]
        elif isinstance(m.get("content"), str):
            out.append(m["content"])
    return out


def _event_texts(span: Flat, name: str, key: str) -> list[str] | None:
    found = [a.get(key) for n, a in span.events if n == name and a.get(key) is not None]
    if not found:
        return None
    out: list[str] = []
    for v in found:
        parsed = _json(v)
        if isinstance(parsed, list):
            out += [str(p["text"]) for p in parsed if isinstance(p, dict) and isinstance(p.get("text"), str)]
        elif isinstance(v, str):
            out.append(v)
    return out


def _indexed(attrs: Mapping[str, Any], prefix: str, role_key: str, content_key: str, role: str | None) -> list[str] | None:
    found: dict[int, dict[str, Any]] = {}
    for k, v in attrs.items():
        m = re.fullmatch(re.escape(prefix) + r"(\d+)\.(.+)", k)
        if m:
            found.setdefault(int(m.group(1)), {})[m.group(2)] = v
    if not found:
        return None
    return [str(e[content_key]) for _, e in sorted(found.items())
            if isinstance(e.get(content_key), str) and (role is None or e.get(role_key) == role)]


def input_text(spans: Sequence[Flat]) -> str | None:
    """The conversation's input text, the first source that holds one: the root's ``input.value``
    (the root not a model call), the user messages of its ``gen_ai.input.messages``, its
    ``traceloop.entity.input``, its ``mlflow.spanInputs``, its older GenAI user entries or user
    message events, then the first model call's user messages."""
    root = root_of(spans)
    if root is not None:
        a = root.attrs
        if kind_word(root) != "llm" and isinstance(a.get("input.value"), str):
            return str(a["input.value"])
        got = _parts(a.get("gen_ai.input.messages"), ("user",)) if "gen_ai.input.messages" in a else None
        if got is not None:
            return "\n".join(got)
        if isinstance(a.get("traceloop.entity.input"), str):
            return str(a["traceloop.entity.input"])
        if "mlflow.spanInputs" in a:
            decoded = _json(a["mlflow.spanInputs"])
            return decoded if isinstance(decoded, str) else json.dumps(decoded)
        got = _indexed(a, "gen_ai.prompt.", "role", "content", "user") or _event_texts(root, "gen_ai.user.message", "content")
        if got is not None:
            return "\n".join(got)
    calls = by_start(s for s in spans if kind_word(s) == "llm")
    if calls:
        first = calls[0]
        a = first.attrs
        got = (_parts(a.get("gen_ai.input.messages"), ("user",)) if "gen_ai.input.messages" in a else None)
        if got is None:
            got = _indexed(a, "gen_ai.prompt.", "role", "content", "user")
        if got is None:
            got = _event_texts(first, "gen_ai.user.message", "content")
        if got is None:
            got = _indexed(a, "llm.input_messages.", "message.role", "message.content", "user")
        if got is not None:
            return "\n".join(got)
    return None


def output_text(spans: Sequence[Flat]) -> str | None:
    """The conversation's output text, the first source that holds one: the root's
    ``output.value`` (the root not a model call), the text parts of its
    ``gen_ai.output.messages``, its ``traceloop.entity.output``, its ``mlflow.spanOutputs``, its
    older GenAI completion entries or ``gen_ai.choice`` events, then the last model call's."""
    root = root_of(spans)
    if root is not None:
        a = root.attrs
        if kind_word(root) != "llm" and isinstance(a.get("output.value"), str):
            return str(a["output.value"])
        got = _parts(a.get("gen_ai.output.messages"), None) if "gen_ai.output.messages" in a else None
        if got is not None:
            return "\n".join(got)
        if isinstance(a.get("traceloop.entity.output"), str):
            return str(a["traceloop.entity.output"])
        if "mlflow.spanOutputs" in a:
            decoded = _json(a["mlflow.spanOutputs"])
            return decoded if isinstance(decoded, str) else json.dumps(decoded)
        got = _indexed(a, "gen_ai.completion.", "role", "content", None) or _event_texts(root, "gen_ai.choice", "message")
        if got is not None:
            return "\n".join(got)
    calls = by_start(s for s in spans if kind_word(s) == "llm")
    if calls:
        last = calls[-1]
        a = last.attrs
        got = _parts(a.get("gen_ai.output.messages"), None) if "gen_ai.output.messages" in a else None
        if got is None:
            got = _indexed(a, "gen_ai.completion.", "role", "content", None)
        if got is None:
            got = _event_texts(last, "gen_ai.choice", "message")
        if got is None:
            got = _indexed(a, "llm.output_messages.", "message.role", "message.content", None)
        if got is not None:
            return "\n".join(got)
    return None


def stored_name(text: str) -> str:
    """A span, tool or agent name as the store keeps it: as written when it is printable, at most
    80 characters and at most two words; else ``sha256:`` and 16 hex of it."""
    if text.isprintable() and len(text) <= 80 and text.count(" ") <= 1 and text == text.strip():
        return text
    return digest(text)


#: The kinds each convention's words give (Prove's ladder; OpenLLMetry's old ``completion`` and
#: ``embedding`` are written as the current words first).
GENAI_KINDS: dict[str, str] = {
    "chat": "llm", "text_completion": "llm", "generate_content": "llm", "fetch_response": "llm",
    "completion": "llm",
    "execute_tool": "tool",
    "embeddings": "retrieval", "retrieval": "retrieval", "embedding": "retrieval",
    "invoke_agent": "agent", "create_agent": "agent", "invoke_workflow": "agent", "plan": "agent",
    "execute_task": "agent",
}
OPENINFERENCE_KINDS: dict[str, str] = {
    "LLM": "llm", "TOOL": "tool", "RETRIEVER": "retrieval", "RERANKER": "retrieval", "EMBEDDING": "retrieval",
    "AGENT": "agent", "CHAIN": "agent", "GUARDRAIL": "other", "EVALUATOR": "other", "PROMPT": "other",
    "UNKNOWN": "other",
}
TRACELOOP_KINDS: dict[str, str] = {"tool": "tool", "agent": "agent", "workflow": "agent", "task": "agent", "unknown": "other"}
#: Words Prove's map does not hold: read as ``other``, the word kept as the span's operation.
UNMAPPED: tuple[str, ...] = (
    "realtime_inference", "user_speech", "invoke_runner", "invoke_my_framework", "search_memory", "create_memory",
    "update_memory", "upsert_memory", "delete_memory", "create_memory_store", "delete_memory_store",
)


# ---------- lane H: OTLP built in the test ----------

#: The start of every built conversation's clock, in nanoseconds since the epoch.
EPOCH = 1_796_000_000_000_000_000
MS = 1_000_000
#: An end to leave out, or to write as JSON null, 0 or "0".
NO_END, NULL_END, ZERO_END, ZERO_TEXT_END = "absent", "null", "zero", "zero-text"


def tid(n: int) -> str:
    """The n-th built trace id, 32 lower-case hex characters."""
    return f"{0xA0000000000000000000000000000000 + n:032x}"


def sid(trace: int, n: int) -> str:
    """The n-th built span id of the trace numbered ``trace``, 16 lower-case hex characters."""
    return f"{0xB000000000000000 + trace * 0x10000 + n:016x}"


def value(x: Any) -> dict[str, Any]:
    """``x`` as an OTLP JSON ``AnyValue``."""
    if isinstance(x, bool):
        return {"boolValue": x}
    if isinstance(x, int):
        return {"intValue": str(x)}
    if isinstance(x, float):
        return {"doubleValue": x}
    if isinstance(x, str):
        return {"stringValue": x}
    if isinstance(x, (list, tuple)):
        return {"arrayValue": {"values": [value(v) for v in x]}}
    if isinstance(x, Mapping):
        return {"kvlistValue": {"values": [{"key": k, "value": value(v)} for k, v in x.items()]}}
    raise TypeError(type(x))


def kv(mapping: Mapping[str, Any] | None) -> list[dict[str, Any]]:
    return [{"key": k, "value": value(v)} for k, v in (mapping or {}).items()]


def event(name: str, time: int, attrs: Mapping[str, Any] | None = None) -> dict[str, Any]:
    return {"timeUnixNano": str(time), "name": name, "attributes": kv(attrs)}


def exception(time: int, kind: str, message: str = "PLANTED-ERROR boom") -> dict[str, Any]:
    """An ``exception`` span event, as the SDK records one."""
    return event("exception", time, {"exception.type": kind, "exception.message": message,
                                     "exception.stacktrace": f"Traceback: {message}", "exception.escaped": "False"})


def link(trace: str, span: str, attrs: Mapping[str, Any] | None = None) -> dict[str, Any]:
    return {"traceId": trace, "spanId": span, "attributes": kv(attrs)}


def span(trace: str, span_id: str, name: str, start: int, end: int | str | None = None, *,
         parent: str | None = None, attrs: Mapping[str, Any] | None = None, status: str | None = None,
         message: str | None = None, events: Sequence[dict[str, Any]] = (), links: Sequence[dict[str, Any]] = (),
         flags: int | None = None, kind: int = 1) -> dict[str, Any]:
    """One OTLP JSON span, as the SDK's JSON exporter writes it (hex ids, times as strings,
    lowerCamelCase). ``end`` None ends it 1 ms after its start; one of ``NO_END``, ``NULL_END``,
    ``ZERO_END`` or ``ZERO_TEXT_END`` writes no end in that spelling. ``status`` ``ok`` or ``error``
    (with ``message``, a status description) or None (unset)."""
    out: dict[str, Any] = {"traceId": trace, "spanId": span_id}
    if parent is not None:
        out["parentSpanId"] = parent
    if flags is not None:
        out["flags"] = flags
    out.update({"name": name, "kind": kind, "startTimeUnixNano": str(start)})
    if end is None:
        out["endTimeUnixNano"] = str(start + MS)
    elif end == NULL_END:
        out["endTimeUnixNano"] = None
    elif end == ZERO_END:
        out["endTimeUnixNano"] = 0
    elif end == ZERO_TEXT_END:
        out["endTimeUnixNano"] = "0"
    elif end != NO_END:
        out["endTimeUnixNano"] = str(end)
    out["attributes"] = kv(attrs)
    if events:
        out["events"] = list(events)
    if links:
        out["links"] = list(links)
    if status == "error":
        out["status"] = {"code": 2, **({"message": message} if message else {})}
    elif status == "ok":
        out["status"] = {"code": 1}
    else:
        out["status"] = {}
    return out


def batch(spans: Sequence[dict[str, Any]], resource: Mapping[str, Any] | None = None,
          scope: tuple[str, str] = ("app.instrumentation", "1.0"), schema_url: str | None = None,
          scope_schema_url: str | None = None) -> dict[str, Any]:
    """One ``resourceSpans`` entry holding ``spans`` under one scope."""
    rs: dict[str, Any] = {"resource": {"attributes": kv(resource if resource is not None else
                                                          {"service.name": "app", "service.version": "1.0.0"})}}
    ss: dict[str, Any] = {"scope": {"name": scope[0], "version": scope[1]}, "spans": list(spans)}
    if scope_schema_url:
        ss["schemaUrl"] = scope_schema_url
    rs["scopeSpans"] = [ss]
    if schema_url:
        rs["schemaUrl"] = schema_url
    return rs


def request(*batches: dict[str, Any]) -> dict[str, Any]:
    """One ``ExportTraceServiceRequest``: a line of JSON Lines, or a whole JSON document."""
    return {"resourceSpans": list(batches)}


def logs_request(records: Sequence[dict[str, Any]], resource: Mapping[str, Any] | None = None) -> dict[str, Any]:
    return {"resourceLogs": [{"resource": {"attributes": kv(resource or {"service.name": "app"})},
                              "scopeLogs": [{"scope": {"name": "app.evaluation"}, "logRecords": list(records)}]}]}


def metrics_request() -> dict[str, Any]:
    return {"resourceMetrics": [{"resource": {"attributes": kv({"service.name": "app"})}, "scopeMetrics": [
        {"scope": {"name": "app"}, "metrics": [{"name": "gen_ai.client.token.usage", "sum": {"dataPoints": [
            {"asInt": "12", "timeUnixNano": str(EPOCH)}]}}]}]}]}


def evaluation_record(trace: str, span_id: str, name: str, *, score: float | None = None, label: str | None = None,
                      time: int = EPOCH, in_attribute: bool = False, explanation: str = "PLANTED-OUTPUT why") -> dict[str, Any]:
    """A ``gen_ai.evaluation.result`` log record parented to the span it judges; its event name in
    OTLP's ``eventName`` field, or in the older ``event.name`` attribute."""
    attrs: dict[str, Any] = {"gen_ai.evaluation.name": name, "gen_ai.evaluation.explanation": explanation}
    if score is not None:
        attrs["gen_ai.evaluation.score.value"] = score
    if label is not None:
        attrs["gen_ai.evaluation.score.label"] = label
    rec: dict[str, Any] = {"timeUnixNano": str(time), "observedTimeUnixNano": str(time), "body": {},
                           "traceId": trace, "spanId": span_id}
    if in_attribute:
        attrs["event.name"] = "gen_ai.evaluation.result"
    else:
        rec["eventName"] = "gen_ai.evaluation.result"
    rec["attributes"] = kv(attrs)
    return rec


@dataclass
class Built:
    """One built conversation: its spans in start order, and its ids by role."""

    trace: str
    spans: list[dict[str, Any]]
    ids: dict[str, str]

    def by(self, role: str) -> dict[str, Any]:
        return next(s for s in self.spans if s["spanId"] == self.ids[role])


def conversation(n: int, case: str | None = "c01", *, outcome: str | None = "pass", root_error: str | None = None,
                 convention: str = "gen_ai", tool_error: bool = False, retried: bool = False,
                 tokens: tuple[int, int] | None = (10, 5), finish: str = "stop", start: int | None = None,
                 root_attrs: Mapping[str, Any] | None = None, every_span: Mapping[str, Any] | None = None,
                 content: bool = True, root_end: int | str | None = None, flags: int | None = None) -> Built:
    """A conversation an agent framework writes, numbered ``n`` (its trace id ``tid(n)``): a
    harness root carrying ``case.id`` (and ``eval.outcome``, ``eval.score``), an agent span, a
    model call, a ``check_stock`` tool call (failing first and tried again with ``retried``;
    failing alone with ``tool_error``), and a last model call, each a leaf but the root and the
    agent. GenAI attributes, or OpenInference's with ``convention`` ``openinference``. Text
    attributes carry planted markers when ``content``; ``root_error`` ends the root in error with
    that exception type; ``every_span`` is stamped on every span (as baggage does)."""
    t = tid(n)
    at = EPOCH + n * 10_000 * MS if start is None else start
    stamp = dict(every_span or {})
    if case is not None:
        stamp.setdefault(CASE_KEY, case)
    oi = convention == "openinference"
    ids = {"root": sid(n, 1), "agent": sid(n, 2), "llm1": sid(n, 3), "tool": sid(n, 4), "llm2": sid(n, 5)}
    spans: list[dict[str, Any]] = []

    def llm(role: str, s: int, reason: str, prompt: bool) -> dict[str, Any]:
        a: dict[str, Any] = {**stamp}
        if oi:
            a.update({"openinference.span.kind": "LLM", "llm.model_name": "gpt-4o-mini", "llm.provider": "openai",
                      "llm.finish_reason": reason})
            if tokens is not None:
                a.update({"llm.token_count.prompt": tokens[0], "llm.token_count.completion": tokens[1],
                          "llm.token_count.total": tokens[0] + tokens[1]})
            if content:
                a.update({"llm.input_messages.0.message.role": "system",
                          "llm.input_messages.0.message.content": "PLANTED-SYSTEM be brief",
                          "llm.input_messages.1.message.role": "user",
                          "llm.input_messages.1.message.content": f"PLANTED-PROMPT-{case} is it in stock?",
                          "llm.output_messages.0.message.role": "assistant",
                          "llm.output_messages.0.message.content": "PLANTED-OUTPUT yes",
                          "input.value": "PLANTED-SYSTEM PLANTED-PROMPT request", "output.value": "PLANTED-OUTPUT"})
        else:
            a.update({"gen_ai.operation.name": "chat", "gen_ai.request.model": "gpt-4o-mini",
                      "gen_ai.response.model": "gpt-4o-mini", "gen_ai.provider.name": "openai",
                      "gen_ai.response.finish_reasons": [reason]})
            if tokens is not None:
                a.update({"gen_ai.usage.input_tokens": tokens[0], "gen_ai.usage.output_tokens": tokens[1]})
            if content:
                msgs = [{"role": "system", "parts": [{"type": "text", "content": "PLANTED-SYSTEM be brief"}]},
                        {"role": "user", "parts": [{"type": "text", "content": f"PLANTED-PROMPT-{case} is it in stock?"}]}]
                a.update({"gen_ai.input.messages": json.dumps(msgs),
                          "gen_ai.output.messages": json.dumps([{"role": "assistant", "parts": [
                              {"type": "text", "content": "PLANTED-OUTPUT yes"}], "finish_reason": reason}])})
        return span(t, ids[role], "ChatCompletion" if oi else "chat gpt-4o-mini", s, s + 20 * MS,
                    parent=ids["agent"], attrs=a, flags=flags, kind=3)

    def tool(span_id: str, s: int, failed: bool) -> dict[str, Any]:
        a: dict[str, Any] = {**stamp}
        if oi:
            a.update({"openinference.span.kind": "TOOL", "tool.name": RETRIED_TOOL})
            if content:
                a.update({"tool.parameters": '{"note": "PLANTED-ARG"}', "input.value": '{"note": "PLANTED-ARG"}',
                          "output.value": "PLANTED-RESULT 7 left"})
        else:
            a.update({"gen_ai.operation.name": "execute_tool", "gen_ai.tool.name": RETRIED_TOOL,
                      "gen_ai.tool.call.id": f"call_{n}_{span_id[-2:]}"})
            if content:
                a.update({"gen_ai.tool.call.arguments": '{"note": "PLANTED-ARG"}',
                          "gen_ai.tool.call.result": "PLANTED-RESULT 7 left"})
        if failed:
            a["error.type"] = "ConnectionError"
        return span(t, span_id, f"execute_tool {RETRIED_TOOL}" if not oi else RETRIED_TOOL, s, s + 5 * MS,
                    parent=ids["agent"], attrs=a, status="error" if failed else None,
                    message="ConnectionError: PLANTED-ERROR down" if failed else None,
                    events=[exception(s + 4 * MS, "ConnectionError", "PLANTED-ERROR down")] if failed else (), flags=flags)

    root_a: dict[str, Any] = {**stamp}
    if outcome is not None:
        root_a[OUTCOME_KEY] = outcome
        root_a[SCORE_KEY] = 1 if outcome == "pass" else 0
    if oi:
        root_a["openinference.span.kind"] = "CHAIN"
        if content:
            root_a.update({"input.value": f"PLANTED-PROMPT-{case} is it in stock?", "output.value": "PLANTED-OUTPUT yes"})
    root_a.update(root_attrs or {})
    agent_a: dict[str, Any] = {**stamp}
    if oi:
        agent_a.update({"openinference.span.kind": "AGENT", "agent.name": "stock-desk"})
    else:
        agent_a.update({"gen_ai.operation.name": "invoke_agent", "gen_ai.agent.name": "stock-desk"})
    end = at + 100 * MS if root_end is None else root_end
    spans.append(span(t, ids["root"], "run_case", at, end, attrs=root_a,
                      status="error" if root_error else None,
                      message=f"{root_error}: PLANTED-ERROR it broke" if root_error else None,
                      events=[exception(at + 99 * MS, root_error, "PLANTED-ERROR it broke")] if root_error else (),
                      flags=flags))
    spans.append(span(t, ids["agent"], "invoke_agent stock-desk" if not oi else "stock-desk", at + 1 * MS, at + 98 * MS,
                      parent=ids["root"], attrs=agent_a, flags=flags))
    spans.append(llm("llm1", at + 2 * MS, "tool_calls", True))
    if retried:
        ids["tool0"] = sid(n, 6)
        spans.append(tool(ids["tool0"], at + 23 * MS, True))
        spans.append(tool(ids["tool"], at + 30 * MS, False))
    else:
        spans.append(tool(ids["tool"], at + 30 * MS, tool_error))
    spans.append(llm("llm2", at + 40 * MS, finish, False))
    return Built(trace=t, spans=spans, ids=ids)


def jsonl(*payloads: Mapping[str, Any]) -> bytes:
    return b"".join(json.dumps(p, separators=(",", ":")).encode("utf-8") + b"\n" for p in payloads)


def write(path: Path, data: bytes | str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data.encode("utf-8") if isinstance(data, str) else data)
    return path


def write_jsonl(path: Path, *payloads: Mapping[str, Any]) -> Path:
    return write(path, jsonl(*payloads))


def write_json(path: Path, payload: Mapping[str, Any], indent: int | None = 2) -> Path:
    return write(path, json.dumps(payload, indent=indent))


def gzipped(data: bytes) -> bytes:
    return gzip.compress(data, mtime=0)


def one_file(path: Path, *built: Built, resource: Mapping[str, Any] | None = None) -> Path:
    """The built conversations as one JSON Lines file, one request a conversation."""
    return write_jsonl(path, *(request(batch(b.spans, resource)) for b in built))


def _id_bytes(payload: Any) -> Any:
    """A request with its hex ids as base64, the spelling protobuf's JSON mapping reads as bytes."""
    if isinstance(payload, dict):
        out = {}
        for k, v in payload.items():
            if k in ("traceId", "spanId", "parentSpanId") and isinstance(v, str) and v:
                out[k] = base64.b64encode(bytes.fromhex(v)).decode("ascii")
            else:
                out[k] = _id_bytes(v)
        return out
    if isinstance(payload, list):
        return [_id_bytes(v) for v in payload]
    return payload


def protobuf_body(payload: Mapping[str, Any]) -> bytes:
    """One binary ``ExportTraceServiceRequest`` (the ``otel`` extra's ``opentelemetry-proto``)."""
    from google.protobuf import json_format
    from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import ExportTraceServiceRequest

    message = ExportTraceServiceRequest()
    json_format.ParseDict(_id_bytes(json.loads(json.dumps(payload))), message)
    return message.SerializeToString()


def protobuf_stream(*payloads: Mapping[str, Any]) -> bytes:
    """The Collector's ``format: proto``: each message after its 4-byte big-endian length."""
    out = b""
    for p in payloads:
        body = protobuf_body(p)
        out += struct.pack(">I", len(body)) + body
    return out


def zstd_stream(data: bytes) -> bytes:
    import zstandard

    return zstandard.ZstdCompressor().compress(data)


def respell(payload: Any, *, ids: str | None = None, times: str | None = None, status: str | None = None,
            keys: str | None = None, legacy: bool = False) -> Any:
    """The same request in another of OTLP's spellings: ``ids`` ``upper`` (upper-case hex) or
    ``base64``; ``times`` ``number`` (JSON numbers) or ``string``; ``status`` ``name``
    (``STATUS_CODE_ERROR``); ``keys`` ``snake`` (``resource_spans``, ``span_id``,
    ``string_value``); ``legacy`` the envelope ``instrumentationLibrarySpans``."""
    out = copy.deepcopy(payload)

    def walk(x: Any) -> Any:
        if isinstance(x, list):
            return [walk(v) for v in x]
        if not isinstance(x, dict):
            return x
        new: dict[str, Any] = {}
        for k, v in x.items():
            if k in ("traceId", "spanId", "parentSpanId") and isinstance(v, str) and v:
                if ids == "upper":
                    v = v.upper()
                elif ids == "base64":
                    v = base64.b64encode(bytes.fromhex(v)).decode("ascii")
            if k in ("startTimeUnixNano", "endTimeUnixNano", "timeUnixNano") and isinstance(v, str) and v.isdigit():
                if times == "number":
                    v = int(v)
            if k == "status" and isinstance(v, dict) and "code" in v and status == "name":
                v = {**v, "code": {0: "STATUS_CODE_UNSET", 1: "STATUS_CODE_OK", 2: "STATUS_CODE_ERROR"}[int(v["code"])]}
            if k == "scopeSpans" and legacy:
                k = "instrumentationLibrarySpans"
                v = [{**{("instrumentationLibrary" if kk == "scope" else kk): vv for kk, vv in s.items()}} for s in v]
            new[_snake(k) if keys == "snake" else k] = walk(v)
        return new

    return walk(out)


def _snake(key: str) -> str:
    if "." in key or key.islower():
        return key
    return re.sub(r"(?<!^)(?=[A-Z])", "_", key).lower()


def sparse(path: Path, head: bytes, size: int, tail: bytes = b"") -> Path:
    """A file of ``size`` bytes that starts with ``head``, holds zeros (a hole, on a file system
    that makes one) and ends with ``tail``."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("wb") as f:
        f.write(head)
        f.seek(size - len(tail))
        f.write(tail)
        f.truncate(size)
    return path


MB = 1024 * 1024
#: The most one document, line, body or framed message may hold.
MOST = 256 * MB


# ---------- running the import ----------

RUN = "r"
STARTED = "2026-11-30T15:00:00Z"


def otel_argv(files: Sequence[Path | str] | Path | str, root: Path | str, run: str | None, *extra: Any,
              episode: str | None = "trace", case: str | None = f"attr:{CASE_KEY}",
              outcome: str | None = "status") -> list[str]:
    """``otel FILE ... --store ROOT --run NAME`` with the three declarations; any given None is
    left out."""
    paths = [files] if isinstance(files, (str, Path)) else list(files)
    argv = [TOOL, *[str(p) for p in paths], "--store", str(root)]
    if run is not None:
        argv += ["--run", run]
    if episode is not None:
        argv += ["--episode-from", episode]
    if case is not None:
        argv += ["--case-from", case]
    if outcome is not None:
        argv += ["--outcome-from", outcome]
    return [*argv, *[str(e) for e in extra]]


#: The flags that read the answer key's outcome from the harness root.
BY_ANSWER: tuple[str, ...] = ("--failed", "fail")


def by_answer(files: Sequence[Path | str] | Path | str, root: Path | str, run: str | None, *extra: Any) -> list[str]:
    """The import that reads each conversation's outcome from ``eval.outcome``, ``fail`` failed."""
    return otel_argv(files, root, run, *BY_ANSWER, *extra, outcome=f"attr:{OUTCOME_KEY}")


def imported(argv: Sequence[Any]) -> dict[str, Any]:
    """The import's ``--json`` summary of a run that was written."""
    result = run_import([*argv, "--json"])
    assert result.code == 0, result.out + result.err
    data: dict[str, Any] = json.loads(result.out)
    assert data["schema"] == "poisson-trace.import/1" and data["verdict"] == "ok", data
    return data


def refused(result: Result) -> str:
    """Exit 1, nothing on stdout, one ``error:`` line with only ``  next:`` lines under it."""
    assert result.code == 1 and result.out == "", result.out + result.err
    lines = result.err.splitlines()
    assert lines and lines[0].startswith("error: "), result.err
    assert all(line.startswith("  next: ") for line in lines[1:]), result.err
    assert "Traceback" not in result.err, result.err
    return lines[0]


def next_lines(result: Result) -> list[str]:
    return [line.removeprefix("  next: ") for line in result.err.splitlines()[1:]]


def wrong_line(result: Result) -> str:
    """Exit 2, nothing on stdout, an ``error:`` line."""
    assert result.code == 2 and result.out == "", result.out + result.err
    lines = [line for line in result.err.splitlines() if line.startswith("error: ")]
    assert lines, result.err
    return lines[0]


def nothing_written(root: Path) -> bool:
    return not root.exists() or not any(p.is_file() for p in root.rglob("*"))


def rows(root: Path, run: str) -> list[dict[str, Any]]:
    """Each stored row's columns and meta, by case then repeat."""
    df = frame(root, run)
    out = df.to_dict("records")
    return sorted(out, key=lambda r: (r["meta"]["trace_signals"]["case"], r["meta"]["trace_signals"]["repeat"]))


def stored_trace(row: Mapping[str, Any]) -> dict[str, Any]:
    """A stored row's trace, as ``meta["trace"]`` holds it."""
    trace = row["meta"]["trace"]
    return dict(trace if isinstance(trace, dict) else json.loads(trace))


def stored_spans(row: Mapping[str, Any]) -> list[dict[str, Any]]:
    held: list[dict[str, Any]] = stored_trace(row)["spans"]
    return held


def detail(row: Mapping[str, Any]) -> dict[str, Any]:
    """What the reader says of a row beside its record (``meta["import"]``): ``tokens_from``,
    ``cost_from`` and the like."""
    return dict(row["meta"].get("import") or {})


def stored_bytes(root: Path) -> bytes:
    """Every file under ``root``, and every Parquet part decoded cell by cell."""
    import pyarrow.parquet as pq

    out = []
    for path in sorted(p for p in root.rglob("*") if p.is_file()):
        out.append(path.read_bytes())
        if path.suffix == ".parquet":
            out.append(json.dumps(pq.read_table(path).to_pylist(), default=str).encode("utf-8"))
    return b"\n".join(out)


def outcomes(root: Path, run: str) -> list[tuple[str, str | None]]:
    """(case, the stored outcome column) of every row, sorted."""
    return sorted((r["config"]["case"], r["outcome"] if isinstance(r["outcome"], str) else None)
                  for r in rows(root, run))


def met_missed(pairs: Iterable[tuple[str, str]]) -> list[tuple[str, str]]:
    """The answer key's words as the store writes them."""
    return sorted((c, "met" if o == "pass" else "missed") for c, o in pairs)


_WORLD: dict[tuple[Any, ...], tuple[Path, dict[str, Any]]] = {}


def world(factory: Any, folder: str, version: str, mode: str = "status", name: str | None = None) -> tuple[Path, dict[str, Any]]:
    """A capture file imported once into a store of its own as the run ``RUN``, with its
    ``--json`` summary: the primary file of ``version`` (or the file ``name`` in the folder), one
    conversation a trace, the case ``case.id``, the outcome the root's status (``mode``
    ``status``) or ``eval.outcome`` (``answer``). Read-only: a test that writes takes its own."""
    key = (folder, version, mode, name)
    if key not in _WORLD:
        path = beside(folder, name) if name else primary(folder, version)
        root = factory.mktemp(f"otel-{folder}-{version}-{mode}") / "st"
        argv = by_answer(path, root, RUN) if mode == "answer" else otel_argv(path, root, RUN)
        _WORLD[key] = (root, imported([*argv, "--started", STARTED]))
    return _WORLD[key]


# ---------- the summary ----------

#: The reader's counts, every one printed, zeros kept, in this order.
COUNTS: tuple[str, ...] = (
    "spans", "traces", "conversations", "selected", "never ended", "several roots", "roots with a remote parent",
    "roots whose parent is not in the files", "no episode", "two episodes in one trace", "no case", "orphan spans",
    "duplicate spans", "spans Prove dropped", "spans with no end", "spans with an end before their start",
    "spans with no start", "spans whose conventions disagree on the kind", "pending spans",
    "attribute keys left out", "values not read", "log and metric batches skipped", "evaluation results read",
)
#: ``--case-from none``'s sentence, one more count.
ONE_INPUT = ("conversations read as one input, which is right only if both versions saw the same mix of "
             "inputs")
#: The declarations the summary's ``declared`` says back, then what the files said of themselves.
DECLARED_SAID: tuple[str, ...] = ("episode_from", "case_from", "outcome_from", "never_ended")
DECLARED_FILES: tuple[str, ...] = ("conventions", "schema_urls", "scopes")
CONVENTIONS: tuple[str, ...] = ("gen_ai", "openinference", "traceloop")
NEVER_ENDED = "never ended"
NO_OUTCOME = "no outcome recorded"
NO_SCORE = "no score"


def counts(data: Mapping[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = dict(data["counts"])
    return out


def recs(root: Path, run: str) -> list[dict[str, Any]]:
    """The stored signals records, by case then repeat."""
    return records(root, run)


# ---------- reading every byte a run left ----------


def documents_of(root: Path, run: str, out: Path) -> dict[str, bytes]:
    """Every document Trace writes of a run: ``where --json --timings``, and the bundle ``where``
    writes with ``--out``."""
    from conftest import run_cli

    got: dict[str, bytes] = {}
    ran = run_cli(["where", run, "--store", str(root), "--event", "missed", "--json", "--timings"])
    got["where --json --timings"] = (ran.out + ran.err).encode("utf-8")
    ran = run_cli(["where", run, "--store", str(root), "--event", "missed", "--out", str(out)])
    got["where --out"] = (ran.out + ran.err).encode("utf-8")
    for path in sorted(p for p in out.rglob("*") if p.is_file()):
        got[f"bundle {path.relative_to(out)}"] = path.read_bytes()
    return got


@contextlib.contextmanager
def hidden(*modules: str) -> Iterator[None]:
    """The named modules made unimportable, as an install without the extra has them."""
    import sys

    held = {m: sys.modules.get(m) for m in modules}
    try:
        for m in modules:
            sys.modules[m] = None  # type: ignore[assignment]
        yield
    finally:
        for m, mod in held.items():
            if mod is None:
                sys.modules.pop(m, None)
            else:
                sys.modules[m] = mod


EXTRA_MODULES: tuple[str, ...] = (
    "opentelemetry.proto", "opentelemetry.proto.collector", "opentelemetry.proto.collector.trace",
    "opentelemetry.proto.collector.trace.v1", "opentelemetry.proto.collector.trace.v1.trace_service_pb2",
    "opentelemetry.proto.trace", "opentelemetry.proto.trace.v1", "opentelemetry.proto.trace.v1.trace_pb2",
    "google.protobuf", "zstandard",
)


def digest(text: str) -> str:
    """The house's name rule for a long or unprintable name: ``sha256:`` and 16 hex of it."""
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def case_id(text: str) -> str:
    return text if len(text) <= 80 and text.isprintable() else digest(text)


def input_key(text: str) -> str:
    """The input key ``--case-from input`` gives: ``input:`` and 12 hex of the text's SHA-256."""
    return "input:" + hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


def same(a: Any, b: Any) -> bool:
    return canonical(a) == canonical(b)


def shuffled(items: Sequence[Any], seed: int) -> list[Any]:
    import random

    out = list(items)
    random.Random(seed).shuffle(out)
    return out


def leaf_spans(spans: Sequence[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
    named = {s.get("parent_id") for s in spans}
    return [s for s in spans if s["span_id"] not in named]


def text_of(result: Result) -> str:
    return result.out + result.err


def summary(argv: Sequence[Any]) -> tuple[Result, str]:
    """The import's markdown summary (no ``--json``)."""
    result = run_import(list(argv))
    assert result.code == 0, result.out + result.err
    return result, result.out

