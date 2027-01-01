"""One ``trace.toml`` serves a store whose runs call a failure by two words.

Of the failures the config lists, those the chosen runs carry or declare are counted, and the
others are passed over by name: on the screen under the verdict, as a note beside ``--json``. Where
the runs have none of them the command is refused, and the refusal ends on the command given with
the failures the runs' own records name. A failure typed with ``--event`` is never passed over."""

from __future__ import annotations

import json
import shlex
from pathlib import Path

import pytest

from declared_support import config_text, run_of, store_of
from look_support import Ran, chdir, trace
from poisson_trace import api

VERBS = {"fix-check": ["--inputs", "all", "--max-mde", "0.5"], "changes": []}
RUNS = [
    run_of("bill-1", {"unpaid": 8, "ok": 7}, target="billing", failures=["unpaid"], successes=["ok"]),
    run_of("bill-2", {"unpaid": 3, "ok": 12}, target="billing", failures=["unpaid"], successes=["ok"]),
    run_of("code-1", {"failed": 9, "passed": 6}, target="coding", failures=["failed"], outcomes=["failed", "passed"]),
    run_of("code-2", {"failed": 2, "passed": 13}, target="coding", failures=["failed"], outcomes=["failed", "passed"]),
]
TWO = "passes over {}, a failure in trace.toml that neither run carries or declares"
ONE = "passes over {}, a failure in trace.toml that this run does not carry or declare"


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    store_of(tmp_path / "runs", RUNS)
    (tmp_path / "trace.toml").write_text(config_text(["unpaid", "failed"]), encoding="utf-8")
    return tmp_path


def _run(folder: Path, *argv: str) -> Ran:
    with chdir(folder):
        return trace(argv)


def _nexts(ran: Ran) -> list[str]:
    return [line.removeprefix("  next: ") for line in ran.err.splitlines() if line.startswith("  next: ")]


@pytest.mark.parametrize("verb", VERBS)
@pytest.mark.parametrize(("pair", "passed"), [(("bill-1", "bill-2"), "failed"), (("code-1", "code-2"), "unpaid")])
def test_two_runs_are_answered_and_the_word_passed_over_is_named(
        folder: Path, verb: str, pair: tuple[str, str], passed: str) -> None:
    ran = _run(folder, verb, *pair, *VERBS[verb])
    assert ran.code == 0, ran.text
    assert f"  {TWO.format(passed)}\n" in ran.out and ran.text.count("passes over") == 1
    kept = {"failed": "unpaid", "unpaid": "failed"}[passed]
    alone = _run(folder, verb, *pair, *VERBS[verb], "--event", kept)
    assert ran.out.replace(f"  {TWO.format(passed)}\n", "") == alone.out.replace(f" --event {kept}", "")


@pytest.mark.parametrize("verb", VERBS)
def test_the_json_counts_the_words_taken_and_a_note_names_the_other(folder: Path, verb: str) -> None:
    ran = _run(folder, verb, "code-1", "code-2", *VERBS[verb], "--json")
    assert ran.code == 0, ran.text
    assert json.loads(ran.out)["events"] == ["failed"]
    assert f"note: {TWO.format('unpaid')}\n" in ran.err


def test_where_says_the_same_of_one_run(folder: Path) -> None:
    ran = _run(folder, "where", "code-2")
    assert ran.code == 0 and f"  {ONE.format('unpaid')}\n" in ran.out, ran.text
    ran = _run(folder, "where", "code-2", "--json")
    assert f"note: {ONE.format('unpaid')}\n" in ran.err


def test_compare_answers_and_names_the_word_too(tmp_path: Path) -> None:
    store_of(tmp_path / "runs", RUNS[2:], traced=True)
    (tmp_path / "trace.toml").write_text(config_text(["unpaid", "failed"]), encoding="utf-8")
    ran = _run(tmp_path, "compare", "code-1", "code-2", "--max-mde-hr", "1.5")
    assert ran.code == 0 and f"  {TWO.format('unpaid')}\n" in ran.out, ran.text
    ran = _run(tmp_path, "compare", "code-1", "code-2", "--max-mde-hr", "1.5", "--json")
    assert json.loads(ran.out)["events"] == ["failed"] and f"note: {TWO.format('unpaid')}\n" in ran.err, ran.text


def test_python_gets_the_note(folder: Path) -> None:
    with chdir(folder):
        found = api.fix_check("runs", "code-1", "code-2", config="trace.toml", inputs="all", max_mde=0.5)
    assert TWO.format("unpaid") in found.notes


def test_a_declared_word_no_try_carries_is_not_passed_over(tmp_path: Path) -> None:
    store_of(tmp_path / "runs", [
        run_of(n, {"unpaid": k, "ok": 15 - k}, failures=["unpaid", "blocked"], successes=["ok"])
        for n, k in (("a", 8), ("b", 3))])
    (tmp_path / "trace.toml").write_text(config_text(["unpaid", "blocked"]), encoding="utf-8")
    ran = _run(tmp_path, "fix-check", "a", "b", *VERBS["fix-check"])
    assert ran.code == 0 and "passes over" not in ran.text, ran.text


@pytest.mark.parametrize("argv", [
    ["fix-check", "code-1", "code-2", *VERBS["fix-check"]], ["changes", "code-1", "code-2"], ["where", "code-2"]])
def test_none_of_the_words_is_refused_with_the_right_command(folder: Path, argv: list[str]) -> None:
    (folder / "trace.toml").write_text(config_text(["unpiad", "blocked"]), encoding="utf-8")
    ran = _run(folder, *argv)
    assert ran.code == 1 and ran.out == "", ran.text
    assert "error: unknown event blocked, unpiad; the run" in ran.err and "passes over" not in ran.err
    assert _nexts(ran) == [" ".join(["poisson-trace", *argv, "--event", "failed"])]
    assert _run(folder, *shlex.split(_nexts(ran)[0])[1:]).code == 0


@pytest.mark.parametrize("typed", [["--event", "flaed"], ["--event=flaed"], ["--event", "flaed", "--event", "nope"]])
def test_a_typed_word_is_refused_and_the_next_has_the_right_one_in_its_place(folder: Path, typed: list[str]) -> None:
    ran = _run(folder, "fix-check", "bill-1", "bill-2", *typed, "--inputs", "all", "--max-mde", "0.5")
    assert ran.code == 1 and ran.out == "", ran.text
    assert _nexts(ran) == ["poisson-trace fix-check bill-1 bill-2 --event unpaid --inputs all --max-mde 0.5"]


def test_one_typed_word_of_two_unknown_is_still_refused(folder: Path) -> None:
    ran = _run(folder, "where", "bill-1", "--event", "unpaid", "--event", "failed")
    assert ran.code == 1 and "unknown event failed" in ran.err, ran.text


def test_runs_is_refused_with_the_same_kind_of_next(folder: Path) -> None:
    ran = _run(folder, "runs", "--event", "nope")
    assert ran.code == 1, ran.text
    (line,) = _nexts(ran)
    assert sorted(shlex.split(line)[2:]) == sorted(["--event", "failed", "--event", "unpaid"])


def test_no_command_is_made_up_where_the_record_says_nothing(tmp_path: Path) -> None:
    store_of(tmp_path / "runs", [run_of("a", {"broken": 8, "ok": 7})])
    ran = _run(tmp_path, "where", "a", "--store", "runs", "--event", "nope")
    assert ran.code == 1 and "the run carries the outcomes: broken, ok" in ran.err, ran.text
    assert _nexts(ran) == []


def test_python_s_refusal_carries_the_same_command(folder: Path) -> None:
    with chdir(folder), pytest.raises(api.Refusal) as refused:
        api.where("runs", "code-2", event=["nope"])
    assert refused.value.next == ("poisson-trace where code-2 --store runs --event failed",)


# ---------- a word is passed over only where every outcome of the runs is accounted for ----------

MISSPELT = ["unpaid", "crahs"]
ALL = {**VERBS, "compare": ["--max-mde-hr", "1.5"]}


def _misspelt(folder: Path, declares: bool) -> None:
    """The new version crashed in 13 of 15 tries, and the config misspells ``crash``."""
    said = {"failures": ["unpaid", "crash"], "successes": ["ok"]} if declares else {}
    store_of(folder / "runs", [run_of("v1", {"unpaid": 8, "ok": 7}, **said), run_of("v2", {"crash": 13, "ok": 2}, **said)], traced=True)
    (folder / "trace.toml").write_text(config_text(MISSPELT), encoding="utf-8")


@pytest.mark.parametrize("more", [[], ["--json"]])
@pytest.mark.parametrize("declares", [True, False])
@pytest.mark.parametrize("verb", ALL)
def test_a_misspelt_word_is_refused_and_never_a_verdict(tmp_path: Path, verb: str, declares: bool, more: list[str]) -> None:
    _misspelt(tmp_path, declares)
    ran = _run(tmp_path, verb, "v1", "v2", *ALL[verb], *more)
    assert ran.code == 1 and "passes over" not in ran.text, ran.text
    assert "unknown event crahs; the runs carry the outcomes: crash, ok, unpaid" in ran.text
    line = " ".join(["poisson-trace", verb, "v1", "v2", *ALL[verb], *more, "--event", "crash", "--event", "unpaid"])
    assert (line in ran.text) is declares


@pytest.mark.parametrize("declares", [True, False])
def test_where_refuses_it_on_the_run_that_has_the_outcome(tmp_path: Path, declares: bool) -> None:
    said = {"failures": ["unpaid", "crash"], "successes": ["ok"]} if declares else {}
    store_of(tmp_path / "runs", [run_of("v2", {"unpaid": 2, "crash": 11, "ok": 2}, **said)])
    (tmp_path / "trace.toml").write_text(config_text(MISSPELT), encoding="utf-8")
    ran = _run(tmp_path, "where", "v2")
    assert ran.code == 1 and "unknown event crahs; the run carries the outcomes: crash, ok, unpaid" in ran.err, ran.text


def test_an_outcome_the_record_says_nothing_of_is_not_passed_by_in_silence(tmp_path: Path) -> None:
    """``refunded`` is declared neither way and is no word for success, so what it means is not known."""
    store_of(tmp_path / "runs", [
        run_of(n, {"unpaid": k, "refunded": 2, "ok": 13 - k}, failures=["unpaid"], successes=["ok"]) for n, k in (("a", 8), ("b", 3))])
    (tmp_path / "trace.toml").write_text(config_text(["unpaid", "refnuded"]), encoding="utf-8")
    ran = _run(tmp_path, "fix-check", "a", "b", *VERBS["fix-check"])
    assert ran.code == 1 and "unknown event refnuded" in ran.err, ran.text


def test_a_success_of_one_run_does_not_stand_for_the_other_s_failure(tmp_path: Path) -> None:
    store_of(tmp_path / "runs", [
        run_of("a", {"unpaid": 8, "late": 7}, failures=["unpaid"], successes=["late"]),
        run_of("b", {"unpaid": 3, "late": 12}, failures=["unpaid", "late"])])
    (tmp_path / "trace.toml").write_text(config_text(["unpaid", "laet"]), encoding="utf-8")
    ran = _run(tmp_path, "fix-check", "a", "b", *VERBS["fix-check"])
    assert ran.code == 1 and "unknown event laet" in ran.err, ran.text


@pytest.mark.parametrize("verb", VERBS)
def test_runs_that_declare_nothing_are_answered_where_the_rest_are_words_for_success(tmp_path: Path, verb: str) -> None:
    store_of(tmp_path / "runs", [run_of(n, {"unpaid": k, "ok": 10 - k, "pass": 5}) for n, k in (("a", 8), ("b", 3))])
    (tmp_path / "trace.toml").write_text(config_text(["unpaid", "failed"]), encoding="utf-8")
    ran = _run(tmp_path, verb, "a", "b", *VERBS[verb])
    assert ran.code == 0 and TWO.format("failed") in ran.out, ran.text


def test_a_declared_success_of_any_name_is_accounted_for(tmp_path: Path) -> None:
    store_of(tmp_path / "runs", [
        run_of(n, {"unpaid": k, "escalated": 15 - k}, failures=["unpaid"], successes=["escalated"]) for n, k in (("a", 8), ("b", 3))])
    (tmp_path / "trace.toml").write_text(config_text(["unpaid", "failed"]), encoding="utf-8")
    ran = _run(tmp_path, "fix-check", "a", "b", *VERBS["fix-check"])
    assert ran.code == 0 and TWO.format("failed") in ran.out, ran.text
