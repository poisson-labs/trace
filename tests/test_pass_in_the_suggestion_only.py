"""``pass`` is left out of the failures ``init`` suggests. Anywhere else it is an outcome like another:
a failure word that two runs which carry ``pass`` do not hold is refused, since it may be misspelt."""

from __future__ import annotations

from pathlib import Path

import pytest

from fixcheck_support import Obs, build_run
from look_support import Ran, chdir, trace
from setup_support import here, scratch_home, tty, work  # noqa: F401

SECOND = "2026-01-02T00:00:00.000000Z"
LOOKS = ["--inputs", "all", "--max-mde", "0.2"]


def _two(folder: Path, *words: str) -> None:
    for run, at in (("old", "2026-01-01T00:00:00.000000Z"), ("new", SECOND)):
        build_run(folder / "st", run, [Obs(f"i{i}", words[i % len(words)]) for i in range(30)], created_at=at)


def _fix_check(folder: Path, event: str) -> Ran:
    with chdir(folder):
        return trace(["fix-check", "old", "new", "--store", "st", "--event", event, *LOOKS])


@pytest.mark.parametrize("words", [("pass",), ("pass", "solved")])
def test_a_failure_word_runs_of_pass_do_not_carry_is_refused(tmp_path: Path, words: tuple[str, ...]) -> None:
    """One of these failures is called ``pass`` by a detector that passes when it finds the fault."""
    _two(tmp_path, *words)
    ran = _fix_check(tmp_path, "fial")
    assert ran.code == 1 and ran.err.startswith(f"error: unknown event fial; the runs carry the outcomes: {', '.join(words)}"), ran.text


def test_runs_of_other_words_for_success_still_say_neither_failed(tmp_path: Path) -> None:
    _two(tmp_path, "solved", "ok")
    ran = _fix_check(tmp_path, "unsolved")
    assert ran.code == 0 and "neither version failed" in ran.out.splitlines()[0], ran.text


def test_doctor_does_not_say_that_pass_leaves_no_failure_to_set(tmp_path: Path) -> None:
    folder = work(tmp_path)
    _two(folder, "pass", "solved")
    (folder / "trace.toml").write_text('version = 1\n[store]\npath = "st"\n', encoding="utf-8")
    ran = here(folder, ["doctor"])
    assert ran.code == 4 and "words for success" not in ran.out and "no failures set; run poisson-trace init" in ran.out, ran.text


def test_init_s_default_still_leaves_pass_out(tmp_path: Path) -> None:
    folder = work(tmp_path)
    _two(folder, "pass", "fail", "solved")
    ran = tty(["init"], [""], cwd=folder, interrupt=True)
    assert ran.code == 0 and "  1) fail " in ran.err and "separated by commas [1]" in ran.err, ran.text
