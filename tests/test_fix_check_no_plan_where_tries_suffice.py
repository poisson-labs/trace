"""Where more tries of the same design are not what is short, the summary plans none.

A reliable range can reach past the size asked on tries whose drop limit is already under it. The
report then offers no plan and says why: the range, not the number of tries, reads the answer. Its
summary said to plan a bigger run all the same, and so did the command it ended on.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import pytest
from poisson_prove.store import EpisodeRecord, RunManifest, Store, config_hash
from poisson_prove.trace import Declaration

from setup_support import here, scratch_home, work  # noqa: F401

INPUTS, TRIES = 20, 10
NO_PLAN = "- none: the drop limit, "
CHANGES = "poisson-trace changes v1 v2 --store st --event failed"


def _report(tmp: Path, old: Sequence[int], new: Sequence[int], size: str) -> dict[str, str]:
    """The fix check of two runs with these failures per input: its first line, its Next line,
    its guidance and the command it ends on."""
    folder = work(tmp)
    store = Store(folder / "st")
    for hour, (name, failed) in enumerate((("v1", old), ("v2", new))):
        store.create_run(RunManifest(
            run_id=name, target_id=f"agent/{name}", t_unit="calls", run_salt=name, axis_types={}, backend="local",
            name=name, environment={}, created_at=f"2026-12-20T{hour:02d}:00:00.000000Z",
            declared=Declaration(failures=("failed",))))
        records = []
        for i, k in enumerate(failed):
            config = {"input": f"c{i:02d}"}
            records += [EpisodeRecord(
                run_id=name, config_hash=config_hash(config), config=config, seed=1000 * i + n, replicate_index=n,
                outcome="failed" if n < k else "ok", t=1.0, horizon=10.0, confidence=None, meta={}, error=None,
                wall_time=1.0, backend_meta={}) for n in range(TRIES)]
        store.append(name, records)
        store.mark_complete(name)
    argv = ["fix-check", "v1", "v2", "--store", "st", "--event", "failed", "--inputs", "all", "--max-mde", size]
    done = here(folder, argv)
    assert done.code == 0, done.text
    lines = done.out.splitlines()
    return {
        "first": lines[0],
        "next": next(line for line in lines if line.startswith("- Next: ")),
        "guidance": lines[lines.index("## Guidance") + 2],
        "last": lines[-1],
    }


def _moved(by: int, inputs: int) -> list[int]:
    return [3 + by if i < inputs else 3 for i in range(INPUTS)]


def test_a_drop_that_still_fits(tmp_path: Path) -> None:
    said = _report(tmp_path, [3] * INPUTS, _moved(-1, 14), "0.15")
    assert said["guidance"].startswith(NO_PLAN)
    assert said["first"] == "too small to tell  the results still fit a 15-point drop"
    assert said["next"] == f"- Next: See which inputs moved: `{CHANGES}`."
    assert said["last"] == f"next: {CHANGES}"


def test_a_rise_that_still_fits(tmp_path: Path) -> None:
    said = _report(tmp_path, [3] * INPUTS, _moved(1, 13), "0.15")
    assert said["guidance"].startswith(NO_PLAN)
    assert said["first"] == "too small to tell  the results still fit a 15-point rise"
    assert said["next"] == (
        f"- Next: If only a 15-point drop mattered, you can stop here; otherwise see which inputs moved: `{CHANGES}`."
    )
    assert said["last"] == f"next: {CHANGES}"


@pytest.mark.parametrize(
    ("by", "first"),
    [(-1, "too few tries to see a 10-point drop"),
     (1, "too few tries to see a 10-point drop by Trace's rule; a drop that size does not fit the results")],
    ids=["drop", "rise"],
)
def test_where_tries_are_short_the_plan_stands(tmp_path: Path, by: int, first: str) -> None:
    """The same runs asked for a smaller change: the limit is over it, and both give the plan."""
    said = _report(tmp_path, [3] * INPUTS, _moved(by, 13), "0.1")
    assert said["guidance"].startswith("- tries: ")
    assert said["first"] == f"too small to tell  {first}"
    assert "un each version " in said["next"] and " times on each of these 20 inputs" in said["next"], said["next"]
    assert CHANGES not in said["last"]
