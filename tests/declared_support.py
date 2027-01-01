"""Runs for the tests of what a run's own record says of its failures: each on 15 inputs, one try
of each, an hour apart in the order given, with the outcomes and the declaration the test names."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from poisson_prove.store import EpisodeRecord, RunManifest, Store, config_hash
from poisson_prove.trace import Declaration, Trace

from conftest import roots

INPUTS = 15


def run_of(name: str, carried: Mapping[str, int], *, target: str = "agent/one", **declared: Sequence[str]) -> dict[str, Any]:
    """One run: how many of its tries end in each outcome, and what its record declares
    (``failures``, ``successes``, ``outcomes``); with none of those its record declares nothing."""
    assert sum(carried.values()) == INPUTS
    return {"name": name, "carried": carried, "target": target, "declared": declared}


def store_of(root: Path, runs: Sequence[Mapping[str, Any]], *, traced: bool = False) -> Path:
    """The runs stored under ``root``; with ``traced``, every try holds a trace of three steps."""
    meta = {"trace": Trace(spans=tuple(roots(["agent", "llm", "tool"])), source="record").to_dict()} if traced else {}
    store = Store(root)
    for hour, run in enumerate(runs):
        name = run["name"]
        declared = {"declared": Declaration(**run["declared"])} if run["declared"] else {}
        store.create_run(RunManifest(
            run_id=name, target_id=run["target"], t_unit="calls", run_salt="s", axis_types={}, backend="local",
            name=name, environment={}, created_at=f"2026-12-20T{hour:02d}:00:00.000000Z", **declared))
        outcomes = [o for o, n in run["carried"].items() for _ in range(n)]
        records = []
        for i, outcome in enumerate(outcomes):
            config = {"input": f"c{i}"}
            records.append(EpisodeRecord(
                run_id=name, config_hash=config_hash(config), config=config, seed=i, replicate_index=0,
                outcome=outcome, t=1.0, horizon=10.0, confidence=None, meta=meta, error=None, wall_time=1.0,
                backend_meta={}))
        store.append(name, records)
        store.mark_complete(name)
    return root


def config_text(events: Sequence[str], store: str = "runs") -> str:
    listed = ", ".join(f'"{e}"' for e in events)
    return f'version = 1\n\n[store]\npath = "{store}"\n\n[events]\nfailed = [{listed}]\n'
