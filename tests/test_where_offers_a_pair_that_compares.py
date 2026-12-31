"""The run ``where`` offers beside the one asked about is one its next command can compare.

``where`` took the run stored just before, by the target word alone: two traced runs with no input
in common ended on a ``compare`` that is refused, and two tools' imports, both of target
``import``, on a pair ``runs`` and ``import`` do not offer. It now goes by the rule those two have,
taking the run before where one fits and a later one where none does. With no such run it gives the
command's form, in which the run asked about may be either of the two, and no help page."""

from __future__ import annotations

import re
import shlex
from pathlib import Path

import pytest
from poisson_prove.store import EpisodeRecord, RunManifest, Store, config_hash
from poisson_prove.trace import Trace

from conftest import roots
from look_support import trace
from names_support import stamp

EVENT = ["--event", "fail"]
FORM = "fix-check OLD NEW"


def _run(root: Path, run_id: str, day: int, cases: str, *, traced: bool = True, target: str = "agent-x/m@v0",
         backend: str = "local", outcomes: tuple[str, str] = ("fail", "ok"), scenario: str | None = None) -> None:
    store = Store(root)
    store.create_run(RunManifest(run_id=run_id, target_id=target, t_unit="steps", run_salt="s" + run_id, axis_types={},
                                 backend=backend, environment={}, created_at=stamp(day, 10)))
    records = []
    for i in range(12):
        config = {"case": f"{cases}{i}"} | ({"scenario": scenario} if scenario and i < 6 else {})
        meta = {"trace": Trace(spans=tuple(roots(["llm"] * (2 + i % 3))), source="record").to_dict()} if traced else {}
        records.append(EpisodeRecord(run_id=run_id, config_hash=config_hash(config), config=config, seed=i, replicate_index=0,
                                     outcome=outcomes[i % 2], t=1.0, horizon=9.0, confidence=None, meta=meta, error=None,
                                     wall_time=1.0, backend_meta={}))
    store.append(run_id, records)
    store.mark_complete(run_id)


def _where(root: Path, run: str) -> tuple[str, str]:
    ran = trace(["where", run, "--store", str(root), *EVENT])
    assert ran.code == 0, ran.text
    return ran.out, ran.out.splitlines()[-1].removeprefix("next: poisson-trace ")


def _runs(line: str) -> list[str]:
    return shlex.split(line, comments=True)[:3]


@pytest.mark.parametrize("traced", [True, False])
def test_two_runs_with_no_input_in_common_are_no_pair(tmp_path: Path, traced: bool) -> None:
    _run(tmp_path, "one", 1, "a", traced=traced)
    _run(tmp_path, "two", 2, "b", traced=traced)
    _, following = _where(tmp_path, "two")
    assert following.startswith(FORM) and following.endswith('  # "agent-x 2026-10-02 a" is OLD or NEW'), following


def test_the_run_before_that_shares_an_input_is_offered_past_one_that_does_not(tmp_path: Path) -> None:
    _run(tmp_path, "one", 1, "a")
    _run(tmp_path, "two", 2, "b")
    _run(tmp_path, "three", 3, "a")
    _, following = _where(tmp_path, "three")
    assert _runs(following) == ["compare", "agent-x 2026-10-01 a", "agent-x 2026-10-03 a"]
    assert trace(shlex.split(following)).code == 0


def test_two_tools_imports_are_no_pair(tmp_path: Path) -> None:
    _run(tmp_path, "of-junit", 1, "a", traced=False, target="import/junit", backend="import:junit")
    _run(tmp_path, "of-table", 2, "a", traced=False, target="import/table", backend="import:table")
    out, following = _where(tmp_path, "of-table")
    assert following.startswith(FORM) and following.endswith("  # of-table is OLD or NEW"), following
    assert "of-junit" not in out


def test_the_oldest_run_is_offered_with_the_next_after_it_the_older_first(tmp_path: Path) -> None:
    for day, name in enumerate(("one", "two", "three"), start=1):
        _run(tmp_path, name, day, "a")
    assert _runs(_where(tmp_path, "one")[1]) == ["compare", "agent-x 2026-10-01 a", "agent-x 2026-10-02 a"]
    # with a run on each side, the one before it
    assert _runs(_where(tmp_path, "two")[1]) == ["compare", "agent-x 2026-10-01 a", "agent-x 2026-10-02 a"]


def test_a_scenario_asked_for_is_compared_with_a_run_that_holds_it(tmp_path: Path) -> None:
    """The run just before shares inputs with this one and has none of the scenario."""
    for day, (name, scenario) in enumerate((("one", "late"), ("two", None), ("three", "late")), start=1):
        _run(tmp_path, name, day, "a", scenario=scenario)
    ran = trace(["where", "three", "--store", str(tmp_path), *EVENT, "--scenario", "late"])
    following = ran.out.splitlines()[-1].removeprefix("next: poisson-trace ")
    assert _runs(following) == ["compare", "agent-x 2026-10-01 a", "agent-x 2026-10-03 a"] and "--scenario late" in following
    assert trace(shlex.split(following)).code == 0
    # where no other run holds it, the runs are compared whole
    _run(tmp_path, "four", 4, "a", scenario="early")
    ran = trace(["where", "four", "--store", str(tmp_path), *EVENT, "--scenario", "early"])
    following = ran.out.splitlines()[-1].removeprefix("next: poisson-trace ")
    assert _runs(following) == ["compare", "agent-x 2026-10-03 a", "agent-x 2026-10-04 a"] and "--scenario" not in following


def test_the_later_run_is_named_as_later_where_it_has_no_traces(tmp_path: Path) -> None:
    _run(tmp_path, "one", 1, "a")
    _run(tmp_path, "two", 2, "a", traced=False)
    assert "- Next: The run after this one has no traces, so compare their failures alone:" in _where(tmp_path, "one")[0]


@pytest.mark.parametrize(("traced", "outcomes"), [(False, ("fail", "ok")), (True, ("ok", "ok"))], ids=["untraced", "none failed"])
def test_a_lone_run_gets_the_form_and_no_order(tmp_path: Path, traced: bool, outcomes: tuple[str, str]) -> None:
    from conftest import Row, build_store
    from poisson_prove.trace import Declaration

    spans = roots(["llm", "tool"]) if traced else None
    build_store(tmp_path, "only", [Row({"case": str(i)}, o, spans) for i, o in enumerate(outcomes)],
                declared=Declaration(steps=["plan"], outcomes=["ok", "fail"], gates=[]))
    out, following = _where(tmp_path, "only")
    assert following.startswith(FORM) and re.search(r"  # \"synthetic [0-9-]+ a\" is OLD or NEW$", following), following
    bullet = next(line for line in out.splitlines() if line.startswith("- Next: "))
    assert f"`poisson-trace {FORM} --store" in bullet and "OLD only" not in bullet
    assert ", with this run in the place of OLD or NEW and the older version first, choosing X" in bullet
    assert "fix-check --help" not in out


def test_the_other_run_is_read_once(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Each read opens every file of a run, which on two hundred files is a fifth of a second."""
    _run(tmp_path, "one", 1, "a")
    _run(tmp_path, "two", 2, "a")
    read: list[str] = []
    real = Store.read
    monkeypatch.setattr(Store, "read", lambda self, run_id, **kw: (read.append(run_id), real(self, run_id, **kw))[1])
    _where(tmp_path, "two")
    assert read == ["two", "one"]
