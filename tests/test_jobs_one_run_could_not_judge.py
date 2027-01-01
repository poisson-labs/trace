"""Two exports of Poisson Tasks are compared on the jobs both runs judged.

``poisson-tasks export --to prove`` writes two runs of one set of jobs. A job an attempt at which
could not be judged has no outcome in that run and keeps its outcome in the other, and Prove leaves
the two rows out together. Read by its setting alone, the run that was judged counted the job and the
other did not: a change that altered nothing read as one. Each job is matched by its setting and seed
where the two runs hold one ``run_salt``, the digest of the jobs exported."""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pytest
from poisson_prove.store import EpisodeRecord, RunManifest, Store, config_hash
from poisson_prove.trace import Declaration, Trace

from conftest import roots
from look_support import trace

EVENT = ["--event", "failed"]
SIZE = ["--inputs", "all", "--max-mde", "0.2"]
ONE, TWO = "depth:d1", "depth:d2"


def _export(root: Path, name: str, day: int, jobs: Mapping[str, str], *, salt: str = "jobs", tool: str = "poisson-tasks",
            traced: bool = False) -> None:
    """A run as the export writes one: ``jobs`` gives each setting a letter a job, ``p`` passed, ``f`` failed, ``-`` not
    judged and a space no such job."""
    run_id = f"2026120{day}T100000Z-{day:04d}"
    store = Store(root)
    store.create_run(
        RunManifest(run_id=run_id, target_id="my-set", t_unit="jobs", run_salt=salt, axis_types={"setting": "categorical"},
                    backend="local", environment={"whole_set": False, "settings": list(jobs)},
                    created_at=f"2026-12-0{day}T10:00:00Z", name=name,
                    declared=Declaration(outcomes=("failed", "passed"), failures=("failed",))),
        produced_by={"tool": tool, "form": "runs-in-prove/1", "from": []})
    meta: dict[str, Any] = {"trace": Trace(spans=tuple(roots(["llm"] * 2)), source="record").to_dict()} if traced else {}
    store.append(run_id, [
        EpisodeRecord(run_id=run_id, config_hash=config_hash({"setting": setting}), config={"setting": setting}, seed=i,
                      replicate_index=i, outcome={"p": "passed", "f": "failed", "-": None}[how],
                      t=None if how == "-" else 1.0, horizon=None if how == "-" else 9.0, confidence=None,
                      meta={} if how == "-" else meta,
                      error="an attempt at this job could not be judged" if how == "-" else None, wall_time=1.0, backend_meta={})
        for setting, letters in jobs.items() for i, how in enumerate(letters) if how != " "])
    store.mark_complete(run_id)


def _pair(root: Path, old: Mapping[str, str], new: Mapping[str, str], *, salts: tuple[str, str] = ("jobs", "jobs"), **kw: Any) -> list[str]:
    _export(root, "v1", 1, old, salt=salts[0], **kw)
    _export(root, "v2", 2, new, salt=salts[1], **kw)
    return ["v1", "v2", "--store", str(root)]


#: Nothing changed: each of the twenty jobs both runs judged passed in both, and the new run could not judge the
#: twenty the old one failed.
SAME = ({ONE: "p" * 20 + "f" * 20}, {ONE: "p" * 20 + "-" * 20})
SAID = "leaves out 20 jobs of both runs: Poisson Tasks could not judge them in v2"


def _doc(verb: str, pair: list[str], *more: str) -> dict[str, Any]:
    ran = trace([verb, *pair, *EVENT, *more, "--json"])
    assert ran.code in (0, 1), ran.text
    doc: dict[str, Any] = json.loads(ran.out)
    return doc


def test_fix_check_finds_no_change_where_the_jobs_both_judged_did_not_change(tmp_path: Path) -> None:
    pair = _pair(tmp_path / "st", *SAME)
    ran = trace(["fix-check", *pair, *EVENT, *SIZE])
    assert ran.out.count(SAID) == 1 and SAID not in ran.err, ran.text
    assert "20 tries of each" in ran.out
    doc = _doc("fix-check", pair, *SIZE)
    rows = {arm: (doc["rows"][arm]["runs"], doc["rows"][arm]["failed"], doc["rows"][arm]["no_outcome"]) for arm in ("old", "new")}
    assert rows == {"old": (20, 0, 0), "new": (20, 0, 20)}
    assert doc["runs"]["old"]["tally"]["rows"] == 20


@pytest.mark.parametrize("verb", ["fix-check", "changes", "compare"])
def test_the_numbers_are_those_of_a_run_that_never_held_the_job(tmp_path: Path, verb: str) -> None:
    old, new = {ONE: "pfpfpfpfff", TWO: "ffp-" * 3}, {ONE: "ppp-pfp-f-", TWO: "pppf" * 3}
    never = {ONE: "pfp pfp f ", TWO: old[TWO]}, {ONE: new[ONE], TWO: "ppp " * 3}
    more = {"fix-check": [*SIZE, "--measures"], "changes": [], "compare": ["--max-mde-hr", "3"]}[verb]
    docs = []
    for n, (a, b) in enumerate(((old, new), never)):
        doc = _doc(verb, _pair(tmp_path / f"st{n}", a, b, traced=True), *more)
        docs.append(json.loads(json.dumps(doc).replace(str(tmp_path / f"st{n}"), "ST")))
    assert docs[0] == docs[1]


def test_one_line_says_how_many_and_in_which_run(tmp_path: Path) -> None:
    pair = _pair(tmp_path / "st", {ONE: "-ppfpf" * 4}, {ONE: "--pfp-" * 4})
    said = "leaves out 12 jobs of both runs: Poisson Tasks could not judge 4 of them in v1 and 12 in v2"
    for verb, more in (("fix-check", SIZE), ("changes", [])):
        ran = trace([verb, *pair, *EVENT, *more])
        assert ran.out.count(said) == 1, ran.text
        assert f"note: {said}" in trace([verb, *pair, *EVENT, *more, "--json"]).err


def test_one_job_is_said_as_one(tmp_path: Path) -> None:
    pair = _pair(tmp_path / "st", {ONE: "p" * 9 + "f"}, {ONE: "p" * 9 + "-"})
    assert "leaves out 1 job of both runs: Poisson Tasks could not judge it in v2" in trace(["changes", *pair, *EVENT]).out


@pytest.mark.parametrize("old, new", [("ppff" * 5, "pfff" * 5), ("ppf-" * 5, "pff-" * 5)], ids=["all judged", "lost in both"])
def test_nothing_is_said_where_no_judged_job_is_left_out(tmp_path: Path, old: str, new: str) -> None:
    ran = trace(["fix-check", *_pair(tmp_path / "st", {ONE: old}, {ONE: new}), *EVENT, *SIZE])
    assert ran.code in (0, 1) and "leaves out" not in ran.text, ran.text


@pytest.mark.parametrize("kw", [{"salts": ("jobs", "others")}, {"tool": "my-exporter"}], ids=["two sets of jobs", "another tool's"])
def test_runs_that_are_not_one_pair_are_counted_as_they_were(tmp_path: Path, kw: dict[str, Any]) -> None:
    doc = _doc("fix-check", _pair(tmp_path / "st", *SAME, **kw), *SIZE)
    assert (doc["rows"]["old"]["runs"], doc["rows"]["new"]["runs"]) == (40, 20)


def test_a_setting_one_run_judged_nothing_of_is_left_out_for_that(tmp_path: Path) -> None:
    pair = _pair(tmp_path / "st", {ONE: "pf" * 10, TWO: "pf" * 5}, {ONE: "pf" * 10, TWO: "-" * 10})
    doc = _doc("fix-check", pair, *SIZE)
    assert {reason: n for reason, n in doc["inputs"]["left_out"].items() if n} == {"no outcome on the new version": 1}
    assert doc["inputs"]["compared"] == 1


def test_where_reads_one_run_whole(tmp_path: Path) -> None:
    pair = _pair(tmp_path / "st", *SAME, traced=True)
    ran = trace(["where", "v1", *pair[2:], *EVENT])
    assert ran.out.startswith("ok  20 of 40 tries failed") and "leaves out" not in ran.text, ran.text


def test_a_save_keeps_the_line_and_checks(tmp_path: Path) -> None:
    pair = _pair(tmp_path / "st", *SAME)
    assert trace(["fix-check", *pair, *EVENT, *SIZE, "--out", str(tmp_path / "b")]).code in (0, 1)
    assert json.loads((tmp_path / "b" / "result.json").read_text(encoding="utf-8"))["note"][0] == SAID
    assert SAID in (tmp_path / "b" / "report.md").read_text(encoding="utf-8")
    assert trace(["handover", "--check", str(tmp_path / "b")]).code == 0
