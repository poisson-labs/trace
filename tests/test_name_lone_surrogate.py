"""A tool or step name that holds a lone surrogate is written as its digest.

A name that is not printable is written as ``sha256:`` and 16 hex digits. Text holding half of
a surrogate pair is not printable and has no UTF-8 bytes, so its digest is taken over the bytes
the surrogate would be written as, which is how a conversation's id is written. Prove's store
holds such a name as JSON writes it (``"\\ud800abc"``), and ``fix-check`` and ``changes``, which
read every span's name, ended in an unexpected failure on a run that held one."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

import pytest
from look_support import trace
from poisson_prove import trace as prove_trace
from poisson_prove.store import EpisodeRecord, RunManifest, Store, config_hash

from poisson_trace.ingest import rows
from poisson_trace.ingest.prove import read_rows

T0 = 1_780_000_000_000_000_000
#: Names with half a surrogate pair: at the start, at the end, alone, and a low half.
LONE = ["\ud800abc", "abc\udbff", "\ud800", "a\udc00b"]
VERBS = {
    "fix-check": ["--inputs", "all", "--max-mde", "0.2"],
    "changes": [],
}


def _digest(name: str) -> str:
    return "sha256:" + hashlib.sha256(name.encode("utf-8", "surrogatepass")).hexdigest()[:16]


def _write(root: Path, run: str, span: dict[str, Any]) -> None:
    store = Store(root)
    config = {"case": "c1"}
    store.create_run(RunManifest(run_id=run, target_id="agent", t_unit="steps", run_salt="t",
                                 axis_types={"case": "categorical"}, backend="test", environment={},
                                 created_at="2026-09-05T18:54:07Z"))
    held = {"span_id": "s1", "parent_id": None, "start_ns": T0, "end_ns": T0 + 5, **span}
    store.append(run, [
        EpisodeRecord(run_id=run, config_hash=config_hash(config), config=config, seed=i, replicate_index=i,
                      outcome="solved" if i < 3 else "unsolved", t=1.0, horizon=1.0, confidence=None,
                      meta={"trace": {"schema": prove_trace.SCHEMA, "spans": [held]}},
                      error=None, wall_time=1.0, backend_meta={})
        for i in range(6)
    ])
    store.mark_complete(run)


@pytest.mark.parametrize("name", LONE, ids=ascii)
def test_a_name_with_a_lone_surrogate_is_written_as_its_digest(name: str) -> None:
    written = rows.written_name(name)
    assert written == _digest(name)
    # the digest of the bytes the surrogate would be written as, as a conversation's id is
    assert written == rows.source_id(name)


def test_two_such_names_are_two_digests() -> None:
    assert len({rows.written_name(name) for name in LONE}) == len(LONE)


@pytest.mark.parametrize("name", ["lookup", "a b", "naïve", "名前"])
def test_a_printable_name_is_written_as_it_is(name: str) -> None:
    assert rows.written_name(name) == name


@pytest.mark.parametrize("name", ["line\nbreak", " padded", "x" * 81])
def test_any_other_unprintable_name_keeps_the_digest_it_had(name: str) -> None:
    assert rows.written_name(name) == "sha256:" + hashlib.sha256(name.encode("utf-8")).hexdigest()[:16]


@pytest.mark.parametrize("verb", list(VERBS))
@pytest.mark.parametrize("span", [
    {"kind": "tool", "name": LONE[0]},
    {"kind": "tool", "name": "t", "attrs": {"tool.name": LONE[0]}},
], ids=["a tool's name", "tool.name"])
def test_a_counting_verb_reads_a_run_that_holds_such_a_name(tmp_path: Path, span: dict[str, Any], verb: str) -> None:
    for run in ("a", "b"):
        _write(tmp_path / "s", run, span)
    ran = trace([verb, "a", "b", "--store", tmp_path / "s", "--event", "unsolved", *VERBS[verb], "--json"])
    assert ran.code == 0, ran.text
    assert "UnicodeEncodeError" not in ran.text and "unexpected failure" not in ran.text
    assert ran.json()["verdict"]


@pytest.mark.parametrize("span", [
    {"kind": "agent", "name": "a", "step_name": LONE[0]},
    {"kind": "agent", "name": "a", "attrs": {"gen_ai.agent.name": LONE[0]}},
], ids=["a step name", "an agent's name"])
def test_where_by_step_reads_a_run_that_holds_such_a_name(tmp_path: Path, span: dict[str, Any]) -> None:
    _write(tmp_path / "s", "a", span)
    ran = trace(["where", "a", "--store", tmp_path / "s", "--event", "unsolved", "--by", "step", "--json"])
    assert ran.code == 0, ran.text
    assert "UnicodeEncodeError" not in ran.text and "unexpected failure" not in ran.text
    assert rows.own_name(span) == _digest(LONE[0])


def test_the_tool_call_of_such_a_span_is_named_by_the_digest(tmp_path: Path) -> None:
    _write(tmp_path / "s", "a", {"kind": "tool", "name": LONE[0]})
    for row in read_rows(tmp_path / "s", "a", failed=("unsolved",)):
        assert [call.name for call in row.tool_calls] == [_digest(LONE[0])]
