"""``previous`` and ``latest`` are words for two versions, and a Break hunt's runs are none.

A hunt stores one run after another, each a fault put on the same agent, so the two newest runs of
its store are two faults. ``fix-check``, ``compare`` and ``changes`` refuse the words where they
reach such a run, and say so; they never pass over it to an older pair without a word. Two runs
given by name are answered, and so is a command on one run: ``where latest`` is about that run."""

from __future__ import annotations

import json
import shlex
from pathlib import Path
from typing import Any

import pytest

from look_support import Ran, chdir, trace
from poisson_trace import api
from test_a_hunt_is_no_version import EVENT, HUNT, MARK, _store

BOTH = "the two newest runs are a Break hunt's, not two versions"
ONE = "one of the two newest runs is a Break hunt's, not a version"
VERBS = {"fix-check": ["--inputs", "all", "--max-mde", "0.2"], "compare": ["--max-mde-hr", "1.5"], "changes": []}
SWEEP: tuple[str, int, dict[str, Any]] = ("sweep", 5, {})
BEFORE: tuple[str, int, dict[str, Any]] = ("before", 12, {})


def _run(folder: Path, *argv: str) -> Ran:
    with chdir(folder):
        return trace(argv)


def _refused(ran: Ran, said: str) -> None:
    """Refused in these words, the listing of the store's runs next and no pair named."""
    assert ran.code == 1 and ran.out == "", ran.text
    error, *nexts = [line for line in ran.err.splitlines() if not line.startswith("note: ")]
    assert error.startswith("error: ") and said in error, ran.err
    assert nexts == ["  next: poisson-trace runs --store st"], ran.err


@pytest.mark.parametrize("verb", VERBS)
@pytest.mark.parametrize(("runs", "said"), [
    (HUNT, BOTH), ([BEFORE, SWEEP, *HUNT], BOTH), ([*HUNT, SWEEP], ONE), ([SWEEP, HUNT[0]], ONE)],
    ids=["a hunt alone", "two sweeps before it", "a sweep after it", "a sweep before it"])
def test_the_two_words_are_refused_on_a_hunt_s_run(
        tmp_path: Path, verb: str, runs: list[tuple[str, int, dict[str, Any]]], said: str) -> None:
    _store(tmp_path, runs)
    _refused(_run(tmp_path, verb, "previous", "latest", *EVENT, *VERBS[verb]), said)


@pytest.mark.parametrize("verb", VERBS)
def test_the_words_of_a_target_are_refused_the_same(tmp_path: Path, verb: str) -> None:
    _store(tmp_path, HUNT)
    _refused(_run(tmp_path, verb, "previous:agent", "latest:agent", *EVENT, *VERBS[verb]),
             "previous:agent and latest:agent are a Break hunt's runs, not two versions")


@pytest.mark.parametrize("verb", VERBS)
@pytest.mark.parametrize("pair", [("sweep", "latest"), ("latest", "sweep"), ("sweep", "previous:agent")])
def test_one_of_the_words_beside_a_name_is_refused(tmp_path: Path, verb: str, pair: tuple[str, str]) -> None:
    _store(tmp_path, [SWEEP, *HUNT])
    (word,) = [w for w in pair if w != "sweep"]
    _refused(_run(tmp_path, verb, *pair, *EVENT, *VERBS[verb]), f"{word} is a Break hunt's run, not a version")


def test_the_run_that_chooses_the_inputs_is_refused_the_same(tmp_path: Path) -> None:
    _store(tmp_path, [BEFORE, SWEEP, HUNT[1]])
    _refused(_run(tmp_path, "fix-check", "before", "sweep", *EVENT, "--failing-from", "latest", "--max-mde", "0.2"),
             "latest is a Break hunt's run, not a version")


def test_a_hunt_s_run_whose_place_is_not_known_is_refused_as_one(tmp_path: Path) -> None:
    """Where the starts do not tell which run is the newest, and one that may be is a hunt's, the
    refusal offers no command that holds it."""
    _store(tmp_path, [SWEEP, HUNT[0]])
    for name in ("sweep", HUNT[0][0]):
        manifest = tmp_path / "st" / name / "manifest.json"
        held = json.loads(manifest.read_text(encoding="utf-8"))
        manifest.write_text(json.dumps({**held, "created_at": "2026-12-20T09:00:00.000000Z"}), encoding="utf-8")
    ran = _run(tmp_path, "fix-check", "previous", "latest", *EVENT, *VERBS["fix-check"])
    _refused(ran, ONE)
    assert "OLDER" not in ran.text


@pytest.mark.parametrize("verb", VERBS)
def test_the_same_from_python(tmp_path: Path, verb: str) -> None:
    _store(tmp_path, HUNT)
    call = {"fix-check": api.fix_check, "compare": api.compare, "changes": api.changes}[verb]
    more: dict[str, Any] = {"fix-check": {"inputs": "all", "max_mde": 0.2}, "compare": {"max_mde_hr": 1.5}, "changes": {}}[verb]
    with pytest.raises(api.Refusal, match=BOTH) as held:
        call(str(tmp_path / "st"), "previous", "latest", event=["failed"], **more)
    assert len(held.value.next) == 1 and held.value.next[0].startswith("poisson-trace runs ")


# ---------- what is answered as before ----------


def test_two_sweeps_newer_than_a_hunt_are_the_two_versions(tmp_path: Path) -> None:
    _store(tmp_path, [*HUNT, BEFORE, SWEEP])
    ran = _run(tmp_path, "fix-check", "previous", "latest", *EVENT, *VERBS["fix-check"])
    assert ran.code == 0 and "hunt" not in ran.out and "old before against new sweep" in ran.out, ran.text


def test_a_run_without_the_whole_mark_is_a_version(tmp_path: Path) -> None:
    part = {k: v for k, v in MARK.items() if k != "stage"}
    _store(tmp_path, [(name, failing, part) for name, failing, _ in HUNT])
    assert _run(tmp_path, "changes", "previous", "latest", *EVENT).code == 0


def test_runs_given_by_name_or_number_are_answered(tmp_path: Path) -> None:
    _store(tmp_path, HUNT)
    for pair in (("h-1-confirm-1", "h-1-confirm-2"), ("#2", "#1")):
        ran = _run(tmp_path, "fix-check", *pair, *EVENT, *VERBS["fix-check"])
        assert ran.code == 0 and ran.out.startswith("too small to tell  "), ran.text


def test_a_command_on_one_run_takes_the_word(tmp_path: Path) -> None:
    _store(tmp_path, HUNT)
    ran = _run(tmp_path, "where", "latest", *EVENT)
    assert ran.code == 0 and "is part of a Break hunt" in ran.out, ran.text


def test_no_command_printed_for_a_hunt_s_store_names_a_pair_the_rule_refuses(tmp_path: Path) -> None:
    """Every next command of the verbs on a hunt's store, run as printed, is no refusal of two words."""
    _store(tmp_path, HUNT)
    for argv in (["runs", *EVENT], ["where", "latest", *EVENT], ["doctor"],
                 *([v, "previous", "latest", *EVENT, *more] for v, more in VERBS.items())):
        ran = _run(tmp_path, *argv)
        for line in ran.text.splitlines():
            if line.strip().startswith("next: poisson-trace "):
                words = shlex.split(line.split("next: ", 1)[1])[1:]
                assert not {"previous", "latest"} & set(words), line
                assert _run(tmp_path, *words).code == 0, line
