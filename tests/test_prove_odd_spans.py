"""A span of a Prove run that a span record cannot hold does not stop a verb that counts outcomes.

Prove's store writes whatever spans a record's trace holds. The reader builds a checked record
for each stored span and a tool call for each tool span; a span whose kind is not one of Prove's,
whose id is empty, that ends before it starts or whose time is text made ``fix-check`` and
``changes`` end in an unexpected failure. Such a span is left out of the row's span records, a
tool call whose times are not numbers has no duration, and the verbs read the run."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from look_support import trace
from poisson_prove import trace as prove_trace
from poisson_prove.store import EpisodeRecord, RunManifest, Store, config_hash

from poisson_trace.ingest.prove import read_rows

T0 = 1_780_000_000_000_000_000


def _span(**over: Any) -> dict[str, Any]:
    held = {"span_id": "s1", "parent_id": None, "kind": "tool", "name": "lookup", "start_ns": T0, "end_ns": T0 + 5}
    return {**held, **over}


#: One odd span each: what a span record refuses, and a time a duration cannot be taken from.
ODD: dict[str, dict[str, Any]] = {
    "a kind that is not one of Prove's": _span(kind="memory"),
    "an end before its start": _span(end_ns=T0 - 5),
    "an empty id": _span(span_id=""),
    "a start that is text": _span(start_ns=str(T0)),
    "an end that is text": _span(end_ns="soon"),
}
VERBS = {
    "fix-check": ["--inputs", "all", "--max-mde", "0.2"],
    "changes": [],
}


def _write(root: Path, run: str, spans: list[dict[str, Any]], solved: int = 3) -> None:
    store = Store(root)
    config = {"case": "c1"}
    store.create_run(RunManifest(run_id=run, target_id="agent", t_unit="steps", run_salt="t",
                                 axis_types={"case": "categorical"}, backend="test", environment={},
                                 created_at="2026-09-05T18:54:07Z"))
    store.append(run, [
        EpisodeRecord(run_id=run, config_hash=config_hash(config), config=config, seed=i, replicate_index=i,
                      outcome="solved" if i < solved else "unsolved", t=1.0, horizon=1.0, confidence=None,
                      meta={"trace": {"schema": prove_trace.SCHEMA, "spans": [dict(s) for s in spans]}},
                      error=None, wall_time=1.0, backend_meta={})
        for i in range(6)
    ])
    store.mark_complete(run)


def _counted(doc: dict[str, Any]) -> dict[str, Any]:
    return {k: doc[k] for k in ("verdict", "test", "difference", "changed", "inputs") if k in doc}


@pytest.mark.parametrize("verb", list(VERBS))
@pytest.mark.parametrize("odd", list(ODD))
def test_a_counting_verb_reads_a_run_with_an_odd_span(tmp_path: Path, odd: str, verb: str) -> None:
    root = tmp_path / "store"
    for run, spans in (("plain-a", [_span()]), ("plain-b", [_span()]), ("odd-a", [ODD[odd]]), ("odd-b", [ODD[odd]])):
        _write(root, run, spans)
    plain = trace([verb, "plain-a", "plain-b", *VERBS[verb], "--store", root, "--event", "unsolved", "--json"])
    ran = trace([verb, "odd-a", "odd-b", *VERBS[verb], "--store", root, "--event", "unsolved", "--json"])
    assert plain.code in (0, 4), plain.text
    assert ran.code == plain.code, ran.text
    assert "unexpected failure" not in ran.err, ran.err
    # the outcomes are the same, so what was counted is
    assert _counted(ran.json()) == _counted(plain.json())


@pytest.mark.parametrize("odd", ["a kind that is not one of Prove's", "an end before its start", "an empty id"])
def test_a_span_a_record_cannot_hold_is_left_out_of_the_records_alone(tmp_path: Path, odd: str) -> None:
    root = tmp_path / "store"
    good = _span(span_id="s2", name="search", start_ns=T0 + 10, end_ns=T0 + 20)
    _write(root, "r", [ODD[odd], good])
    rows = read_rows(root, "r", failed=("unsolved",))
    assert len(rows) == 6
    for row in rows:
        assert row.span_records is not None
        assert [(s.span_id, s.name) for s in row.span_records] == [("s2", "search")]


def test_a_well_formed_run_keeps_a_record_for_every_span(tmp_path: Path) -> None:
    root = tmp_path / "store"
    spans = [_span(), _span(span_id="s2", name="search", kind="retrieval", start_ns=T0 + 10, end_ns=None)]
    _write(root, "r", spans)
    for row in read_rows(root, "r", failed=("unsolved",)):
        assert row.span_records is not None
        assert [(s.span_id, s.kind, s.start_ns, s.end_ns) for s in row.span_records] == [
            ("s1", "tool", T0, T0 + 5), ("s2", "retrieval", T0 + 10, None)]


@pytest.mark.parametrize("odd", ["a start that is text", "an end that is text"])
def test_a_tool_call_whose_time_is_text_is_a_call_with_no_duration(tmp_path: Path, odd: str) -> None:
    root = tmp_path / "store"
    _write(root, "r", [ODD[odd], _span(span_id="s2", start_ns=T0 + 10, end_ns=T0 + 10 + 2_000_000_000)])
    for row in read_rows(root, "r", failed=("unsolved",)):
        assert row.tool_calls is not None
        assert sorted(((c.name, c.duration_s) for c in row.tool_calls), key=repr) == [("lookup", 2.0), ("lookup", None)]


def test_spans_whose_starts_are_text_and_numbers_are_put_in_one_order(tmp_path: Path) -> None:
    root = tmp_path / "store"
    spans = [_span(span_id="b", start_ns=T0 + 10, end_ns=T0 + 20), _span(span_id="a", start_ns="early", end_ns=None),
             _span(span_id="c", start_ns=T0, end_ns=T0 + 5)]
    _write(root, "r", spans)
    rows = read_rows(root, "r", failed=("unsolved",))
    assert len(rows) == 6 and all(row.tool_calls is not None and len(row.tool_calls) == 3 for row in rows)
