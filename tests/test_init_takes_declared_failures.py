"""``init`` takes which outcomes are failures from the runs' own record where the record says.

A run Prove swept may declare its failures and its successes. Where every run read declares its
failures, those are the answer and nothing is asked; the list of words that mean success stands in
only for a run that declares none. What a record declares and what the tries carry may differ, and
``init`` says where they do."""

from __future__ import annotations

from pathlib import Path

import pytest

from declared_support import run_of, store_of
from setup_support import config, doctor_doc, here, init_yes, scratch_home, tty, work  # noqa: F401

WHICH = "Which outcomes count as a failure?"
GUESS = "The default is a guess: every outcome whose name is not a word for success."
TAKEN = "Failures: {}, as the runs' own record declares. To count others, give --event.\n"


def _events(folder: Path) -> list[str]:
    return list(config(folder)["events"]["failed"])


def test_the_declared_failures_are_taken_and_nothing_is_asked(tmp_path: Path) -> None:
    """``escalated`` is no word for success, and the run says it is no failure either."""
    folder = work(tmp_path)
    store_of(folder / "runs", [
        run_of("one", {"unpaid": 4, "escalated": 3, "ok": 8}, failures=["unpaid"], successes=["escalated", "ok"])])
    ran = tty(["init"], [], cwd=folder)
    assert ran.code == 0, ran.text
    assert WHICH not in ran.err and TAKEN.format("unpaid") in ran.err
    assert _events(folder) == ["unpaid"]


def test_a_declared_word_for_success_is_a_failure_all_the_same(tmp_path: Path) -> None:
    folder = work(tmp_path)
    store_of(folder / "runs", [run_of("one", {"fast": 5, "slow": 10}, failures=["fast"], successes=["slow"])])
    ran = init_yes(folder)
    assert ran.code == 0 and TAKEN.format("fast") in ran.err, ran.text
    assert _events(folder) == ["fast"]


def test_the_failures_of_every_run_are_taken_together(tmp_path: Path) -> None:
    folder = work(tmp_path)
    store_of(folder / "runs", [
        run_of("one", {"unpaid": 4, "ok": 11}, failures=["unpaid"], successes=["ok"]),
        run_of("two", {"failed": 9, "passed": 6}, failures=["failed"], outcomes=["failed", "passed"])])
    ran = init_yes(folder)
    assert ran.code == 0 and TAKEN.format("failed and unpaid") in ran.err, ran.text
    assert _events(folder) == ["failed", "unpaid"]
    assert "neither" not in ran.err, "passed is a word for success, so its place is known"


def test_a_declared_failure_no_try_ended_in_is_kept_and_said(tmp_path: Path) -> None:
    folder = work(tmp_path)
    store_of(folder / "runs", [
        run_of("one", {"unpaid": 4, "ok": 11}, failures=["unpaid", "blocked"], successes=["ok"])])
    ran = init_yes(folder)
    assert "  no try has ended in blocked yet\n" in ran.err, ran.text
    assert _events(folder) == ["unpaid", "blocked"]
    code, doc = doctor_doc(folder)
    assert (code, doc["verdict"]) == (0, "ok"), doc
    assert here(folder, ["where", "latest"]).code == 0


def test_several_such_words_take_one_line(tmp_path: Path) -> None:
    folder = work(tmp_path)
    store_of(folder / "runs", [run_of(
        "one", {"unpaid": 4, "refunded": 3, "held": 2, "ok": 6}, failures=["unpaid", "blocked", "lost", "late"])])
    err = init_yes(folder).err
    assert "  no try has ended in blocked, late or lost yet\n" in err, err
    assert "  refunded and held are declared neither a failure nor a success: not counted as failures\n" in err


def test_an_outcome_the_record_says_nothing_of_is_named_and_not_counted(tmp_path: Path) -> None:
    folder = work(tmp_path)
    store_of(folder / "runs", [
        run_of("one", {"unpaid": 4, "refunded": 3, "ok": 8}, failures=["unpaid"], successes=["ok"])])
    ran = init_yes(folder)
    assert "  refunded is declared neither a failure nor a success: not counted as a failure\n" in ran.err
    assert _events(folder) == ["unpaid"]


def test_a_failure_of_one_run_and_a_success_of_another_is_counted_and_said(tmp_path: Path) -> None:
    folder = work(tmp_path)
    store_of(folder / "runs", [
        run_of("one", {"late": 4, "ok": 11}, failures=["late"], successes=["ok"]),
        run_of("two", {"late": 4, "lost": 11}, failures=["lost"], successes=["late"])])
    ran = init_yes(folder)
    assert "  late is a failure in some runs and a success in others: counted as a failure\n" in ran.err
    assert sorted(_events(folder)) == ["late", "lost"]


def test_a_run_that_declares_none_is_still_asked_about(tmp_path: Path) -> None:
    """The word list stands in for that run alone: ``escalated`` is the other run's success."""
    folder = work(tmp_path)
    store_of(folder / "runs", [
        run_of("one", {"unpaid": 4, "escalated": 3, "ok": 8}, failures=["unpaid"], successes=["escalated", "ok"]),
        run_of("two", {"broken": 5, "ok": 10})])
    ran = tty(["init"], [""], cwd=folder)
    assert ran.code == 0 and WHICH in ran.err, ran.text
    assert "Some of these runs don't say which outcomes are failures." in ran.err and GUESS not in ran.err
    assert sorted(_events(folder)) == ["broken", "unpaid"]


@pytest.mark.parametrize("declared", [{}, {"successes": ["ok"]}])
def test_runs_that_declare_no_failure_are_asked_about_as_before(tmp_path: Path, declared: dict[str, list[str]]) -> None:
    folder = work(tmp_path)
    store_of(folder / "runs", [run_of("one", {"broken": 5, "ok": 10}, **declared)])
    ran = tty(["init"], [""], cwd=folder)
    assert ran.code == 0 and WHICH in ran.err and GUESS in ran.err, ran.text
    assert "own record" not in ran.err
    assert _events(folder) == ["broken"]


def test_a_failure_given_wins_over_the_declared_ones(tmp_path: Path) -> None:
    folder = work(tmp_path)
    store_of(folder / "runs", [
        run_of("one", {"unpaid": 4, "ok": 11}, failures=["unpaid", "blocked"], successes=["ok"])])
    ran = init_yes(folder, "--event", "blocked")
    assert ran.code == 0, ran.text
    assert _events(folder) == ["blocked"], "a declared word is known though no try carries it"
    ran = init_yes(folder, "--force", "--event", "blokced")
    assert ran.code == 1 and "unknown event blokced; its one run carries the outcomes: ok, unpaid" in ran.err


def test_a_config_with_no_failures_is_completed_from_the_record(tmp_path: Path) -> None:
    folder = work(tmp_path)
    store_of(folder / "runs", [run_of("one", {"unpaid": 4, "ok": 11}, failures=["unpaid"], successes=["ok"])])
    (folder / "trace.toml").write_text('version = 1\n\n[store]\npath = "runs"\n', encoding="utf-8")
    ran = tty(["init"], [], cwd=folder)
    assert ran.code == 0 and WHICH not in ran.err, ran.text
    assert _events(folder) == ["unpaid"]
