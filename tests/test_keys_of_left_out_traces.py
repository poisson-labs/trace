"""A key that only left-out traces carry: the refusal says that they were left out, and why.

A trace with two spans that have no parent is left out, and so are spans whose parents form a
loop. Where every span that carries the key of ``--episode-from`` or ``--outcome-from`` was left
out so, the files do carry the key, and the import has nothing to read it from.

- LK-1: the key of a conversation, carried only by traces with several roots, alone or beside a
  trace that is read.
- LK-2: the key of an outcome, the same.
- LK-3: carried by a span of a loop, or by both kinds of left-out span.
- LK-4: a key one read trace carries refuses nothing, and a key no span carries is said to be
  carried by none, as before.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from otel_support import (
    MS,
    batch,
    conversation,
    counts,
    imported,
    nothing_written,
    otel_argv,
    refused,
    request,
    sid,
    span,
    tid,
    write_json,
)
from signals_support import run_import

RUN = "r"
T0 = 1_780_000_000_000 * MS
KEY = "session.id"
OUTCOME = "eval.outcome"


def _two_roots(n: int = 1) -> list[dict[str, Any]]:
    return [span(tid(n), sid(n, k), f"root {k}", T0, T0 + k * MS,
                 attrs={"case.id": f"c{n:02d}", KEY: "chat", OUTCOME: "pass"}) for k in (1, 2)]


def _with_a_loop(n: int = 2) -> list[dict[str, Any]]:
    """A conversation that is read, and beside its spans two that are each other's parent and
    alone carry the keys."""
    held = {KEY: "chat", OUTCOME: "pass"}
    return conversation(n, "c02", outcome=None).spans + [
        span(tid(n), sid(n, 8), "x", T0, T0 + MS, parent=sid(n, 9), attrs=held),
        span(tid(n), sid(n, 9), "y", T0, T0 + MS, parent=sid(n, 8), attrs=held)]


def _said(tmp_path: Path, spans: list[dict[str, Any]], **declared: Any) -> str:
    path = write_json(tmp_path / "t.json", request(batch(spans)))
    extra = ("--failed", "fail") if "outcome" in declared else ()
    line = refused(run_import(otel_argv(path, tmp_path / "s", RUN, *extra, **declared)))
    assert nothing_written(tmp_path / "s")
    return line.removeprefix("error: ")


BESIDE = pytest.mark.parametrize("beside", [False, True], ids=["alone", "beside a trace that is read"])


@BESIDE
def test_lk_1_a_conversation_s_key_on_traces_with_several_roots(tmp_path: Path, beside: bool) -> None:
    spans = _two_roots() + (conversation(2, "c02").spans if beside else [])
    assert _said(tmp_path, spans, episode=f"attr:{KEY}") == (
        f"the traces that carry {KEY} have several roots and were left out, so --episode-from attr:{KEY} finds no "
        "conversation")


@BESIDE
def test_lk_2_an_outcome_s_key_on_traces_with_several_roots(tmp_path: Path, beside: bool) -> None:
    spans = _two_roots() + (conversation(2, "c02", outcome=None).spans if beside else [])
    assert _said(tmp_path, spans, outcome=f"attr:{OUTCOME}") == (
        f"the traces that carry {OUTCOME} have several roots and were left out, so --outcome-from attr:{OUTCOME} "
        "reads no outcome")


def test_lk_3_a_key_on_spans_of_a_loop(tmp_path: Path) -> None:
    why = "the spans that carry {} have parents that form a loop and were left out, so "
    assert _said(tmp_path, _with_a_loop(), episode=f"attr:{KEY}") == (
        why.format(KEY) + f"--episode-from attr:{KEY} finds no conversation")
    assert _said(tmp_path, _with_a_loop(), outcome=f"attr:{OUTCOME}") == (
        why.format(OUTCOME) + f"--outcome-from attr:{OUTCOME} reads no outcome")


def test_lk_3_a_key_on_both_kinds_of_left_out_span(tmp_path: Path) -> None:
    assert _said(tmp_path, _two_roots() + _with_a_loop(), outcome=f"attr:{OUTCOME}") == (
        f"the spans that carry {OUTCOME} were left out, for a trace with several roots or for parents that form a "
        f"loop, so --outcome-from attr:{OUTCOME} reads no outcome")


def test_lk_4_a_key_a_read_trace_carries_refuses_nothing(tmp_path: Path) -> None:
    path = write_json(tmp_path / "t.json", request(batch(
        _two_roots() + conversation(2, "c02", every_span={KEY: "other"}).spans)))
    data = imported(otel_argv(path, tmp_path / "s", RUN, "--failed", "fail", episode=f"attr:{KEY}",
                              outcome=f"attr:{OUTCOME}"))
    assert data["rows"] == 1 and counts(data)["several roots"] == 1


def test_lk_4_a_key_no_span_carries_is_carried_by_none(tmp_path: Path) -> None:
    assert _said(tmp_path, _two_roots(), episode="attr:chat.id") == (
        "no span of the files carries chat.id, so --episode-from attr:chat.id finds no conversation")
    assert _said(tmp_path, conversation(2, "c02").spans, outcome="attr:chat.end") == (
        "no span of the files carries chat.end, so --outcome-from attr:chat.end reads no outcome")
