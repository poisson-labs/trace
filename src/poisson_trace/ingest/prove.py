"""A stored run as normalised rows: the Prove reader.

A run Trace imported comes back from each record's ``meta["trace_signals"]`` exactly as the
writer put it there. A run Prove swept is read from Prove's own columns and its trace: the case
is the condition's hash, as every verb pairs; the repeat is the replicate; the result is
``fail`` when the outcome is one of the words given as failures, ``censored`` for an errored
row, else ``pass``; the time is the ``wall_time`` column; steps and the horizon are ``t`` and
``horizon``; a cost is read only from ``meta["cost_usd"]``, a finite number from zero or a plain
decimal written as text. Nothing is read from a span's content.

A simulated user's turns and the spans below them are not the conversation's. Of the spans that
remain: tokens are summed from their ``in`` and ``out``, and where Prove recorded no count of a
side on an ``llm`` span, from the OpenInference count its attributes carry
(``llm.token_count.prompt`` and ``.completion``); the total is the two sides added when both
are read; the LLM calls are the ``llm`` spans; the tool calls are the ``tool`` spans that are
not a handoff between agents, each named by its ``tool.name``, else by its span's name; the
memory calls are the spans whose stored operation is one of the GenAI conventions' seven. Error
fields are set only on a failed or errored try: the type is the last line's class of a
traceback, else the fixed word ``span_error`` when a span failed, and the span kind is the kind
of the step it failed at, ``agent`` for a handoff: the last leaf span that ended in error, else
the failing span whose error text is read. No field of a row holds a span's error text: a
tool call's and a span record's error is ``span_error`` too.

The try's ending is its last leaf span in start order, then span id, and that span's ancestors.
The failing span whose error text is read is the last on the ending, else the first. When no
traceback names a class and that span is not on the ending, the try went on past the error, and
the error does not make it a crash.

A failed or errored try of a run Prove swept takes its kind from the first of these that gives
one: the kind its rollout recorded itself (``failure_kind`` in a ``poisson.trace-signals/1``
record with no ``case``, one of the 13 kinds; nothing else of that record is read); the kind a
run Break made records (``failure.kind`` of a ``poisson_break.run/1`` record, by the team's
``[taxonomy.labels]``, else ``BREAK_KINDS``); Prove's own word ``timeout`` short of the step
cap; the team's ``[[taxonomy.rules]]``, the first that matches in the order written; the
built-in rules that find a cause (these two read the failing span's error text, which is then
dropped); the kind its outcome label names (the team's ``[taxonomy.labels]``, else
``LABEL_KINDS``), never on a Break row, whose outcome says only ``ok`` or ``failed``;
``wrong_answer`` for a graded try; else ``unclassified_error``. Every try, failed or not, is
held to the team's ``[signals.budgets]`` by what it records: its wall time, its total tokens,
and its ``cost_usd``. An imported run's rows are not classified again.

Reading writes nothing, and goes through the writer's ``stored``, so that the writer stays the
one module under ``ingest/`` that imports ``poisson_prove``. This is not an import tool:
``cli.READERS`` does not name it.
"""

from __future__ import annotations

import math
import re
from collections.abc import Mapping, Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any

from poisson_trace.ingest.rows import (
    FAILURE_KINDS,
    MEMORY_OPERATIONS,
    SPAN_ERROR,
    MemoryCallRecord,
    Row,
    SpanRecord,
    ToolCallRecord,
    agent_spans,
    finite,
    is_handoff,
    tool_name,
)
from poisson_trace.ingest.taxonomy import BREAK_KINDS, LABEL_KINDS, Budgets, Rule, classify
from poisson_trace.ingest.writer import RECORD_SCHEMA, stored

#: The class a traceback's last line names, ``package.module.Error: message`` or the class alone.
CLASS = re.compile(r"^([A-Za-z_][\w.]*)(?::|$)")
#: Prove's own error for a harness failure: a prefix, not a class.
INFRA = "infra:"
#: Prove's outcome word for a try its executor stopped at its time or step cap: read as the
#: source's own ``timeout`` when the try did not reach its step cap.
TIMEOUT_WORD = "timeout"
#: The OpenInference token counts of a span, read for a side Prove recorded no count of.
TOKEN_ATTRS = {"in": "llm.token_count.prompt", "out": "llm.token_count.completion"}
#: The attributes a span's total of tokens is written under: Prove keeps them as written.
TOTAL_ATTRS = ("llm.token_count.total", "llm.usage.total_tokens", "gen_ai.usage.total_tokens")
#: A cost written as text: a plain decimal, no sign, no exponent, no spaces.
DECIMAL = re.compile(r"(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)")
#: The longest cost text read.
DECIMAL_CHARS = 32
#: The record a run Break made keeps under ``meta["poisson_break"]``, and the one number of it
#: whose failure kind is read.
BREAK = "poisson_break"
BREAK_SCHEMA = "poisson_break.run/"
BREAK_READ = "poisson_break.run/1"


def _num(x: Any) -> float | None:
    if x is None or isinstance(x, bool):
        return None
    try:
        value = float(x)
    except (TypeError, ValueError, OverflowError):
        # an integer too large to be a float is no number
        return None
    return None if math.isnan(value) else value


def _count(x: Any) -> int | None:
    """A stored float that is a whole number, as the count it is; None otherwise."""
    value = _num(x)
    if value is None or not value.is_integer() or value < 0:
        return None
    return int(value)


def _spans(meta: Any) -> list[dict[str, Any]]:
    """The stored spans, in the order of their start then their id."""
    trace = meta.get("trace") if isinstance(meta, Mapping) else None
    spans = trace.get("spans") if isinstance(trace, Mapping) else None
    if not isinstance(spans, list):
        return []
    held = [dict(s) for s in spans if isinstance(s, Mapping)]
    return sorted(held, key=lambda s: (_ns(s.get("start_ns")) or 0, str(s.get("span_id"))))


def _ns(x: Any) -> float | None:
    """A stored time, in nanoseconds; None for one that is not a number, such as text."""
    if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x):
        return None
    return x


def _tokens(span: Mapping[str, Any], side: str) -> int | None:
    tokens = span.get("tokens")
    if not isinstance(tokens, Mapping):
        return None
    return _count(tokens.get(side))


def _row_tokens(span: Mapping[str, Any], side: str) -> int | None:
    """A side of a span's tokens as the row reads them: Prove's own count; else the
    OpenInference count in its attributes when that is a whole number from zero that a float
    can hold. Only the spans ``_usage`` reads counts from are asked."""
    own = _tokens(span, side)
    if own is not None:
        return own
    attrs = span.get("attrs")
    return _attr_count(attrs.get(TOKEN_ATTRS[side]) if isinstance(attrs, Mapping) else None)


def _row_total(span: Mapping[str, Any]) -> int | None:
    """The total of a span's tokens it records itself, under the first of ``TOTAL_ATTRS`` it
    carries."""
    attrs = span.get("attrs")
    if not isinstance(attrs, Mapping):
        return None
    for key in TOTAL_ATTRS:
        if attrs.get(key) is not None:
            return _attr_count(attrs[key])
    return None


def _attr_count(value: Any) -> int | None:
    """An attribute's value as a count: a whole number from zero that a float can hold."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if value >= 0 and finite(value) is not None else None
    if isinstance(value, float) and math.isfinite(value) and value.is_integer() and value >= 0:
        return int(value)
    return None


def _model_calls(
    spans: Sequence[Mapping[str, Any]],
) -> tuple[list[Mapping[str, Any]], dict[str, list[Mapping[str, Any]]]]:
    """The model calls, the ``llm`` spans with no ``llm`` span under them, in the order given;
    and each ``llm`` span's ``llm`` ancestors, the nearest first."""
    by_id = {str(span.get("span_id")): span for span in spans}
    above: dict[str, list[Mapping[str, Any]]] = {}
    for span in spans:
        if span.get("kind") != "llm":
            continue
        chain: list[Mapping[str, Any]] = []
        seen = {str(span.get("span_id"))}
        at = span.get("parent_id")
        while at is not None and str(at) in by_id and str(at) not in seen:
            seen.add(str(at))
            parent = by_id[str(at)]
            if parent.get("kind") == "llm":
                chain.append(parent)
            at = parent.get("parent_id")
        above[str(span.get("span_id"))] = chain
    over = {str(a.get("span_id")) for chain in above.values() for a in chain}
    calls = [s for s in spans if s.get("kind") == "llm" and str(s.get("span_id")) not in over]
    return calls, above


def _usage(
    spans: Sequence[Mapping[str, Any]],
) -> tuple[int | None, int | None, int | None, int]:
    """Tokens in, out and in all, and the number of model calls, as ``import otel`` reads them:
    summed over the model calls, each call's own counts or those of its nearest ``llm``
    ancestor, each span's counted once; else the roots' own. A side is known only when every
    span read for counts recorded it, and the total only when every such span has one: its
    own, or its two sides added. What a span did not record is never read as zero."""
    calls, above = _model_calls(spans)
    ids = {str(span.get("span_id")) for span in spans}

    def counts(span: Mapping[str, Any]) -> tuple[int | None, int | None, int | None]:
        return _row_tokens(span, "in"), _row_tokens(span, "out"), _row_total(span)

    taken: set[str] = set()
    held: list[tuple[int | None, int | None, int | None]] = []
    for call in calls:
        for holder in (call, *above[str(call.get("span_id"))]):
            found = counts(holder)
            if found != (None, None, None):
                if str(holder.get("span_id")) not in taken:
                    taken.add(str(holder.get("span_id")))
                    held.append(found)
                break
    if not held:
        roots = [s for s in spans if s.get("parent_id") is None or str(s["parent_id"]) not in ids]
        held = [found for found in map(counts, roots) if found != (None, None, None)]
    if not held:
        return None, None, None, len(calls)
    ins = [found[0] for found in held]
    outs = [found[1] for found in held]
    totals = [
        found[2] if found[2] is not None
        else None if found[0] is None or found[1] is None
        else found[0] + found[1]
        for found in held
    ]
    return _known(ins), _known(outs), _known(totals), len(calls)


def _known(counts: Sequence[int | None]) -> int | None:
    """The sum of the counts, when every one is known."""
    return None if None in counts else sum(n for n in counts if n is not None)


def _cost(meta: Mapping[str, Any]) -> float | None:
    """``meta["cost_usd"]``: a finite number from zero, or a plain decimal of at most 32
    characters written as text; anything else is no cost."""
    cost = meta.get("cost_usd")
    if isinstance(cost, (int, float)) and not isinstance(cost, bool):
        value = finite(cost)
        return value if value is not None and value >= 0 else None
    if isinstance(cost, str) and len(cost) <= DECIMAL_CHARS and DECIMAL.fullmatch(cost):
        return float(cost)
    return None


def _break_word(meta: Mapping[str, Any]) -> tuple[bool, str | None]:
    """Whether the row is one Break made (its ``poisson_break`` a mapping whose ``schema``
    starts ``poisson_break.run/``), and the failure kind it records when that record is
    ``poisson_break.run/1``."""
    record = meta.get(BREAK)
    if not isinstance(record, Mapping):
        return False, None
    schema = record.get("schema")
    if not isinstance(schema, str) or not schema.startswith(BREAK_SCHEMA):
        return False, None
    failure = record.get("failure")
    if schema != BREAK_READ or not isinstance(failure, Mapping):
        return True, None
    word = failure.get("kind")
    return True, word if isinstance(word, str) else None


def _ending(spans: Sequence[Mapping[str, Any]]) -> set[str]:
    """The ids of the try's ending: its last leaf span in start order, then span id, and that
    span's ancestors. ``spans`` are in that order."""
    by_id = {str(s.get("span_id")): s for s in spans}
    parents = {_str(s.get("parent_id")) for s in spans}
    leaves = [s for s in spans if str(s.get("span_id")) not in parents]
    if not leaves:
        return set()
    out: set[str] = set()
    at: str | None = str(leaves[-1].get("span_id"))
    while at is not None and at in by_id and at not in out:
        out.add(at)
        at = _str(by_id[at].get("parent_id"))
    return out


def _span_records(spans: Sequence[Mapping[str, Any]]) -> tuple[SpanRecord, ...]:
    """The stored spans as records, but for a span a record cannot hold: one whose kind is not
    one of Prove's, whose id is empty, whose times are not numbers or that ends before it
    starts. Such a span is still counted wherever the row's own signals count it."""
    return tuple(record for record in map(_span_record, spans) if record is not None)


def _span_record(span: Mapping[str, Any]) -> SpanRecord | None:
    try:
        return _checked_span_record(span)
    except (TypeError, ValueError):
        return None


def _checked_span_record(span: Mapping[str, Any]) -> SpanRecord:
    ins, outs = _tokens(span, "in"), _tokens(span, "out")
    total = None if ins is None and outs is None else (ins or 0) + (outs or 0)
    return SpanRecord(
        span_id=str(span.get("span_id")),
        parent_id=_str(span.get("parent_id")),
        kind=str(span.get("kind")),
        name=str(span.get("name") or ""),
        start_ns=int(span.get("start_ns") or 0),
        end_ns=None if span.get("end_ns") is None else int(span["end_ns"]),
        tokens=total,
        input_tokens=ins,
        output_tokens=outs,
        error=SPAN_ERROR if span.get("error") else _str(span.get("error")),
        code=_str(span.get("code")),
        operation=_str(span.get("operation")),
        step_name=_str(span.get("step_name")),
        outcome=_str(span.get("outcome")),
        outcome_by=_str(span.get("outcome_by")),
        attempt=_count(span.get("attempt")) or None,
        gate=_str(span.get("gate")),
        truncated=_str(span.get("truncated")),
        bytes_original=_count(span.get("bytes_original")),
    )


def _str(x: Any) -> str | None:
    return None if x is None else str(x)


def _duration(span: Mapping[str, Any]) -> float | None:
    """How long a stored span took, in seconds; None with no end, or a time that is no number."""
    start, end = _ns(span.get("start_ns")), _ns(span.get("end_ns"))
    return None if end is None or start is None else max(0.0, (end - start) / 1e9)


def _tool_call(span: Mapping[str, Any]) -> ToolCallRecord:
    failed = bool(span.get("error"))
    name = tool_name(span)
    if name is None:
        # a tool span with a blank name, or one of only spaces, and no tool.name is still a call:
        # named by the word the OpenTelemetry reader names a tool call with no name by
        name = str(span.get("name") or "").strip() or "tool"
    return ToolCallRecord(
        name=name,
        status="error" if failed else "ok",
        duration_s=_duration(span),
        error_type=SPAN_ERROR if failed else None,
        attempt=_count(span.get("attempt")) or 1,
    )


def _memory_call(span: Mapping[str, Any]) -> MemoryCallRecord:
    failed = bool(span.get("error"))
    return MemoryCallRecord(
        operation=str(span["operation"]),
        status="error" if failed else "ok",
        duration_s=_duration(span),
        error_type=SPAN_ERROR if failed else None,
    )


def _class_of(error: str | None) -> str | None:
    """The class the last line of a traceback names; None for an error that is no traceback,
    or that is Prove's own ``infra:`` word."""
    if error is None:
        return None
    lines = [line for line in error.strip().splitlines() if line.strip()]
    if len(lines) < 2:
        return None
    last = lines[-1].strip()
    if last.startswith(INFRA):
        return None
    found = CLASS.match(last)
    return found.group(1) if found else None


def _span_kind(span: Mapping[str, Any]) -> str:
    """The kind of step a failing span is: its own, or ``agent`` for a handoff between agents,
    which is a step of the agent handing off and no tool call."""
    return "agent" if is_handoff(span) else str(span["kind"])


def _swept(
    record: Mapping[str, Any], failed: Sequence[str], own: Any = None, by_break: Any = None
) -> tuple[Row, bool]:
    """A row of a run Prove swept, from its columns and its trace, as the classification reads
    it, and whether the try went on past the error its type was read from. Its error type is
    the failing span's error text where no traceback names a class, which ``_shown`` drops once
    the kind is decided. ``own`` is the kind its rollout recorded itself, if any: kept on a
    failed or errored try when it is one of the 13 kinds, before Prove's own ``timeout``;
    ``by_break`` is the kind its Break record gives, kept after it."""
    meta = record.get("meta") if isinstance(record.get("meta"), Mapping) else {}
    outcome = _str(record.get("outcome"))
    error = _str(record.get("error"))
    every = _spans(meta)
    spans = agent_spans(every)
    failing = [s for s in spans if s.get("error")]
    ending = _ending(spans)
    on_ending = [s for s in failing if str(s.get("span_id")) in ending]
    chosen = on_ending[-1] if on_ending else failing[0] if failing else None
    # the step it failed at: the last leaf that ended in error, else the span whose error is read
    parents = {_str(s.get("parent_id")) for s in spans}
    failed_leaves = [s for s in failing if str(s.get("span_id")) not in parents]
    step = failed_leaves[-1] if failed_leaves else chosen
    tokens_in, tokens_out, tokens, model_calls = _usage(spans)
    attempts = [a for a in (_count(s.get("attempt")) for s in spans) if a is not None]
    steps, horizon = _count(record.get("t")), _count(record.get("horizon"))
    if error is not None:
        result = "censored"
    else:
        result = "fail" if outcome in failed else "pass"
    kind = None
    at_cap = steps is not None and horizon is not None and horizon > 0 and steps >= horizon
    if result in ("fail", "censored") and isinstance(own, str) and own in FAILURE_KINDS:
        kind = own
    elif result in ("fail", "censored") and isinstance(by_break, str):
        kind = by_break
    elif result == "fail" and outcome == TIMEOUT_WORD and not at_cap:
        kind = TIMEOUT_WORD
    error_type = _class_of(error)
    recovered = False
    if error_type is None and chosen is not None:
        error_type = _str(chosen.get("error"))
        recovered = not on_ending
    row = Row(
        str(record["config_hash"]),
        outcome,
        error,
        _num(record.get("confidence")),
        None,
        {},
        repeat=int(record["replicate_index"]),
        result=result,
        failure_kind=kind,
        error_type=error_type,
        error_span_kind=None if step is None else _span_kind(step),
        wall_time_s=_num(record.get("wall_time")),
        input_tokens=tokens_in,
        output_tokens=tokens_out,
        total_tokens=tokens,
        cost_usd=_cost(meta) if isinstance(meta, Mapping) else None,
        steps=steps,
        horizon=horizon,
        llm_calls=model_calls if every else None,
        tool_calls=tuple(
            _tool_call(s) for s in spans if s.get("kind") == "tool" and not is_handoff(s)
        )
        if every
        else None,
        retries=sum(a - 1 for a in attempts) if attempts else None,
        memory_calls=tuple(
            _memory_call(s) for s in spans if s.get("operation") in MEMORY_OPERATIONS
        )
        if every
        else None,
        # every stored span, a simulated user's among them: the records mirror the trace
        span_records=_span_records(every) if every else None,
    )
    return row, recovered


def _shown(row: Row, named: str | None) -> Row:
    """A classified row of a run Prove swept with no span's error text left in it: its error
    type is ``named``, the class its traceback names (read from the stored error, which the row
    holds only the head of), else ``span_error`` where a span's text stood, and both error
    fields are unset unless the try failed or errored."""
    if row.result not in ("fail", "censored"):
        error_type, span_kind = None, None
    else:
        error_type = named if named is not None or row.error_type is None else SPAN_ERROR
        span_kind = row.error_span_kind
    if (error_type, span_kind) == (row.error_type, row.error_span_kind):
        return row
    return replace(row, error_type=error_type, error_span_kind=span_kind)


def _imported(record: Mapping[str, Any], signals: Mapping[str, Any]) -> Row:
    """A row of a run Trace imported, from the record the writer kept."""
    calls = signals.get("tool_calls")
    # a record written before the three keys of where a row came from has none of them, and one
    # written before the six of its service and its memory calls none of those
    ended = signals.get("ended")
    memory = signals.get("memory_calls")
    return Row(
        str(signals["case"]),
        _str(record.get("outcome")),
        _str(record.get("error")),
        signals.get("score"),
        None,
        {},
        repeat=signals.get("repeat"),
        result=signals.get("outcome"),
        failure_kind=signals.get("failure_kind"),
        error_type=signals.get("error_type"),
        error_span_kind=signals.get("error_span_kind"),
        wall_time_s=signals.get("wall_time_s"),
        working_time_s=signals.get("working_time_s"),
        ttft_s=signals.get("ttft_s"),
        input_chars=signals.get("input_chars"),
        output_chars=signals.get("output_chars"),
        input_tokens=signals.get("input_tokens"),
        output_tokens=signals.get("output_tokens"),
        cached_tokens=signals.get("cached_tokens"),
        reasoning_tokens=signals.get("reasoning_tokens"),
        total_tokens=signals.get("total_tokens"),
        cost_usd=signals.get("cost_usd"),
        steps=signals.get("steps"),
        horizon=signals.get("horizon"),
        llm_calls=signals.get("llm_calls"),
        tool_calls=None if calls is None else tuple(ToolCallRecord(**c) for c in calls),
        retries=signals.get("retries"),
        scores=signals.get("scores") or {},
        feedback=signals.get("feedback") or {},
        signals=tuple(signals.get("signals") or ()),
        source_id=_str(signals.get("source_id")),
        started_at=_str(signals.get("started_at")),
        ended=ended if isinstance(ended, bool) else None,
        service_name=_str(signals.get("service_name")),
        service_namespace=_str(signals.get("service_namespace")),
        service_version=_str(signals.get("service_version")),
        deployment_environment=_str(signals.get("deployment_environment")),
        memory_calls=None
        if memory is None
        else tuple(
            MemoryCallRecord(
                c["operation"], c["status"], c.get("duration_s"), c.get("error_type")
            )
            for c in memory
        ),
    )


def exported_jobs(frame: Any) -> list[tuple[str, int]]:
    """Which job each row of a run exported by Poisson Tasks is: the digest of its setting, and
    its seed. In such a run a seed names a job. In any other it names nothing, and no comparison
    reads it."""
    return [
        (str(setting), int(seed))
        for setting, seed in zip(frame["config_hash"], frame["seed"], strict=True)
    ]


def read_rows(
    root: Path,
    run_id: str,
    failed: Sequence[str],
    labels: Mapping[str, str] | None = None,
    rules: Sequence[Rule] = (),
    budgets: Budgets | None = None,
) -> tuple[Row, ...]:
    """The rows of the run ``run_id`` of the store at ``root``, classified. ``failed`` names the
    outcome words that are failures of a run Prove swept; ``labels`` is the team's
    ``[taxonomy.labels]``, which wins over ``LABEL_KINDS``; ``rules`` and ``budgets`` are the
    team's ``[[taxonomy.rules]]`` and ``[signals.budgets]``. An imported run's result, kind and
    signals were decided at the import, and none of the four is read for it."""
    frame = stored(root, run_id)
    named = {**LABEL_KINDS, **(labels or {})}
    breaks = {**BREAK_KINDS, **(labels or {})}
    rows = []
    for record in frame.to_dict("records"):
        meta = record.get("meta")
        signals = meta.get("trace_signals") if isinstance(meta, Mapping) else None
        if not isinstance(signals, Mapping) or signals.get("schema") != RECORD_SCHEMA:
            signals = None
        if signals is not None and "case" in signals:
            # the whole record Trace's own import wrote
            rows.append(_imported(record, signals))
        else:
            # a rollout's own record of that schema carries no case: only its kind is read
            own = None if signals is None else signals.get("failure_kind")
            made_by_break, word = _break_word(meta) if isinstance(meta, Mapping) else (False, None)
            by_break = None if word is None else breaks.get(word)
            row, recovered = _swept(record, tuple(failed), own, by_break)
            # a Break row's outcome says only ok or failed: it names no label
            classified = classify(
                row,
                tuple(rules),
                budgets,
                labels=None if made_by_break else named,
                recovered=recovered,
            )
            rows.append(_shown(classified, _class_of(_str(record.get("error")))))
    return tuple(rows)
