"""An export of Poisson Tasks holds rows that count its jobs again, over the whole set.

``poisson-tasks export --to prove`` stores each job under its setting and, with two settings or
more, the same jobs once more under ``{"setting": "whole set"}``. Read as they lie, twenty jobs are
forty tries. Every command that counts tries leaves those rows out and says so in one line;
``runs`` shows the rows a run holds and says beside them how many are of that kind. The names Tasks
gives its runs are not the user's."""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pytest
from poisson_prove.store import EpisodeRecord, RunManifest, Store, config_hash
from poisson_prove.trace import Trace

from conftest import roots
from look_support import trace

EVENT = ["--event", "failed"]
SIZE = ["--inputs", "all", "--max-mde", "0.2"]
WHOLE = "whole set"


def _export(root: Path, name: str, day: int, failing: Sequence[int], *, whole: bool = True, marked: bool = True,
            tool: str = "poisson-tasks", traced: bool = False, settings: Sequence[str] = ("landed:l1", "landed:l2")) -> str:
    """A run as the export writes one: ten jobs a setting, those of ``failing`` failed."""
    run_id = f"2026120{day}T100000Z-{day:04d}"
    store = Store(root)
    store.create_run(
        RunManifest(run_id=run_id, target_id="my-set", t_unit="steps", run_salt="s", axis_types={"setting": "categorical"},
                    backend="local", environment={"whole_set": marked, "settings": list(settings)},
                    created_at=f"2026-12-0{day}T10:00:00Z", name=name),
        produced_by={"tool": tool, "form": "runs-in-prove/1", "from": []})
    records = []
    for at, setting in enumerate([*settings, *([WHOLE] if whole else [])]):
        jobs = range(10 * len(settings)) if setting == WHOLE else range(10 * at, 10 * at + 10)
        config = {"setting": setting}
        meta: dict[str, Any] = {"trace": Trace(spans=tuple(roots(["llm"] * 2)), source="record").to_dict()} if traced else {}
        records += [
            EpisodeRecord(run_id=run_id, config_hash=config_hash(config), config=config, seed=i, replicate_index=i,
                          outcome="failed" if job in failing else "solved", t=1.0, horizon=9.0, confidence=None, meta=meta,
                          error=None, wall_time=1.0, backend_meta={})
            for i, job in enumerate(jobs)]
    store.append(run_id, records)
    store.mark_complete(run_id)
    return run_id


def _pair(root: Path, **kw: Any) -> list[str]:
    _export(root, "v1", 1, range(0, 20, 2), **kw)
    _export(root, "v2", 2, range(0, 20, 4), **kw)
    return ["v1", "v2", "--store", str(root)]


SAID = "leaves out 20 rows of v1 and 20 rows of v2: Poisson Tasks counts the same jobs again there, as one whole set"


def test_fix_check_counts_each_job_once(tmp_path: Path) -> None:
    pair = _pair(tmp_path / "st")
    ran = trace(["fix-check", *pair, *EVENT, *SIZE])
    assert "on the same 2 inputs: 20 tries of each." in ran.out, ran.text
    assert ran.out.count(SAID) == 1 and SAID not in ran.err
    doc = json.loads(trace(["fix-check", *pair, *EVENT, *SIZE, "--json"]).out)
    assert (doc["rows"]["old"]["runs"], doc["rows"]["old"]["failed"], doc["inputs"]["selected"]) == (20, 10, 2)
    assert doc["runs"]["old"]["tally"]["rows"] == 20


@pytest.mark.parametrize("verb", ["fix-check", "changes", "compare"])
def test_the_numbers_are_those_of_an_export_without_the_whole_set(tmp_path: Path, verb: str) -> None:
    more = {"fix-check": [*SIZE, "--measures"], "changes": [], "compare": ["--max-mde-hr", "3"]}[verb]
    docs = []
    for whole in (True, False):
        pair = _pair(tmp_path / f"st{whole}", whole=whole, marked=whole, traced=True)
        ran = trace([verb, *pair, *EVENT, *more, "--json"])
        assert ran.code == 0, ran.text
        assert (f"note: {SAID}" in ran.err) is whole, ran.err
        docs.append(json.loads(ran.out.replace(str(tmp_path / f"st{whole}"), "ST")))
    assert docs[0] == docs[1]


def test_where_places_each_job_once(tmp_path: Path) -> None:
    pair = _pair(tmp_path / "st", traced=True)
    ran = trace(["where", *pair[1:], *EVENT])
    assert ran.out.startswith("ok  5 of 20 tries failed"), ran.text
    assert "leaves out 20 rows of v2: Poisson Tasks counts the same jobs again there, as one whole set" in ran.out


def test_failing_from_selects_no_input_by_the_whole_set(tmp_path: Path) -> None:
    pair = _pair(tmp_path / "st")
    _export(tmp_path / "st", "v0", 3, [1, 2, 3])
    doc = json.loads(trace(["fix-check", *pair, *EVENT, "--failing-from", "v0", "--max-mde", "0.2", "--json"]).out)
    assert (doc["inputs"]["selected"], doc["inputs"]["compared"], doc["rows"]["new"]["runs"]) == (1, 1, 10)


def test_a_save_keeps_the_line(tmp_path: Path) -> None:
    pair = _pair(tmp_path / "st")
    assert trace(["fix-check", *pair, *EVENT, *SIZE, "--out", str(tmp_path / "b")]).code == 0
    assert json.loads((tmp_path / "b" / "result.json").read_text(encoding="utf-8"))["note"][0] == SAID
    assert SAID in (tmp_path / "b" / "report.md").read_text(encoding="utf-8")
    assert trace(["handover", "--check", str(tmp_path / "b")]).code == 0


@pytest.mark.parametrize("kw", [{"tool": "my-exporter"}, {"marked": False}], ids=["another tool's", "not marked"])
def test_a_condition_of_that_name_in_another_run_is_an_input_like_any_other(tmp_path: Path, kw: dict[str, Any]) -> None:
    ran = trace(["fix-check", *_pair(tmp_path / "st", **kw), *EVENT, *SIZE])
    assert "on the same 3 inputs: 40 tries of each." in ran.out and "leaves out" not in ran.text


def test_two_exports_that_share_only_the_whole_set_are_not_offered_as_a_pair(tmp_path: Path) -> None:
    _export(tmp_path / "st", "v1", 1, [1])
    _export(tmp_path / "st", "v2", 2, [1], settings=("depth:d1", "depth:d2"))
    for argv in (["runs"], ["where", "v2"]):
        ran = trace([*argv, "--store", str(tmp_path / "st"), *EVENT])
        assert ran.code == 0 and "fix-check v1 v2" not in ran.text, ran.text


def test_runs_shows_the_rows_held_and_says_which_count_twice(tmp_path: Path) -> None:
    pair = _pair(tmp_path / "st")
    listed = trace(["runs", *pair[2:], *EVENT])
    assert ("  the rows of v2 and v1 hold 40 in which Poisson Tasks counts the same jobs again, as one whole set; the other "
            "commands leave them out\n") in listed.out, listed.text
    doc = trace(["runs", *pair[2:], *EVENT, "--json"]).json()
    assert [r["rows"] for r in doc["runs"]] == [40, 40]


def test_a_name_tasks_wrote_is_not_the_user_s(tmp_path: Path) -> None:
    pair = _pair(tmp_path / "st")
    listed = trace(["runs", *pair[2:]])
    assert "0 named by you, 2 named from their manifests" in listed.out.splitlines()[0], listed.text
    assert trace(["name", "v2", "mine", *pair[2:]]).code == 0
    assert "1 named by you, 1 named from its manifest" in trace(["runs", *pair[2:]]).out.splitlines()[0]
