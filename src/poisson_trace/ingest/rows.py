"""What a reader hands the writer: one row per case read, and the run they make.

A ``Row`` has six positional fields (``case``, ``outcome``, ``error``, ``score``, ``spans``,
``detail``) and the normalised signals as keyword-only fields after them. ``outcome`` stays the word
written to Prove's outcome column; the normalised verdict is ``result`` (``pass``, ``fail``,
``censored`` or ``None`` for an unscored row). A signal left ``None`` was not recorded by the
source; ``0`` is a recorded zero. An error is cut to 240 characters, and no field holds a prompt, a
completion or a tool's arguments.

Standard library only.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import KW_ONLY, dataclass, field
from typing import Any

# where a run's start was read: given on the command line, the time in the first file's name,
# the earliest span's, the first file's modification time, or a time the tool wrote in the file
STARTED_FROM: tuple[str, ...] = ("given", "file name", "earliest span", "file time", "file")

#: The normalised verdicts, kept as ``Row.result``.
RESULTS: tuple[str, ...] = ("pass", "fail", "censored")
#: The 13 terminal failure kinds, in precedence order.
FAILURE_KINDS: tuple[str, ...] = (
    "timeout",
    "rate_limit",
    "context_overflow",
    "loop_detected",
    "step_limit",
    "guardrail_blocked",
    "tool_error",
    "retrieval_error",
    "format_error",
    "abstained",
    "crash",
    "wrong_answer",
    "unclassified_error",
)
#: The 3 non-exclusive behavioural signals, in the order a row lists them.
SIGNALS: tuple[str, ...] = ("gave_up", "retry_storm", "over_budget")
#: The span kinds of the Prove Trace reads, which a ``SpanRecord`` takes.
PROVE_KINDS: tuple[str, ...] = ("llm", "tool", "retrieval", "db", "http", "agent", "other")
#: The kinds a source may name as where its error happened: Prove's, and the words other sources
#: use for a span that is not one of Prove's.
ERROR_SPAN_KINDS: tuple[str, ...] = (
    *PROVE_KINDS,
    "retriever",
    "parser",
    "grader",
    "gate",
    "step",
    "lifecycle",
)
#: What a tool call, or a memory call, ended as.
TOOL_STATUSES: tuple[str, ...] = ("ok", "error")
#: The operations of OpenTelemetry's GenAI conventions that call a memory store. An open list:
#: the conventions may add to theirs, so a record that holds another word is read as it is.
MEMORY_OPERATIONS: tuple[str, ...] = (
    "search_memory",
    "create_memory",
    "update_memory",
    "upsert_memory",
    "delete_memory",
    "create_memory_store",
    "delete_memory_store",
)
#: The operation of a memory call whose source says only that it is one.
MEMORY = "memory"

#: The signal fields that are counts (whole numbers from zero).
COUNT_SIGNALS: tuple[str, ...] = (
    "input_chars",
    "output_chars",
    "input_tokens",
    "output_tokens",
    "cached_tokens",
    "reasoning_tokens",
    "total_tokens",
    "steps",
    "horizon",
    "llm_calls",
    "retries",
)
#: The signal fields that are amounts (non-negative numbers).
AMOUNT_SIGNALS: tuple[str, ...] = ("wall_time_s", "working_time_s", "ttft_s", "cost_usd")
#: Each numeric signal and its unit.
UNITS: Mapping[str, str] = {
    "wall_time_s": "seconds",
    "working_time_s": "seconds",
    "ttft_s": "seconds",
    "input_chars": "characters",
    "output_chars": "characters",
    "input_tokens": "tokens",
    "output_tokens": "tokens",
    "cached_tokens": "tokens",
    "reasoning_tokens": "tokens",
    "total_tokens": "tokens",
    "cost_usd": "US dollars",
    "steps": "steps",
    "horizon": "steps",
    "llm_calls": "calls",
    "retries": "tries",
}
#: The most of an error that is kept.
ERROR_MAX = 240

#: The longest word a refusal repeats from a file.
WORD = 24


def withheld(value: Any) -> str | None:
    """What a refusal says in place of a value read from a file, or None where it repeats it. One
    short word is repeated, since it is what a typing error in a cell looks like, and so are a
    short number and true or false. A value that is longer, or holds a space, may be an answer or
    a person's text: only its length is said."""
    if isinstance(value, Mapping):
        return "an object"
    if isinstance(value, (list, tuple)):
        return "a list"
    text = value if isinstance(value, str) else json.dumps(value, default=str)
    if len(text) > WORD or any(ch.isspace() for ch in text):
        return f"a value of {len(text):,} characters"
    return None


# the seconds since the epoch at which the year 1 starts, and the year 10000, in UTC
_YEARS = (-62_135_596_800, 253_402_300_800)


def in_calendar(seconds: float) -> bool:
    """Whether an instant, in seconds since the epoch, falls in the years 1 to 9999 in UTC. One
    outside them cannot be written as a time."""
    return _YEARS[0] <= seconds < _YEARS[1]


def zone_of(started: str) -> dict[str, str]:
    """The name and the offset from UTC (``UTC+02:00``) of this machine's zone at the instant
    ``started``, an ISO-8601 time: the zone a time in a file's name is read in."""
    from datetime import datetime

    local = datetime.fromisoformat(started.replace("Z", "+00:00")).astimezone()
    offset = local.strftime("%z")
    return {"name": local.strftime("%Z"), "offset": f"UTC{offset[:3]}:{offset[3:5]}"}


# The longest text that is its own case id.
_OWN_ID = 80
_DIGEST = re.compile(r"sha256:[0-9a-f]{16}")


class Refusal(Exception):
    """One sentence, exit 1, nothing written; under it, the commands to run next, if any."""

    def __init__(self, sentence: str, *nexts: str) -> None:
        super().__init__(sentence)
        self.nexts = nexts


# ---------- checks on a field ----------


def count(name: str, value: Any) -> int | None:
    """``value`` as a count (a whole number from zero), or None when it is None."""
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{name} is a count, a whole number, not {value!r}")
    if value < 0:
        raise ValueError(f"{name} is a count and cannot be {value}")
    return value


#: A model call's tokens in, tokens out and tokens in all.
TOKEN_SIDES: tuple[str, ...] = ("input_tokens", "output_tokens", "total_tokens")


def summed_tokens(calls: Iterable[Mapping[str, int | None]]) -> dict[str, int | None] | None:
    """Token counts summed over model calls, each call's counts by name; None when no call
    records tokens in, out or in all. Only the calls that record one of those three are read. A
    call's total is the one it records, else its own tokens in and out added. Each of the three
    is known only when every call read has it: a count one call left out is not recorded for the
    whole, never read as zero. Cached and reasoning tokens, which break a side out and which some
    calls do not, are summed over the calls read that record them."""
    held = [
        {**call, "total_tokens": _call_total(call)}
        for call in calls
        if any(call.get(side) is not None for side in TOKEN_SIDES)
    ]
    if not held:
        return None
    out: dict[str, int | None] = {}
    for name in dict.fromkeys(name for call in held for name in call):
        found = [call.get(name) for call in held]
        if name in TOKEN_SIDES:
            out[name] = None if None in found else sum(n for n in found if n is not None)
        else:
            counted = [n for n in found if n is not None]
            out[name] = sum(counted) if counted else None
    return out


def _call_total(call: Mapping[str, int | None]) -> int | None:
    """A model call's tokens in all: its own total, else its own two sides added."""
    given, out, total = (call.get(side) for side in TOKEN_SIDES)
    if total is None and given is not None and out is not None:
        return given + out
    return total


def finite(value: Any) -> float | None:
    """A number as a finite float; None for anything else: text, true or false, a number that
    is not finite, and an integer too large to be a float (``2**1024`` and up)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        out = float(value)
    except OverflowError:
        return None
    return out if math.isfinite(out) else None


def amount(name: str, value: Any) -> float | None:
    """``value`` as an amount (a finite number from zero), or None when it is None."""
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"{name} is a number, not {value!r}")
    out = finite(value)
    if out is None:
        raise ValueError(f"{name} is a number and cannot be {_shown_number(value)}")
    if out < 0.0:
        raise ValueError(f"{name} cannot be below zero; it is {value!r}")
    return out


def _shown_number(value: Any) -> str:
    """A value as a refusal names it: an integer too large to be a float by its count of digits,
    since its digits may be thousands long."""
    if isinstance(value, int) and not isinstance(value, bool) and finite(value) is None:
        return "an integer of more than 308 digits"
    return repr(value)


def _word(name: str, value: Any, words: tuple[str, ...]) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise TypeError(f"{name} is one of {', '.join(words)}, not {value!r}")
    if value not in words:
        raise ValueError(f"{name} is one of {', '.join(words)}, not {value!r}")
    return value


def _text(name: str, value: Any) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise TypeError(f"{name} is text, not {value!r}")
    return value


def _try(name: str, value: Any) -> int:
    """A try number: a whole number from one."""
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{name} is a try number, a whole number from 1, not {value!r}")
    if value < 1:
        raise ValueError(f"{name} is a try number from 1, not {value}")
    return value


def _scores(value: Any) -> dict[str, float]:
    if not isinstance(value, Mapping):
        raise TypeError(f"scores is a mapping of names to numbers, not {value!r}")
    out: dict[str, float] = {}
    for key, score in value.items():
        if not isinstance(key, str):
            raise TypeError(f"a score is named by text, not {key!r}")
        if isinstance(score, bool) or not isinstance(score, (int, float)):
            raise TypeError(f"the score {key} is a number, not {score!r}")
        held = finite(score)
        if held is None:
            raise ValueError(f"the score {key} is a number, not {_shown_number(score)}")
        out[key] = held
    return out


def _feedback(value: Any) -> dict[str, float | str | bool]:
    if not isinstance(value, Mapping):
        raise TypeError(f"feedback is a mapping of names to values, not {value!r}")
    out: dict[str, float | str | bool] = {}
    for key, item in value.items():
        if not isinstance(key, str):
            raise TypeError(f"feedback is named by text, not {key!r}")
        if isinstance(item, (bool, str)):
            out[key] = item
        elif finite(item) is not None:
            out[key] = float(item)
        else:
            raise TypeError(
                f"the feedback {key} is a number, text or true/false, not {_shown_number(item)}"
            )
    return out


def _signals(value: Any) -> tuple[str, ...]:
    if isinstance(value, str) or not isinstance(value, Iterable):
        raise TypeError(f"signals is a list drawn from {', '.join(SIGNALS)}, not {value!r}")
    given = list(value)
    for word in given:
        if word not in SIGNALS:
            raise ValueError(f"a signal is one of {', '.join(SIGNALS)}, not {word!r}")
    if len(set(given)) != len(given):
        raise ValueError(f"a signal is listed once; given {given!r}")
    return tuple(s for s in SIGNALS if s in given)


def _records(name: str, value: Any, kind: type) -> tuple[Any, ...] | None:
    if value is None:
        return None
    if isinstance(value, (str, Mapping)) or not isinstance(value, Iterable):
        raise TypeError(f"{name} is a list of {kind.__name__}, not {value!r}")
    out = tuple(value)
    for item in out:
        if not isinstance(item, kind):
            raise TypeError(f"{name} holds {kind.__name__} records, not {item!r}")
    return out


# ---------- the shape ----------


@dataclass(frozen=True)
class ToolCallRecord:
    """One tool call: its name, how it ended, its time, the error's type and which try it was.
    Never the tool's arguments or what it returned."""

    name: str
    status: str
    duration_s: float | None = None
    error_type: str | None = None
    attempt: int = 1

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name:
            raise ValueError(f"a tool call is named by text, not {self.name!r}")
        _word("a tool call's status", self.status, TOOL_STATUSES)
        if self.status is None:
            raise ValueError("a tool call's status is ok or error")
        object.__setattr__(self, "duration_s", amount("duration_s", self.duration_s))
        _text("error_type", self.error_type)
        _try("attempt", self.attempt)


@dataclass(frozen=True)
class MemoryCallRecord:
    """One call to a memory store: its operation, how it ended, its time and the error's type.
    Never what was asked for, what was stored or returned, or the store's id."""

    operation: str
    status: str
    duration_s: float | None = None
    error_type: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.operation, str) or not self.operation:
            raise ValueError(f"a memory call's operation is text, not {self.operation!r}")
        _word("a memory call's status", self.status, TOOL_STATUSES)
        if self.status is None:
            raise ValueError("a memory call's status is ok or error")
        object.__setattr__(self, "duration_s", amount("duration_s", self.duration_s))
        _text("error_type", self.error_type)


@dataclass(frozen=True)
class SpanRecord:
    """One span as the Prove Trace reads stores it: its identity, kind, name and times,
    then every optional field Prove's span has, ``None`` where the span did not record it.
    ``tokens`` is the span's total; ``input_tokens`` and ``output_tokens`` are its ``in`` and
    ``out``."""

    span_id: str
    parent_id: str | None
    kind: str
    name: str
    start_ns: int
    end_ns: int | None
    tokens: int | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    cost_usd: float | None = None
    error: str | None = None
    code: str | None = None
    operation: str | None = None
    step_name: str | None = None
    outcome: str | None = None
    outcome_by: str | None = None
    attempt: int | None = None
    gate: str | None = None
    truncated: str | None = None
    bytes_original: int | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.span_id, str) or not self.span_id:
            raise ValueError(f"a span is identified by text, not {self.span_id!r}")
        _text("parent_id", self.parent_id)
        if self.kind not in PROVE_KINDS:
            raise ValueError(f"a span's kind is one of {', '.join(PROVE_KINDS)}, not {self.kind!r}")
        if not isinstance(self.name, str):
            raise TypeError(f"a span is named by text, not {self.name!r}")
        if isinstance(self.start_ns, bool) or not isinstance(self.start_ns, int):
            raise TypeError(f"start_ns is a whole number of nanoseconds, not {self.start_ns!r}")
        if self.end_ns is not None:
            if isinstance(self.end_ns, bool) or not isinstance(self.end_ns, int):
                raise TypeError(f"end_ns is a whole number of nanoseconds, not {self.end_ns!r}")
            if self.end_ns < self.start_ns:
                raise ValueError(
                    f"a span cannot end ({self.end_ns}) before it starts ({self.start_ns})"
                )
        for name in ("tokens", "input_tokens", "output_tokens", "bytes_original"):
            count(name, getattr(self, name))
        object.__setattr__(self, "cost_usd", amount("cost_usd", self.cost_usd))
        for name in (
            "error", "code", "operation", "step_name", "outcome", "outcome_by", "gate", "truncated"
        ):
            _text(name, getattr(self, name))
        if self.attempt is not None:
            _try("attempt", self.attempt)


@dataclass(frozen=True)
class Row:
    """One try of one case. The first six fields are by position; the rest are the signals, by
    keyword."""

    case: str
    outcome: str | None
    error: str | None
    score: float | None = None
    spans: tuple[Mapping[str, Any], ...] | None = None
    detail: Mapping[str, Any] = field(default_factory=dict)
    _: KW_ONLY
    # identity: the repeat's number, None when only the order read says which it is
    repeat: int | None = None
    # the normalised verdict and the failure taxonomy
    result: str | None = None
    failure_kind: str | None = None
    error_type: str | None = None
    error_span_kind: str | None = None
    # duration, in seconds
    wall_time_s: float | None = None
    working_time_s: float | None = None
    ttft_s: float | None = None
    # input and output length, in characters, measured before the text was dropped
    input_chars: int | None = None
    output_chars: int | None = None
    # tokens
    input_tokens: int | None = None
    output_tokens: int | None = None
    cached_tokens: int | None = None
    reasoning_tokens: int | None = None
    total_tokens: int | None = None
    # cost, in US dollars
    cost_usd: float | None = None
    # step structure, tool calls and retries
    steps: int | None = None
    horizon: int | None = None
    llm_calls: int | None = None
    tool_calls: tuple[ToolCallRecord, ...] | None = None
    retries: int | None = None
    # eval scores and human feedback
    scores: Mapping[str, float] = field(default_factory=dict)
    feedback: Mapping[str, float | str | bool] = field(default_factory=dict)
    # the behavioural signals, and the spans as records apart from the spans the writer stores
    signals: tuple[str, ...] = ()
    span_records: tuple[SpanRecord, ...] | None = None
    # where the row came from, for a reader that reads conversations: the conversation's id in
    # its source as it is written (``source_id``), when it started, in UTC, and whether it ended
    source_id: str | None = None
    started_at: str | None = None
    ended: bool | None = None
    # the service the conversation ran in, for a reader whose source names one, each value as
    # ``written_name`` writes it; and its calls to a memory store, None for a reader whose source
    # has no way to mark one
    service_name: str | None = None
    service_namespace: str | None = None
    service_version: str | None = None
    deployment_environment: str | None = None
    memory_calls: tuple[MemoryCallRecord, ...] | None = None

    def __post_init__(self) -> None:
        put = object.__setattr__
        if isinstance(self.error, str) and len(self.error) > ERROR_MAX:
            put(self, "error", self.error[:ERROR_MAX])
        put(self, "repeat", count("repeat", self.repeat))
        _word("result", self.result, RESULTS)
        _word("failure_kind", self.failure_kind, FAILURE_KINDS)
        if self.failure_kind is not None and self.result not in ("fail", "censored"):
            raise ValueError(
                f"only a row whose result is fail or censored has a failure kind; this one's "
                f"result is {self.result!r}"
            )
        _text("error_type", self.error_type)
        _word("error_span_kind", self.error_span_kind, ERROR_SPAN_KINDS)
        for name in AMOUNT_SIGNALS:
            put(self, name, amount(name, getattr(self, name)))
        for name in COUNT_SIGNALS:
            count(name, getattr(self, name))
        if (
            self.total_tokens is None
            and self.input_tokens is not None
            and self.output_tokens is not None
        ):
            put(self, "total_tokens", self.input_tokens + self.output_tokens)
        put(self, "tool_calls", _records("tool_calls", self.tool_calls, ToolCallRecord))
        put(self, "scores", _scores(self.scores))
        put(self, "feedback", _feedback(self.feedback))
        put(self, "signals", _signals(self.signals))
        put(self, "span_records", _records("span_records", self.span_records, SpanRecord))
        _text("source_id", self.source_id)
        _text("started_at", self.started_at)
        if self.ended is not None and not isinstance(self.ended, bool):
            raise TypeError(f"ended is true, false or None, not {self.ended!r}")
        for name in (
            "service_name", "service_namespace", "service_version", "deployment_environment"
        ):
            _text(name, getattr(self, name))
        put(self, "memory_calls", _records("memory_calls", self.memory_calls, MemoryCallRecord))


@dataclass(frozen=True)
class Run:
    name: str
    tool: str
    rows: tuple[Row, ...]
    started: str
    started_from: str
    declared: Mapping[str, Any]
    files: tuple[Mapping[str, str], ...]
    counts: Mapping[str, int] = field(default_factory=dict)  # the reader's own, as printed
    # the outcome column's cells as written, each with its rows (a table read by --failed)
    cells: Mapping[str, int] = field(default_factory=dict)
    # what the summary adds to where the start came from, such as a zone the file left out
    started_note: str | None = None
    # for a start read in the files: whether every time it was taken from was written with a zone
    zoned: bool = False
    # each case's input key (``input:`` and 12 hex characters), for a reader that reads an
    # input: what ``--verdicts`` joins by when a verdict names no case; never the
    # input's text
    inputs: Mapping[str, str] = field(default_factory=dict)
    # what a pull did, when the run was pulled from a service's API and read from the raw copy
    # it saved: the address, the raw copy's folder, what it holds
    pull: Mapping[str, Any] | None = None
    # what the reader found that the summary says before a user acts on the run and that is
    # not one of its counts: each a name and whether it holds, or the facts its sentence states
    noted: Mapping[str, Any] = field(default_factory=dict)
    # what the reader found beside each row for the classifier, in the rows' order: whether the
    # agent's turn limit was found where the row's text cannot show it, and whether the try went
    # on past the error its type was read from. Read only when the rows are classified; never a
    # field of a row, never written. Empty for a reader that finds neither.
    found: tuple[tuple[bool, bool], ...] = ()


def digest_id(text: str) -> str:
    """``sha256:`` and the first 16 hex characters of the SHA-256 of the text's UTF-8 bytes:
    an identity that holds nothing of the text. A text that cannot be encoded as UTF-8 (it
    holds a lone surrogate) is digested over the bytes the surrogate would be written as, which
    leaves every text that can be encoded with the digest it had."""
    return "sha256:" + hashlib.sha256(text.encode("utf-8", "surrogatepass")).hexdigest()[:16]


def in_digest_form(text: str) -> bool:
    """Whether a text reads as a digest Trace writes: ``sha256:`` and 16 hex characters."""
    return _DIGEST.fullmatch(text) is not None


def source_id(text: str) -> str:
    """A conversation's id in its source, in its one written form: the text itself when it is
    printable, at most 80 characters and not itself in the form of a digest, else its digest, the
    empty text's included, so that no two ids are written alike. What this returns is not given
    to it again (``kept_id``). A text that cannot be encoded as UTF-8 (it holds a lone surrogate)
    is not printable, and its digest is taken over the bytes the surrogate would be written as."""
    return digest_id(text) if in_digest_form(text) else kept_id(text)


def kept_id(text: str) -> str:
    """An id as a record holds it: one already written (``source_id``) as it is, and any other
    text that is not printable, or is over 80 characters, as its digest."""
    return text if text and len(text) <= _OWN_ID and text.isprintable() else digest_id(text)


def could_mean(text: str, asked: str) -> bool:
    """Whether the id ``asked`` could mean the conversation whose id in its source is ``text``:
    it is that id as it is written, or as a run imported by an earlier version holds it."""
    return source_id(text) == asked or (text == asked and in_digest_form(text))


def case_id(text: str) -> str:
    """A case in its one written form, by the rule of ``source_id``. An empty text identifies
    nothing and raises ``ValueError``."""
    if text == "":
        raise ValueError("an empty text is not a case")
    return source_id(text)


# ---------- a stored span: whose it is, what it is, and its name ----------

#: A simulated user's turn: a span of this name carrying one of the markers as the boolean true.
#: ``demo.simulated_user`` is the older marker.
CUSTOMER_TURN = "simulated_user.turn"
CUSTOMER_MARKERS: tuple[str, ...] = ("poisson.simulated_user", "demo.simulated_user")
#: The label of a handoff between agents, and how the name of one opens where it says to whom.
HANDOFF = "handoff"
HANDOFF_TO = "handoff to "
#: The operations of a tool span as Prove stores them: OpenInference's span kind, and the GenAI
#: conventions' operation name, which Prove reads first where a span carries both.
_TOOL_OPERATIONS = frozenset({"tool", "execute_tool"})
#: What an error field holds in place of a span's own error text.
SPAN_ERROR = "span_error"
#: The attributes that name a graph node or an agent, in the order they are tried.
_NAMED_BY: tuple[str, ...] = ("graph.node.id", "gen_ai.agent.name", "agent.name")
_NAME_MAX = 80


def _attrs(span: Mapping[str, Any]) -> Mapping[str, Any]:
    attrs = span.get("attrs")
    return attrs if isinstance(attrs, Mapping) else {}


def is_customer_turn(span: Mapping[str, Any]) -> bool:
    """Whether a stored span is a simulated user's turn: named ``simulated_user.turn`` and
    marked with the boolean true. Any other value of the marker, or the marker on a span of
    another name, is not one."""
    if span.get("name") != CUSTOMER_TURN:
        return False
    attrs = _attrs(span)
    return any(attrs.get(marker) is True for marker in CUSTOMER_MARKERS)


def agent_spans(spans: Sequence[Mapping[str, Any]]) -> Sequence[Mapping[str, Any]]:
    """The spans that are not a simulated user's, in the order given: each turn of a simulated
    user and every span below it is left out. A conversation with no such turn comes back as it
    was given."""
    theirs = {span.get("span_id") for span in spans if is_customer_turn(span)}
    if not theirs:
        return spans
    below: dict[Any, list[Any]] = {}
    for span in spans:
        below.setdefault(span.get("parent_id"), []).append(span.get("span_id"))
    reach = list(theirs)
    while reach:
        for child in below.get(reach.pop(), ()):
            if child not in theirs:
                theirs.add(child)
                reach.append(child)
    return [span for span in spans if span.get("span_id") not in theirs]


def handoff_named(name: Any) -> bool:
    """Whether a name is a handoff's: ``handoff``, or ``handoff to`` and the agent handed to."""
    return isinstance(name, str) and (name == HANDOFF or name.startswith(HANDOFF_TO))


def handoff_agent(name: str) -> str:
    """The agent a handoff's name says was handed to; empty where it names none."""
    return name.removeprefix(HANDOFF_TO).strip() if name.startswith(HANDOFF_TO) else ""


def is_handoff(span: Mapping[str, Any], *, named: bool | None = None) -> bool:
    """Whether a stored span is a handoff between agents, the one rule both readers keep: a
    ``tool`` span whose operation is OpenInference's ``tool`` or the GenAI conventions'
    ``execute_tool``, that names no tool (no ``tool.name`` that is text), and whose name is a
    handoff's (``handoff_named``), as OpenInference's OpenAI Agents instrumentation writes one.
    Prove stores a tool span under its ``gen_ai.tool.name`` where it has one, so that is the name
    read. ``named`` stands for the name, for a reader that does not store it as written. Nothing
    of its content is read."""
    return (
        span.get("kind") == "tool"
        and span.get("operation") in _TOOL_OPERATIONS
        and not isinstance(_attrs(span).get("tool.name"), str)
        and (handoff_named(span.get("name")) if named is None else named)
    )


def source_name(value: Any) -> str | None:
    """A name read from a source, as ``written_name`` writes it and by the rule of ``source_id``:
    ``written_name`` itself leaves a name already written as it is, since a stored span holds
    such names."""
    if isinstance(value, str) and in_digest_form(value):
        return digest_id(value)
    return written_name(value)


def written_name(value: Any) -> str | None:
    """A name as it is printed: text that is printable, at most 80 characters and has no space
    at either end, as written; any other text as its digest. None for a value that is not text
    or is blank, a value a sweep cut among them. A name that cannot be encoded as UTF-8 (it
    holds a lone surrogate) is not printable, and its digest is taken over the bytes the
    surrogate would be written as, as ``source_id`` takes it: for any other name those are its
    UTF-8 bytes."""
    if not isinstance(value, str) or not value.strip():
        return None
    if value.isprintable() and len(value) <= _NAME_MAX and value == value.strip():
        return value
    return "sha256:" + hashlib.sha256(value.encode("utf-8", "surrogatepass")).hexdigest()[:16]


def tool_name(span: Mapping[str, Any]) -> str | None:
    """The name a ``tool`` span that is no handoff gives its tool: its ``tool.name``, else its
    own name as stored. Prove stores a tool span under its tool's name: the name given to
    ``record()``, or on an imported span its ``gen_ai.tool.name``, which is then not in its
    attributes, whatever its operation. None for any other span, and for a tool span whose
    names are blank."""
    if span.get("kind") != "tool" or is_handoff(span):
        return None
    found = written_name(_attrs(span).get("tool.name"))
    if found is None:
        found = written_name(span.get("name"))
    return found


def own_name(span: Mapping[str, Any]) -> str | None:
    """A stored span's own name, the first of these that gives one, as ``written_name`` writes
    it: its step name; its tool's name; its ``graph.node.id``, ``gen_ai.agent.name`` or
    ``agent.name``. None when it has none."""
    found = written_name(span.get("step_name"))
    if found is not None:
        return found
    found = tool_name(span)
    if found is not None:
        return found
    attrs = _attrs(span)
    for key in _NAMED_BY:
        found = written_name(attrs.get(key))
        if found is not None:
            return found
    return None
