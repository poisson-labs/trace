"""``where --scenario`` offers a comparison of that scenario only where the two runs share it.

Both runs can hold a scenario and no input of it in common. ``where`` then pairs them by the inputs
the whole runs share, and the comparison it printed still named the scenario, which ``compare`` refuses:
there is no common input to set side by side. It is offered over the whole runs."""

from __future__ import annotations

import shlex
from pathlib import Path

import pytest
from poisson_prove.store import EpisodeRecord, RunManifest, Store, config_hash
from poisson_prove.trace import Trace

from conftest import roots
from look_support import Ran, trace
from names_support import stamp


def _run(root: Path, run_id: str, day: int, late: str, *, late_traced: bool = True) -> None:
    """Eight tries: four of the scenario ``late``, on inputs named from ``late``, and four every run has."""
    store = Store(root)
    store.create_run(RunManifest(run_id=run_id, target_id="agent-x/m@v0", t_unit="steps", run_salt="s" + run_id, axis_types={},
                                 backend="local", environment={}, created_at=stamp(day, 10)))
    records = []
    for i in range(8):
        config = {"case": f"{late}{i}", "scenario": "late"} if i < 4 else {"case": str(i), "scenario": "shared"}
        meta = {"trace": Trace(spans=tuple(roots(["llm"] * (2 + i % 3))), source="record").to_dict()} if late_traced or i >= 4 else {}
        records.append(EpisodeRecord(run_id=run_id, config_hash=config_hash(config), config=config, seed=i, replicate_index=0,
                                     outcome="fail" if i % 2 else "ok", t=1.0, horizon=9.0, confidence=None, meta=meta, error=None,
                                     wall_time=1.0, backend_meta={}))
    store.append(run_id, records)
    store.mark_complete(run_id)


def _offered(root: Path, *more: str) -> tuple[Ran, list[str]]:
    ran = trace(["where", "two", "--store", str(root), "--event", "fail", *more])
    assert ran.code == 0, ran.text
    return ran, shlex.split(ran.out.splitlines()[-1].removeprefix("next: poisson-trace "))


@pytest.mark.parametrize("scenario", ["late", "shared"])
def test_the_comparison_offered_runs(tmp_path: Path, scenario: str) -> None:
    _run(tmp_path, "one", 1, "a")
    _run(tmp_path, "two", 2, "b")
    ran, argv = _offered(tmp_path, "--scenario", scenario)
    assert argv[0] == "compare" and ("--scenario" in argv) is (scenario == "shared"), argv
    assert trace(argv).code in (0, 1) and not trace(argv).err.startswith("error"), trace(argv).text
    # the report's own line names the same comparison
    line = next(ln for ln in ran.out.splitlines() if ln.startswith("- Next: "))
    assert ("--scenario" in line) is (scenario == "shared"), line


def test_a_scenario_the_other_run_holds_no_trace_of_is_not_compared_by_step(tmp_path: Path) -> None:
    _run(tmp_path, "one", 1, "a", late_traced=False)
    _run(tmp_path, "two", 2, "a")
    _, argv = _offered(tmp_path, "--scenario", "late")
    assert argv[0] == "fix-check", argv
    assert trace(argv).code in (0, 1) and not trace(argv).err.startswith("error")
