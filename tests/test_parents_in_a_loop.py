"""Spans that are their own ancestor are left out, and the import says so.

A span may name itself as its parent, or two name each other. No such span has a place in a
conversation, and Prove keeps none. Read as the spans of a conversation that never ended, they made
a row with no steps and no service.

- LP-1: a trace of nothing but a loop makes no conversation: the import is refused, naming the
  trace, however the case and the outcome are read.
- LP-2: beside a trace that is read, the loop's trace makes no row and no count of a conversation
  that never ended; the summary says how many spans were left out and of which trace.
- LP-3: a loop in a trace that has a root changes nothing of the row but the spans that are in it.
- LP-4: spans that hang under a loop are kept, as those of a parent that is not in the files are.
- LP-5: of more than three such traces, the line names three.
- LP-6: with a trace of several roots and one of a loop, and no other, the refusal says both.
- LP-7: files with no loop say nothing of one.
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
    rows,
    sid,
    span,
    stored_spans,
    summary,
    tid,
    write_json,
)
from signals_support import run_import

RUN = "r"
T0 = 1_780_000_000_000 * MS
SERVICE = {"service.name": "app", "service.version": "1.0.0"}


def _loop(n: int, size: int, first: int = 1) -> list[dict[str, Any]]:
    """``size`` spans of trace ``n``, each the parent of the one before it and the first of the last."""
    return [span(tid(n), sid(n, first + k), f"s{k}", T0 + k * MS, T0 + (k + 5) * MS,
                 parent=sid(n, first + (k + 1) % size), attrs={"case.id": "c01"}) for k in range(size)]


def _write(tmp_path: Path, *spans: dict[str, Any]) -> Path:
    return write_json(tmp_path / "t.json", request(batch(list(spans), SERVICE)))


@pytest.mark.parametrize("extra", [(), ("--never-ended", "failed")], ids=["", "never ended is failed"])
@pytest.mark.parametrize("case", ["attr:case.id", "none"])
@pytest.mark.parametrize("size", [1, 2, 3])
def test_lp_1_a_trace_of_a_loop_alone_is_refused(tmp_path: Path, size: int, case: str, extra: tuple[str, ...]) -> None:
    path = _write(tmp_path, *_loop(1, size))
    got = run_import(otel_argv(path, tmp_path / "s", RUN, *extra, case=case))
    assert refused(got) == (f"error: the spans' parents form a loop in trace {tid(1)}, so no conversation can be read "
                            "and there is no run to write")
    assert "dropping" not in got.err
    assert nothing_written(tmp_path / "s")


@pytest.mark.parametrize("case", ["attr:case.id", "none"])
def test_lp_2_beside_a_trace_that_is_read_it_makes_no_row(tmp_path: Path, case: str) -> None:
    path = _write(tmp_path, *_loop(1, 2), *conversation(2, "c02").spans)
    argv = otel_argv(path, tmp_path / "s", RUN, "--never-ended", "failed", case=case)
    result, text = summary(argv)
    (row,) = rows(tmp_path / "s", RUN)
    assert row["meta"]["trace_signals"]["service_name"] == "app"
    assert "dropping" not in result.err
    assert f"The parents of 2 spans form a loop, in trace {tid(1)}; those spans are left out." in text
    data = imported(otel_argv(path, tmp_path / "t", RUN, "--never-ended", "failed", case=case))
    got = counts(data)
    assert (got["conversations"], got["never ended"], got["spans Prove dropped"], got["traces"]) == (1, 0, 2, 2)


def test_lp_3_a_loop_in_a_trace_with_a_root_changes_nothing_else_of_its_row(tmp_path: Path) -> None:
    good = conversation(1, "c01").spans
    imported(otel_argv(_write(tmp_path / "a", *good), tmp_path / "s", RUN))
    data = imported(otel_argv(_write(tmp_path / "b", *good, *_loop(1, 2, first=8)), tmp_path / "t", RUN))
    assert counts(data)["spans Prove dropped"] == 2
    (one,), (two,) = rows(tmp_path / "s", RUN), rows(tmp_path / "t", RUN)
    assert two["meta"]["trace_signals"] == one["meta"]["trace_signals"]
    assert [s["span_id"] for s in stored_spans(two)] == [s["span_id"] for s in stored_spans(one)]


def test_lp_4_spans_under_a_loop_are_kept(tmp_path: Path) -> None:
    good = conversation(1, "c01").spans
    under = span(tid(1), sid(1, 7), "under", T0, T0 + MS, parent=sid(1, 8))
    imported(otel_argv(_write(tmp_path, *good, *_loop(1, 2, first=8), under), tmp_path / "s", RUN))
    (row,) = rows(tmp_path / "s", RUN)
    held = {s["span_id"] for s in stored_spans(row)}
    assert sid(1, 7) in held and not held & {sid(1, 8), sid(1, 9)}


def test_lp_5_three_traces_are_named_and_the_rest_counted(tmp_path: Path) -> None:
    for many, said in ((2, f"{tid(1)} and {tid(2)}"), (3, f"{tid(1)}, {tid(2)} and {tid(3)}"),
                       (5, f"{tid(1)}, {tid(2)}, {tid(3)} and 2 more")):
        path = _write(tmp_path, *(s for n in range(1, many + 1) for s in _loop(n, 1)))
        line = refused(run_import(otel_argv(path, tmp_path / "s", RUN)))
        assert f"form a loop in traces {said}, so no conversation" in line, line


def test_lp_6_a_loop_and_a_trace_of_several_roots(tmp_path: Path) -> None:
    roots = [span(tid(2), sid(2, k), f"root {k}", T0, T0 + MS, attrs={"case.id": "c02"}) for k in (1, 2)]
    line = refused(run_import(otel_argv(_write(tmp_path, *_loop(1, 2), *roots), tmp_path / "s", RUN)))
    assert f"form a loop in trace {tid(1)}; the other traces have several roots, so no conversation" in line, line


def test_lp_7_files_with_no_loop_say_nothing_of_one(tmp_path: Path) -> None:
    _, text = summary(otel_argv(_write(tmp_path, *conversation(1, "c01").spans), tmp_path / "s", RUN))
    assert "form a loop" not in text
