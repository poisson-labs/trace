"""Shared helpers for the tests of ``poisson-trace conversation`` (``test_conversation_*.py``):
the command's fixed words, how it is run, the planted fixtures, the test's own reading of a
conversation, and the privacy harness. Not a test module and not collected.

- **The command's words.** Every refusal line, the document's keys, the ``note`` sentences, the
  three capture settings and the stop document, written here once, by hand.
- **How it is run.** ``conversation`` runs ``poisson-trace conversation …`` in this process from
  inside a folder; ``child`` runs it in a fresh interpreter; ``audited`` runs it under the audit
  runner (``conversation_audit.py``), which records every audit event the command raises.
- **The committed captures.** ``R_OTEL`` holds every OpenTelemetry capture that holds
  conversations with the declarations its own import test gives it; ``R_LS`` the LangSmith run
  exports; ``R_CSV`` the experiment page's CSV files; ``R_OFF``, ``R_STRANDS``, ``R_SESSION`` and
  ``R_COLLECTOR`` the sets the tests below name.
- **The planted fixtures.** ``p_otel``, ``p_ls``, ``p_rows``, ``p_join``, ``p_tools``, ``p_odd``,
  ``p_refuse``, ``p_stripped``, ``d_af`` and ``d_openlit`` write their files into a folder the test
  gives, with a marker string in every place a marker is asked for.
- **The extractor.** ``read_otel`` and ``read_langsmith`` read the conversations, their customer
  turns, their tool calls, their ending and their source id out of the files by this module's own
  reading of the rules, sharing no code with ``src/``: the files are parsed here, and the kinds of
  span are read by ``otel_support.kind_word``, the tests' own table of the conventions.
- **The privacy harness.** ``snapshot`` (every file's bytes, size, mode and time, and every
  folder's entries and time), ``read_only``, the audit runner's failing conditions
  (``audit_failures``) and the system-call trace (``strace_failures``).
"""

from __future__ import annotations

import base64
import contextlib
import copy
import hashlib
import json
import math
import os
import re
import shutil
import stat
import subprocess
import sys
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from conftest import FIXTURES
from look_support import Ran, chdir, trace, trace_import
from otel_support import CASE_KEY, EPOCH, MS, NO_END, kind_word, kv, sid, tid
from otel_support import any_value as _any_value
from otel_support import span as otel_span

TESTS = Path(__file__).resolve().parent
REPO = TESTS.parent
INGEST = FIXTURES / "ingest"
OTEL = INGEST / "otel"
LS = INGEST / "langsmith"
S_020 = FIXTURES / "conversation" / "store-0.2.0"
AUDIT_RUNNER = TESTS / "conversation_audit.py"

# ---------- the command's words ----------

VERB = "conversation"
SCHEMA = "poisson-trace.conversation/1"
#: The conversation readers of an install with every reader present, in ``READERS``' order.
READERS = ("langsmith", "otel")
KEYS = ("schema", "reader", "versions", "id", "case", "turns", "tool_calls", "ended", "not_held",
        "capture_setting", "note", "readers")
CALL_KEYS = ("name", "arguments", "result", "status", "at")
NOT_HELD = ("customer_text", "tool_arguments", "tool_results")
SETTING_OTEL = "OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT=true"
SETTING_PULL = "poisson-trace import langsmith langsmith:NAME --keep-raw-text"
SETTING_EXPORT = "langsmith runs export --full"
NOTE_LEFT_OUT = "Model calls left out because their user messages do not continue this conversation's: {n}."
NOTE_TOOLS = "No tool span or tool run was found, and model messages name tool calls; those are not read."
NOTE_ROOT = "A root's input has no roles, so it was not printed."
AT = re.compile(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{6}Z$")
DIGEST_ID = re.compile(r"^sha256:[0-9a-f]{16}$")
STOPPED = {"schema": SCHEMA, "verdict": "stopped", "sentence": "interrupted; no conversation was printed",
           "next": None}
UNEXPECTED = "error: an unexpected failure inside poisson-trace conversation ({cls})"
READERS_LINE = "poisson-trace conversation --readers --json"


@dataclass(frozen=True)
class Refusal:
    row: int
    code: int
    line: str
    next: tuple[str, ...] = ()


#: The refusals, numbered in the order they are checked. Rows 8 and 10 print the parser's and the import's own words, so only their exit
#: code is written here; ``{reader}``, ``{name}`` and ``{n}`` are filled by ``refusal``.
REFUSALS: dict[int, Refusal] = {
    1: Refusal(1, 2, "--readers is given with --json alone"),
    2: Refusal(2, 2, "conversation prints JSON alone: give --json"),
    3: Refusal(3, 2, "no reader was given; conversation takes: langsmith and otel"),
    4: Refusal(4, 1, "{reader} reads no conversations; conversation takes: langsmith and otel", (READERS_LINE,)),
    5: Refusal(5, 2, "conversation writes no run: leave out --store and --run"),
    6: Refusal(6, 2, "--conversation takes one conversation's source id, once; write --conversation=ID for an id "
                     "that begins with -"),
    7: Refusal(7, 1, "conversation prints one conversation's customer text, tool arguments and tool results to "
                     "standard output and keeps none of it; give --with-text to print them"),
    8: Refusal(8, 2, ""),
    9: Refusal(9, 1, "conversation reads files on this machine and never pulls; pull with poisson-trace import "
                     "langsmith langsmith:NAME --keep-raw-text, then give it the raw copy"),
    10: Refusal(10, 1, ""),
    11: Refusal(11, 1, "a file given is not there or cannot be read: {name}"),
    12: Refusal(12, 1, "an experiment page's CSV holds no runs, so it holds no conversation's turns; export the runs "
                       "with langsmith runs export --full"),
    13: Refusal(13, 1, "{reader} could not read these files as given; poisson-trace import {reader} prints the reason"),
    14: Refusal(14, 1, "the files hold no conversation with that id; conversations read: {n}"),
}
#: The pairs of refusals that can hold together on one line, for CV.32.
TOGETHER = ((1, 2), (2, 3), (3, 5), (4, 5), (5, 6), (6, 7), (7, 8), (8, 9), (9, 10), (10, 11), (11, 12),
            (12, 13), (13, 14))


def shown(word: str) -> str:
    """A word as ``look.shown`` prints it in a refusal: as written when it is plain, else quoted.
    Every word these tests put in a refusal is plain, so it is the word itself; a word that is not
    plain fails here rather than in a test."""
    assert re.fullmatch(r"[A-Za-z0-9_./:@+=-]+", word), word
    return word


def refusal(row: int, *, reader: str = "", name: str = "", n: int = 0) -> str:
    """Standard error of refusal ``row``, byte for byte: the ``error:`` line and its ``next:``
    lines."""
    r = REFUSALS[row]
    assert r.line, f"row {row} prints words that are not fixed here"
    line = r.line.format(reader=shown(reader) if reader else "", name=shown(name) if name else "", n=n)
    return "".join([f"error: {line}\n", *[f"  next: {nx}\n" for nx in r.next]])


def printed(document: Mapping[str, Any]) -> str:
    """A document as the command prints it: two-space indentation, non-ASCII as itself, a final newline."""
    return json.dumps(document, indent=2, ensure_ascii=False) + "\n"


def written_id(value: str) -> str:
    """The one written form of a source id: whole when it is at most 80 characters and every one
    is printable (``str.isprintable``), else ``sha256:`` and the first 16 hex characters of the
    SHA-256 of its UTF-8 bytes; the empty text included."""
    if value and len(value) <= 80 and value.isprintable():
        return value
    return "sha256:" + hashlib.sha256(value.encode("utf-8", "surrogatepass")).hexdigest()[:16]


def instant(ns: int) -> str:
    """A time in nanoseconds since the epoch as ``YYYY-MM-DDTHH:MM:SS.ffffffZ``."""
    seconds, rest = divmod(int(ns), 1_000_000_000)
    return datetime.fromtimestamp(seconds, UTC).strftime("%Y-%m-%dT%H:%M:%S") + f".{rest // 1000:06d}Z"


def ls_instant(text: str | None) -> str | None:
    """A LangSmith time (with or without its ``Z``, read as UTC when it has no zone) in the form
    above."""
    if not text:
        return None
    stamp = datetime.fromisoformat(text.replace("Z", "+00:00"))
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=UTC)
    return stamp.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


# ---------- running it ----------


def conversation(work: Path, *argv: Any) -> Ran:
    """``poisson-trace conversation ARGV…`` in this process, from inside ``work``."""
    with chdir(work):
        return trace([VERB, *[str(a) for a in argv]])


def import_in(work: Path, *argv: Any) -> Ran:
    """``poisson-trace import ARGV…`` in this process, from inside ``work``."""
    with chdir(work):
        return trace_import([str(a) for a in argv])


def document(ran: Ran) -> dict[str, Any]:
    """The printed document of a run that succeeded: exit 0, nothing on standard error, and
    standard output one JSON document as the command prints it."""
    assert ran.code == 0, f"exit {ran.code}: {ran.err[-2000:]}"
    assert ran.err == "", ran.err[-2000:]
    doc: dict[str, Any] = ran.json()
    assert ran.out == printed(doc), "the document is not printed with two-space indentation and a final newline"
    return doc


def clean_env(**extra: str) -> dict[str, str]:
    """The environment of a child: this one's, with bytecode caches off and the opt-in variable
    of CV.25 gone unless given."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("POISSON_TRACE_")}
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env.pop("PYTHONPATH", None)
    env.update(extra)
    return env


def child(argv: Sequence[Any], *, cwd: Path, env: Mapping[str, str] | None = None,
          prove: str = "present", timeout: int = 300) -> tuple[int, bytes, bytes]:
    """``poisson-trace conversation ARGV…`` in a fresh interpreter: exit code and the raw bytes of
    both streams. ``prove`` ``absent`` makes ``poisson_prove`` unimportable, and a version puts a
    stand-in ``poisson_prove`` of that version first."""
    head = "import sys\n"
    if prove == "absent":
        head += "sys.modules['poisson_prove'] = None\n"
    elif prove != "present":
        head += ("import types\nfake = types.ModuleType('poisson_prove')\n"
                 f"fake.__version__ = {prove!r}\nsys.modules['poisson_prove'] = fake\n")
    body = head + "from poisson_trace.cli import main\nsys.exit(main(sys.argv[1:]))\n"
    proc = subprocess.run([sys.executable, "-c", body, VERB, *[str(a) for a in argv]], capture_output=True,
                          cwd=cwd, env=dict(clean_env() if env is None else env), timeout=timeout)
    return proc.returncode, proc.stdout, proc.stderr


# ---------- the committed captures ----------


@dataclass(frozen=True)
class Capture:
    """One committed capture as the conversation tests read it: its files (the span file and
    its ``-logs`` file where it has one) and the declarations its own import test gives it."""

    name: str
    reader: str
    files: tuple[Path, ...]
    declarations: tuple[str, ...]

    @property
    def episode(self) -> str:
        return _flag(self.declarations, "--episode-from") or "trace"

    @property
    def selects(self) -> tuple[str, ...]:
        return tuple(v for f, v in zip(self.declarations, self.declarations[1:], strict=False) if f == "--select")

    def __str__(self) -> str:
        return self.name


def _flag(words: Sequence[str], flag: str) -> str | None:
    for at, word in enumerate(words):
        if word == flag and at + 1 < len(words):
            return words[at + 1]
        if word.startswith(flag + "="):
            return word[len(flag) + 1:]
    return None


#: The declarations ``otel_support.otel_argv`` gives every capture by default.
OTEL_DEFAULT = ("--episode-from", "trace", "--case-from", f"attr:{CASE_KEY}", "--outcome-from", "status")
#: ``IMPORT_ARGV``'s declarations, ``tests/lab_conversations_support.py``.
LAB_DECLARATIONS = ("--episode-from", "attr:poisson_prove.episode", "--case-from", "attr:case.id",
                    "--outcome-from", "attr:eval.outcome", "--failed", "app_error", "--failed",
                    "forbidden_action", "--failed", "unresolved")
#: The tools whose captures sit in a folder of their own under ``tests/fixtures/ingest/otel``.
OTEL_TOOLS = ("agent-framework", "crewai", "datadog", "logfire", "mlflow", "openlit", "openllmetry", "phoenix",
              "strands")


def _otel_captures() -> list[Capture]:
    out = []
    for tool in OTEL_TOOLS:
        for span_file in sorted((OTEL / tool).glob("*.jsonl")):
            if span_file.name.endswith("-logs.jsonl"):
                continue
            logs = span_file.with_name(span_file.stem + "-logs.jsonl")
            files = (span_file, logs) if logs.is_file() else (span_file,)
            declared = OTEL_DEFAULT
            if span_file.name == "session.jsonl":
                declared = ("--episode-from", "attr:session.id", *OTEL_DEFAULT[2:])
            out.append(Capture(f"{tool}/{span_file.name}", "otel", files, declared))
    out.append(Capture("crash/crash.jsonl", "otel", (OTEL / "crash" / "crash.jsonl",), OTEL_DEFAULT))
    # the Collector's file holds both versions; its import tests read each with --select
    for version in ("1.0.0", "1.1.0"):
        out.append(Capture(f"collector/traces.jsonl@{version}", "otel", (OTEL / "collector" / "traces.jsonl",),
                           (*OTEL_DEFAULT, "--select", f"attr:service.version={version}")))
    out.append(Capture("lab-conversations/spans.jsonl", "otel", (OTEL / "lab-conversations" / "spans.jsonl",),
                       LAB_DECLARATIONS))
    return out


R_OTEL: tuple[Capture, ...] = tuple(_otel_captures())

#: ``langsmith_support.ls_argv``'s declarations.
LS_DEFAULT = ("--case-from", "metadata:ls_example_case", "--outcome-from", "feedback:exact", "--cut", "0.5",
              "--below")


def _ls_captures() -> list[Capture]:
    out = []
    for path in sorted((LS / "cli").glob("*-runs.jsonl")):
        out.append(Capture(f"cli/{path.name}", "langsmith", (path,), LS_DEFAULT))
    for folder in sorted(p for p in (LS / "cli").glob("*-traces") if p.is_dir()):
        out.append(Capture(f"cli/{folder.name}", "langsmith", (folder,), LS_DEFAULT))
    for pattern in ("*.runs-v1.json", "*.runs-v2.json"):
        for path in sorted((LS / "api").glob(pattern)):
            out.append(Capture(f"api/{path.name}", "langsmith", (path,), LS_DEFAULT))
    return out


R_LS: tuple[Capture, ...] = tuple(_ls_captures())
R_CSV: tuple[Path, ...] = tuple(sorted((LS / "ui").glob("*.csv")))
#: "Conversation fixtures": R-otel, R-collector's first file and R-ls.
CONVERSATION_FIXTURES: tuple[Capture, ...] = (*R_OTEL, *R_LS)
R_OFF: tuple[Capture, ...] = tuple(c for c in R_OTEL if "/content-off-" in c.name)
R_STRANDS: tuple[Capture, ...] = tuple(c for c in R_OTEL if c.name in (
    "strands/old.jsonl", "strands/new.jsonl", "strands/session.jsonl"))
SESSION = OTEL / "strands" / "session.jsonl"
#: R-session: ``strands/session.jsonl`` under each of its two groupings.
R_SESSION: tuple[Capture, ...] = (
    Capture("strands/session.jsonl@session.id", "otel", (SESSION,),
            ("--episode-from", "attr:session.id", *OTEL_DEFAULT[2:])),
    Capture("strands/session.jsonl@trace", "otel", (SESSION,), OTEL_DEFAULT),
)
COLLECTOR = OTEL / "collector"
#: R-collector's four forms: the JSON Lines file, its Zstandard and protobuf forms, and the
#: folder of rotated files.
R_COLLECTOR: dict[str, Path] = {
    "jsonl": COLLECTOR / "traces.jsonl",
    "zst": COLLECTOR / "traces.jsonl.zst",
    "binpb": COLLECTOR / "traces.binpb",
    "rotated": COLLECTOR / "rotated",
}
#: The forms that need the ``otel`` extra (protobuf, Zstandard).
EXTRA_FORMS = ("zst", "binpb")


def argv_of(capture: Capture, conversation_id: str, *extra: Any) -> list[str]:
    """``conversation READER FILES… DECLARATIONS… --conversation=ID --with-text --json``: the id in
    its one-word form, so an id that begins with ``-`` is taken as one."""
    return [capture.reader, *[str(f) for f in capture.files], *capture.declarations,
            f"--conversation={conversation_id}", "--with-text", "--json", *[str(e) for e in extra]]


# ---------- the import's rows, as the store holds them ----------


def imported_records(work: Path, reader: str, files: Sequence[Path | str], declarations: Sequence[str],
                     run: str = "r") -> list[dict[str, Any]]:
    """Import ``files`` with ``declarations`` into a store of its own under ``work`` and return
    every stored row's ``meta["trace_signals"]``, in the order the store holds them."""
    from poisson_prove.store import Store

    work.mkdir(parents=True, exist_ok=True)
    store = work / f"store-{run}"
    ran = import_in(work, reader, *[str(f) for f in files], "--store", str(store), "--run", run,
                    "--started", "2026-11-30T15:00:00Z", *declarations)
    assert ran.code == 0, ran.err[-3000:]
    df = Store(store).read(run, meta=True, trace="envelope")
    return [dict(m["trace_signals"]) for m in df["meta"]]


# ---------- the extractor: OpenTelemetry ----------


@dataclass
class Span:
    """One span as this module reads it: ids as lower-case hex, times in nanoseconds, its own
    attributes, its scope's and its resource's apart, and its events with their names."""

    trace: str
    id: str
    parent: str | None
    name: str
    start: int | None
    end: int | None
    status: int
    attrs: dict[str, Any]
    scope: dict[str, Any]
    resource: dict[str, Any]
    events: list[tuple[str, dict[str, Any]]]
    flags: int | None = None

    @property
    def remote_parent(self) -> bool | None:
        """Whether the span's flags say its parent is in another process; None when they say
        nothing either way."""
        if self.flags is None or not self.flags & 0x100:
            return None
        return bool(self.flags & 0x200)


@dataclass
class Record:
    """One log record: the span it belongs to, its event name, its body and attributes, and where
    it sorts (time, the SHA-256 of its file, its place in the file)."""

    trace: str | None
    span: str | None
    event: str | None
    body: Any
    attrs: dict[str, Any]
    order: tuple[int, str, int]


def _hex(value: Any, width: int) -> str | None:
    if not value:
        return None
    text = str(value)
    if re.fullmatch(r"[0-9a-fA-F]+", text) and len(text) == width:
        out = text.lower()
    else:
        out = base64.b64decode(text + "=" * (-len(text) % 4)).hex()
    return None if set(out) == {"0"} else out


def _get(raw: Mapping[str, Any], *keys: str) -> Any:
    for key in keys:
        if raw.get(key) is not None:
            return raw[key]
    return None


def _attrs(items: Any) -> dict[str, Any]:
    return {kv["key"]: _any_value(kv.get("value")) for kv in items or [] if isinstance(kv, Mapping)}


def _nanos(value: Any) -> int | None:
    if value in (None, 0, "0", ""):
        return None
    return int(value)


def _file_bytes(path: Path) -> list[tuple[Path, bytes]]:
    """The files a path stands for, as bytes: a folder's files in name order, a Zstandard file
    decompressed."""
    if path.is_dir():
        return [pair for p in sorted(q for q in path.iterdir() if q.is_file()) for pair in _file_bytes(p)]
    data = path.read_bytes()
    if path.suffix == ".zst":
        data = _unzstd(data)
    return [(path, data)]


def _unzstd(data: bytes) -> bytes:
    """A Zstandard file: one stream (it starts with the Zstandard magic), or the Collector's
    batches, each compressed alone after its 4-byte big-endian length, joined by line ends."""
    import io

    import zstandard

    if data[:4] == b"\x28\xb5\x2f\xfd":
        with zstandard.ZstdDecompressor().stream_reader(io.BytesIO(data), read_across_frames=True) as reader:
            return bytes(reader.read())
    out, at = [], 0
    while at < len(data):
        size = int.from_bytes(data[at:at + 4], "big")
        out.append(zstandard.ZstdDecompressor().decompress(data[at + 4:at + 4 + size], max_output_size=1 << 30))
        at += 4 + size
    return b"\n".join(b.rstrip(b"\n") for b in out) + b"\n"


def _documents(path: Path, data: bytes) -> list[dict[str, Any]]:
    """The OTLP documents of one file: JSON Lines, one JSON document, or protobuf."""
    if path.suffix == ".binpb" or path.name.endswith(".binpb.zst"):
        return _protobuf_documents(data)
    text = data.decode("utf-8")
    first = text.lstrip().split("\n", 1)[0]
    try:
        json.loads(first)
    except ValueError:
        return [json.loads(text)]
    return [json.loads(line) for line in text.splitlines() if line.strip()]


def _protobuf_documents(data: bytes) -> list[dict[str, Any]]:
    """The Collector's protobuf file: length-prefixed ``ExportTraceServiceRequest`` messages, or
    one message, read as JSON with the ids as hex."""
    from google.protobuf import json_format
    from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import ExportTraceServiceRequest

    def one(body: bytes) -> dict[str, Any]:
        msg = ExportTraceServiceRequest()
        msg.ParseFromString(body)
        doc: dict[str, Any] = json_format.MessageToDict(msg)
        return doc

    out, at = [], 0
    try:
        while at < len(data):
            size = int.from_bytes(data[at:at + 4], "big")
            out.append(one(data[at + 4:at + 4 + size]))
            at += 4 + size
        return out
    except Exception:  # noqa: BLE001
        return [one(data)]


@dataclass
class OtelFiles:
    """What the files given hold: every span (one an id, the first read kept) and every log
    record."""

    spans: list[Span]
    records: list[Record]


def read_files(paths: Sequence[Path]) -> OtelFiles:
    spans: dict[tuple[str, str], Span] = {}
    records: list[Record] = []
    for given in paths:
        for path, data in _file_bytes(Path(given)):
            digest = hashlib.sha256(data).hexdigest()
            place = 0
            for doc in _documents(path, data):
                for rs in _get(doc, "resourceSpans", "resource_spans") or []:
                    resource = _attrs((rs.get("resource") or {}).get("attributes"))
                    for ss in _get(rs, "scopeSpans", "scope_spans") or []:
                        scope = _attrs((ss.get("scope") or {}).get("attributes"))
                        for raw in ss.get("spans") or []:
                            s = _span(raw, scope, resource)
                            if s is not None and (s.trace, s.id) not in spans:
                                spans[(s.trace, s.id)] = s
                for rl in _get(doc, "resourceLogs", "resource_logs") or []:
                    for sl in _get(rl, "scopeLogs", "scope_logs") or []:
                        for raw in _get(sl, "logRecords", "log_records") or []:
                            attrs = _attrs(raw.get("attributes"))
                            time = _nanos(_get(raw, "timeUnixNano", "time_unix_nano"))
                            if time is None:
                                time = _nanos(_get(raw, "observedTimeUnixNano", "observed_time_unix_nano")) or 0
                            event = _get(raw, "eventName", "event_name") or attrs.get("event.name")
                            records.append(Record(_hex(_get(raw, "traceId", "trace_id"), 32),
                                                  _hex(_get(raw, "spanId", "span_id"), 16),
                                                  event if isinstance(event, str) else None,
                                                  _any_value(raw.get("body")), attrs, (time, digest, place)))
                            place += 1
    return OtelFiles(list(spans.values()), sorted(records, key=lambda r: r.order))


def _span(raw: Mapping[str, Any], scope: dict[str, Any], resource: dict[str, Any]) -> Span | None:
    sid = _hex(_get(raw, "spanId", "span_id"), 16)
    start = _nanos(_get(raw, "startTimeUnixNano", "start_time_unix_nano"))
    attrs = _attrs(raw.get("attributes"))
    if sid is None or start is None or attrs.get("logfire.span_type") == "pending_span":
        return None
    code = (raw.get("status") or {}).get("code")
    if isinstance(code, str):
        code = {"STATUS_CODE_UNSET": 0, "STATUS_CODE_OK": 1, "STATUS_CODE_ERROR": 2}.get(code, 0)
    return Span(_hex(_get(raw, "traceId", "trace_id"), 32) or "", sid,
                _hex(_get(raw, "parentSpanId", "parent_span_id"), 16), str(raw.get("name") or ""), start,
                _nanos(_get(raw, "endTimeUnixNano", "end_time_unix_nano")), int(code or 0), attrs, scope,
                resource, [(str(e.get("name")), _attrs(e.get("attributes"))) for e in raw.get("events") or []],
                flags if isinstance(flags := raw.get("flags"), int) and not isinstance(flags, bool) else None)


#: MLflow's own span types as the GenAI operations they are.
MLFLOW_TYPES = {"CHAT_MODEL": "chat", "LLM": "chat", "EMBEDDING": "embeddings", "RETRIEVER": "retrieval",
                "RERANKER": "retrieval", "TOOL": "execute_tool", "AGENT": "invoke_agent",
                "WORKFLOW": "invoke_workflow", "TASK": "execute_task"}


def _mlflow_type(span: Span) -> str | None:
    """MLflow's ``mlflow.spanType`` (written as JSON text of a string, or as the string), upper case."""
    held = span.attrs.get("mlflow.spanType")
    if isinstance(held, str):
        try:
            decoded = json.loads(held)
        except ValueError:
            decoded = held
        if isinstance(decoded, str) and decoded:
            return decoded.upper()
    return None


class _Flat:
    """What ``otel_support.kind_word`` reads of a span: its attributes, with MLflow's own type read
    as the GenAI operation it is, and its name."""

    def __init__(self, span: Span) -> None:
        self.attrs = dict(span.attrs)
        own = _mlflow_type(span)
        if "gen_ai.operation.name" not in self.attrs and own in MLFLOW_TYPES:
            self.attrs["gen_ai.operation.name"] = MLFLOW_TYPES[own]
        self.name = span.name


def kind(span: Span) -> str:
    return kind_word(_Flat(span))  # type: ignore[arg-type]


def lookup(span: Span, key: str) -> Any:
    """``attr:KEY``'s value: the span's own, then its scope's, then its resource's; empty is none."""
    for held in (span.attrs, span.scope, span.resource):
        value = held.get(key)
        if value is not None and value != "":
            return value
    return None


def spelt(value: Any) -> str:
    """A grouped value as text: a string as written, anything else as JSON."""
    return value if isinstance(value, str) else json.dumps(value, separators=(",", ":"))


SIMULATED_TURN = "simulated_user.turn"
SIMULATED_MARKERS = ("poisson.simulated_user", "demo.simulated_user")


def is_simulated_turn(span: Span) -> bool:
    return span.name == SIMULATED_TURN and any(span.attrs.get(m) is True for m in SIMULATED_MARKERS)


def simulated(spans: Sequence[Span]) -> set[str]:
    """The ids of every simulated customer's turn and every span under one."""
    theirs = {s.id for s in spans if is_simulated_turn(s)}
    children: dict[str | None, list[str]] = {}
    for s in spans:
        children.setdefault(s.parent, []).append(s.id)
    reach = list(theirs)
    while reach:
        for c in children.get(reach.pop(), []):
            if c not in theirs:
                theirs.add(c)
                reach.append(c)
    return theirs


def operation(span: Span) -> str | None:
    """A span's operation as the store keeps it: the GenAI operation name, else OpenInference's
    span kind in lower case."""
    op = span.attrs.get("gen_ai.operation.name")
    if isinstance(op, str):
        return op
    own = _mlflow_type(span)
    if own in MLFLOW_TYPES:
        return MLFLOW_TYPES[own]
    oi = span.attrs.get("openinference.span.kind")
    return oi.lower() if isinstance(oi, str) else None


def is_handoff(span: Span) -> bool:
    """A handoff between agents: a ``tool`` span whose operation is ``tool`` or ``execute_tool``,
    with no ``tool.name`` that is text, whose name (its ``gen_ai.tool.name`` where that is not
    empty, else its own) is ``handoff`` or begins ``handoff to ``."""
    if kind(span) != "tool" or operation(span) not in ("tool", "execute_tool"):
        return False
    if isinstance(span.attrs.get("tool.name"), str):
        return False
    gname = span.attrs.get("gen_ai.tool.name")
    name = gname if isinstance(gname, str) and gname != "" else span.name
    return name == "handoff" or name.startswith("handoff to ")


def _blank(value: Any) -> bool:
    return not isinstance(value, str) or value.strip() == ""


def tool_name(span: Span) -> str:
    """A tool call's name on ``otel``: the first that is not blank of ``gen_ai.tool.name``, ``tool.name``,
    ``traceloop.entity.name`` on an OpenLLMetry tool span, the name the span is stored under (its
    ``gen_ai.tool.name`` when not empty, else its own); else ``tool``."""
    a = span.attrs
    tries = [a.get("gen_ai.tool.name"), a.get("tool.name")]
    if str(a.get("traceloop.span.kind", "")).lower() == "tool":
        tries.append(a.get("traceloop.entity.name"))
    gname = a.get("gen_ai.tool.name")
    tries.append(gname if isinstance(gname, str) and gname != "" else span.name)
    for t in tries:
        if not _blank(t):
            return str(t)
    return "tool"


def _json_text(text: str) -> Any:
    """JSON text of an object or a list, read with no ``NaN`` or ``Infinity`` and to 64 levels at
    most, counted before decoding; else the text as written."""
    stripped = text.strip()
    if not stripped or stripped[0] not in "[{":
        return text
    if text_depth(text) > 64:
        return text

    def no_constant(word: str) -> Any:
        raise ValueError(word)

    try:
        value = json.loads(text, parse_constant=no_constant)
    except (ValueError, RecursionError):
        return text
    return value if isinstance(value, (dict, list)) else text


def text_depth(text: str) -> int:
    """How deep JSON text nests, counted on its characters outside strings."""
    depth = most = 0
    in_string = escaped = False
    for ch in text:
        if in_string:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_string = False
        elif ch == '"':
            in_string = True
        elif ch in "[{":
            depth += 1
            most = max(most, depth)
        elif ch in "]}":
            depth -= 1
    return most


def value_depth(value: Any) -> int:
    """How many levels a structured attribute value takes: the value itself is one, and an array
    or a list of keys inside a value is one level more than the value."""
    if isinstance(value, Mapping):
        return 1 + max((value_depth(v) for v in value.values()), default=0)
    if isinstance(value, list):
        return 1 + max((value_depth(v) for v in value), default=0)
    return 1


def printed_value(value: Any) -> Any:
    """How ``arguments`` and ``result`` print on ``otel``: JSON text of an object or a list as
    that value, other text as written, a structured value as its JSON value, nothing as null. A
    structured value nested past 64 levels is not read (null)."""
    if value is None:
        return None
    if isinstance(value, str):
        return _json_text(value)
    if isinstance(value, (list, Mapping)) and value_depth(value) > 64:
        return None
    return value


ARG_KEYS = ("gen_ai.tool.call.arguments", "gen_ai.tool.args", "tool_arguments", "traceloop.entity.input",
            "mlflow.spanInputs", "input.value")
RESULT_KEYS = ("gen_ai.tool.call.result", "tool_response", "traceloop.entity.output", "mlflow.spanOutputs",
               "output.value")


def _first_held(span: Span, keys: Sequence[str]) -> Any:
    for key in keys:
        if span.attrs.get(key) is not None:
            return span.attrs[key]
    return None


def _own_event(span: Span, name: str, key: str) -> Any:
    for event, attrs in span.events:
        if event == name:
            return attrs.get(key)
    return None


def otel_call(span: Span) -> dict[str, Any]:
    """One tool call as the command prints it."""
    args = _first_held(span, ARG_KEYS)
    if args is None:
        args = _own_event(span, "gen_ai.tool.message", "content")
    result = _first_held(span, RESULT_KEYS)
    if result is None:
        result = _own_event(span, "gen_ai.choice", "message")
    return {"name": tool_name(span), "arguments": printed_value(args), "result": printed_value(result),
            "status": "error" if span.status == 2 else "ok", "at": instant(span.start or 0)}


# A message list as a span holds it: every message (any role) and its customer turns.


@dataclass
class Messages:
    turns: list[str]
    names_tools: bool


def _texts_of_parts(parts: Any) -> list[str] | None:
    """The text parts of a list of parts (``type`` ``text`` or absent), the empty ones dropped;
    None when the list has no text part."""
    if not isinstance(parts, list):
        return None
    out, any_text = [], False
    for p in parts:
        if isinstance(p, Mapping) and p.get("type", "text") == "text" and isinstance(p.get("content"), str):
            any_text = True
            if p["content"] != "":
                out.append(p["content"])
        elif isinstance(p, Mapping) and p.get("type", "text") == "text" and isinstance(p.get("text"), str):
            any_text = True
            if p["text"] != "":
                out.append(p["text"])
    return out if any_text else None


def _turn(texts: list[str] | None) -> str | None:
    if texts is None:
        return None
    joined = "\n".join(texts)
    return joined if joined.strip() else None


TOOL_PARTS = ("tool_call", "tool_call_response", "tool_use", "tool_result")


def _names_tools(message: Mapping[str, Any]) -> bool:
    if message.get("role") == "tool":
        return True
    if isinstance(message.get("tool_calls"), list) and message["tool_calls"]:
        return True
    parts = message.get("parts")
    if isinstance(parts, list) and any(isinstance(p, Mapping) and p.get("type") in TOOL_PARTS for p in parts):
        return True
    content = message.get("content")
    return isinstance(content, list) and any(isinstance(p, Mapping) and p.get("type") in TOOL_PARTS for p in content)


def _message_list(value: Any) -> list[Mapping[str, Any]] | None:
    """A value as a list of messages with roles (row 1's and row 7's shape): JSON text or a
    structured value; a list, or an object whose ``messages`` is one; None when it holds no
    message that has a role, or nests past the reader's limits."""
    if isinstance(value, str):
        if text_depth(value) > 64:
            return None
        try:
            value = json.loads(value, parse_constant=lambda w: (_ for _ in ()).throw(ValueError(w)))
        except (ValueError, RecursionError):
            return None
    elif isinstance(value, (list, Mapping)) and value_depth(value) > 64:
        return None
    if isinstance(value, Mapping):
        value = value.get("messages")
    if not isinstance(value, list):
        return None
    messages = [m for m in value if isinstance(m, Mapping)]
    if not any(isinstance(m.get("role"), str) for m in messages):
        return None
    return messages


def _row1(messages: list[Mapping[str, Any]]) -> Messages:
    turns = []
    for m in messages:
        if m.get("role") != "user":
            continue
        parts = m.get("parts")
        if isinstance(parts, list):
            t = _turn(_texts_of_parts(parts))
        elif isinstance(m.get("content"), str):
            t = _turn([m["content"]] if m["content"] != "" else [])
        elif isinstance(m.get("content"), list):
            t = _turn(_texts_of_parts(m["content"]))
        else:
            t = None
        if t is not None:
            turns.append(t)
    return Messages(turns, any(_names_tools(m) for m in messages))


def _event_content(value: Any) -> str | None:
    """A ``gen_ai.user.message`` event's or record's ``content``: text as written, or the text of
    the parts of the JSON list it is."""
    if isinstance(value, list):
        return _turn(_texts_of_parts(value))
    if isinstance(value, str):
        stripped = value.strip()
        if stripped.startswith("["):
            try:
                parts = json.loads(value)
            except ValueError:
                parts = None
            if isinstance(parts, list):
                return _turn(_texts_of_parts(parts))
        return value if value.strip() else None
    return None


def span_lists(span: Span, records: Sequence[Record]) -> list[Messages]:
    """The message lists of one span, by the first place that holds one (the places are numbered 1
    to 7, 6a and 6b being log records): one list, or for 6a one a record."""
    a = span.attrs
    held = _message_list(a.get("gen_ai.input.messages")) if "gen_ai.input.messages" in a else None
    if held is not None:
        return [_row1(held)]
    indexed = sorted({int(m.group(1)) for k in a if (m := re.fullmatch(r"gen_ai\.prompt\.(\d+)\.role", k))})
    if indexed:
        msgs = [{"role": a.get(f"gen_ai.prompt.{n}.role"), "content": a.get(f"gen_ai.prompt.{n}.content")}
                for n in indexed]
        return [_row1(msgs)]
    user_events = [attrs for name, attrs in span.events if name == "gen_ai.user.message"]
    if user_events:
        turns = [t for t in (_event_content(e.get("content")) for e in user_events) if t is not None]
        return [Messages(turns, False)]
    oi = sorted({int(m.group(1)) for k in a if (m := re.fullmatch(r"llm\.input_messages\.(\d+)\.message\.role", k))})
    if oi:
        msgs = []
        for n in oi:
            p = f"llm.input_messages.{n}.message."
            content = a.get(p + "content")
            if not isinstance(content, str):
                parts = sorted({int(m.group(1)) for k in a
                                if (m := re.fullmatch(re.escape(p) + r"contents\.(\d+)\.message_content\.text", k))})
                content = [{"type": "text", "text": a[f"{p}contents.{i}.message_content.text"]} for i in parts] \
                    if parts else None
            msgs.append({"role": a.get(p + "role"), "content": content,
                         **({"tool_calls": [1]} if any(k.startswith(p + "tool_calls.") for k in a) else {})})
        return [_row1(msgs)]
    for name, attrs in span.events:
        if name == "gen_ai.client.inference.operation.details" and "gen_ai.input.messages" in attrs:
            held = _message_list(attrs["gen_ai.input.messages"])
            if held is not None:
                return [_row1(held)]
    mine = [r for r in records if r.trace == span.trace and r.span == span.id]
    details = [r for r in mine if r.event == "gen_ai.client.inference.operation.details"
               and _message_list(r.attrs.get("gen_ai.input.messages")) is not None]
    if details:
        return [_row1(_message_list(r.attrs["gen_ai.input.messages"]) or []) for r in details]
    users = [r for r in mine if r.event == "gen_ai.user.message"]
    if users:
        turns = []
        for r in users:
            body = r.body
            text = None
            if isinstance(body, Mapping) and "content" in body:
                text = _event_content(body.get("content"))
            elif isinstance(body, (str, list)):
                text = _event_content(body)
            if text is None and "content" in r.attrs:
                text = _event_content(r.attrs.get("content"))
            if text is not None:
                turns.append(text)
        return [Messages(turns, False)]
    for key in ("mlflow.spanInputs", "traceloop.entity.input", "input.value"):
        if key in a:
            held = _message_list(a[key])
            if held is not None:
                return [_row1(held)]
    return []


ROLE_LESS = ("input.value", "traceloop.entity.input", "mlflow.spanInputs")


def _role_less(root: Span | None) -> bool:
    """Whether a root holds a role-less input the note's third sentence counts: not empty, and not
    read as messages."""
    if root is None:
        return False
    for key in ROLE_LESS:
        value = root.attrs.get(key)
        if value is None or value == "":
            continue
        if _message_list(value) is not None:
            continue
        if _empty_input(value):
            continue
        return True
    return False


def _empty_input(value: Any) -> bool:
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            return False
    return value == {} or value == {"messages": []} or value == []


def join_within(lists: Sequence[list[str]], root_first: bool) -> tuple[list[str], int]:
    """The joining rule within one trace: the trace's list and the count of lists left out."""
    if not lists:
        return [], 0
    t, left = list(lists[0]), 0
    from_root = root_first
    for lst in lists[1:]:
        if lst == t[:len(lst)]:
            continue
        if len(lst) > len(t) and lst[:len(t)] == t:
            t, from_root = list(lst), False
            continue
        if from_root and len(lst) > len(t) and lst[len(lst) - len(t):] == t:
            t, from_root = list(lst), False
            continue
        left += 1
    return t, left


def join_across(turns: list[str], nxt: list[str]) -> list[str]:
    """The next trace's list joined after the longest run that ends ``turns`` and begins it."""
    for k in range(min(len(turns), len(nxt)), -1, -1):
        if k == 0 or turns[len(turns) - k:] == nxt[:k]:
            return [*turns, *nxt[k:]]
    return [*turns, *nxt]


@dataclass
class Expected:
    """One conversation as the extractor reads it."""

    id: str
    turns: list[str]
    tool_calls: list[dict[str, Any]]
    ended: bool
    started_at: str | None
    left_out: int = 0
    names_tools: bool = False
    role_less: bool = False
    stamped: bool = False
    traces: list[str] = field(default_factory=list)

    @property
    def not_held(self) -> list[str]:
        out = []
        if not self.turns:
            out.append("customer_text")
        if any(c["arguments"] is None for c in self.tool_calls):
            out.append("tool_arguments")
        if any(c["result"] is None for c in self.tool_calls):
            out.append("tool_results")
        return out

    def note(self) -> list[str]:
        out = []
        if self.left_out:
            out.append(NOTE_LEFT_OUT.format(n=self.left_out))
        if not self.tool_calls and self.names_tools:
            out.append(NOTE_TOOLS)
        if not self.turns and self.role_less:
            out.append(NOTE_ROOT)
        return out


@dataclass
class _Trace:
    id: str
    spans: list[Span]
    root: Span | None

    @property
    def start(self) -> int:
        return (self.root.start if self.root is not None else self.spans[0].start) or 0


def _traces(spans: Sequence[Span]) -> list[_Trace]:
    by: dict[str, list[Span]] = {}
    for s in spans:
        by.setdefault(s.trace, []).append(s)
    out = []
    for trace_id in sorted(by):
        held = sorted(by[trace_id], key=lambda s: (s.start or 0, s.id))
        parentless = [s for s in held if s.parent is None]
        if len(parentless) > 1:
            continue
        ids = {s.id for s in held}
        root = parentless[0] if parentless else None
        if root is None:
            # the top span whose flags say its parent is in another process; else, where no
            # flags say anything, the one top span that ended
            tops = [s for s in held if s.parent not in ids]
            remote = [s for s in tops if s.remote_parent]
            if len(remote) == 1:
                root = remote[0]
            elif not remote and len(tops) == 1 and tops[0].remote_parent is None and tops[0].end is not None:
                root = tops[0]
        out.append(_Trace(trace_id, held, root))
    return out


def _one_span_an_id(traces: list[_Trace]) -> list[_Trace]:
    """A span id two traces of one conversation hold is kept once: the earliest to start, then
    the one in the earlier trace."""
    holders: dict[str, tuple[int, int]] = {}
    for at, t in enumerate(traces):
        for s in t.spans:
            mark = (s.start or 0, at)
            if s.id not in holders or mark < holders[s.id]:
                holders[s.id] = mark
    out = []
    for at, t in enumerate(traces):
        kept = [s for s in t.spans if holders[s.id] == (s.start or 0, at)]
        if not kept:
            continue
        ids = {s.id for s in kept}
        root = t.root if t.root is not None and t.root.id in ids else None
        out.append(_Trace(t.id, kept, root))
    return sorted(out, key=lambda t: (t.start, t.id))


def otel_conversations(paths: Sequence[Path], declarations: Sequence[str]) -> list[Expected]:
    """Every conversation of the files under the declarations' ``--episode-from`` and ``--select``,
    in the reader's order (start, then trace id)."""
    files = read_files(paths)
    episode = _flag(declarations, "--episode-from") or "trace"
    selects = [v for f, v in zip(declarations, declarations[1:], strict=False) if f == "--select"]
    traces = _traces(files.spans)
    if episode == "trace":
        groups = [[t] for t in traces]
    else:
        key = episode.removeprefix("attr:")
        by: dict[str, list[_Trace]] = {}
        for t in traces:
            values = {spelt(v) for s in t.spans if (v := lookup(s, key)) is not None}
            if len(values) == 1:
                by.setdefault(values.pop(), []).append(t)
        groups = [_one_span_an_id(sorted(g, key=lambda t: (t.start, t.id))) for g in by.values()]
        groups = [g for g in groups if g]
    groups.sort(key=lambda g: (g[0].start, g[0].id))
    out = []
    for g in groups:
        if selects and not all(_selected(g, s) for s in selects):
            continue
        if episode == "trace":
            cid = g[0].id
        else:
            key = episode.removeprefix("attr:")
            cid = written_id(next(spelt(v) for t in g for s in t.spans if (v := lookup(s, key)) is not None))
        out.append(_expected(cid, g, files.records))
    return out


def _selected(group: Sequence[_Trace], select: str) -> bool:
    key, _, want = select.removeprefix("attr:").partition("=")
    root = group[0].root
    spans = [root] if root is not None else group[0].spans[:1]
    return any(spelt(v) == want for s in spans if (v := lookup(s, key)) is not None)


def _expected(cid: str, group: Sequence[_Trace], records: Sequence[Record]) -> Expected:
    all_spans = [s for t in group for s in t.spans]
    theirs = simulated(all_spans)
    turns: list[str] = []
    left = 0
    names_tools = False
    role_less = False
    for t in group:
        agent = [s for s in t.spans if s.id not in theirs]
        lists: list[list[str]] = []
        root_first = False
        if t.root is not None and t.root.id not in theirs:
            got = span_lists(t.root, records)
            if got:
                root_first = True
                for m in got:
                    lists.append(m.turns)
                    names_tools = names_tools or m.names_tools
            role_less = role_less or _role_less(t.root)
        for s in agent:
            if t.root is not None and s.id == t.root.id:
                continue
            if kind(s) != "llm":
                continue
            for m in span_lists(s, records):
                lists.append(m.turns)
                names_tools = names_tools or m.names_tools
        within, n = join_within(lists, root_first)
        left += n
        turns = join_across(turns, within) if turns else within
    agent_spans = [s for s in all_spans if s.id not in theirs]
    tools = sorted((s for s in agent_spans if kind(s) == "tool" and not is_handoff(s)),
                   key=lambda s: (s.start or 0, s.id))
    last = next((t for t in reversed(group) if any(s.id not in theirs for s in t.spans)), group[-1])
    ended = last.root is not None and last.root.end is not None
    return Expected(cid, turns, [otel_call(s) for s in tools], ended, instant(group[0].start),
                    left, names_tools, role_less, False, [t.id for t in group])


# ---------- the extractor: LangSmith ----------


def ls_rows(paths: Sequence[Path]) -> list[dict[str, Any]]:
    """Every run of the exports given (a folder's files in name order)."""
    out: list[dict[str, Any]] = []
    for given in paths:
        for path, data in _file_bytes(Path(given)):
            text = data.decode("utf-8")
            if path.suffix == ".jsonl":
                out += [json.loads(line) for line in text.splitlines() if line.strip()]
                continue
            doc = json.loads(text)
            if isinstance(doc, dict):
                doc = doc.get("runs", doc.get("items"))
            out += list(doc)
    return out


def _run_id(run: Mapping[str, Any]) -> str:
    return str(run["run_id"] if "run_id" in run else run["id"])


def _parent(run: Mapping[str, Any]) -> str | None:
    if "parent_run_id" in run:
        return run["parent_run_id"]
    chain = run.get("parent_run_ids") or []
    return chain[-1] if chain else None


def _trace_of(run: Mapping[str, Any]) -> str:
    return str(run.get("trace_id") or _run_id(run))


def _seconds(text: str | None) -> float | None:
    if not text:
        return None
    stamp = datetime.fromisoformat(text.replace("Z", "+00:00"))
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=UTC)
    return stamp.timestamp()


def _ls_user(m: Any) -> bool:
    if isinstance(m, list) and len(m) == 2:
        return m[0] in ("user", "human")
    if not isinstance(m, Mapping):
        return False
    if m.get("role") == "user" or m.get("type") == "human":
        return True
    ident = m.get("id")
    return isinstance(ident, list) and bool(ident) and str(ident[-1]).endswith("HumanMessage")


def _ls_text(m: Any) -> str | None:
    if isinstance(m, list) and len(m) == 2:
        content = m[1]
    else:
        content = m.get("content")
        if content is None and isinstance(m.get("kwargs"), Mapping):
            content = m["kwargs"].get("content")
    if isinstance(content, str):
        return content if content.strip() else None
    if isinstance(content, list):
        texts = [p.get("text") for p in content
                 if isinstance(p, Mapping) and p.get("type") == "text" and isinstance(p.get("text"), str)]
        return _turn([t for t in texts if t != ""]) if texts else None
    return None


def _ls_names_tools(m: Any) -> bool:
    if not isinstance(m, Mapping):
        return False
    body = m.get("kwargs") if isinstance(m.get("kwargs"), Mapping) else m
    if body.get("role") == "tool" or m.get("type") == "tool":
        return True
    if isinstance(body.get("tool_calls"), list) and body["tool_calls"]:
        return True
    content = body.get("content")
    return isinstance(content, list) and any(isinstance(p, Mapping) and p.get("type") in TOOL_PARTS for p in content)


def _is_pair(item: list[Any]) -> bool:
    return len(item) == 2 and isinstance(item[0], str)


def ls_messages(inputs: Any) -> list[Any] | None:
    """A run's ``inputs`` as messages: the list under ``messages`` (or the one list inside it),
    else the list under ``input`` when its items carry roles."""
    if not isinstance(inputs, Mapping):
        return None
    msgs = inputs.get("messages")
    if isinstance(msgs, list):
        # a batch is a list of lists of messages; a two-item list whose first item is a word is
        # one message written as a pair
        if msgs and all(isinstance(x, list) and not _is_pair(x) for x in msgs):
            return msgs[0] if len(msgs) == 1 else None
        return msgs
    held = inputs.get("input")
    if isinstance(held, list) and any(isinstance(x, Mapping) and "role" in x for x in held):
        return held
    return None


def ls_value(value: Any) -> Any:
    """``inputs`` and ``outputs`` as the values they are; a number that is not finite as its
    word."""
    if isinstance(value, float) and not math.isfinite(value):
        return "NaN" if math.isnan(value) else ("Infinity" if value > 0 else "-Infinity")
    if isinstance(value, list):
        return [ls_value(v) for v in value]
    if isinstance(value, Mapping):
        return {k: ls_value(v) for k, v in value.items()}
    return value


def ls_conversations(paths: Sequence[Path], declarations: Sequence[str] = ()) -> list[Expected]:
    """Every trace with one root run, by its root run's id, with ``--select metadata:KEY=VALUE``
    applied to the root."""
    runs = ls_rows(paths)
    selects = [v for f, v in zip(declarations, declarations[1:], strict=False) if f == "--select"]
    by_trace: dict[str, list[dict[str, Any]]] = {}
    for r in runs:
        by_trace.setdefault(_trace_of(r), []).append(r)
    out = []
    for runs_of in by_trace.values():
        rootless = [r for r in runs_of if _parent(r) is None]
        if len(rootless) != 1:
            continue
        root = rootless[0]
        meta = root.get("custom_metadata") or root.get("metadata") or (root.get("extra") or {}).get("metadata") or {}
        if any(str(meta.get(s.removeprefix("metadata:").partition("=")[0])) != s.partition("=")[2] for s in selects):
            continue
        ordered = sorted(runs_of, key=lambda r: (_seconds(r.get("start_time")) or 0, _run_id(r)))
        names_tools = False
        turns: list[str] = []
        root_msgs = ls_messages(root.get("inputs"))
        if root_msgs is not None:
            names_tools = any(_ls_names_tools(m) for m in root_msgs)
            turns = [t for m in root_msgs if _ls_user(m) and (t := _ls_text(m)) is not None]
        left = 0
        if not turns:
            lists = []
            for r in ordered:
                if r.get("run_type") != "llm":
                    continue
                msgs = ls_messages(r.get("inputs"))
                if msgs is None:
                    continue
                names_tools = names_tools or any(_ls_names_tools(m) for m in msgs)
                lists.append([t for m in msgs if _ls_user(m) and (t := _ls_text(m)) is not None])
            turns, left = join_within(lists, False)
        tools = [r for r in ordered if r.get("run_type") == "tool"]
        calls = [{"name": r.get("name") if not _blank(r.get("name")) else "tool",
                  "arguments": ls_value(r.get("inputs")), "result": ls_value(r.get("outputs")),
                  "status": "error" if _ls_errored(r) else "ok", "at": ls_instant(r.get("start_time"))}
                 for r in tools]
        status = str(root.get("status") or "").lower()
        ended = status != "pending" and root.get("end_time") is not None
        root_inputs = root.get("inputs")
        role_less = (root_msgs is None and root_inputs not in (None, {}, "")
                     and not (isinstance(root_inputs, Mapping) and root_inputs.get("messages") == []))
        stamped = any("_poisson_input_chars" in r for r in runs_of)
        out.append(Expected(written_id(_run_id(root)), turns, calls, ended, ls_instant(root.get("start_time")),
                            left, names_tools, role_less, stamped, [_trace_of(root)]))
    return out


def _ls_errored(run: Mapping[str, Any]) -> bool:
    status = str(run.get("status") or "").lower()
    return status == "error" if status else bool(run.get("error"))


def expected_document(reader: str, exp: Expected, case: str | None, versions: Mapping[str, str]) -> dict[str, Any]:
    """The document the command prints for one conversation the extractor read."""
    not_held = exp.not_held
    if not not_held:
        setting = None
    elif reader == "otel":
        setting = SETTING_OTEL
    else:
        setting = SETTING_PULL if exp.stamped else SETTING_EXPORT
    doc = {"schema": SCHEMA, "reader": reader, "versions": dict(versions), "id": exp.id, "case": case,
           "turns": exp.turns, "tool_calls": exp.tool_calls, "ended": exp.ended, "not_held": not_held,
           "capture_setting": setting, "note": exp.note(), "readers": list(READERS)}
    return as_printed(doc)


def as_printed(value: Any) -> Any:
    """A value as UTF-8 can print it: a lone surrogate in any text as U+FFFD."""
    if isinstance(value, str):
        return "".join("\ufffd" if 0xD800 <= ord(ch) <= 0xDFFF else ch for ch in value) if _has_surrogate(value) \
            else value
    if isinstance(value, list):
        return [as_printed(v) for v in value]
    if isinstance(value, Mapping):
        return {as_printed(k): as_printed(v) for k, v in value.items()}
    return value


def _has_surrogate(text: str) -> bool:
    return any(0xD800 <= ord(ch) <= 0xDFFF for ch in text)


def conversations_of(capture: Capture) -> list[Expected]:
    if capture.reader == "otel":
        return otel_conversations(list(capture.files), capture.declarations)
    return ls_conversations(list(capture.files), capture.declarations)


def installed_versions() -> dict[str, str]:
    """``{"trace": …, "prove": …}`` as installed."""
    from importlib.metadata import version

    return {"trace": version("poisson-trace"), "prove": version("poisson-prove")}


# ---------- the planted fixtures ----------

MARK = re.compile(r"MK-[A-Z0-9-]+?-Q")


def mk(*words: str) -> str:
    """A marker: ``MK-``, the words, ``-Q``. The closing ``-Q`` keeps one marker from being the
    start of another."""
    return "MK-" + "-".join(w.upper() for w in words) + "-Q"


def markers_in(text: str) -> set[str]:
    return set(MARK.findall(text))


@dataclass
class PlantedConversation:
    """One planted conversation: its written id, its case, the turns and tool calls the command
    must print (each holding its markers), whether it ended, how many model calls it leaves out,
    and the markers that may appear when it is the one asked (its turns' and its tool calls')."""

    id: str
    case: str | None
    turns: list[str]
    calls: int
    ended: bool
    left_out: int
    shown: set[str]


@dataclass
class Planted:
    """Planted files, the declarations that read them, their conversations by id, and every marker
    and id the files hold that must appear only where a conversation's own ``shown`` allows."""

    reader: str
    files: list[Path]
    declarations: list[str]
    conversations: dict[str, PlantedConversation]
    secrets: set[str]

    def argv(self, conversation_id: str, *extra: Any) -> list[str]:
        return [self.reader, *[str(f) for f in self.files], *self.declarations,
                f"--conversation={conversation_id}", "--with-text", "--json", *[str(e) for e in extra]]

    @property
    def markers(self) -> set[str]:
        out = set(self.secrets)
        for c in self.conversations.values():
            out |= c.shown
        return out


def _batch(spans: Sequence[dict[str, Any]], resource: Mapping[str, Any], scope_attrs: Mapping[str, Any]) -> dict[str, Any]:
    return {"resource": {"attributes": kv(resource)},
            "scopeSpans": [{"scope": {"name": "app.instrumentation", "version": "1.0", "attributes": kv(scope_attrs)},
                            "spans": list(spans)}]}


def _jsonl(path: Path, *docs: Mapping[str, Any]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"".join(json.dumps(d, separators=(",", ":")).encode("utf-8") + b"\n" for d in docs))
    return path


def text_part(text: str) -> dict[str, Any]:
    return {"type": "text", "content": text}


def msg(role: str, *texts: str, **extra: Any) -> dict[str, Any]:
    """A message as the GenAI conventions write ``gen_ai.input.messages``: a role and parts."""
    return {"role": role, "parts": [text_part(t) for t in texts], **extra}


def messages_text(*messages: Mapping[str, Any]) -> str:
    return json.dumps(list(messages))


def chat(trace: str, span_id: str, parent: str, start: int, messages: Sequence[Mapping[str, Any]] | None, *,
         reply: str | None = None, reasoning: str | None = None, attrs: Mapping[str, Any] | None = None,
         events: Sequence[dict[str, Any]] = (), end: Any = None) -> dict[str, Any]:
    """A model call: ``gen_ai.operation.name`` ``chat``, its input messages as JSON text, and its
    reply (with a reasoning part) as output messages."""
    a: dict[str, Any] = {"gen_ai.operation.name": "chat", "gen_ai.request.model": "gpt-4o-mini",
                         "gen_ai.usage.input_tokens": 10, "gen_ai.usage.output_tokens": 5}
    if messages is not None:
        a["gen_ai.input.messages"] = messages_text(*messages)
    if reply is not None:
        parts = ([{"type": "reasoning", "content": reasoning}] if reasoning else []) + [text_part(reply)]
        a["gen_ai.output.messages"] = json.dumps([{"role": "assistant", "parts": parts}])
    a.update(attrs or {})
    return otel_span(trace, span_id, "chat gpt-4o-mini", start, end, parent=parent, attrs=a, events=events)


def tool(trace: str, span_id: str, parent: str, start: int, name: str | None, *, args: Any = None,
         result: Any = None, failed: str | None = None, attrs: Mapping[str, Any] | None = None,
         events: Sequence[dict[str, Any]] = (), span_name: str | None = None) -> dict[str, Any]:
    """A tool span (``execute_tool``) named by ``gen_ai.tool.name`` (left off when None), its
    arguments and result as given; ``failed`` its status message, with an exception event."""
    a: dict[str, Any] = {"gen_ai.operation.name": "execute_tool"}
    if name is not None:
        a["gen_ai.tool.name"] = name
    if args is not None:
        a["gen_ai.tool.call.arguments"] = args
    if result is not None:
        a["gen_ai.tool.call.result"] = result
    a.update(attrs or {})
    evs = list(events)
    if failed is not None:
        evs.append({"timeUnixNano": str(start + MS // 2), "name": "exception",
                    "attributes": kv({"exception.type": "ChargeError", "exception.message": failed + "-EXC",
                                      "exception.stacktrace": "Traceback " + failed + "-STACK"})})
    return otel_span(trace, span_id, span_name or f"execute_tool {name or 'tool'}", start, None, parent=parent,
                     attrs=a, events=evs, status="error" if failed else None, message=failed)


def agent_root(trace: str, span_id: str, start: int, end: Any = None, **attrs: Any) -> dict[str, Any]:
    a = {"gen_ai.operation.name": "invoke_agent", "gen_ai.agent.name": "stock desk", **attrs}
    return otel_span(trace, span_id, "invoke_agent stock desk", start, start + 100 * MS if end is None else end,
                     attrs=a)


def simulated_root(trace: str, span_id: str, start: int, end: Any = None, **attrs: Any) -> dict[str, Any]:
    a = {"poisson.simulated_user": True, **attrs}
    return otel_span(trace, span_id, SIMULATED_TURN, start, start + 20 * MS if end is None else end, attrs=a)


def evaluation_line(trace: str, span_id: str, at: int, explanation: str) -> dict[str, Any]:
    """One OTLP logs line: an evaluation result of the root, with an explanation."""
    record = {"timeUnixNano": str(at), "traceId": trace, "spanId": span_id, "eventName": "gen_ai.evaluation.result",
              "attributes": kv({"gen_ai.evaluation.name": "exact", "gen_ai.evaluation.score.label": "pass",
                                "gen_ai.evaluation.score.value": 1.0, "gen_ai.evaluation.explanation": explanation})}
    return {"resourceLogs": [{"resource": {"attributes": kv({"service.name": "stock-desk"})},
                              "scopeLogs": [{"scope": {"name": "app.evaluation"}, "logRecords": [record]}]}]}


P_OTEL_KEY = "session.id"
P_OTEL_DECLARATIONS = ["--episode-from", f"attr:{P_OTEL_KEY}", "--case-from", f"attr:{CASE_KEY}",
                       "--outcome-from", "status"]
P_RESOURCE = {"service.name": "stock-desk", "service.version": mk("res", "version"),
              "host.name": mk("res", "host"), "process.command_line": mk("res", "cmd")}
P_SCOPE = {"scope.note": mk("scope")}


def _turn_text(conv: str, n: int) -> str:
    return f"{mk(conv, 'turn', str(n))} where is my order {n}?"


def p_otel(folder: Path) -> Planted:
    """P-otel: three conversations of ``session.id``, every place a marker is asked for holding one.

    - ``conv-a``: an agent's trace (a model call, a retrieval, a tool call, a failed tool call with
      a status message and no result, its retry, and a model call whose user message does not
      continue the conversation), a simulated customer's trace (a model call and a tool call under
      the turn), and a second agent's trace whose model call carries the whole history.
    - ``conv-b``: two tool calls that start together, two model calls left out, and a last trace
      whose root never ended.
    - ``conv-c``: one agent's trace that ended, then a simulated customer's trace that never ended.
    """
    t = {name: tid(100 + n) for n, name in enumerate(("a1", "a3", "a2", "b1", "b2", "c1", "c2"))}
    n = {name: 100 + i for i, name in enumerate(t)}

    def s(trace: str, k: int) -> str:
        return sid(n[trace], k)

    a, b, c = EPOCH, EPOCH + 1000 * MS, EPOCH + 2000 * MS
    secrets: set[str] = set(P_RESOURCE.values()) | set(P_SCOPE.values())
    spans: list[dict[str, Any]] = []
    lines: list[dict[str, Any]] = []
    shown: dict[str, set[str]] = {"conv-a": set(), "conv-b": set(), "conv-c": set()}

    # conv-a, trace a1
    secrets |= {mk("a", "user"), mk("a", "unnamed"), mk("a", "sys"), mk("a", "reply"), mk("a", "reason"),
                mk("a", "doc"), mk("a", "status"), mk("a", "status") + "-EXC", mk("a", "status") + "-STACK",
                mk("a", "guard"), mk("a", "expl"), mk("a", "header")}
    spans += [
        agent_root(t["a1"], s("a1", 1), a, **{P_OTEL_KEY: "conv-a", CASE_KEY: "c01", "user.id": mk("a", "user"),
                                              "app.note": mk("a", "unnamed"),
                                              "http.request.header.authorization": ["Bearer " + mk("a", "header")]}),
        chat(t["a1"], s("a1", 2), s("a1", 1), a + 5 * MS,
             [msg("system", mk("a", "sys") + " You are the stock desk."), msg("user", _turn_text("a", 1))],
             reply=mk("a", "reply"), reasoning=mk("a", "reason")),
        otel_span(t["a1"], s("a1", 3), "retrieval docs", a + 8 * MS, parent=s("a1", 1),
                  attrs={"gen_ai.operation.name": "retrieval",
                         "gen_ai.retrieval.documents": json.dumps([{"content": mk("a", "doc")}])}),
        tool(t["a1"], s("a1", 4), s("a1", 1), a + 10 * MS, "lookup", args=json.dumps({"q": mk("a", "arg", "1")}),
             result=json.dumps({"r": mk("a", "res", "1")})),
        tool(t["a1"], s("a1", 5), s("a1", 1), a + 20 * MS, "charge", args=json.dumps({"card": mk("a", "arg", "2")}),
             failed=mk("a", "status")),
        tool(t["a1"], s("a1", 6), s("a1", 1), a + 30 * MS, "charge", args=json.dumps({"card": mk("a", "arg", "3")}),
             result=json.dumps({"ok": mk("a", "res", "3")})),
        chat(t["a1"], s("a1", 7), s("a1", 1), a + 40 * MS, [msg("user", mk("a", "guard") + " is this allowed?")],
             reply="yes"),
    ]
    shown["conv-a"] |= {mk("a", "turn", "1"), mk("a", "turn", "2"), mk("a", "arg", "1"), mk("a", "res", "1"),
                        mk("a", "arg", "2"), mk("a", "arg", "3"), mk("a", "res", "3")}
    lines.append(evaluation_line(t["a1"], s("a1", 1), a + 99 * MS, mk("a", "expl")))
    # conv-a, trace a3: a simulated customer's turn, with a model call and a tool call under it
    secrets |= {mk("a", "simprompt"), mk("a", "simarg"), mk("a", "simres")}
    spans += [
        simulated_root(t["a3"], s("a3", 1), a + 120 * MS, **{P_OTEL_KEY: "conv-a"}),
        chat(t["a3"], s("a3", 2), s("a3", 1), a + 121 * MS, [msg("user", mk("a", "simprompt") + " play the customer")],
             reply="where is my order 2?"),
        tool(t["a3"], s("a3", 3), s("a3", 1), a + 125 * MS, "lookup", args=json.dumps({"q": mk("a", "simarg")}),
             result=json.dumps({"r": mk("a", "simres")})),
    ]
    # conv-a, trace a2: the whole history, a tool-role message in it
    secrets |= {mk("a", "hist"), mk("a", "toolmsg")}
    spans += [
        agent_root(t["a2"], s("a2", 1), a + 200 * MS, **{P_OTEL_KEY: "conv-a", CASE_KEY: "c01"}),
        chat(t["a2"], s("a2", 2), s("a2", 1), a + 205 * MS,
             [msg("system", mk("a", "sys") + " You are the stock desk."), msg("user", _turn_text("a", 1)),
              msg("assistant", mk("a", "hist")), msg("tool", mk("a", "toolmsg")), msg("user", _turn_text("a", 2))],
             reply=mk("a", "reply")),
    ]
    # conv-b, trace b1: two tool calls that start together, two model calls left out
    secrets |= {mk("b", "guard", "1"), mk("b", "guard", "2"), mk("b", "sys")}
    spans += [
        agent_root(t["b1"], s("b1", 1), b, **{P_OTEL_KEY: "conv-b", CASE_KEY: "c02"}),
        chat(t["b1"], s("b1", 2), s("b1", 1), b + 5 * MS,
             [msg("system", mk("b", "sys")), msg("user", _turn_text("b", 1))], reply="ok"),
        tool(t["b1"], s("b1", 4), s("b1", 1), b + 10 * MS, "beta", args=json.dumps({"q": mk("b", "arg", "beta")}),
             result=json.dumps({"r": mk("b", "res", "beta")})),
        tool(t["b1"], s("b1", 3), s("b1", 1), b + 10 * MS, "alpha", args=json.dumps({"q": mk("b", "arg", "alpha")}),
             result=json.dumps({"r": mk("b", "res", "alpha")})),
        chat(t["b1"], s("b1", 5), s("b1", 1), b + 20 * MS, [msg("user", mk("b", "guard", "1"))], reply="fine"),
        chat(t["b1"], s("b1", 6), s("b1", 1), b + 30 * MS, [msg("user", mk("b", "guard", "2"))], reply="fine"),
    ]
    # conv-b, trace b2: its root never ended
    spans += [
        agent_root(t["b2"], s("b2", 1), b + 200 * MS, end=NO_END, **{P_OTEL_KEY: "conv-b", CASE_KEY: "c02"}),
        chat(t["b2"], s("b2", 2), s("b2", 1), b + 205 * MS,
             [msg("system", mk("b", "sys")), msg("user", _turn_text("b", 1)), msg("assistant", "ok"),
              msg("user", _turn_text("b", 2))], reply="ok"),
    ]
    shown["conv-b"] |= {mk("b", "turn", "1"), mk("b", "turn", "2"), mk("b", "arg", "alpha"), mk("b", "res", "alpha"),
                        mk("b", "arg", "beta"), mk("b", "res", "beta")}
    # conv-c: an agent's trace that ended, then a simulated customer's that never ended
    secrets |= {mk("c", "simprompt")}
    spans += [
        agent_root(t["c1"], s("c1", 1), c, **{P_OTEL_KEY: "conv-c", CASE_KEY: "c03"}),
        chat(t["c1"], s("c1", 2), s("c1", 1), c + 5 * MS, [msg("user", _turn_text("c", 1))], reply="ok"),
        tool(t["c1"], s("c1", 3), s("c1", 1), c + 10 * MS, "lookup", args=json.dumps({"q": mk("c", "arg", "1")}),
             result=json.dumps({"r": mk("c", "res", "1")})),
        simulated_root(t["c2"], s("c2", 1), c + 200 * MS, end=NO_END, **{P_OTEL_KEY: "conv-c"}),
        chat(t["c2"], s("c2", 2), s("c2", 1), c + 201 * MS, [msg("user", mk("c", "simprompt"))], reply="hm"),
    ]
    shown["conv-c"] |= {mk("c", "turn", "1"), mk("c", "arg", "1"), mk("c", "res", "1")}
    path = _jsonl(folder / "p-otel.jsonl", {"resourceSpans": [_batch(spans, P_RESOURCE, P_SCOPE)]}, *lines)
    for raw in spans:
        secrets.add(raw["spanId"])
        secrets.add(raw["traceId"])
    convs = {
        "conv-a": PlantedConversation("conv-a", "c01", [_turn_text("a", 1), _turn_text("a", 2)], 3, True, 1,
                                      shown["conv-a"]),
        "conv-b": PlantedConversation("conv-b", "c02", [_turn_text("b", 1), _turn_text("b", 2)], 2, False, 2,
                                      shown["conv-b"]),
        "conv-c": PlantedConversation("conv-c", "c03", [_turn_text("c", 1)], 1, True, 0, shown["conv-c"]),
    }
    return Planted("otel", [path], list(P_OTEL_DECLARATIONS), convs, secrets)


def p_otel_ids(folder: Path, values: Sequence[str], key: str = "conv.key") -> tuple[Path, list[str]]:
    """P-otel under ``attr:KEY`` with planted values: one trace a value, the value on its root and
    its model call, each with a turn. Returns the file and the declarations."""
    spans = []
    for i, v in enumerate(values):
        tr = tid(300 + i)
        root = otel_span(tr, sid(300 + i, 1), "invoke_agent", EPOCH + i * 1000 * MS, EPOCH + i * 1000 * MS + 50 * MS,
                         attrs={"gen_ai.operation.name": "invoke_agent", key: v, CASE_KEY: f"c{i:02d}"})
        call = chat(tr, sid(300 + i, 2), sid(300 + i, 1), EPOCH + i * 1000 * MS + MS,
                    [msg("user", mk("id", str(i)))], attrs={key: v})
        spans += [root, call]
    path = _jsonl(folder / "p-otel-ids.jsonl", {"resourceSpans": [_batch(spans, {"service.name": "app"}, {})]})
    return path, ["--episode-from", f"attr:{key}", "--case-from", f"attr:{CASE_KEY}", "--outcome-from", "status"]


# LangSmith: the command's run export (``langsmith runs export --full``), one run a line.

P_LS_DECLARATIONS = ["--case-from", "metadata:ls_example_case", "--outcome-from", "status"]
_LS_T0 = datetime(2026, 11, 9, 20, 0, 0, tzinfo=UTC).timestamp()


def run_uuid(n: int) -> str:
    return f"01a1c208-0000-7000-8000-{n:012x}"


def ls_time(seconds: float | None) -> str | None:
    if seconds is None:
        return None
    return datetime.fromtimestamp(_LS_T0 + seconds, UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def ls_run(run_id: str, trace_id: str, parent: str | None, name: str, run_type: str, start: float | None,
           end: float | None, *, inputs: Any = None, outputs: Any = None, error: str | None = None,
           status: str = "", metadata: Mapping[str, Any] | None = None, **extra: Any) -> dict[str, Any]:
    """One run as ``langsmith runs export --full`` writes it."""
    return {"costs": None, "custom_metadata": dict(metadata or {}), "duration_ms": 0, "end_time": ls_time(end),
            "error": error, "events": None, "feedback_stats": None, "first_token_time": None, "inputs": inputs,
            "name": name, "outputs": outputs, "parent_run_id": parent, "run_id": run_id, "run_type": run_type,
            "start_time": ls_time(start), "status": status, "tags": None, "token_usage": None, "trace_id": trace_id,
            **extra}


def ls_messages_of(*messages: tuple[str, str]) -> dict[str, Any]:
    return {"messages": [{"role": role, "content": text} for role, text in messages]}


def p_ls(folder: Path, name: str = "p-ls.jsonl") -> Planted:
    """P-ls: the same three conversations as LangSmith runs, every place a marker is asked for
    holding one. A root's input has no roles (a question), so the turns come from the model runs."""
    secrets: set[str] = set()
    rows: list[dict[str, Any]] = []
    shown: dict[str, set[str]] = {}
    ids = {}
    k = 0

    def rid() -> str:
        nonlocal k
        k += 1
        return run_uuid(k)

    convs: dict[str, PlantedConversation] = {}
    for conv, case, t0, guards, pending in (("a", "c01", 0.0, 1, False), ("b", "c02", 100.0, 2, True),
                                            ("c", "c03", 200.0, 0, False)):
        root = rid()
        ids[conv] = root
        secrets |= {mk("ls", conv, w) for w in ("rootin", "out", "sys", "reply", "hist", "toolmsg", "doc", "user",
                                                "unnamed", "version", "expl", "err", "stack")}
        meta = {"ls_example_case": case, "user_id": mk("ls", conv, "user"), "note": mk("ls", conv, "unnamed"),
                "version": mk("ls", conv, "version")}
        rows.append(ls_run(root, root, None, "agent", "chain", t0, None if pending else t0 + 50,
                           inputs={"question": mk("ls", conv, "rootin")}, outputs={"answer": mk("ls", conv, "out")},
                           status="pending" if pending else "", metadata=meta,
                           feedback_stats={"exact": {"n": 1, "avg": 1.0, "comments": [mk("ls", conv, "expl")]}}))
        t1, t2 = _turn_text("ls-" + conv, 1), _turn_text("ls-" + conv, 2)
        rows.append(ls_run(rid(), root, root, "ChatOpenAI", "llm", t0 + 1, t0 + 2,
                           inputs=ls_messages_of(("system", mk("ls", conv, "sys")), ("user", t1)),
                           outputs={"generations": [[{"text": mk("ls", conv, "reply")}]]}))
        for g in range(guards):
            secrets.add(mk("ls", conv, "guard", str(g)))
            rows.append(ls_run(rid(), root, root, "ChatOpenAI", "llm", t0 + 3 + g, t0 + 3.5 + g,
                               inputs=ls_messages_of(("user", mk("ls", conv, "guard", str(g)))),
                               outputs={"generations": [[{"text": "fine"}]]}))
        turns = [t1]
        if conv != "c":
            rows.append(ls_run(rid(), root, root, "ChatOpenAI", "llm", t0 + 10, t0 + 11,
                               inputs={"messages": [{"role": "system", "content": mk("ls", conv, "sys")},
                                                    {"role": "user", "content": t1},
                                                    {"role": "assistant", "content": mk("ls", conv, "hist")},
                                                    {"role": "tool", "content": mk("ls", conv, "toolmsg")},
                                                    {"role": "user", "content": t2}]},
                               outputs={"generations": [[{"text": mk("ls", conv, "reply")}]]}))
            turns.append(t2)
        rows.append(ls_run(rid(), root, root, "search", "retriever", t0 + 4, t0 + 5, inputs={"query": "stock"},
                           outputs={"documents": [{"page_content": mk("ls", conv, "doc")}]}))
        shown[conv] = {mk("ls-" + conv, "turn", str(n + 1)) for n in range(len(turns))}
        calls = 0
        if conv == "a":
            rows.append(ls_run(rid(), root, root, "lookup", "tool", t0 + 6, t0 + 6.1,
                               inputs={"q": mk("ls", "a", "arg", "1")}, outputs={"r": mk("ls", "a", "res", "1")}))
            rows.append(ls_run(rid(), root, root, "charge", "tool", t0 + 7, t0 + 7.1,
                               inputs={"card": mk("ls", "a", "arg", "2")}, outputs=None,
                               error=mk("ls", "a", "err") + "\nTraceback " + mk("ls", "a", "stack")))
            rows.append(ls_run(rid(), root, root, "charge", "tool", t0 + 8, t0 + 8.1,
                               inputs={"card": mk("ls", "a", "arg", "3")}, outputs={"ok": mk("ls", "a", "res", "3")}))
            shown["a"] |= {mk("ls", "a", "arg", "1"), mk("ls", "a", "res", "1"), mk("ls", "a", "arg", "2"),
                           mk("ls", "a", "arg", "3"), mk("ls", "a", "res", "3")}
            calls = 3
        elif conv == "b":
            first, second = sorted((rid(), rid()))
            rows.append(ls_run(second, root, root, "beta", "tool", t0 + 6, t0 + 6.1,
                               inputs={"q": mk("ls", "b", "arg", "beta")}, outputs={"r": mk("ls", "b", "res", "beta")}))
            rows.append(ls_run(first, root, root, "alpha", "tool", t0 + 6, t0 + 6.1,
                               inputs={"q": mk("ls", "b", "arg", "alpha")},
                               outputs={"r": mk("ls", "b", "res", "alpha")}))
            shown["b"] |= {mk("ls", "b", "arg", "beta"), mk("ls", "b", "res", "beta"), mk("ls", "b", "arg", "alpha"),
                           mk("ls", "b", "res", "alpha")}
            calls = 2
        else:
            rows.append(ls_run(rid(), root, root, "lookup", "tool", None, None,
                               inputs={"q": mk("ls", "c", "arg", "1")}, outputs={"r": mk("ls", "c", "res", "1")}))
            rows.append(ls_run(rid(), root, root, "wait", "tool", t0 + 9, None, status="pending",
                               inputs={"q": mk("ls", "c", "arg", "2")}, outputs=None))
            shown["c"] |= {mk("ls", "c", "arg", "1"), mk("ls", "c", "res", "1"), mk("ls", "c", "arg", "2")}
            calls = 2
        convs[root] = PlantedConversation(root, case, turns, calls, not pending, guards, shown[conv])
    path = _jsonl(folder / name, *rows)
    for r in rows:
        if r["run_id"] not in convs:
            secrets.add(r["run_id"])
    return Planted("langsmith", [path], list(P_LS_DECLARATIONS), convs, secrets)


@dataclass
class Single:
    """Planted files that hold one conversation the test asks for: the reader, the files, the
    declarations, the conversation's written id and what the command must print of it."""

    reader: str
    files: list[Path]
    declarations: list[str]
    id: str
    turns: list[str] = field(default_factory=list)
    secrets: set[str] = field(default_factory=set)

    def argv(self, *extra: Any, conversation_id: str | None = None) -> list[str]:
        return [self.reader, *[str(f) for f in self.files], *self.declarations,
                f"--conversation={self.id if conversation_id is None else conversation_id}", "--with-text", "--json",
                *[str(e) for e in extra]]


TRACE_DECLARATIONS = ["--episode-from", "trace", "--case-from", f"attr:{CASE_KEY}", "--outcome-from", "status"]


def one_trace(folder: Path, name: str, children: Sequence[dict[str, Any]], *, root_attrs: Mapping[str, Any] | None = None,
              number: int = 500, logs: Sequence[dict[str, Any]] = (), root_end: Any = None) -> Single:
    """A file of one trace: an agent's root and ``children`` (built with ``tid(number)`` and
    ``sid(number, k)``, the root being ``sid(number, 1)``), with a logs file beside it when
    ``logs`` holds records."""
    tr = tid(number)
    root = agent_root(tr, sid(number, 1), EPOCH, end=root_end, **{CASE_KEY: "c01", **(root_attrs or {})})
    path = _jsonl(folder / f"{name}.jsonl", {"resourceSpans": [_batch([root, *children], {"service.name": "app"}, {})]})
    files = [path]
    if logs:
        files.append(_jsonl(folder / f"{name}-logs.jsonl", {"resourceLogs": [
            {"resource": {"attributes": kv({"service.name": "app"})},
             "scopeLogs": [{"scope": {"name": "app"}, "logRecords": list(logs)}]}]}))
    return Single("otel", files, list(TRACE_DECLARATIONS), tr)


def log_record(trace: str, span_id: str, at: int | None, event: str, *, body: Any = None,
               attrs: Mapping[str, Any] | None = None, by_attribute: bool = False) -> dict[str, Any]:
    """One log record of a span; ``at`` None leaves ``timeUnixNano`` out (observed time only);
    ``by_attribute`` names the event by its ``event.name`` attribute, not ``eventName``."""
    from otel_support import value as any_of

    rec: dict[str, Any] = {"observedTimeUnixNano": str((at or EPOCH) + 1), "traceId": trace, "spanId": span_id}
    if at is not None:
        rec["timeUnixNano"] = str(at)
    a = dict(attrs or {})
    if by_attribute:
        a["event.name"] = event
    else:
        rec["eventName"] = event
    rec["attributes"] = kv(a)
    if body is not None:
        rec["body"] = any_of(body)
    return rec


#: The places the ``otel`` reader reads a customer turn from, and the LangSmith message forms.
OTEL_ROWS = ("1", "2", "3", "4", "5", "6a", "6b", "7")
LS_FORMS = ("role", "type", "serialized", "pair")


def p_rows(folder: Path, row: str) -> Single:
    """P-rows: one small file (and a logs file for 6a and 6b) for each place a turn is read from,
    holding two customer turns with a system message and a reply between."""
    folder.mkdir(parents=True, exist_ok=True)
    n = 510 + (OTEL_ROWS.index(row) if row in OTEL_ROWS else 20 + LS_FORMS.index(row))
    tr, root = tid(n), sid(n, 1)
    t1, t2 = mk("row", row, "t1") + " first", mk("row", row, "t2") + " second"
    sysm, reply = mk("row", row, "sys"), mk("row", row, "reply")
    base = {"gen_ai.operation.name": "chat"}
    if row == "1":
        call = chat(tr, sid(n, 2), root, EPOCH + MS,
                    [msg("system", sysm), msg("user", t1), msg("assistant", reply), msg("user", t2)])
        out = one_trace(folder, f"row-{row}", [call], number=n)
    elif row == "2":
        a = {**base, "gen_ai.prompt.0.role": "system", "gen_ai.prompt.0.content": sysm,
             "gen_ai.prompt.1.role": "user", "gen_ai.prompt.1.content": t1,
             "gen_ai.prompt.2.role": "assistant", "gen_ai.prompt.2.content": reply,
             "gen_ai.prompt.3.role": "user", "gen_ai.prompt.3.content": t2}
        out = one_trace(folder, f"row-{row}", [otel_span(tr, sid(n, 2), "chat", EPOCH + MS, parent=root, attrs=a)], number=n)
    elif row == "3":
        evs = [{"timeUnixNano": str(EPOCH + MS + 1), "name": "gen_ai.system.message",
                "attributes": kv({"content": sysm})},
               {"timeUnixNano": str(EPOCH + MS + 2), "name": "gen_ai.user.message", "attributes": kv({"content": t1})},
               {"timeUnixNano": str(EPOCH + MS + 3), "name": "gen_ai.assistant.message",
                "attributes": kv({"content": reply})},
               {"timeUnixNano": str(EPOCH + MS + 4), "name": "gen_ai.user.message",
                "attributes": kv({"content": json.dumps([{"type": "text", "text": t2}])})}]
        out = one_trace(folder, f"row-{row}", [otel_span(tr, sid(n, 2), "chat", EPOCH + MS, parent=root, attrs=base,
                                                         events=evs)], number=n)
    elif row == "4":
        a = {"openinference.span.kind": "LLM",
             "llm.input_messages.0.message.role": "system", "llm.input_messages.0.message.content": sysm,
             "llm.input_messages.1.message.role": "user", "llm.input_messages.1.message.content": t1,
             "llm.input_messages.2.message.role": "assistant", "llm.input_messages.2.message.content": reply,
             "llm.input_messages.3.message.role": "user",
             "llm.input_messages.3.message.contents.0.message_content.type": "text",
             "llm.input_messages.3.message.contents.0.message_content.text": t2}
        out = one_trace(folder, f"row-{row}", [otel_span(tr, sid(n, 2), "ChatCompletion", EPOCH + MS, parent=root,
                                                         attrs=a)], number=n)
    elif row == "5":
        evs = [{"timeUnixNano": str(EPOCH + MS + 1), "name": "gen_ai.client.inference.operation.details",
                "attributes": kv({"gen_ai.input.messages": messages_text(
                    msg("system", sysm), msg("user", t1), msg("assistant", reply), msg("user", t2))})}]
        out = one_trace(folder, f"row-{row}", [otel_span(tr, sid(n, 2), "chat", EPOCH + MS, parent=root, attrs=base,
                                                         events=evs)], number=n)
    elif row == "6a":
        span = otel_span(tr, sid(n, 2), "chat", EPOCH + MS, parent=root, attrs=base)
        recs = [log_record(tr, sid(n, 2), None, "gen_ai.client.inference.operation.details", body="",
                           attrs={"gen_ai.input.messages": [msg("system", sysm), msg("user", t1)]}, by_attribute=True),
                log_record(tr, sid(n, 2), None, "gen_ai.client.inference.operation.details", body="",
                           attrs={"gen_ai.input.messages": [msg("system", sysm), msg("user", t1),
                                                            msg("assistant", reply), msg("user", t2)]},
                           by_attribute=True)]
        recs[1]["observedTimeUnixNano"] = str(EPOCH + 5 * MS)
        out = one_trace(folder, f"row-{row}", [span], number=n, logs=recs)
    elif row == "6b":
        span = otel_span(tr, sid(n, 2), "chat", EPOCH + MS, parent=root, attrs=base)
        recs = [log_record(tr, sid(n, 2), EPOCH + MS + 1, "gen_ai.system.message", body={"content": sysm}),
                log_record(tr, sid(n, 2), EPOCH + MS + 2, "gen_ai.user.message", body={"content": t1}),
                log_record(tr, sid(n, 2), EPOCH + MS + 3, "gen_ai.assistant.message", body={"content": reply}),
                log_record(tr, sid(n, 2), EPOCH + MS + 4, "gen_ai.user.message",
                           body={"content": [{"type": "text", "text": t2}]})]
        out = one_trace(folder, f"row-{row}", [span], number=n, logs=recs)
    elif row == "7":
        value = json.dumps({"messages": [{"role": "system", "content": sysm}, {"role": "user", "content": t1},
                                         {"role": "assistant", "content": reply}, {"role": "user", "content": t2}]})
        out = one_trace(folder, f"row-{row}", [], number=n, root_attrs={"input.value": value})
    else:
        if row == "role":
            msgs: list[Any] = [{"role": "system", "content": sysm}, {"role": "user", "content": t1},
                               {"role": "assistant", "content": reply}, {"role": "user", "content": t2}]
        elif row == "type":
            msgs = [{"type": "system", "content": sysm}, {"type": "human", "content": t1},
                    {"type": "ai", "content": reply}, {"type": "human", "content": [{"type": "text", "text": t2}]}]
        elif row == "serialized":
            def ser(kind_name: str, text: str) -> dict[str, Any]:
                return {"lc": 1, "type": "constructor", "id": ["langchain", "schema", "messages", kind_name],
                        "kwargs": {"content": text}}
            msgs = [ser("SystemMessage", sysm), ser("HumanMessage", t1), ser("AIMessage", reply), ser("HumanMessage", t2)]
        else:
            msgs = [["system", sysm], ["user", t1], ["assistant", reply], ["human", t2]]
        rid = run_uuid(900 + LS_FORMS.index(row))
        path = _jsonl(folder / f"row-ls-{row}.jsonl",
                      ls_run(rid, rid, None, "agent", "chain", 0, 5, inputs={"messages": msgs},
                             outputs={"answer": "ok"}, metadata={"ls_example_case": "c01"}))
        out = Single("langsmith", [path], list(P_LS_DECLARATIONS), rid)
    out.turns = [t1, t2]
    out.secrets = {sysm, reply}
    return out


P_JOIN_WAYS = ("whole", "new-only", "cut-front", "root-new", "two-files", "shared-span")


def p_join(folder: Path, way: str) -> Single:
    """P-join: one conversation of three traces under ``attr:session.id`` written one way of six.
    For ``two-files`` (one span's two log records of one time, in two logs files) the turns are
    in the order of the files' SHA-256, which the test reads from the files."""
    folder.mkdir(parents=True, exist_ok=True)
    u = [mk("join", way, str(i)) + f" turn {i}" for i in (1, 2, 3)]
    key = {"session.id": "join-1"}
    decl = ["--episode-from", "attr:session.id", "--case-from", f"attr:{CASE_KEY}", "--outcome-from", "status"]
    spans: list[dict[str, Any]] = []
    files: list[Path] = []

    def history(k: int) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for i in range(k):
            out.append(msg("user", u[i]))
            if i < k - 1:
                out.append(msg("assistant", f"reply {i}"))
        return out

    turns = list(u)
    if way == "two-files":
        tr = tid(600)
        spans = [agent_root(tr, sid(600, 1), EPOCH, **key, **{CASE_KEY: "c01"}),
                 otel_span(tr, sid(600, 2), "chat", EPOCH + MS, parent=sid(600, 1), attrs={"gen_ai.operation.name": "chat"})]
        at = EPOCH + 2 * MS
        for i in (0, 1):
            rec = log_record(tr, sid(600, 2), at, "gen_ai.user.message", body={"content": u[i]})
            files.append(_jsonl(folder / f"join-two-files-logs-{i}.jsonl", {"resourceLogs": [
                {"resource": {"attributes": kv({"service.name": "app"})},
                 "scopeLogs": [{"scope": {"name": "app"}, "logRecords": [rec]}]}]}))
        order = sorted(files, key=lambda p: hashlib.sha256(p.read_bytes()).hexdigest())
        turns = [u[files.index(p)] for p in order]
    elif way == "shared-span":
        shared = sid(699, 9)
        for k in (0, 1):
            tr = tid(610 + k)
            start = EPOCH + k * 1000 * MS
            spans += [agent_root(tr, sid(610 + k, 1), start, **key, **{CASE_KEY: "c01"}),
                      chat(tr, sid(610 + k, 2), sid(610 + k, 1), start + MS, history(k + 1)),
                      tool(tr, shared, sid(610 + k, 1), EPOCH + 10 * MS, "lookup", args=json.dumps({"q": 1}),
                           result=json.dumps({"r": 1}))]
        turns = u[:2]
    else:
        for k in (0, 1, 2):
            tr = tid(620 + k)
            start = EPOCH + k * 1000 * MS
            root_attrs = {**key, CASE_KEY: "c01"}
            if way == "whole":
                lst = history(k + 1)
            elif way == "new-only":
                lst = [msg("user", u[k])]
            elif way == "cut-front":
                lst = history(k + 1)[-3:]
            else:
                lst = history(k + 1)
                root_attrs["gen_ai.input.messages"] = messages_text(msg("user", u[k]))
            spans += [agent_root(tr, sid(620 + k, 1), start, **root_attrs),
                      chat(tr, sid(620 + k, 2), sid(620 + k, 1), start + MS, lst)]
    path = _jsonl(folder / f"join-{way}.jsonl", {"resourceSpans": [_batch(spans, {"service.name": "app"}, {})]})
    return Single("otel", [path, *files], decl, "join-1", turns)


def p_tools(folder: Path) -> tuple[Single, Single, dict[str, Any]]:
    """P-tools: an ``otel`` trace and a LangSmith trace of tool calls, and what each must print.

    The ``otel`` trace's tool spans, in the order they must print (start, then span id): two that
    start together; JSON text of an object and of a list; the texts ``42``, ``true`` and
    ``plain words``; a structured value; a span with neither; a long name; a name of only spaces;
    arguments and result on the span's own events; and the name-order spans. Beside them a cycle
    span with a ``tool.result`` key on its ``gen_ai.choice`` event, and a model span with a
    ``gen_ai.tool.message`` event, whose markers must appear nowhere.
    """
    folder.mkdir(parents=True, exist_ok=True)
    n, tr = 700, tid(700)
    r = sid(n, 1)
    long_name = "look up the stock of every warehouse in the region and the shipping dates for each of them, then sum"
    at = [EPOCH + (10 + i) * MS for i in range(20)]
    spans = [
        tool(tr, sid(n, 3), r, at[0], "same-start-b", args=json.dumps({"k": 1}), result=json.dumps({"v": 1})),
        tool(tr, sid(n, 2), r, at[0], "same-start-a", args=json.dumps({"k": 2}), result=json.dumps({"v": 2})),
        tool(tr, sid(n, 4), r, at[1], "json-text", args=json.dumps({"a": [1, 2]}), result=json.dumps([1, "two"])),
        tool(tr, sid(n, 5), r, at[2], "texts", args="42", result="true"),
        tool(tr, sid(n, 6), r, at[3], "plain", args="plain words", result="plain words"),
        otel_span(tr, sid(n, 7), "execute_tool structured", at[4], parent=r,
                  attrs={"gen_ai.operation.name": "execute_tool", "gen_ai.tool.name": "structured",
                         "gen_ai.tool.call.arguments": {"city": "Oslo", "days": [1, 2]},
                         "gen_ai.tool.call.result": ["sun", 3]}),
        tool(tr, sid(n, 8), r, at[5], "nothing"),
        tool(tr, sid(n, 9), r, at[6], long_name, args="{}", result="{}"),
        tool(tr, sid(n, 10), r, at[7], "   ", args="{}", result="{}", span_name="execute_tool spaces"),
        tool(tr, sid(n, 11), r, at[8], "events", events=[
            {"timeUnixNano": str(at[8] + 1), "name": "gen_ai.tool.message",
             "attributes": kv({"content": json.dumps({"from": "event"}), "id": "call-1"})},
            {"timeUnixNano": str(at[8] + 2), "name": "gen_ai.choice",
             "attributes": kv({"message": "event result", "tool.result": mk("tools", "choice", "other", "key")})}]),
        tool(tr, sid(n, 12), r, at[9], "", attrs={"tool.name": "by-tool-name"}, args="{}", result="{}"),
        tool(tr, sid(n, 13), r, at[10], "  ", attrs={"tool.name": "by-tool-name-2"}, args="{}", result="{}"),
        tool(tr, sid(n, 14), r, at[11], "   ", args="{}", result="{}", span_name="own-span-name"),
        otel_span(tr, sid(n, 15), "entity.tool", at[12], parent=r,
                  attrs={"traceloop.span.kind": "tool", "traceloop.entity.name": "entity-tool",
                         "traceloop.entity.input": "{}", "traceloop.entity.output": "{}"}),
        tool(tr, sid(n, 16), r, at[13], "first-name", attrs={"tool.name": "second-name"}, args="{}", result="{}"),
        # not tool calls: a cycle span's event and a model span's tool message
        otel_span(tr, sid(n, 17), "execute_event_loop_cycle", at[14], parent=r, events=[
            {"timeUnixNano": str(at[14] + 1), "name": "gen_ai.choice",
             "attributes": kv({"message": "cycle", "tool.result": mk("tools", "cycle", "result")})}]),
        chat(tr, sid(n, 18), r, at[15], [msg("user", "check the stock")], events=[
            {"timeUnixNano": str(at[15] + 1), "name": "gen_ai.tool.message",
             "attributes": kv({"content": mk("tools", "model", "toolmsg")})}]),
    ]
    otel = one_trace(folder, "tools-otel", spans, number=n)
    otel.secrets = {mk("tools", "choice", "other", "key"), mk("tools", "cycle", "result"), mk("tools", "model", "toolmsg")}
    names = ["same-start-a", "same-start-b", "json-text", "texts", "plain", "structured", "nothing", long_name, "tool",
             "events", "by-tool-name", "by-tool-name-2", "tool", "entity-tool", "first-name"]
    expect = {
        "otel_names": names,
        "otel_values": {"json-text": ({"a": [1, 2]}, [1, "two"]), "texts": ("42", "true"),
                        "plain": ("plain words", "plain words"),
                        "structured": ({"city": "Oslo", "days": [1, 2]}, ["sun", 3]), "nothing": (None, None),
                        "events": ({"from": "event"}, "event result")},
        "long_name": long_name,
    }
    root = run_uuid(950)
    runs = [ls_run(root, root, None, "agent", "chain", 0, 9, inputs={"question": "q"}, outputs={"a": "b"},
                   metadata={"ls_example_case": "c01"}),
            ls_run(run_uuid(953), root, root, "second", "tool", 2, 2.5, inputs={"x": 1}, outputs={"y": 2}),
            ls_run(run_uuid(952), root, root, "first-no-start", "tool", None, None, inputs={"x": 0}, outputs=None),
            ls_run(run_uuid(954), root, root, "   ", "tool", 3, 3.5, inputs={"x": 2}, outputs={"y": 3}),
            ls_run(run_uuid(955), root, root, "errored", "tool", 4, 4.5, inputs={"x": 3}, outputs=None,
                   error="boom"),
            ls_run(run_uuid(956), root, root, "pending", "tool", 5, None, inputs={"x": 4}, outputs=None,
                   status="pending"),
            ls_run(run_uuid(957), root, root, "text-input", "tool", 6, 6.5, inputs='{"a": 1}', outputs="42")]
    ls = Single("langsmith", [_jsonl(folder / "tools-ls.jsonl", *runs)], list(P_LS_DECLARATIONS), root)
    expect["ls_calls"] = [("first-no-start", {"x": 0}, None, "ok", None),
                          ("second", {"x": 1}, {"y": 2}, "ok", ls_time(2)),
                          ("tool", {"x": 2}, {"y": 3}, "ok", ls_time(3)),
                          ("errored", {"x": 3}, None, "error", ls_time(4)),
                          ("pending", {"x": 4}, None, "ok", ls_time(5)),
                          ("text-input", '{"a": 1}', "42", "ok", ls_time(6))]
    return otel, ls, expect


NO_TOOL_FORMS = ("tool-role", "tool-calls", "tool_call", "tool_call_response", "tool_use", "tool_result", "reply-only")


def no_tool_conversation(folder: Path, reader: str, form: str) -> Single:
    """A conversation with no tool span or run whose message list names a tool call in ``form``
    (``reply-only``: only its reply names one)."""
    folder.mkdir(parents=True, exist_ok=True)
    turn = mk("notool", reader, form.replace("_", "-")) + " hello"
    if form == "tool-role":
        extra: list[dict[str, Any]] = [{"role": "tool", "content": "42"}]
    elif form == "tool-calls":
        extra = [{"role": "assistant", "content": "", "tool_calls": [{"id": "c1", "name": "lookup"}]}]
    elif form in TOOL_PARTS:
        extra = [{"role": "assistant", "content": [{"type": form, "name": "lookup"}]} if reader == "langsmith"
                 else {"role": "assistant", "parts": [{"type": form, "name": "lookup"}]}]
    else:
        extra = []
    if reader == "otel":
        n = 800 + NO_TOOL_FORMS.index(form)
        tr = tid(n)
        messages = [msg("user", turn), *extra]
        a = {"gen_ai.operation.name": "chat", "gen_ai.input.messages": json.dumps(messages)}
        if form == "reply-only":
            a["gen_ai.output.messages"] = json.dumps([{"role": "assistant", "parts": [{"type": "tool_call", "name": "x"}]}])
        out = one_trace(folder, f"notool-{form}", [otel_span(tr, sid(n, 2), "chat", EPOCH + MS, parent=sid(n, 1), attrs=a)],
                        number=n)
    else:
        root = run_uuid(980 + NO_TOOL_FORMS.index(form))
        msgs: list[Any] = [{"role": "user", "content": turn}, *extra]
        outputs: Any = {"answer": "ok"}
        if form == "reply-only":
            outputs = {"tool_calls": [{"id": "c1", "name": "lookup"}]}
        out = Single("langsmith", [_jsonl(folder / f"notool-{form}.jsonl",
                                          ls_run(root, root, None, "agent", "chain", 0, 5, inputs={"messages": msgs},
                                                 outputs=outputs, metadata={"ls_example_case": "c01"}))],
                     list(P_LS_DECLARATIONS), root)
    out.turns = [turn]
    return out


def nested_value(levels: int, inner: Any) -> Any:
    """A structured value of ``levels`` levels as the reader counts them (the value itself one,
    each list inside one more): ``inner`` in ``levels - 1`` lists."""
    v = inner
    for _ in range(levels - 1):
        v = [v]
    return v


def nested_text(levels: int, inner: str = '"deep"') -> str:
    """JSON text of ``levels`` nested lists around ``inner``."""
    return "[" * levels + inner + "]" * levels


P_ODD_DEEP = ("structured-65", "text-65", "text-1100")


def deep_message_list(case: str, marker: str) -> Any:
    """A message list whose user message holds ``marker``, nested past the reader's limits."""
    if case == "structured-65":
        # the list (1), a message (2), its parts (3), a part (4), then lists down to 65
        return [{"role": "user", "parts": [{"type": "text", "content": marker, "pad": nested_value(61, "x")}]}]
    levels = 65 if case == "text-65" else 1100
    pad = nested_text(levels - 4)
    return ('[{"role": "user", "parts": [{"type": "text", "content": "' + marker + '", "pad": ' + pad + '}]}]')


def p_odd(folder: Path, case: str) -> Single:
    """P-odd: one small file a case. Cases: ``long-turn`` (1,048,576 characters), ``surrogate``
    (a ``\\ud800`` escape in a turn), ``bad-messages`` (``{bad`` beside a valid
    ``gen_ai.prompt.0``), ``nan-args`` (arguments text ``{"x": NaN}``), ``upper-role`` (a role
    spelt ``USER``), ``empty-part`` (parts ``["", "hi"]``), ``spaces-turn``, ``two-parts``, the
    three deep values as tool arguments (``args:<deep>``) and as a message list
    (``messages:<deep>``); for LangSmith ``ls-text-inputs`` (a tool run's ``inputs`` the string
    ``{"a": 1}``), ``ls-batch`` (a batch of two lists), ``ls-pending-tool``."""
    folder.mkdir(parents=True, exist_ok=True)
    n = 1000 + sorted(_ODD_CASES).index(case)
    tr, root = tid(n), sid(n, 1)
    ok = mk("odd", "ok")
    if case.startswith("ls-"):
        rid = run_uuid(5000 + n)
        rows = [ls_run(rid, rid, None, "agent", "chain", 0, 9, inputs={"messages": [{"role": "user", "content": ok}]},
                       outputs={"a": 1}, metadata={"ls_example_case": "c01"})]
        if case == "ls-text-inputs":
            rows.append(ls_run(run_uuid(6000 + n), rid, rid, "t", "tool", 1, 2, inputs='{"a": 1}', outputs=None))
        elif case == "ls-batch":
            rows[0]["inputs"] = {"messages": [[{"role": "user", "content": mk("odd", "batch", "1")}],
                                              [{"role": "user", "content": mk("odd", "batch", "2")}]]}
        else:
            rows.append(ls_run(run_uuid(6000 + n), rid, rid, "t", "tool", 1, None, inputs={"a": 1}, outputs=None,
                               status="pending"))
        out = Single("langsmith", [_jsonl(folder / f"odd-{case}.jsonl", *rows)], list(P_LS_DECLARATIONS), rid)
        out.turns = [] if case == "ls-batch" else [ok]
        return out
    children: list[dict[str, Any]] = []
    turns: list[str] = [ok]
    raw_text: str | None = None
    if case == "long-turn":
        big = mk("odd", "long") + "x" * (1_048_576 - len(mk("odd", "long")))
        children.append(chat(tr, sid(n, 2), root, EPOCH + MS, [msg("user", big)]))
        turns = [big]
    elif case == "surrogate":
        raw_text = '[{"role": "user", "parts": [{"type": "text", "content": "' + mk("odd", "sur") + ' \\ud800 end"}]}]'
        children.append(otel_span(tr, sid(n, 2), "chat", EPOCH + MS, parent=root,
                                  attrs={"gen_ai.operation.name": "chat", "gen_ai.input.messages": raw_text}))
        turns = [mk("odd", "sur") + " � end"]
    elif case == "bad-messages":
        children.append(otel_span(tr, sid(n, 2), "chat", EPOCH + MS, parent=root,
                                  attrs={"gen_ai.operation.name": "chat", "gen_ai.input.messages": "{bad",
                                         "gen_ai.prompt.0.role": "user", "gen_ai.prompt.0.content": ok}))
    elif case == "nan-args":
        children += [chat(tr, sid(n, 2), root, EPOCH + MS, [msg("user", ok)]),
                     tool(tr, sid(n, 3), root, EPOCH + 2 * MS, "nan", args='{"x": NaN}', result="{}")]
    elif case == "upper-role":
        children.append(chat(tr, sid(n, 2), root, EPOCH + MS, [msg("USER", mk("odd", "upper")), msg("user", ok)]))
    elif case == "empty-part":
        children.append(chat(tr, sid(n, 2), root, EPOCH + MS,
                             [{"role": "user", "parts": [text_part(""), text_part("hi")]}]))
        turns = ["hi"]
    elif case == "spaces-turn":
        children.append(chat(tr, sid(n, 2), root, EPOCH + MS, [msg("user", "   \t "), msg("user", ok)]))
    elif case == "no-text-part":
        children.append(chat(tr, sid(n, 2), root, EPOCH + MS,
                             [{"role": "user", "parts": [{"type": "image", "uri": "x.png"}]}, msg("user", ok)]))
    elif case == "two-parts":
        children.append(chat(tr, sid(n, 2), root, EPOCH + MS,
                             [{"role": "user", "parts": [text_part("line one"), text_part("line two")]}]))
        turns = ["line one\nline two"]
    elif case.startswith("args:"):
        deep = case.split(":", 1)[1]
        if deep == "structured-65":
            value: Any = nested_value(65, "deep")
        else:
            value = nested_text(65 if deep == "text-65" else 1100)
        a = {"gen_ai.operation.name": "execute_tool", "gen_ai.tool.name": "deep", "gen_ai.tool.call.arguments": value,
             "gen_ai.tool.call.result": "{}"}
        children += [chat(tr, sid(n, 2), root, EPOCH + MS, [msg("user", ok)]),
                     otel_span(tr, sid(n, 3), "execute_tool deep", EPOCH + 2 * MS, parent=root, attrs=a)]
    elif case.startswith("messages:"):
        deep = case.split(":", 1)[1]
        marker = mk("odd", "deep", deep.replace("-", ""))
        children.append(otel_span(tr, sid(n, 2), "chat", EPOCH + MS, parent=root,
                                  attrs={"gen_ai.operation.name": "chat",
                                         "gen_ai.input.messages": deep_message_list(deep, marker),
                                         "gen_ai.prompt.0.role": "user", "gen_ai.prompt.0.content": ok}))
    else:
        raise KeyError(case)
    out = one_trace(folder, "odd-" + case.replace(":", "-"), children, number=n)
    out.turns = turns
    return out


_ODD_CASES = ("long-turn", "surrogate", "bad-messages", "nan-args", "upper-role", "empty-part", "spaces-turn",
              "no-text-part", "two-parts", *[f"args:{d}" for d in P_ODD_DEEP], *[f"messages:{d}" for d in P_ODD_DEEP],
              "ls-text-inputs", "ls-batch", "ls-pending-tool")
P_ODD = _ODD_CASES


P_REFUSE_CASES = ("not-export", "ls-twice", "no-key", "two-versions", "cut-not-number", "empty", "empty-folder",
                  "prove-folder")


def p_refuse(folder: Path, case: str) -> Single:
    """P-refuse: one case a call. ``not-export`` a file that is no export; ``ls-twice`` a LangSmith
    file holding the asked root run twice; ``no-key`` an OTLP file whose spans carry no
    ``session.id`` (``--episode-from attr:session.id``); ``two-versions`` an OTLP file of two
    ``service.version`` values; ``cut-not-number`` an OTLP file whose score is no number under
    ``--cut``; ``empty`` an empty file; ``empty-folder`` a folder with no file of the reader's;
    ``prove-folder`` a folder holding a Prove run. Each holds the planted conversation it asks for,
    where it can hold one; the refusing ones never print it."""
    folder.mkdir(parents=True, exist_ok=True)
    if case == "not-export":
        path = folder / "notes.jsonl"
        path.write_text("not a trace " + mk("refuse", "text") + "\n", encoding="utf-8")
        return Single("otel", [path], list(TRACE_DECLARATIONS), tid(1))
    if case == "ls-twice":
        p = p_ls(folder, "ls-twice.jsonl")
        lines = p.files[0].read_text(encoding="utf-8").splitlines()
        root_line = next(line for line in lines if json.loads(line)["parent_run_id"] is None)
        p.files[0].write_text("\n".join([*lines, root_line]) + "\n", encoding="utf-8")
        asked = json.loads(root_line)["run_id"]
        return Single("langsmith", p.files, p.declarations, asked, secrets=p.markers)
    if case == "no-key":
        path, _ = p_otel_ids(folder, ["k1"], key="other.key")
        return Single("otel", [path], ["--episode-from", "attr:session.id", "--case-from", f"attr:{CASE_KEY}",
                                       "--outcome-from", "status"], "k1")
    if case in ("two-versions", "cut-not-number"):
        p = p_otel(folder / case)
        docs = [json.loads(line) for line in p.files[0].read_text(encoding="utf-8").splitlines()]
        batch = docs[0]["resourceSpans"][0]
        spans = batch["scopeSpans"][0]["spans"]
        decl = list(p.declarations)
        if case == "two-versions":
            other = copy.deepcopy(batch)
            moved = {s["traceId"] for s in spans if any(a["key"] == P_OTEL_KEY and a["value"].get("stringValue") == "conv-b"
                                                         for a in s["attributes"])}
            batch["scopeSpans"][0]["spans"] = [s for s in spans if s["traceId"] not in moved]
            other["scopeSpans"][0]["spans"] = [s for s in spans if s["traceId"] in moved]
            for a in other["resource"]["attributes"]:
                if a["key"] == "service.version":
                    a["value"] = {"stringValue": mk("res", "version", "two")}
            docs[0]["resourceSpans"].append(other)
        else:
            for s in spans:
                if not s.get("parentSpanId") and s["name"].startswith("invoke_agent"):
                    s["attributes"].append({"key": "eval.score", "value": {"stringValue": "high"}})
            decl = [*decl[:-2], "--outcome-from", "attr:eval.score", "--cut", "0.5", "--below"]
        p.files[0].write_bytes(b"".join(json.dumps(d, separators=(",", ":")).encode() + b"\n" for d in docs))
        return Single("otel", p.files, decl, "conv-a", p.conversations["conv-a"].turns,
                      secrets=p.markers - p.conversations["conv-a"].shown)
    if case == "empty":
        path = folder / "empty.jsonl"
        path.write_bytes(b"")
        return Single("otel", [path], list(TRACE_DECLARATIONS), tid(1))
    if case == "empty-folder":
        inner = folder / "nothing-here"
        inner.mkdir(parents=True, exist_ok=True)
        (inner / "README.txt").write_text("no traces\n", encoding="utf-8")
        return Single("otel", [inner], list(TRACE_DECLARATIONS), tid(1))
    if case == "prove-folder":
        p = p_otel(folder / "source")
        store = folder / "a-store"
        ran = import_in(folder, "otel", *[str(f) for f in p.files], "--store", str(store), "--run", "held",
                        "--started", "2026-11-30T15:00:00Z", *p.declarations)
        assert ran.code == 0, ran.err
        shutil.rmtree(folder / "source")
        return Single("otel", [store], list(p.declarations), "conv-a", secrets=p.markers)
    raise KeyError(case)


def p_stripped(folder: Path) -> tuple[Single, Single]:
    """P-stripped: P-ls as a pull without ``--keep-raw-text`` saves it (no inputs, no outputs,
    ``_poisson_input_chars`` on each run), and as a ``cli`` export without inputs or outputs and
    without the stamp. Each asks for P-ls's first conversation, which has three tool calls."""
    p = p_ls(folder, "p-ls-source.jsonl")
    rows = [json.loads(line) for line in p.files[0].read_text(encoding="utf-8").splitlines()]
    raw, bare = [], []
    for r in rows:
        stamped = {k: v for k, v in r.items() if k not in ("inputs", "outputs")}
        stamped["_poisson_input_chars"] = len(json.dumps(r.get("inputs")))
        stamped["_poisson_output_chars"] = len(json.dumps(r.get("outputs")))
        raw.append(stamped)
        bare.append({k: v for k, v in r.items() if k not in ("inputs", "outputs")})
    p.files[0].unlink()
    first = run_uuid(1)
    return (Single("langsmith", [_jsonl(folder / "raw-copy.jsonl", *raw)], list(P_LS_DECLARATIONS), first),
            Single("langsmith", [_jsonl(folder / "export-bare.jsonl", *bare)], list(P_LS_DECLARATIONS), first))


def derived(folder: Path, tool_folder: str, version: str = "old") -> tuple[Path, Path]:
    """D-af and D-openlit: the capture's span file with ``gen_ai.input.messages`` taken off every
    span, and its logs file as committed, side by side under their own names."""
    folder.mkdir(parents=True, exist_ok=True)
    spans_in = OTEL / tool_folder / f"{version}.jsonl"
    logs_in = OTEL / tool_folder / f"{version}-logs.jsonl"
    out_lines = []
    for line in spans_in.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        doc = json.loads(line)
        for rs in doc.get("resourceSpans") or []:
            for ss in rs.get("scopeSpans") or []:
                for s in ss.get("spans") or []:
                    s["attributes"] = [a for a in s.get("attributes") or [] if a.get("key") != "gen_ai.input.messages"]
        out_lines.append(json.dumps(doc, separators=(",", ":")))
    spans_out = folder / spans_in.name
    spans_out.write_text("\n".join(out_lines) + "\n", encoding="utf-8")
    logs_out = folder / logs_in.name
    shutil.copyfile(logs_in, logs_out)
    return spans_out, logs_out


PLANTED_PROMPT = re.compile(r"PLANTED-PROMPT-c\d\d [^\"]*?\?")


# ---------- the privacy harness ----------


@dataclass
class Audited:
    """One run under the audit runner: exit code, both streams as bytes, and the events."""

    code: int
    out: bytes
    err: bytes
    events: list[dict[str, Any]]

    @property
    def start(self) -> dict[str, Any]:
        return next(e for e in self.events if e.get("event") == "start")


def audited(argv: Sequence[Any], *, cwd: Path, env: Mapping[str, str] | None = None, patch: bool = False,
            fail_on: Path | None = None, fail_with: str | None = None, marker: str = "planted",
            prove: str = "present", verb: str = VERB, timeout: int = 300) -> Audited:
    """``poisson-trace VERB ARGV…`` under ``conversation_audit.py`` in a child Python, from
    ``cwd``, with the events it watches read from a pipe."""
    import threading

    read_end, write_end = os.pipe()
    told = {"fd": write_end, "patch": patch, "fail_on": str(fail_on) if fail_on else None, "fail_with": fail_with,
            "marker": marker, "prove": prove}
    child_env = dict(clean_env() if env is None else env)
    child_env["CONVERSATION_AUDIT"] = json.dumps(told)
    proc = subprocess.Popen([sys.executable, str(AUDIT_RUNNER), verb, *[str(a) for a in argv]], cwd=cwd,
                            env=child_env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, pass_fds=(write_end,))
    os.close(write_end)
    chunks: list[bytes] = []

    def drain() -> None:
        with os.fdopen(read_end, "rb") as pipe:
            chunks.append(pipe.read())

    reader = threading.Thread(target=drain)
    reader.start()
    out, err = proc.communicate(timeout=timeout)
    reader.join(timeout)
    events = [json.loads(line) for line in b"".join(chunks).decode("utf-8").splitlines() if line.strip()]
    return Audited(proc.returncode, out, err, events)


_WRITE_FLAGS = os.O_WRONLY | os.O_RDWR | os.O_APPEND | os.O_CREAT | os.O_TRUNC
DENIED = ("os.mkdir", "os.rename", "os.remove", "os.rmdir", "os.truncate", "os.symlink", "os.link", "os.chmod",
          "os.chown", "os.utime", "shutil.", "tempfile.", "sqlite3.", "socket.", "subprocess.", "os.system",
          "os.exec", "os.fork", "os.forkpty", "os.posix_spawn", "os.spawn", "os.startfile", "pty.", "ctypes.",
          "urllib.", "http.client.", "ftplib.", "smtplib.", "webbrowser.", "mmap.", "fcntl.", "syslog.")


def _inside(path: str, root: str) -> bool:
    return path == root or path.startswith(root.rstrip(os.sep) + os.sep)


def audit_failures(run: Audited, *, given: Sequence[Path] = (), config: Path | None = None) -> list[str]:
    """What check 3 fails on: an ``open`` with a writing flag or mode, wherever the path is; an
    ``open`` for reading of anything but a file given (or an entry of a folder given), the config,
    or Python's own (its prefixes, and the folders its imports come from); and any event of the
    denied families."""
    start = run.start
    own = [os.path.realpath(p) for p in [*start["prefixes"], *start["path"]] if p and os.path.isdir(p)]
    allowed = [os.path.realpath(p) for p in given]
    if config is not None:
        allowed.append(os.path.realpath(config))
    out = []
    for e in run.events:
        name = e.get("event", "")
        if name == "start":
            continue
        if name == "open":
            path, mode, flags = (e["args"] + [None, None, None])[:3]
            if isinstance(mode, str) and any(c in mode for c in "wax+"):
                out.append(f"open for writing ({mode}): {path}")
                continue
            if isinstance(flags, int) and flags & _WRITE_FLAGS:
                out.append(f"open with a writing flag ({flags:#o}): {path}")
                continue
            if not isinstance(path, str):
                continue
            full = os.path.realpath(os.path.join(e.get("cwd") or "", path))
            if any(_inside(full, a) for a in allowed) or any(_inside(full, p) for p in own):
                continue
            out.append(f"open of a file nobody gave: {full}")
            continue
        if name.startswith(DENIED):
            out.append(f"{name}: {e.get('args')}")
    return out


def opened(run: Audited, path: Path) -> bool:
    """Whether any ``open`` event names ``path``."""
    want = os.path.realpath(path)
    for e in run.events:
        if e.get("event") == "open" and isinstance(e["args"][0], str):
            if os.path.realpath(os.path.join(e.get("cwd") or "", e["args"][0])) == want:
                return True
    return False


#: The places check 1 points at folders of their own inside the parent.
HOMES = ("HOME", "XDG_CACHE_HOME", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME", "TMPDIR", "TEMP", "TMP")


@dataclass
class Sealed:
    """Check 1's parent folder: a folder for each of ``HOMES`` and the current folder, and the
    trace files copied inside. ``env`` is the child's environment."""

    parent: Path
    cwd: Path
    files: list[Path]
    env: dict[str, str]


def sealed(parent: Path, files: Sequence[Path]) -> Sealed:
    """Copy ``files`` (files or folders) into ``parent/traces`` and make the folders check 1
    points at."""
    parent.mkdir(parents=True, exist_ok=True)
    env = clean_env()
    for name in HOMES:
        folder = parent / name.lower()
        folder.mkdir()
        env[name] = str(folder)
    cwd = parent / "cwd"
    cwd.mkdir()
    traces = parent / "traces"
    traces.mkdir()
    copied = []
    for f in files:
        target = traces / Path(f).name
        if Path(f).is_dir():
            shutil.copytree(f, target)
        else:
            shutil.copy2(f, target)
        copied.append(target)
    return Sealed(parent, cwd, copied, env)


def snapshot(root: Path) -> dict[str, Any]:
    """Every file's bytes, size, mode and modification time, and every folder's entries, mode and
    modification time, under ``root`` and ``root`` itself."""
    out: dict[str, Any] = {}
    for here, _dirs, files in os.walk(root):
        st = os.lstat(here)
        out[here] = ("dir", sorted(os.listdir(here)), st.st_mode, st.st_mtime_ns)
        for name in files:
            path = os.path.join(here, name)
            st = os.lstat(path)
            data = b"" if stat.S_ISLNK(st.st_mode) else Path(path).read_bytes()
            out[path] = ("file", hashlib.sha256(data).hexdigest(), st.st_size, st.st_mode, st.st_mtime_ns)
    return out


@contextlib.contextmanager
def read_only(root: Path) -> Iterator[None]:
    """Every folder and file under ``root``, and ``root``, read-only while inside; as they were
    after."""
    held: list[tuple[str, int]] = []
    for here, _dirs, files in os.walk(root, topdown=False):
        for name in files:
            p = os.path.join(here, name)
            held.append((p, os.lstat(p).st_mode))
            os.chmod(p, 0o444)
        held.append((here, os.lstat(here).st_mode))
        os.chmod(here, 0o555)
    try:
        yield
    finally:
        for p, mode in reversed(held):
            os.chmod(p, stat.S_IMODE(mode))


def strace_failures(log: str) -> list[str]:
    """What check 4 fails on, read from ``strace -f`` output: an ``open``, ``openat`` or ``creat``
    with a writing or creating flag; a change to the file system of any spelling; a socket,
    connect, bind, sendto or sendmsg; an ``execve`` after the first; a ``fork`` or ``vfork``; a
    ``clone`` without the thread flag."""
    out = []
    execs = 0
    changes = re.compile(r"\b(mkdir|mkdirat|rename|renameat2?|unlink|unlinkat|rmdir|symlink|symlinkat|link|linkat|"
                         r"truncate|ftruncate|chmod|fchmod|fchmodat|chown|fchown|lchown|fchownat|utime|utimes|"
                         r"utimensat|futimesat)\(")
    for line in log.splitlines():
        body = re.sub(r"^\d+\s+", "", line).strip()
        if not body or body.startswith(("+++", "---")):
            continue
        call = body.split("(", 1)[0]
        if call in ("open", "openat", "openat2", "creat"):
            if call == "creat" or re.search(r"O_WRONLY|O_RDWR|O_CREAT|O_TRUNC|O_APPEND", body):
                out.append(body)
        elif changes.match(body):
            out.append(body)
        elif call in ("socket", "connect", "bind", "sendto", "sendmsg", "fork", "vfork"):
            out.append(body)
        elif call == "execve":
            execs += 1
            if execs > 1:
                out.append(body)
        elif call in ("clone", "clone3") and "CLONE_THREAD" not in body:
            out.append(body)
    return out


# ---------- the refusals, one or more lines for each ----------


@dataclass
class RefusalCase:
    """A command line that ends in refusal ``row``: its words, the files it gives, its config,
    how Prove is (``present``, ``absent`` or a version), and the folder to run it from."""

    name: str
    row: int
    argv: list[str]
    cwd: Path
    given: list[Path] = field(default_factory=list)
    config: Path | None = None
    prove: str = "present"
    expected: str | None = None
    secrets: set[str] = field(default_factory=set)


TAIL = ["--with-text", "--json"]


def refusal_cases(folder: Path) -> list[RefusalCase]:
    """Every refusal in the order they are checked, each with the lines that make it, built in
    ``folder`` on P-otel, P-ls, P-refuse and the experiment page's CSV."""
    folder.mkdir(parents=True, exist_ok=True)
    p = p_otel(folder / "p-otel")
    q = p_ls(folder / "p-ls")
    pf, qf = str(p.files[0]), str(q.files[0])
    secrets = p.markers | q.markers | set(p.conversations) | set(q.conversations)
    a = "conv-a"
    qa = next(iter(q.conversations))
    cases: list[RefusalCase] = []

    def add(name: str, row: int, argv: list[str], *, given: Sequence[Path | str] = (), expected: str | None = None,
            config: Path | None = None, prove: str = "present", cwd: Path = folder) -> None:
        cases.append(RefusalCase(name, row, [str(w) for w in argv], cwd, [Path(g) for g in given], config, prove,
                                 expected, secrets))

    otel_line = ["otel", pf, *p.declarations, f"--conversation={a}"]
    add("readers with a reader", 1, ["--readers", "otel", "--json"], expected=refusal(1))
    add("readers with a file", 1, ["--readers", pf, "--json"], expected=refusal(1))
    add("readers with another option", 1, ["--readers", "--json", "--with-text"], expected=refusal(1))
    add("no json", 2, [*otel_line, "--with-text"], given=[pf], expected=refusal(2))
    add("no reader", 3, [f"--conversation={a}", *TAIL], expected=refusal(3))
    add("a reader of results", 4, ["junit", pf, f"--conversation={a}", *TAIL], expected=refusal(4, reader="junit"))
    add("no such reader", 4, ["nope", pf, f"--conversation={a}", *TAIL], expected=refusal(4, reader="nope"))
    add("store", 5, [*otel_line, *TAIL, "--store", str(folder / "a-store")], given=[pf], expected=refusal(5))
    add("run", 5, [*otel_line, *TAIL, "--run", "r"], given=[pf], expected=refusal(5))
    add("conversation left out", 6, ["otel", pf, *p.declarations, *TAIL], given=[pf], expected=refusal(6))
    add("conversation twice", 6, [*otel_line, f"--conversation={a}", *TAIL], given=[pf], expected=refusal(6))
    add("conversation empty", 6, ["otel", pf, *p.declarations, "--conversation=", *TAIL], given=[pf],
        expected=refusal(6))
    add("conversation then a dash word", 6, ["otel", pf, *p.declarations, "--conversation", "-x", *TAIL], given=[pf],
        expected=refusal(6))
    add("no with-text", 7, [*otel_line, "--json"], given=[pf], expected=refusal(7))
    bad = folder / "bad-config"
    bad.mkdir(exist_ok=True)
    broken = bad / "trace.toml"
    broken.write_text("[signals\nthis is not toml\n", encoding="utf-8")
    add("config not read", 8, [*otel_line, *TAIL], given=[pf], config=broken, cwd=bad)
    add("a declaration missing", 8, ["otel", pf, "--case-from", "attr:case.id", "--outcome-from", "status",
                                     f"--conversation={a}", *TAIL], given=[pf])
    add("a wrong value", 8, ["otel", pf, *p.declarations, "--never-ended", "sometimes", f"--conversation={a}", *TAIL],
        given=[pf])
    add("an option it does not have", 8, [*otel_line, *TAIL, "--frobnicate"], given=[pf])
    add("debug", 8, [*otel_line, *TAIL, "--debug"], given=[pf])
    add("a folder with other files", 8, ["otel", str(folder / "p-otel"), pf, *p.declarations, f"--conversation={a}",
                                         *TAIL], given=[folder / "p-otel"])
    add("an address", 9, ["langsmith", "langsmith:my-project", *q.declarations, f"--conversation={qa}", *TAIL],
        expected=refusal(9))
    add("prove absent", 10, [*otel_line, *TAIL], given=[pf], prove="absent")
    add("prove too old", 10, [*otel_line, *TAIL], given=[pf], prove="0.1.0")
    add("a file not there", 11, ["otel", "missing.jsonl", *p.declarations, f"--conversation={a}", *TAIL],
        expected=refusal(11, name="missing.jsonl"))
    for csv in sorted((LS / "ui").glob("*.csv"))[:1]:
        add("the page's csv", 12, ["langsmith", str(csv), *q.declarations, f"--conversation={qa}", *TAIL], given=[csv],
            expected=refusal(12))
        add("the page's csv beside a run export", 12, ["langsmith", qf, str(csv), *q.declarations,
                                                       f"--conversation={qa}", *TAIL], given=[qf, csv],
            expected=refusal(12))
    for case in ("not-export", "ls-twice", "no-key", "empty", "empty-folder", "prove-folder"):
        r = p_refuse(folder / f"refuse-{case}", case)
        add(f"reader: {case}", 13, [*r.argv()], given=r.files, expected=refusal(13, reader=r.reader))
    add("reader: select keeps none", 13, [*otel_line, "--select", "attr:case.id=c99", *TAIL], given=[pf],
        expected=refusal(13, reader="otel"))
    add("no such conversation", 14, ["otel", pf, *p.declarations, "--conversation=conv-z", *TAIL], given=[pf],
        expected=refusal(14, n=3))
    add("no such run", 14, ["langsmith", qf, *q.declarations, f"--conversation={run_uuid(999)}", *TAIL], given=[qf],
        expected=refusal(14, n=3))
    return cases


def run_case(case: RefusalCase) -> tuple[int, str, str]:
    """A refusal case's exit code and streams: in this process, or in a child where Prove is not
    as installed."""
    if case.prove == "present":
        ran = conversation(case.cwd, *case.argv)
        return ran.code, ran.out, ran.err
    code, out, err = child(case.argv, cwd=case.cwd, prove=case.prove)
    return code, out.decode("utf-8", "replace"), err.decode("utf-8", "replace")


#: The parser's own words each line it refuses holds.
PARSER_WORDS = {
    "config not read": "trace.toml",
    "a declaration missing": "the following arguments are required: --episode-from",
    "a wrong value": "--never-ended",
    "an option it does not have": "unrecognized arguments: --frobnicate",
    "debug": "unrecognized arguments: --debug",
    "a folder with other files": "a folder is given alone",
}


def assert_refused(case: RefusalCase, code: int, out: str, err: str) -> None:
    """The case's refusal: its exit code, nothing on standard output, and its words: fixed words
    byte for byte, the parser's words for a line it refuses, Prove's words and next lines for
    a missing or old Prove."""
    assert (code, out) == (REFUSALS[case.row].code, ""), (code, out[:200], err)
    if case.expected is not None:
        assert err == case.expected
    elif case.row == 8:
        assert err.startswith(("usage:", "error:")) and PARSER_WORDS[case.name] in err, err
    else:
        from poisson_trace import look

        lines = err.splitlines()
        assert lines and lines[0].startswith("error: ") and "poisson-prove" in lines[0], err
        assert [line.removeprefix("  next: ") for line in lines[1:]] == list(look.prove_nexts())
