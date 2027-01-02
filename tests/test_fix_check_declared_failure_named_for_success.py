"""An outcome a run declares a failure is one to the fix check, whatever it is called.

Where no try of two runs failed under any name, the fix check answers that neither version failed,
and a failure named for it that neither run has counts nothing. Whether an outcome is a failure was
asked of a list of words for success alone, which has ``fast``. A run may declare ``fast`` a
failure, and then a misspelt name beside it (``fsat``) has to be refused, as ``changes`` refuses it:
the tries that failed are there under the name that was meant.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import pytest
from declared_support import config_text, run_of, store_of
from setup_support import here, scratch_home, work  # noqa: F401

FIX = ["fix-check", "v1", "v2", "--inputs", "all", "--max-mde", "0.2"]
CHANGES = ["changes", "v1", "v2"]
BOTH = {"failures": ("failed", "fast")}
REFUSED = "error: unknown event fsat; the runs carry the outcomes: fast, ok"


def _folder(tmp: Path, events: Sequence[str], old: Mapping[str, Any], new: Mapping[str, Any],
            carried: Mapping[str, int] | None = None, before: Sequence[Mapping[str, Any]] = ()) -> Path:
    """v1 with 15 tries that succeeded and v2 with what ``carried`` says, each declaring what it
    is given, under a ``trace.toml`` with these failures."""
    folder = work(tmp)
    runs = [*before, run_of("v1", {"ok": 15}, **old), run_of("v2", carried or {"fast": 13, "ok": 2}, **new)]
    store_of(folder / "runs", runs)
    (folder / "trace.toml").write_text(config_text(events), encoding="utf-8")
    return folder


@pytest.mark.parametrize(
    ("old", "new"), [(BOTH, BOTH), ({}, BOTH), (BOTH, {})], ids=["both", "the new run", "the old run"]
)
def test_a_misspelt_name_is_refused_as_changes_refuses_it(tmp_path: Path, old, new) -> None:  # noqa: ANN001
    folder = _folder(tmp_path, ["fsat"], old, new)
    fix, changes = here(folder, FIX), here(folder, CHANGES)
    assert (fix.code, fix.out) == (changes.code, changes.out) and fix.code != 0, fix.text
    assert fix.err.splitlines()[0] == changes.err.splitlines()[0] == REFUSED


def test_the_refusal_ends_on_the_command_that_counts_them(tmp_path: Path) -> None:
    folder = _folder(tmp_path, ["fsat"], BOTH, BOTH)
    nxt = here(folder, FIX).err.splitlines()[-1]
    assert nxt == "  next: poisson-trace fix-check v1 v2 --inputs all --max-mde 0.2 --event failed --event fast"
    answered = here(folder, nxt.removeprefix("  next: poisson-trace ").split())
    assert answered.code == 0 and "failed 13 of 15 tries" in answered.out, answered.text


def test_a_misspelt_name_beside_a_right_one_is_refused(tmp_path: Path) -> None:
    """``failed`` is declared and no try ended in it; ``fsat`` is passed over only where every
    outcome is accounted for, and ``fast`` is not."""
    folder = _folder(tmp_path, ["failed", "fsat"], BOTH, BOTH)
    fix, changes = here(folder, FIX), here(folder, CHANGES)
    assert fix.err.splitlines()[0] == changes.err.splitlines()[0] == REFUSED, fix.text


def test_a_name_given_by_hand_is_refused_the_same_way(tmp_path: Path) -> None:
    folder = _folder(tmp_path, ["fast"], BOTH, BOTH)
    refused = here(folder, [*FIX, "--event", "fsat"])
    assert refused.code != 0 and refused.err.splitlines()[0] == REFUSED, refused.text


def test_runs_gives_no_fix_check_that_is_refused(tmp_path: Path) -> None:
    """A third run has the misspelt name, so ``runs`` lists the store; the two it would compare do
    not, and the command it ends on must not be one the fix check refuses."""
    odd = run_of("v0", {"ok": 14, "fsat": 1})
    folder = _folder(tmp_path, ["fsat"], BOTH, BOTH, before=[odd])
    listed = here(folder, ["runs"])
    assert listed.code == 0, listed.text
    nxt = listed.out.splitlines()[-1].removeprefix("next: poisson-trace ").split()
    assert here(folder, nxt).code == 0, nxt


@pytest.mark.parametrize("declared", [{}, BOTH], ids=["declares nothing", "declares them"])
def test_where_no_try_failed_it_still_answers(tmp_path: Path, declared) -> None:  # noqa: ANN001
    """Every try of both runs ended ``ok``: no name could count one, misspelt or not."""
    folder = _folder(tmp_path, ["fsat"], declared, declared, {"ok": 15})
    fix = here(folder, FIX)
    assert fix.code == 0 and fix.out.splitlines()[0].endswith(
        "neither version failed, on too few tries to rule out a 20-point change"
    ), fix.text
    assert "- event fsat: carried by neither run" in fix.out


def test_a_word_for_success_no_run_declares_stays_one(tmp_path: Path) -> None:
    folder = _folder(tmp_path, ["fsat"], {}, {})
    fix = here(folder, FIX)
    assert fix.code == 0 and "neither version failed" in fix.out.splitlines()[0], fix.text
