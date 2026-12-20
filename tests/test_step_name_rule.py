"""A step name recorded through Prove is printed by the rule for every ``--by step`` name.

``docs/handover.md``: a name is written as stored when it is printable, at most 80 characters and
has no space at either end, else as ``sha256:`` and 16 hex digits of its digest; a step with no
name of its own takes its parent's; no text in ``result.json`` is longer than 400 characters, and
``handover --check`` refuses a bundle where one is.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest
from poisson_prove.trace import Span, collect, record

from conftest import CELL_A, CELL_B, Row, build_store, compare, run_cli, where

EVENTS = ("fail",)


def _digest(text: str) -> str:
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def _spans(step: str | None, agent: str | None = "Ann") -> list[Span]:
    """A model call recorded under the step name, under an agent's span."""
    with collect() as got:
        with record("agent", "outer", attrs={} if agent is None else {"agent.name": agent}):
            with record("llm", "model", step_name=step):
                pass
    return list(got.trace.spans)


def _store(root: Path, spans: list[Span]) -> Path:
    for run in ("a", "b"):
        build_store(root, run, [Row(c, "fail" if run == "a" or i else "pass", spans, replicate_index=i)
                                for c in (CELL_A, CELL_B) for i in range(3)])
    return root


#: A step name, and the label its step has.
NAMES: dict[str, tuple[str, str]] = {
    "a word": ("plan", "plan"),
    "four words": ("plan the next step", "plan the next step"),
    "80 characters": ("x" * 80, "x" * 80),
    "81 characters": ("x" * 81, _digest("x" * 81)),
    "401 characters": ("y" * 401, _digest("y" * 401)),
    "a line break": ("line one\nline two", _digest("line one\nline two")),
    "a control character": ("plan\x1b[31m", _digest("plan\x1b[31m")),
    "spaces around": (" plan ", _digest(" plan ")),
    "empty": ("", "Ann"),
    "only spaces": ("   ", "Ann"),
    "only a tab": ("\t", "Ann"),
}


@pytest.mark.parametrize("label", list(NAMES))
def test_where_prints_a_step_name_by_the_rule(tmp_path: Path, label: str) -> None:
    step, want = NAMES[label]
    root = _store(tmp_path / "st", _spans(step))
    found = where(root, "a", EVENTS, "--by", "step", "--json")
    assert found.code == 0, found.text
    doc = found.json()
    assert [c["cause"] for c in doc["causes"]] == [want]
    assert {n["label"] for s in doc["steps"] for n in s["died_by"]} == {want}


@pytest.mark.parametrize("label", list(NAMES))
def test_compare_prints_a_step_name_by_the_rule(tmp_path: Path, label: str) -> None:
    step, want = NAMES[label]
    root = _store(tmp_path / "st", _spans(step))
    found = compare(root, "a", "b", EVENTS, 2.0, "--by", "step", "--json")
    assert found.code == 0, found.text
    assert [c["cause"] for c in found.json()["per_cause"]] == [want]


@pytest.mark.parametrize("label", list(NAMES))
def test_the_bundle_passes_its_own_check(tmp_path: Path, label: str) -> None:
    root = _store(tmp_path / "st", _spans(NAMES[label][0]))
    bundle = tmp_path / "bundle"
    written = where(root, "a", EVENTS, "--by", "step", "--out", str(bundle))
    assert written.code == 0, written.text
    checked = run_cli(["handover", "--check", str(bundle)])
    assert checked.code == 0, checked.text


@pytest.mark.parametrize("blank", ["", "   "])
def test_a_blank_step_name_with_no_name_above_is_unnamed(tmp_path: Path, blank: str) -> None:
    root = _store(tmp_path / "st", _spans(blank, agent=None))
    found = where(root, "a", EVENTS, "--by", "step", "--json")
    assert [c["cause"] for c in found.json()["causes"]] == ["unnamed"]


def test_a_blank_step_name_leaves_the_span_its_tools_name(tmp_path: Path) -> None:
    with collect() as got:
        with record("tool", "lookup", step_name=" "):
            pass
    root = _store(tmp_path / "st", list(got.trace.spans))
    found = where(root, "a", EVENTS, "--by", "step", "--json")
    assert [c["cause"] for c in found.json()["causes"]] == ["lookup"]
