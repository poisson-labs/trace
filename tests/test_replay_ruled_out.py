"""Two runs whose targets differ and that failed equally often on every input may be one run and
its replay. A replay plays back a run's own tries under their own seeds, and a sweep makes its
seeds from the run's salt, so two sweeps with different salts are not one: ``fix-check`` and
``compare`` say that the targets differ and read the counts as they read any others. Where nothing
rules a replay out, they still ask for the check."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from conftest import CS, CS_EVENTS, CS_RECORD, CS_REPLAY, Row, build_store, compare, roots
from fixcheck_support import Obs, build_run, fix_check

MAY = "one run may replay the other: check that before adding tries"
FEW = "too few tries to see a drop of any size"
IF = "if one replays the other, this is not a comparison of two versions"


def _pair(root: Path, salts: tuple[str, str], swept: tuple[bool, bool] = (True, True), failed: int = 1) -> Path:
    for run, salt, sweep, target, hour in zip(("old", "new"), salts, swept, ("agent/v1", "agent/v2"), (0, 1), strict=True):
        rows = [Obs(f"i{k}", "fail" if j < failed else "ok", replicate_index=j, seed=1000 * k + j) for k in range(3) for j in range(4)]
        build_run(root, run, rows, run_salt=salt, target_id=target, replicates=4 if sweep else None,
                  created_at=f"2026-01-01T0{hour}:00:00.000000Z")
    return root


def _swept(manifest: Path) -> None:
    """The run's manifest as a sweep of four tries writes it."""
    doc = json.loads(manifest.read_text(encoding="utf-8"))
    doc["environment"]["sweep"] = {"replicates": 4}
    manifest.write_text(json.dumps(doc), encoding="utf-8")


def _fix_check(root: Path) -> str:
    ran = fix_check(root, "old", "new", ("fail",), "--inputs", "all", "--max-mde", "0.2")
    assert ran.code == 0, ran.text
    return ran.out


def test_two_sweeps_with_different_seeds_are_read_as_two_versions(tmp_path: Path) -> None:
    out = _fix_check(_pair(tmp_path, ("a1", "b2")))
    assert out.splitlines()[0] == f"too small to tell  {FEW}"
    assert "Their targets differ (agent/v1, agent/v2)." in out
    assert "replay the other" not in out and "replays" not in out.split("## Before you act on this")[0]
    assert out.rstrip().splitlines()[-1].startswith("next: run ")


@pytest.mark.parametrize(("salts", "swept"), [
    (("a1", "a1"), (True, True)), (("a1", "b2"), (True, False)), (("a1", "b2"), (False, True)), (("a1", "b2"), (False, False)),
], ids=["one salt", "the new not swept", "the old not swept", "neither swept"])
def test_where_a_replay_is_possible_it_is_still_said(tmp_path: Path, salts: tuple[str, str], swept: tuple[bool, bool]) -> None:
    out = _fix_check(_pair(tmp_path, salts, swept))
    assert out.splitlines()[0] == f"too small to tell  {MAY}"
    assert IF in out


def test_a_stored_replay_has_its_recording_s_seeds() -> None:
    """The recorded run and its replay in the fixtures: every try of one has the seed the other's
    has, since both hold one salt."""
    from poisson_prove.store import Store

    store = Store(CS)
    held = []
    for run in (CS_RECORD, CS_REPLAY):
        frame = store.read(run, meta=False, trace="none")
        held.append(dict(zip(zip(frame["config_hash"], frame["replicate_index"], strict=True), frame["seed"], strict=True)))
    assert held[0] == held[1] and len(held[0]) == 24
    assert store.manifest(CS_RECORD).run_salt == store.manifest(CS_REPLAY).run_salt
    assert IF.split(",")[0] in fix_check(CS, CS_RECORD, CS_REPLAY, CS_EVENTS, "--inputs", "all", "--max-mde", "0.2").out


@pytest.mark.parametrize(("salts", "said"), [(("a1", "b2"), False), (("a1", "a1"), True)])
def test_compare_reads_the_seeds_the_same_way(tmp_path: Path, salts: tuple[str, str], said: bool) -> None:
    rows = [Row({"input": f"i{n}"}, "fail" if i < 2 else "ok", roots(["llm"] * 4), replicate_index=i) for n in range(12) for i in range(4)]
    for run, salt, target in zip(("a", "b"), salts, ("agent/v1", "agent/v2"), strict=True):
        build_store(tmp_path, run, rows, target_id=target, run_salt=salt)
        _swept(tmp_path / run / "manifest.json")
    ran = compare(tmp_path, "a", "b", ("fail",), 1.5)
    assert ran.code == 0, ran.text
    assert "Their targets differ (agent/v1, agent/v2)" in ran.out
    assert (IF in ran.out) is said and ("replays agent/v1" in ran.out) is said
