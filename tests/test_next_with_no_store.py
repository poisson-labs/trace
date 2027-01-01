"""A verb that has no store to read, because no ``trace.toml`` is here or the one here names none,
ends on the step that gives it one: the step ``doctor`` names. With a config that names no store
that step is ``init --force`` where the folder holds results, and how to get results where it holds
none. A verb that has a store and lacks only the failures still ends on its own help."""

from __future__ import annotations

from pathlib import Path

import pytest

from poisson_trace.setup import GET_RESULTS
from setup_support import doctor_doc, here, scratch_home, work, write_config  # noqa: F401

VERBS = [["fix-check", "previous", "latest"], ["compare", "previous", "latest"], ["changes", "previous", "latest"],
         ["where", "latest"], ["runs"]]
NO_STORE = 'version = 1\n\n[events]\nfailed = ["missed"]\n'
IDS = [v[0] for v in VERBS]


def _results(folder: Path) -> None:
    """A result file ``init`` reads, so the folder holds results."""
    (folder / "results.csv").write_text("id,outcome\nc1,pass\nc2,fail\n", encoding="utf-8")


def _next(err: str) -> str:
    (line,) = [line for line in err.splitlines() if line.startswith("  next: ")]
    return line.removeprefix("  next: ")


@pytest.mark.parametrize("argv", VERBS, ids=IDS)
def test_with_no_config_the_next_step_is_init(tmp_path: Path, argv: list[str]) -> None:
    ran = here(tmp_path, argv)
    assert (ran.code, ran.out) == (2, ""), ran.text
    assert _next(ran.err) == "poisson-trace init" == doctor_doc(tmp_path)[1]["next"]


@pytest.mark.parametrize("argv", VERBS, ids=IDS)
def test_with_a_config_that_names_no_store_the_next_step_is_doctor_s(tmp_path: Path, argv: list[str]) -> None:
    folder = work(tmp_path)
    write_config(folder, NO_STORE)
    ran = here(folder, argv)
    assert (ran.code, ran.out) == (2, ""), ran.text
    assert _next(ran.err) == GET_RESULTS == doctor_doc(folder)[1]["next"]
    _results(folder)
    ran = here(folder, argv)
    assert (ran.code, ran.out) == (2, ""), ran.text
    assert _next(ran.err) == "poisson-trace init --force" == doctor_doc(folder)[1]["next"]


def test_a_config_given_by_name_is_kept_in_the_step(tmp_path: Path) -> None:
    folder = work(tmp_path)
    write_config(folder, NO_STORE, "other.toml")
    _results(folder)
    ran = here(folder, ["runs", "--config", "other.toml"])
    assert _next(ran.err) == "poisson-trace init --force --config other.toml", ran.err


def test_with_a_store_and_no_failures_it_is_the_verb_s_help(tmp_path: Path) -> None:
    ran = here(tmp_path, ["where", "latest", "--store", "s"])
    assert ran.code == 2 and _next(ran.err) == "poisson-trace where --help", ran.text
