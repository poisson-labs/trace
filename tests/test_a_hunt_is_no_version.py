"""A run that Poisson Break stored as part of a hunt is never offered as a version.

A hunt's runs are faults put on one agent, stored one after another, so the run before one of them
is another fault and not an earlier version. Break marks each in the manifest: its environment holds
``poisson_break_version``, ``hunt`` and ``stage``. ``where``, ``runs`` and the app's two pickers
offer no such run on either side of a comparison; a user who names two is answered."""

from __future__ import annotations

import json
import shlex
from pathlib import Path
from typing import Any

import pytest
from poisson_prove.store import EpisodeRecord, RunManifest, Store, config_hash

from app_support import drive
from look_support import Ran, chdir, trace
from otel_support import CASE_KEY, otel_argv, primary

EVENT = ["--store", "st", "--event", "failed"]
HELP = "poisson-trace fix-check --help"
MARK = {"poisson_break_version": "0.3.11", "hunt": "h-1", "stage": "confirm"}
SIZE = "--inputs all --max-mde 0.2"


def _store(folder: Path, runs: list[tuple[str, int, dict[str, Any]]]) -> None:
    """Runs of one target on 15 inputs, an hour apart in the order given: a name, how many of its
    tries failed, and what its manifest's environment holds."""
    store = Store(folder / "st")
    for hour, (name, failing, environment) in enumerate(runs):
        store.create_run(RunManifest(
            run_id=name, target_id="agent/one", t_unit="calls", run_salt="s", axis_types={}, backend="local", name=name,
            environment=environment, created_at=f"2026-12-20T{hour:02d}:00:00.000000Z"))
        records = []
        for i in range(15):
            config = {"input": f"c{i}"}
            records.append(EpisodeRecord(
                run_id=name, config_hash=config_hash(config), config=config, seed=i, replicate_index=0,
                outcome="failed" if i < failing else "completed", t=1.0, horizon=10.0, confidence=None, meta={},
                error=None, wall_time=1.0, backend_meta={}))
        store.append(name, records)
        store.mark_complete(name)
    (folder / "trace.toml").write_text(
        'version = 1\n[store]\npath = "st"\n[events]\nfailed = ["failed"]\n', encoding="utf-8")


HUNT = [("h-1-control", 1, MARK), ("h-1-confirm-1", 15, MARK), ("h-1-confirm-2", 10, MARK)]


def _run(folder: Path, *argv: str) -> Ran:
    with chdir(folder):
        ran = trace(argv)
    assert ran.code == 0, ran.text
    return ran


def _next(out: str) -> str:
    return out.rstrip("\n").splitlines()[-1].removeprefix("next: ")


# ---------- where ----------


@pytest.mark.parametrize("asked", ["h-1-confirm-1", "h-1-confirm-2"])
def test_where_offers_a_hunt_s_run_no_other_version(tmp_path: Path, asked: str) -> None:
    _store(tmp_path, HUNT)
    ran, doc = _run(tmp_path, "where", asked, *EVENT), _run(tmp_path, "where", asked, *EVENT, "--json")
    assert _next(ran.out) == HELP == doc.json()["next"]
    (bullet,) = [line for line in ran.out.splitlines() if "**Next:**" in line or line.startswith("- Next:")]
    assert "is part of a Break hunt" in bullet and HELP in bullet, bullet
    for said in ("another version", "other version", "OLD", "h-1-control", "h-1-confirm-1 h-1"):
        assert said not in ran.out, (said, ran.out)


@pytest.mark.parametrize("failing", [True, False])
def test_a_hunt_s_run_with_traces_is_offered_no_other_version(tmp_path: Path, failing: bool) -> None:
    """The same where the run's steps are stored, with tries that failed and with none."""
    for name, start in (("one", "2026-12-20T10:00:00Z"), ("two", "2026-12-20T11:00:00Z")):
        chosen = [] if failing else ["--select", f"attr:{CASE_KEY}=c01"]
        _run(tmp_path, "import", *otel_argv(primary("logfire", "old"), "st", name), "--started", start, *chosen)
        manifest = tmp_path / "st" / name / "manifest.json"
        held = json.loads(manifest.read_text(encoding="utf-8"))
        held["environment"].update(MARK)
        # a run with no failure is asked about by a failure its manifest declares
        held["declared"] = {"steps": [], "outcomes": ["met", "missed"], "gates": [], "failures": ["missed"], "successes": ["met"]}
        manifest.write_text(json.dumps(held), encoding="utf-8")
    ran = _run(tmp_path, "where", "two", "--store", "st", "--event", "missed")
    assert _next(ran.out) == HELP
    assert ("Before blaming that step" if failing else "is part of a Break hunt") in ran.out, ran.out
    for said in ("another version", "other version", "OLD", " one "):
        assert said not in ran.out.split("## ")[0], (said, ran.out)


def test_where_does_not_offer_a_sweep_the_hunt_s_run_before_it(tmp_path: Path) -> None:
    _store(tmp_path, [*HUNT, ("sweep", 5, {})])
    ran = _run(tmp_path, "where", "sweep", *EVENT)
    assert _next(ran.out) == ("poisson-trace fix-check OLD NEW --store st --event failed --inputs all --max-mde X")
    assert "h-1" not in ran.out


def test_where_does_not_offer_a_hunt_s_run_the_sweep_before_it(tmp_path: Path) -> None:
    _store(tmp_path, [("sweep", 5, {}), *HUNT])
    ran = _run(tmp_path, "where", "h-1-control", *EVENT)
    assert _next(ran.out) == HELP and "sweep" not in ran.out


def test_two_sweeps_with_a_hunt_between_them_are_the_two_versions(tmp_path: Path) -> None:
    _store(tmp_path, [("first", 12, {}), *HUNT, ("second", 2, {})])
    line = f"poisson-trace fix-check first second --store st --event failed {SIZE}"
    for argv in (["where", "second", *EVENT], ["runs", *EVENT]):
        ran = _run(tmp_path, *argv)
        assert _next(ran.out) == line == _run(tmp_path, *argv, "--json").json()["next"]
    assert _run(tmp_path, *shlex.split(line)[1:]).out.startswith("different  the new version failed less often")


@pytest.mark.parametrize("missing", sorted(MARK))
def test_the_mark_is_what_break_wrote_and_not_the_run_s_name(tmp_path: Path, missing: str) -> None:
    """A run named as a hunt's is, without the whole mark, is a version like any other."""
    part = {k: v for k, v in MARK.items() if k != missing}
    _store(tmp_path, [(name, failing, part) for name, failing, _ in HUNT])
    ran = _run(tmp_path, "where", "h-1-confirm-2", *EVENT)
    assert _next(ran.out) == f"poisson-trace fix-check h-1-confirm-1 h-1-confirm-2 --store st --event failed {SIZE}"


# ---------- runs ----------


@pytest.mark.parametrize("runs", [HUNT, [*HUNT, ("sweep", 5, {})], [("sweep", 5, {}), *HUNT]],
                         ids=["a hunt alone", "a sweep after it", "a sweep before it"])
def test_runs_offers_no_comparison_with_a_hunt_s_run(tmp_path: Path, runs: list[tuple[str, int, dict[str, Any]]]) -> None:
    _store(tmp_path, runs)
    assert _next(_run(tmp_path, "runs", *EVENT).out) == HELP == _run(tmp_path, "runs", *EVENT, "--json").json()["next"]


# ---------- the runs a user names ----------


def test_two_runs_of_a_hunt_named_by_the_user_are_answered(tmp_path: Path) -> None:
    """By name; ``previous`` and ``latest`` name no run, and are refused where they reach a hunt's."""
    _store(tmp_path, HUNT)
    ran = _run(tmp_path, "fix-check", "h-1-control", "h-1-confirm-2", *EVENT, *SIZE.split())
    assert ran.out.startswith("different  the new version failed more often"), ran.out
    with chdir(tmp_path):
        ran = trace(["fix-check", "previous", "latest", *EVENT, *SIZE.split()])
    assert (ran.code, ran.out) == (1, "") and "the two newest runs are a Break hunt's, not two versions" in ran.err, ran.text


# ---------- the app's pickers ----------


def _screen(folder: Path, keys: list[str]) -> str:
    return " ".join(" ".join(drive(folder, keys).last.rows).split())


PICK = "choose before, then after, with space: "


@pytest.mark.parametrize("picker", ["f", "c"])
@pytest.mark.parametrize("more", [[], ["l"]])
@pytest.mark.parametrize(("runs", "why"), [
    (HUNT, "the two newest runs are a Break hunt's, not two versions"),
    ([*HUNT, ("sweep", 5, {})], "one of the two newest runs is a Break hunt's, not a version"),
    ([("sweep", 5, {}), HUNT[0]], "one of the two newest runs is a Break hunt's, not a version")],
    ids=["a hunt alone", "a sweep after it", "a sweep before it"])
def test_a_picker_chooses_neither_where_a_newest_run_is_a_hunt_s(
        tmp_path: Path, picker: str, more: list[str], runs: list[tuple[str, int, dict[str, Any]]], why: str) -> None:
    _store(tmp_path, runs)
    said = _screen(tmp_path, [picker, *more])
    assert "before none chosen" in said and "after none chosen" in said and PICK + why in said, said


def test_the_picker_still_takes_any_two(tmp_path: Path) -> None:
    _store(tmp_path, HUNT)
    said = _screen(tmp_path, ["f", "space", "down", "space"])
    assert "before h-1-confirm-2 after h-1-confirm-1" in said, said


def test_the_picker_chooses_two_sweeps_newer_than_a_hunt(tmp_path: Path) -> None:
    _store(tmp_path, [*HUNT, ("first", 12, {}), ("second", 2, {})])
    said = _screen(tmp_path, ["f"])
    assert "before first after second" in said and "Break hunt" not in said, said
