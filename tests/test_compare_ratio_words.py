"""CR.21 and CR.30: the sentences ``compare`` prints about its ratio, its range, what these tries
would catch and what decided, whole, each on a pair of its own.

The words are written out here; the numbers in them are worked out by ``compare_ratio_support``,
which shares nothing with the code that prints them. The per-step rate is named as the sum of
failures per try still going, the range by its own level, and the size these tries would catch
always as an estimate that counts for planning and decides nothing.

- Wherever the floor's two counts are printed, how a try is counted is said once in the Summary
  and once in the report's guidance; that a step counts at the smaller number of tries is said
  exactly where the two versions had unequal tries at a step.
- The caution that the change is taken to be about the same on every input is in every Summary, once.
- Nothing printed, drawn, offered as help or written on a docs page names the estimate used before,
  or says that a hazard ratio could not have been detected, or that results fit a ratio.
- The caution that a ratio is a rough figure on short tries is gone, and its helper with it.
"""

from __future__ import annotations

import contextlib
import inspect
import io
import json
import math
import re
from collections.abc import Callable
from pathlib import Path

import pytest

from compare_ratio_support import Table, ends, floor, limit, ratio, store_of, tries_of, write_run
from conftest import CS, CS_EVENTS, CS_RECORD, CS_REPLAY, TAU2, TAU2_A, TAU2_B, TAU2_EVENTS, compare, norm, run_cli
from summaries_support import bold_line, caveats, first_line, section, summary

ROOT = Path(__file__).resolve().parents[1]

LEVEL: list[Table] = [(20, 40, 20, 40)]
SHORT: list[Table] = [(60, 200, 74, 200)]
WORSE: list[Table] = [(60, 200, 90, 200)]
NONE_BEFORE: list[Table] = [(0, 100, 20, 100)]
NONE_AFTER: list[Table] = [(20, 100, 0, 100)]
ALL_FAIL: list[Table] = [(20, 20, 20, 20)]
FLOOR: list[Table] = [(7, 14, 7, 14)]
UNEVEN: list[Table] = [(100, 200, 2, 5)]
FLOORED: list[Table] = [(160, 200, 1, 1), (0, 1, 32, 200)]
FEW_FAILED: list[Table] = [(15, 40, 15, 40)]
FEW_PASSED: list[Table] = [(35, 40, 35, 40)]

HOW_COUNTED = (
    "A try is counted at each step where one failed on its input, if it was still running there and did not fail there. So one "
    "try can count more than once, and a try that failed later counts too."
)
SMALLER = "A step counts as if both versions had had the smaller number of tries there."
ASKS = (
    "Trace also asks for at least 20 failures and at least 10 tries that did not fail in each version before it says no significant "
    "difference; these runs count for {} and {} failures, and {} and {} that did not fail."
)
ESTIMATE = "The {} times per input is an estimate from these runs' failure rates. Make it a fresh run, judged on its own."
LONGEST = 400  # docs/handover.md: no text of a saved result is longer
SAME_ON_EVERY = (
    "This compares like inputs with each other, at the steps where both versions still had tries, and takes the change to be about "
    "the same on every input. If the change helps some inputs and hurts others, the range and the verdict can be wrong, most of all "
    "where the two versions had very different numbers of tries."
)
NO_SIZE = "By Trace's estimate these tries are too few to put a size on what they would catch 4 times in 5."
MORE_TRIES = "Run more tries of each version, or more inputs, with your own harness, then run `poisson-trace compare` on the two new runs."

Printed = Callable[..., str]


@pytest.fixture(scope="module")
def printed(tmp_path_factory: pytest.TempPathFactory) -> Printed:
    """What ``compare`` prints on a pair of step tables, each asked once."""
    stores: dict[str, Path] = {}
    said: dict[tuple[object, ...], str] = {}

    def out(tables: list[Table], size: float, *extra: str) -> str:
        key = (str(tables), size, *extra)
        if key not in said:
            if str(tables) not in stores:
                stores[str(tables)] = store_of(tmp_path_factory.mktemp("pair"), tables)
            got = compare(stores[str(tables)], "a", "b", ["fail"], size, *extra)
            assert got.code == 0, got.text
            said[key] = got.out
        return said[key]

    return out


def _tail(answer: str) -> str:
    """The Answer from the ratio on: before it, main's own words on how many tries failed."""
    at = answer.index("after against before, the per-step") if "after against before" in answer else answer.index("where both versions")
    return answer[at:]


def _numbers(tables: list[Table], alpha: float = 0.05) -> tuple[float, float, float]:
    r, (lo, hi) = ratio(tables), ends(tables, alpha)
    assert r is not None and hi is not None
    return r, lo, hi


def _limit(tables: list[Table], alpha: float = 0.05) -> float:
    found = limit(tables, alpha)
    assert found is not None
    return found


def _line(out: str, start: str) -> str:
    found = [line for line in out.splitlines() if line.startswith(start)]
    assert len(found) == 1, (start, found)
    return found[0]


# ---------- the Answer, by what decided ----------


def test_cr_21_the_answer_of_a_different(printed: Printed) -> None:
    out = printed(WORSE, 1.5)
    assert first_line(out) == ("different", "over all steps, tries still running fail more often after the change")
    r, lo, hi = _numbers(WORSE)
    answer = summary(out)["Answer"]
    assert answer.startswith("Over all steps, tries still running fail more often after the change. ")
    assert _tail(answer) == f"after against before, the per-step failure rate is {r:.2f} times as high ({lo:.2f} to {hi:.2f})."
    assert f"{r:.2f} {lo:.2f} {hi:.2f}" == "1.50 1.16 1.95"


def test_cr_21_the_answer_of_no_significant_difference(printed: Printed) -> None:
    out = printed(LEVEL, 1.6)
    r, lo, hi = _numbers(LEVEL)
    assert first_line(out)[0] == "no significant difference"
    assert _tail(summary(out)["Answer"]) == (
        f"after against before, the per-step failure rate is {r:.2f} times as high, with a 95% range of {lo:.2f} to {hi:.2f} times "
        "(counting tries as independent). A 1.6-fold change, either way, lies outside it."
    )


def test_cr_21_the_answer_where_the_range_reaches_the_size_asked(printed: Printed) -> None:
    out = printed(SHORT, 1.5)
    r, lo, hi = _numbers(SHORT)
    assert first_line(out) == ("too small to tell", "the range still reaches a 1.5-fold rise")
    assert _tail(summary(out)["Answer"]) == (
        f"after against before, the per-step failure rate is {r:.2f} times as high, with a 95% range of {lo:.2f} to {hi:.2f} times "
        "(counting tries as independent). That range still reaches a 1.5-fold rise."
    )


def test_cr_21_the_answer_where_the_floor_decided(printed: Printed) -> None:
    out = printed(FLOOR, 3)
    r, lo, hi = _numbers(FLOOR)
    assert first_line(out) == ("too small to tell", "too few tries to rule out a 3-fold change")
    start = (
        f"after against before, the per-step failure rate is {r:.2f} times as high, with a 95% range of {lo:.2f} to {hi:.2f} times "
        "(counting tries as independent). A 3-fold change lies outside it, but that rests on too few tries to rule one out."
    )
    assert _tail(summary(out)["Answer"]) == start
    assert summary(out)["Next"] == MORE_TRIES


def test_cr_21_what_the_tries_count_for_where_the_floor_decided(printed: Printed) -> None:
    for tables, size, counted in ((FLOOR, 3, (7, 7, 7, 7)), (FEW_FAILED, 9, (15, 15, 25, 25)), (FEW_PASSED, 9, (35, 35, 5, 5)),
                                  (FLOORED, 4, (0, 1, 1, 0))):
        found = floor(tables)
        assert tuple(int(x + 1e-9) for x in (*found.failed, *found.went_on)) == counted
        out = printed(tables, size)
        assert first_line(out)[1] == f"too few tries to rule out a {size}-fold change"
        assert summary(out)["Answer"].endswith("but that rests on too few tries to rule one out.")
        how = f"{HOW_COUNTED} {SMALLER}" if tables is FLOORED else HOW_COUNTED
        said = caveats(out)
        at = said.index(ASKS.format(*counted))
        assert said[at + 1] == how and at + 2 == len(said)


def test_cr_21_what_these_tries_would_catch_is_a_line_of_its_own(printed: Printed) -> None:
    for tables, size in ((LEVEL, 1.6), (SHORT, 1.5), (LEVEL, 1.3), (FLOOR, 3), (UNEVEN, 1.5), (FLOORED, 4), ([(6, 20, 6, 20)], 2)):
        out, found = printed(tables, size), limit(tables)
        line = NO_SIZE if found is None else (
            f"By Trace's estimate these tries would catch a {found:.2f}-fold change, either way, about 4 times in 5; you asked about "
            f"{size}-fold.")
        assert caveats(out).count(line) == 1 and norm(" ".join(summary(out).values())).count("would catch") == 0
        assert _summary_text(out).count("By Trace's estimate") == 1
    # a difference was found, and with no variation there is no size: nothing to say
    for tables, size in ((WORSE, 1.5), (NONE_AFTER, 1.5), (NONE_BEFORE, 1.5), (ALL_FAIL, 1.3)):
        assert "By Trace's estimate" not in _summary_text(printed(tables, size))


def test_cr_21_no_failure_in_one_version_is_a_line_of_its_own(printed: Printed) -> None:
    for tables, often, said in (
        (NONE_BEFORE, "more", "Where both versions still had tries on the same input, no try failed before, so there is no ratio; the "
         f"95% range starts at {ends(NONE_BEFORE)[0]:.2f} times as high after and has no upper end."),
        (NONE_AFTER, "less", "Where both versions still had tries on the same input, no try failed after; the 95% range runs from 0 to "
         f"{ends(NONE_AFTER)[1]:.2f} times the per-step failure rate before."),
    ):
        out = printed(tables, 1.5)
        assert first_line(out) == ("different", f"over all steps, tries still running fail {often} often after the change")
        assert caveats(out).count(said) == 1
        answer = summary(out)["Answer"]
        assert answer.endswith(" (counting tries as independent).") and "times as high" not in answer and "no try failed" not in answer


def test_cr_21_no_failure_in_one_version_and_no_difference_found(tmp_path: Path) -> None:
    for i, (tables, size, said) in enumerate((
        ([(0, 100, 3, 100)], 1.5, "no try failed before, so there is no ratio; the 95% range starts at {lo:.2f} times as high after and has "
         "no upper end (counting tries as independent). That range still reaches a 1.5-fold rise."),
        ([(3, 100, 0, 100)], 1.5, "no try failed after; the 95% range runs from 0 to {hi:.2f} times the per-step failure rate before "
         "(counting tries as independent). That range still reaches a 1.5-fold {end}."),
    )):
        lo, hi = ends(tables)
        out = compare(store_of(tmp_path / str(i), tables), "a", "b", ["fail"], size).out
        assert first_line(out)[0] == "too small to tell"
        end = "fall" if hi is None or hi <= size else "change either way"
        assert _tail(summary(out)["Answer"]) == "where both versions still had tries on the same input, " + said.format(lo=lo, hi=hi or 0, end=end)


def test_cr_21_the_answer_with_no_variation(printed: Printed) -> None:
    out = printed(ALL_FAIL, 1.3)
    assert first_line(out) == ("too small to tell", "these tries give the test no way to tell the rates apart")
    assert summary(out)["Answer"].endswith(
        "Each version failed 20 of 20 tries; these tries give the test no way to tell the rates apart, so Trace can't say what "
        "change they would catch, and you asked about 1.3-fold.")
    line = _line(out, "no detection limit: ")
    assert "the log-rank's variance is 0 over the common cells" in line and "no information" in line


def test_cr_21_the_answer_where_the_range_reaches_the_size_both_ways(printed: Printed) -> None:
    for tables, size in ((UNEVEN, 1.5), ([(6, 20, 6, 20)], 2)):
        assert limit(tables) is None
        assert summary(printed(tables, size))["Answer"].endswith(f"That range still reaches a {size}-fold change either way.")


# ---------- the report's lines ----------


def test_cr_21_the_ratio_line(printed: Printed) -> None:
    how = "failures per try still going, pooled over steps and inputs, with a score range"
    for tables, alpha, level in ((LEVEL, 0.05, "95%"), (SHORT, 0.01, "99%"), (NONE_AFTER, 0.05, "95%")):
        r, lo, hi = _numbers(tables, alpha)
        out = printed(tables, 1.5, "--alpha", str(alpha))
        assert _line(out, "hazard ratio, after") == f"hazard ratio, after against before: {r:.2f} ({lo:.2f} to {hi:.2f}, {level}); {how}"
    assert _line(printed(NONE_BEFORE, 1.5), "hazard ratio, after") == (
        "hazard ratio, after against before: none, no try failed before where both versions still had tries on the same input "
        f"(from {ends(NONE_BEFORE)[0]:.2f} up, 95%); {how}"
    )
    assert "hazard ratio, after" not in printed(ALL_FAIL, 1.3)


def test_cr_21_the_limit_line(printed: Printed) -> None:
    assert _line(printed(LEVEL, 1.6), "by Trace's estimate") == (
        f"by Trace's estimate these tries would catch a hazard ratio of {_limit(LEVEL):.3f}, or a fall as large, about 4 times in 5 "
        "(α = 0.05)"
    )
    assert _line(printed(SHORT, 1.5, "--alpha", "0.01"), "by Trace's estimate").endswith(
        f"a hazard ratio of {_limit(SHORT, 0.01):.3f}, or a fall as large, about 4 times in 5 (α = 0.01)")
    assert _line(printed(UNEVEN, 1.5), "no limit") == (
        "no limit: by Trace's estimate these tries are too few to put a size on what they would catch 4 times in 5"
    )
    assert "no limit" not in printed(ALL_FAIL, 1.3)


def test_cr_21_the_bold_lines(printed: Printed) -> None:
    _, lo, hi = _numbers(LEVEL)
    assert bold_line(printed(LEVEL, 1.6)) == (
        f"no significant difference (p = 1.000); the 95% range, {lo:.3f} to {hi:.3f}, lies inside 0.625 to 1.6"
    )
    _, lo, hi = _numbers(SHORT)
    assert bold_line(printed(SHORT, 1.5)) == (
        f"too small to tell: the 95% range, {lo:.3f} to {hi:.3f}, does not lie inside 0.667 to 1.5, which was asked for"
    )
    _, lo, hi = _numbers(FLOOR)
    assert bold_line(printed(FLOOR, 3)) == (
        f"too small to tell: the 95% range, {lo:.3f} to {hi:.3f}, lies inside 0.333 to 3, but rests on too few tries"
    )


def test_cr_21_the_per_kind_table(printed: Printed) -> None:
    head = "| kind | deaths A | deaths B | χ² | p | q | would catch about 4 times in 5, by estimate |"
    out = printed(LEVEL, 1.6)
    assert _line(out, "| kind | deaths") == head and _line(out, "| llm | 20 |").endswith(f" | {_limit(LEVEL):.3f} |")
    assert _line(printed(UNEVEN, 1.5), "| llm | 100 |").endswith("| – |")


# ---------- the guidance ----------


def test_cr_21_the_guidance_where_a_number_of_tries_is_offered(printed: Printed) -> None:
    out = printed(LEVEL, 1.5)
    tries = re.match(r"- tries: ([\d,]+) per input per version on this input\. By Trace's estimate \1 is the fewest that would catch a "
                     r"1\.5-fold change, either way, about 4 times in 5; this design has 40$", section(out, "Guidance")[0])
    assert tries, section(out, "Guidance")[0]
    n = tries.group(1)
    assert summary(out)["Next"] == (
        f"Run each version {n} times on this input with your own harness, then run `poisson-trace compare` on the two new runs.")
    assert ESTIMATE.format(n) in caveats(out)
    assert "about half" not in " ".join([*summary(out).values(), *caveats(out)])


def test_cr_21_the_guidance_under_the_floor_with_unequal_tries(printed: Printed) -> None:
    out = printed(UNEVEN, 1.5)
    asks = ASKS.format(2, 2, 2, 3)
    assert section(out, "Guidance")[0] == (
        "- tries: 201 per input per version on this input. By Trace's estimate 177 is the fewest that would catch a 1.5-fold change, "
        f"either way, about 4 times in 5; this design has 200. {asks} ({HOW_COUNTED}) ({SMALLER})"
    )
    assert caveats(out)[-2:] == [f"{ESTIMATE.format(201)} {asks}", f"{HOW_COUNTED} {SMALLER}"]


def test_cr_21_the_guidance_where_the_floor_decided(printed: Printed) -> None:
    out = printed(FLOOR, 3)
    # no number is offered, so nothing is said of what the numbers assume
    assert [line for line in section(out, "Guidance") if not line.startswith("For the share of runs")] == [
        "- tries: no number offered. Trace asks for at least 20 failures and at least 10 tries that did not fail in each version; "
        f"these runs count for 7 and 7 failures, and 7 and 7 that did not fail. ({HOW_COUNTED})"
    ]
    assert "These numbers assume" not in out


def test_cr_21_what_the_guidance_assumes(printed: Printed) -> None:
    assert section(printed(LEVEL, 1.3), "Guidance")[-2] == (
        "These numbers assume each input fails and finishes, step by step, at the rates these two runs show (no change between the "
        "versions), and that the next runs are on the same inputs. It is a guide to the next design and not a promise about it."
    )
    for tables, size in ((LEVEL, 1.3), (SHORT, 1.5), (UNEVEN, 1.5)):
        assert "half the time" not in printed(tables, size) and "expected limit" not in printed(tables, size)


def test_cr_21_the_size_to_accept(printed: Printed) -> None:
    for tables in (LEVEL, SHORT):
        _, lo, hi = _numbers(tables)
        size = math.ceil(max(hi, 1.0 / lo) * 1000.0) / 1000.0
        out = printed(tables, 1.3)
        assert (
            f"If a {size:.2f}-fold change is the smallest that matters to you, and you would have said so before seeing this, "
            f"`--max-mde-hr {size:.3f}` accepts these results as they stand. That changes the label only, not the evidence."
        ) in caveats(out)
        assert _line(out, "- ceiling: ") == f"- ceiling: --max-mde-hr {size:.3f} accepts these results as they stand"


# ---------- how a try is counted, and the caution on every Summary ----------


def _summary_text(out: str) -> str:
    return " ".join([*summary(out).values(), *caveats(out)])


@pytest.mark.parametrize(("tables", "size", "unequal"), [
    (FLOOR, 3, False), (UNEVEN, 1.5, True), (FLOORED, 4, True), ([(6, 20, 6, 20)], 2, False), ([(12, 13, 20, 21), (9, 9, 9, 9)], 1.2, True),
], ids=["the floor", "200 against 5", "the floor, unequal", "the range", "unequal at one step of two"])
def test_cr_21_how_a_try_is_counted_is_said_once_in_each_place(printed: Printed, tables: list[Table], size: float, unequal: bool) -> None:
    out = printed(tables, size)
    guidance = section(out, "Guidance")[0]
    assert not floor(tables).met and floor(tables).unequal is unequal
    for text in (_summary_text(out), guidance):
        assert text.count(HOW_COUNTED) == 1 and text.count(SMALLER) == int(unequal), text


def test_cr_21_the_pair_where_every_try_failed_and_some_did_not_fail_somewhere(tmp_path: Path) -> None:
    # 21 tries a side fail at steps 1 to 4, 18 of them at the first: 3, 2 and 1 went on
    tries = [("one", step, True) for step in [1] * 18 + [2, 3, 4]]
    for run in ("a", "b"):
        write_run(tmp_path, run, tries)
    out = compare(tmp_path, "a", "b", ["fail"], 9).out
    said = summary(out)["Answer"]
    assert "Each version failed 21 of 21 tries" in said
    assert said.endswith("but that rests on too few tries to rule one out.") and ASKS.format(21, 21, 6, 6) in caveats(out)
    assert _summary_text(out).count(HOW_COUNTED) == 1 and SMALLER not in out
    assert "these runs count for 21 and 21 failures, and 6 and 6 that did not fail" in section(out, "Guidance")[0]


def test_cr_21_nothing_is_said_of_the_floor_where_it_is_met(printed: Printed) -> None:
    for tables, size in ((LEVEL, 1.3), (LEVEL, 1.6), (SHORT, 1.5), (WORSE, 1.5)):
        out = printed(tables, size)
        assert "Trace asks for" not in out and "Trace also asks for" not in out and "A try is counted at each" not in out


@pytest.mark.parametrize(("tables", "size"), [
    (WORSE, 1.5), (LEVEL, 1.6), (LEVEL, 1.3), (FLOOR, 3), (ALL_FAIL, 1.3), (NONE_BEFORE, 1.5), (NONE_AFTER, 1.5), (UNEVEN, 1.5),
], ids=["different", "none", "the range", "the floor", "no variation", "none before", "none after", "unequal"])
def test_cr_21_the_caution_on_a_change_that_differs_by_input_is_said_once(printed: Printed, tables: list[Table], size: float) -> None:
    out = printed(tables, size)
    assert caveats(out).count(SAME_ON_EVERY) == 1 and norm(out).count("takes the change to be about the same on every input") == 1


def test_cr_21_turns_are_called_turns_in_the_summary() -> None:
    got = compare(CS, CS_RECORD, CS_REPLAY, CS_EVENTS, 3)
    text = _summary_text(got.out)
    assert "the per-turn failure rate is 1.00 times as high, with a 95% range of 0.42 to 2.37 times" in text
    assert HOW_COUNTED.replace("each step", "each turn") in text and SAME_ON_EVERY.replace("the steps", "the turns") in text
    assert bold_line(got.out) == "too small to tell: the 95% range, 0.422 to 2.368, lies inside 0.333 to 3, but rests on too few tries"


def test_cr_21_the_stored_pair_as_it_is_printed() -> None:
    out = compare(TAU2, TAU2_A, TAU2_B, TAU2_EVENTS, 1.3).out
    assert out.splitlines()[0] == "too small to tell  the range still reaches a 1.3-fold rise"
    assert summary(out)["Answer"].endswith(
        "the per-step failure rate is 1.09 times as high, with a 95% range of 0.84 to 1.42 times (counting tries as independent). "
        "That range still reaches a 1.3-fold rise.")
    assert ("By Trace's estimate these tries would catch a 1.53-fold change, either way, about 4 times in 5; you asked about 1.3-fold."
            in caveats(out))
    assert ("hazard ratio, after against before: 1.09 (0.84 to 1.42, 95%); failures per try still going, pooled over steps and inputs, "
            "with a score range") in out.splitlines()
    assert ("by Trace's estimate these tries would catch a hazard ratio of 1.532, or a fall as large, about 4 times in 5 (α = 0.05)"
            in out.splitlines())
    assert bold_line(out) == "too small to tell: the 95% range, 0.838 to 1.418, does not lie inside 0.769 to 1.3, which was asked for"
    assert any("If a 1.42-fold change is the smallest that matters to you" in c and "`--max-mde-hr 1.418`" in c for c in caveats(out))
    out = compare(TAU2, TAU2_A, TAU2_B, TAU2_EVENTS, 1.5).out
    assert bold_line(out) == "no significant difference (p = 0.521); the 95% range, 0.838 to 1.418, lies inside 0.667 to 1.5"


# ---------- a saved result keeps its promise on length ----------


def _texts(held: object) -> list[str]:
    if isinstance(held, dict):
        return [t for v in held.values() for t in _texts(v)]
    if isinstance(held, list):
        return [t for v in held for t in _texts(v)]
    return [held] if isinstance(held, str) else []


@pytest.mark.parametrize(("tables", "size", "extra"), [
    (WORSE, 1.5, ()), (LEVEL, 1.6, ()), (LEVEL, 1.3, ()), (FLOOR, 3, ()), (FLOORED, 4, ()), (UNEVEN, 1.5, ()), (ALL_FAIL, 1.3, ()),
    ([(4, 100, 0, 100)], 1.234567, ()), ([(0, 100, 4, 100)], 1.234567, ()), ([(1500, 12000, 1523, 12001)], 1.012345, ("--alpha", "0.0123456")),
    ([(2990, 3005, 2987, 2996)], 1.234567, ()),
], ids=["different", "none", "the range", "the floor", "the floor, unequal", "unequal", "no variation", "none after", "none before",
        "large counts", "large counts, the floor"])
def test_cr_21_a_saved_result_passes_its_own_check(tmp_path: Path, tables: list[Table], size: float, extra: tuple[str, ...]) -> None:
    root, (a, b) = tmp_path / "st", tries_of(tables)
    # each run holds a failure on an input of its own, so that a run with none on the shared inputs can be saved too
    write_run(root, "a", [*a, ("own-a", 1, True)])
    write_run(root, "b", [*b, ("own-b", 1, True)])
    assert compare(root, "a", "b", ["fail"], size, *extra, "--out", str(tmp_path / "bundle")).code == 0
    result = json.loads((tmp_path / "bundle" / "result.json").read_text(encoding="utf-8"))
    longest = max(_texts(result), key=len)
    assert len(longest) <= LONGEST, (len(longest), longest)
    checked = run_cli(["handover", "--check", str(tmp_path / "bundle")])
    assert checked.code == 0, checked.err


# ---------- help ----------


def _helped(argv: list[str]) -> str:
    from poisson_trace.cli import main

    said = io.StringIO()
    with contextlib.redirect_stdout(said), pytest.raises(SystemExit) as left:
        main([*argv, "--help"])
    assert left.value.code == 0
    return norm(said.getvalue())


def _help(option: str) -> str:
    text = _helped(["compare"])
    found = re.search(rf"{option} \S+ (.*?)(?= --[a-z]|$)", text[text.index("options") :] if "options" in text else text)
    assert found, text
    return found.group(1)


def test_cr_21_the_help_of_the_two_numbers() -> None:
    assert _help("--max-mde-hr").startswith(
        "the smallest change in the per-step failure rate that would matter to you, as a ratio above 1: 1.5 is half as often again, "
        "or as often divided by 1.5")
    assert _help("--alpha").startswith("the test's level, from 0.000001 to 0.5 (default: 0.05)")


# ---------- the words that are gone ----------

GONE = re.compile(r"\bPeto\b|\bone-step\b|could not have detected a hazard ratio|\b(still )?fits? a ratio|\bfits? the (whole )?range", re.IGNORECASE)


def test_cr_21_nothing_printed_says_the_old_words(printed: Printed, tmp_path: Path) -> None:
    for tables, size in ((WORSE, 1.5), (LEVEL, 1.6), (LEVEL, 1.3), (FLOOR, 3), (ALL_FAIL, 1.3), (NONE_BEFORE, 1.5), (NONE_AFTER, 1.5)):
        for extra in ((), ("--json",)):
            assert not GONE.search(norm(printed(tables, size, *extra))), GONE.search(norm(printed(tables, size, *extra)))
    root = store_of(tmp_path / "st", SHORT)
    assert compare(root, "a", "b", ["fail"], 1.5, "--save", "--out", str(tmp_path / "bundle")).code == 0
    texts = [p for p in tmp_path.rglob("*") if p.suffix in (".md", ".json", ".svg", ".html") and p.is_file()]
    assert {p.suffix for p in texts} == {".md", ".json", ".svg", ".html"}
    for path in texts:
        found = GONE.search(norm(path.read_text(encoding="utf-8")))
        assert not found, (path.name, found)


def test_cr_21_no_help_and_no_docs_page_says_the_old_words() -> None:
    for argv in ([], ["compare"], ["fix-check"], ["changes"], ["where"], ["init"]):
        text = _helped(argv)
        assert text and not GONE.search(text), argv
    pages = [*sorted((ROOT / "docs").rglob("*.md")), ROOT / "README.md"]
    assert len(pages) > 5
    said = {str(p.relative_to(ROOT)): m.group(0) for p in pages if (m := GONE.search(norm(p.read_text(encoding="utf-8"))))}
    assert said == {}


# ---------- CR.30 ----------


def test_cr_30_the_rough_figure_caution_and_its_helper_are_gone(tmp_path: Path) -> None:
    from poisson_trace import core, report, summary, survival

    # short tries: every try ends within three steps, and more than one in ten fails at a step
    root = tmp_path / "store"
    for run, steps in (("a", [1, 1, 2, 2, 3, 3] * 5), ("b", [1, 2, 2, 3, 3, 3] * 5)):
        write_run(root, run, [("one", s, j % 3 != 0) for j, s in enumerate(steps)])
    for size in (1.2, 3, 50):
        text = norm(compare(root, "a", "b", ["fail"], size).out)
        assert "rough figure" not in text and "one in ten of the tries still going" not in text
    for module in (core, report, summary, survival):
        assert not [n for n, _ in inspect.getmembers(module) if n in ("MANY_AT_ONE_STEP", "many_at_one_step")], module.__name__
        assert "rough figure" not in inspect.getsource(module)
