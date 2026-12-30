"""CR.6, CR.7, CR.10, CR.13 to CR.15, CR.22, CR.32 to CR.34 and CR.36: what ``compare`` decides from
the ratio's range, what it offers where it cannot tell, and what it refuses.

- CR.6: nothing failed after is a ratio of 0 with an upper end; nothing before is no ratio, with a
  lower end. Both are said of the steps where both versions still had tries on the same input.
- CR.7: with no variation there is no ratio, no range and no limit, and nothing named as deciding.
- CR.10: different where p is below alpha; else no significant difference where the whole range lies
  inside the size asked, its edge included, on enough tries; else too small to tell.
- CR.13: the tries offered: the fewest whose expected limit is at or under the size asked, always
  more than any input had, and none where the floor decided.
- CR.14: the size the guidance names is one the range accepts, and is null where none is.
- CR.15: each kind's limit is its own tables'.
- CR.22: the first line names the ends of the range that pass the size asked, and only those.
- CR.32: the floor: 20 failures and 10 tries that did not fail in each version, every step counted
  at the smaller number of tries.
- CR.33: a size at or under 1, not a number or infinite is refused before a run is read.
- CR.34: a null limit beside some variation is never called no information.
- CR.36: ``--alpha`` runs from 0.000001 to 0.5 on ``compare``, and is as it was elsewhere.
"""

from __future__ import annotations

import functools
import math
from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from compare_ratio_support import (
    DIFFERENT, NO_DIFFERENCE, SAME_INPUT, TOO_SMALL, Table, decide, ends, expected_sums, floor, limit, limit_of, p_value,
    seed_of, store_of, swapped, tables_of, write_run,
)
from conftest import (
    CS, CS_EVENTS, CS_RECORD, CS_REPLAY, TAU2, TAU2_A, TAU2_B, TAU2_EVENTS, CliResult, Row, build_store, chdir, compare,
    deaths_rows, norm, roots, run_cli,
)
from summaries_support import bold_line, caveats, draw_run, first_line, section, summary

Stores = Callable[[list[Table]], Path]

SHORT: list[Table] = [(60, 200, 74, 200)]
GAP: list[Table] = [(1, 1, 9, 11), (1, 1, 1, 11)]
FIVE: list[Table] = [(0, 5, 1, 1), *[(5, 5, 1, 1)] * 4]
UNEVEN: list[Table] = [(100, 200, 2, 5)]
FLOORED: list[Table] = [(160, 200, 1, 1), (0, 1, 32, 200)]
LEVEL: list[Table] = [(20, 40, 20, 40)]


@pytest.fixture(scope="module")
def stores(tmp_path_factory: pytest.TempPathFactory) -> Stores:
    made: dict[str, Path] = {}

    def store(tables: list[Table]) -> Path:
        if str(tables) not in made:
            made[str(tables)] = store_of(tmp_path_factory.mktemp("pair"), tables)
        return made[str(tables)]

    return store


def _ran(root: Path, size: float, *extra: str) -> CliResult:
    result = compare(root, "a", "b", ["fail"], size, *extra)
    assert result.code == 0, result.text
    return result


def _comparison(root: Path, size: float, *extra: str) -> dict[str, Any]:
    found: dict[str, Any] = _ran(root, size, "--json", *extra).json()["comparison"]
    return found


# ---------- CR.6 ----------


@pytest.mark.parametrize("tables", [[(12, 40, 0, 40)], [(3, 10, 0, 4), (5, 9, 0, 9), (0, 6, 0, 6)]], ids=["one input", "three"])
def test_cr_6_no_failure_after_is_a_ratio_of_nought_with_an_upper_end(stores: Stores, tables: list[Table]) -> None:
    c = _comparison(stores(tables), 1.5)
    assert (c["hazard_ratio"], c["hazard_ratio_lo"]) == (0.0, 0.0)
    assert c["hazard_ratio_hi"] == pytest.approx(ends(tables)[1], rel=1e-9)


@pytest.mark.parametrize("tables", [[(0, 40, 12, 40)], [(0, 4, 3, 10), (0, 9, 5, 9), (0, 6, 0, 6)]], ids=["one input", "three"])
def test_cr_6_no_failure_before_is_no_ratio_with_a_lower_end(stores: Stores, tables: list[Table]) -> None:
    c = _comparison(stores(tables), 1.5)
    assert (c["hazard_ratio"], c["hazard_ratio_hi"]) == (None, None)
    assert c["hazard_ratio_lo"] == pytest.approx(ends(tables)[0], rel=1e-9) and c["hazard_ratio_lo"] > 0


@pytest.mark.parametrize("later", ["after", "before"])
def test_cr_6_every_try_failing_in_both_only_later_in_one(two_run_store, later: str) -> None:  # type: ignore[no-untyped-def]
    early, late = deaths_rows(list(range(1, 21))), deaths_rows(list(range(21, 41)))
    c_ = _comparison(two_run_store(*((early, late) if later == "after" else (late, early))), 100)
    if later == "after":
        assert (c_["hazard_ratio"], c_["hazard_ratio_lo"]) == (0.0, 0.0) and c_["hazard_ratio_hi"] > 0
    else:
        assert (c_["hazard_ratio"], c_["hazard_ratio_hi"]) == (None, None) and c_["hazard_ratio_lo"] > 0
    out = _ran(two_run_store(*((early, late) if later == "after" else (late, early))), 100).out
    assert "Each version failed 20 of 20 tries" in summary(out)["Answer"]
    where = f"{SAME_INPUT[0].upper()}{SAME_INPUT[1:]}, no try failed {later}"
    assert len([line for line in caveats(out) if line.startswith(where)]) == 1
    text = norm(out)
    for at in range(len(text)):
        if text.startswith("no try failed", at):
            near = text[max(0, at - len(SAME_INPUT) - 2) : at + len(SAME_INPUT) + 40]
            assert SAME_INPUT in near.replace("Where both", "where both"), near


# ---------- CR.7 ----------


@pytest.mark.parametrize("tables", [[(20, 20, 20, 20)], [(20, 20, 20, 20), (0, 9, 0, 3)], [(4, 4, 1, 1)] * 6], ids=["one", "two", "six"])
def test_cr_7_no_variation_is_no_ratio_no_range_no_limit_and_no_exception(stores: Stores, tables: list[Table]) -> None:
    for extra in ([], ["--alpha", "0.01"], ["--alpha", "0.5"]):
        c = _comparison(stores(tables), 1.3, *extra)
        assert c["variance"] == 0.0 and c["verdict"] == TOO_SMALL and c["decided_by"] is None
        for key in ("hazard_ratio", "hazard_ratio_lo", "hazard_ratio_hi", "mde_hazard_ratio"):
            assert c[key] is None, key
        assert c["guidance"]["accepts_at"] is None


@pytest.mark.parametrize(("a", "b", "words"), [
    ([("one", False)], [("one", False)], "no death in either run for the events fail; there is no curve to compare"),
    ([("one", True)], [("two", True)], "the runs share no config cell, so there is nothing to stratify by"),
    ([("one", False), ("two", True)], [("one", False), ("three", True)], "no death in either run over the common cells; nothing to compare"),
], ids=["nothing failed", "no input in both", "failures on inputs not in both"])
def test_cr_7_a_pair_refused_before_the_test_is_refused_as_it_was(
    tmp_path: Path, a: list[tuple[str, bool]], b: list[tuple[str, bool]], words: str
) -> None:
    for run, held in (("a", a), ("b", b)):
        rows = [Row({"input": i}, "fail" if failed else "ok", roots(["llm"]), replicate_index=j) for i, failed in held for j in range(3)]
        # a failure with no trace is on no step: the run carries the outcome and places none
        build_store(tmp_path, run, [*rows, Row({"input": "untraced"}, "fail", None)])
    got = compare(tmp_path, "a", "b", ["fail"], 1.5)
    assert (got.code, got.out) == (1, "") and words in norm(got.err), got.text


# ---------- CR.10 ----------


@pytest.mark.parametrize(("tables", "size", "alpha"), [
    (LEVEL, 1.6, 0.05), (LEVEL, 1.5, 0.05), (LEVEL, 1.6, 0.01), (LEVEL, 1.9, 0.01), (LEVEL, 1.2, 0.5),
    ([(60, 200, 90, 200)], 1.5, 0.05), ([(60, 200, 90, 200)], 1.5, 0.001), ([(60, 200, 90, 200)], 3.0, 0.001),
    ([(90, 200, 60, 200)], 100.0, 0.05), (SHORT, 1.5, 0.05), (SHORT, 1.7, 0.05), (UNEVEN, 5.0, 0.05), (FLOORED, 4.0, 0.05),
    ([(0, 40, 2, 40)], 100.0, 0.05), ([(2, 40, 0, 40)], 100.0, 0.05), (GAP, 1.2, 0.05), (GAP, 9.0, 0.05),
], ids=str)
def test_cr_10_the_verdict_is_the_test_s_then_the_range_s(stores: Stores, tables: list[Table], size: float, alpha: float) -> None:
    c = _comparison(stores(tables), size, "--alpha", str(alpha))
    want = decide(tables, size, alpha)
    assert (c["verdict"], c["decided_by"]) == (want.verdict, want.decided_by), (c, want)


def test_cr_10_the_edge_of_the_range_is_inside_and_the_float_under_it_is_not(stores: Stores) -> None:
    c = _comparison(stores(LEVEL), 3)
    edge = max(c["hazard_ratio_hi"], 1.0 / c["hazard_ratio_lo"])
    assert edge == pytest.approx(1.5629371677967, abs=1e-12) and floor(LEVEL).met
    at, under = (_comparison(stores(LEVEL), size) for size in (edge, math.nextafter(edge, 0.0)))
    assert (at["verdict"], under["verdict"]) == (NO_DIFFERENCE, TOO_SMALL)
    assert (at["decided_by"], under["decided_by"]) == ("range", "range")


def test_cr_10_a_limit_above_the_size_asked_does_not_withhold_the_words(stores: Stores) -> None:
    c = compare(TAU2, TAU2_A, TAU2_B, TAU2_EVENTS, 1.5, "--json").json()["comparison"]
    assert c["mde_hazard_ratio"] > 1.5 and c["verdict"] == NO_DIFFERENCE
    low = _comparison(stores([(60, 200, 80, 200)]), 1.6)
    assert low["mde_hazard_ratio"] < 1.6 and low["verdict"] in (TOO_SMALL, DIFFERENT)


# ---------- CR.13 ----------


@functools.cache
def _tries(root: Path, run: str, events: tuple[str, ...]) -> list[tuple[str, int, bool]]:
    from poisson_prove.store import Store
    from poisson_trace.clock import place

    store = Store(root)
    placed = place(store.manifest(run), store.read(run, meta=False, trace="envelope"), store.tally(run),
                   events=frozenset(events), by="kind")
    return [(p.config_hash, p.index, p.died) for p in placed.rows]


@pytest.mark.parametrize(("runs", "tries"), [((TAU2, TAU2_A, TAU2_B, TAU2_EVENTS), 10), ((CS, CS_RECORD, CS_REPLAY, CS_EVENTS), 21)],
                         ids=["tau2", "cs-agents"])
def test_cr_13_the_expected_sums_are_the_mean_of_drawn_runs(runs: tuple[Any, ...], tries: int) -> None:
    from poisson_trace.survival import expected_sums as closed_form
    from poisson_trace.survival import fit_cells

    root, a, b, events = runs
    fit = fit_cells([*_tries(root, a, events), *_tries(root, b, events)])
    got = closed_form(fit, tries)
    assert got == pytest.approx(expected_sums(fit, tries), rel=1e-6)
    rng = np.random.default_rng(seed_of(f"{a} {tries}"))
    drawn = []
    for _ in range(120):
        tables = tables_of(draw_run(rng, fit, tries), draw_run(rng, fit, tries))
        da, na, db, nb = (np.array(v, dtype=float) for v in zip(*tables, strict=True))
        n, d = na + nb, da + db
        w = na * nb / n
        drawn.append((float((w * d / n).sum()), float((w * d * (d - 1) / (n * np.maximum(n - 1, 1))).sum())))
    mean, error = np.mean(drawn, axis=0), np.std(drawn, axis=0, ddof=1) / math.sqrt(len(drawn))
    assert (np.abs(mean - np.array(got)) <= 4.5 * error).all(), (mean, got, error)


@pytest.mark.parametrize(("size", "fewest"), [(1.3, 10), (1.5, 5), (2.0, None)])
def test_cr_13_the_fewest_tries_reach_the_size_and_one_fewer_do_not(size: float, fewest: int | None) -> None:
    from poisson_trace.survival import fit_cells, tries_needed

    fit = fit_cells([*_tries(TAU2, TAU2_A, TAU2_EVENTS), *_tries(TAU2, TAU2_B, TAU2_EVENTS)])
    r = tries_needed(fit, size)
    assert r is not None and r > 1 and (fewest is None or r == fewest)
    reached, short = limit_of(*expected_sums(fit, r)), limit_of(*expected_sums(fit, r - 1))
    assert reached is not None and reached <= size and (short is None or short > size)


def test_cr_13_the_tries_offered_are_the_fewest_where_the_runs_had_less() -> None:
    result = compare(TAU2, TAU2_A, TAU2_B, TAU2_EVENTS, 1.3)
    assert compare(TAU2, TAU2_A, TAU2_B, TAU2_EVENTS, 1.3, "--json").json()["comparison"]["guidance"]["repeats"] == 10
    body = section(result.out, "Guidance")
    assert body[0] == (
        "- tries: 10 per input per version on these 50 inputs. By Trace's estimate 10 is the fewest that would catch a "
        "1.3-fold change, either way, about 4 times in 5; this design has 4"
    )


def test_cr_13_the_tries_offered_are_one_more_than_any_input_had(stores: Stores) -> None:
    c = _comparison(stores(UNEVEN), 1.5)
    assert c["decided_by"] == "range" and c["guidance"]["repeats"] == 201
    line = section(_ran(stores(UNEVEN), 1.5).out, "Guidance")[0]
    assert line.startswith(
        "- tries: 201 per input per version on this input. By Trace's estimate 177 is the fewest that would catch a 1.5-fold "
        "change, either way, about 4 times in 5; this design has 200. Trace also asks for at least 20 failures and at least 10 "
        "tries that did not fail in each version before it says no significant difference; these runs count for 2 and 2 "
        "failures, and 2 and 3 that did not fail."), line


def test_cr_13_no_number_is_offered_where_the_floor_decided() -> None:
    got = compare(CS, CS_RECORD, CS_REPLAY, CS_EVENTS, 5, "--json").json()["comparison"]
    assert got["decided_by"] == "floor" and got["guidance"]["repeats"] is None
    out = compare(CS, CS_RECORD, CS_REPLAY, CS_EVENTS, 5).out
    assert section(out, "Guidance")[0].startswith("- tries: no number offered. "), out
    assert "times on" not in summary(out)["Next"]


def test_cr_13_no_line_says_a_number_is_likely_to_meet_the_floor(stores: Stores) -> None:
    for result in (_ran(stores(UNEVEN), 1.5), _ran(stores([(6, 20, 6, 20)]), 2), compare(CS, CS_RECORD, CS_REPLAY, CS_EVENTS, 5)):
        text = norm(result.out)
        for words in ("likely", "would meet", "would reach the 20", "enough to reach 20"):
            assert words not in text, words


# ---------- CR.14 ----------


@pytest.mark.parametrize(("tables", "size", "alpha"), [
    (LEVEL, 1.3, 0.05), (SHORT, 1.5, 0.05), ([(60, 200, 60, 200)], 1.2, 0.01), ([(22, 40, 20, 40)], 1.3, 0.05),
    ([(30, 60, 25, 50), (12, 40, 15, 40)], 1.1, 0.1), (swapped(SHORT), 1.5, 0.05),
], ids=str)
def test_cr_14_the_size_offered_is_one_the_range_accepts(stores: Stores, tables: list[Table], size: float, alpha: float) -> None:
    extra = ("--alpha", str(alpha))
    c = _comparison(stores(tables), size, *extra)
    assert c["verdict"] == TOO_SMALL and c["decided_by"] == "range"
    offered = c["guidance"]["accepts_at"]
    lo, hi = ends(tables, alpha)
    assert hi is not None
    assert offered == pytest.approx(math.ceil(max(hi, 1.0 / lo) * 1000.0) / 1000.0, abs=1e-12)
    again = _comparison(stores(tables), offered, *extra)
    assert again["verdict"] == NO_DIFFERENCE and again["guidance"] is None
    out = _ran(stores(tables), size, *extra).out
    assert f"--max-mde-hr {offered:.3f}" in norm(" ".join(section(out, "Guidance")))
    assert any(f"`--max-mde-hr {offered:.3f}` accepts these results as they stand." in line for line in caveats(out))


@pytest.mark.parametrize(("tables", "size"), [
    ([(0, 40, 2, 40)], 2), ([(2, 40, 0, 40)], 2), (UNEVEN, 1.2), ([(6, 20, 6, 20)], 2), (FLOORED, 4), ([(20, 20, 20, 20)], 2),
], ids=str)
def test_cr_14_no_size_is_offered_with_an_open_end_or_under_the_floor(stores: Stores, tables: list[Table], size: float) -> None:
    c = _comparison(stores(tables), size)
    assert c["verdict"] == TOO_SMALL and c["guidance"]["accepts_at"] is None
    out = _ran(stores(tables), size).out
    assert "accepts these results" not in out and "accepts this design" not in out and "ceiling:" not in out


def test_cr_14_the_size_is_printed_where_the_limit_is_null(stores: Stores) -> None:
    extra = ("--alpha", "0.000001")
    c = _comparison(stores(LEVEL), 1.5, *extra)
    assert c["mde_hazard_ratio"] is None and floor(LEVEL).met and c["guidance"]["accepts_at"] is not None
    offered = c["guidance"]["accepts_at"]
    assert any(f"`--max-mde-hr {offered:.3f}` accepts these results as they stand." in line
               for line in caveats(_ran(stores(LEVEL), 1.5, *extra).out))


def test_cr_14_guidance_is_only_where_trace_cannot_tell(stores: Stores) -> None:
    for tables, size in ((LEVEL, 2.0), ([(60, 200, 90, 200)], 1.5)):
        assert _comparison(stores(tables), size)["guidance"] is None


# ---------- CR.15 ----------


def test_cr_15_each_kind_s_limit_is_its_own_tables(two_run_store) -> None:  # type: ignore[no-untyped-def]
    held = {
        "a": {"llm": [2, 3, 5, 7, 9, 11, 3, 4, 6, 8, 2, 5], "tool": [4, 6, 8, 3, 5, 9, 10, 2, 4]},
        "b": {"llm": [3, 4, 6, 9, 10, 2, 5, 7, 7, 8, 3], "tool": [2, 5, 7, 12, 3, 4, 6, 9, 11, 8]},
    }
    root = two_run_store(*(deaths_rows(h["llm"]) + deaths_rows(h["tool"], kind="tool", start_rep=20) for h in held.values()))
    d = _ran(root, 100, "--json").json()
    found = {row["cause"]: row["mde_hazard_ratio"] for row in d["per_cause"]}
    want = {}
    for kind in ("llm", "tool"):
        # a try that failed at the other kind is one still going until its step
        runs = [[("A", s, k == kind) for k, steps in h.items() for s in steps] for h in held.values()]
        want[kind] = limit(tables_of(*runs))
    assert want["llm"] is not None and want["llm"] != want["tool"]
    assert found == pytest.approx(want, rel=1e-9)


# ---------- CR.22 ----------


@pytest.mark.parametrize(("tables", "size", "alpha", "words"), [
    (SHORT, "1.5", 0.05, "the range still reaches a 1.5-fold rise"),
    (GAP, "1.2", 0.05, "the range still reaches a 1.2-fold fall"),
    (swapped(GAP), "1.2", 0.05, "the range still reaches a 1.2-fold rise"),
    ([(22, 40, 20, 40)], "1.6922797936187346", 0.05, "the range still reaches a 1.69228-fold fall"),
    (LEVEL, "1.3", 0.05, "the range still reaches a 1.3-fold change either way"),
    ([(0, 40, 2, 40)], "2", 0.05, "the range still reaches a 2-fold rise"),
    ([(0, 40, 1, 40)], "1.5", 0.05, "the range still reaches a 1.5-fold change either way"),
    ([(20, 20, 20, 20)], "1.3", 0.05, "these tries give the test no way to tell the rates apart"),
    (FLOORED, "4", 0.05, "too few tries to rule out a 4-fold change"),
], ids=["a rise", "a fall", "turned round", "a fall by one last digit", "both", "no upper end", "no upper end, both", "no variation", "the floor"])
def test_cr_22_the_first_line_names_the_ends_that_pass_the_size_asked(
    stores: Stores, tables: list[Table], size: str, alpha: float, words: str
) -> None:
    out = _ran(stores(tables), float(size), "--alpha", str(alpha)).out
    assert first_line(out) == (TOO_SMALL, words)
    p = p_value(tables)
    if p is None or words.startswith("too few"):
        return
    c = _comparison(stores(tables), float(size), "--alpha", str(alpha))
    lo, hi = c["hazard_ratio_lo"], c["hazard_ratio_hi"]
    rise, fall = hi is None or hi > float(size), lo == 0.0 or 1.0 / lo > float(size)
    assert ("rise" in words or "either way" in words) == rise and ("fall" in words or "either way" in words) == fall
    assert words.replace("the range", "That range") + "." in summary(out)["Answer"]


def test_cr_22_a_low_end_of_nought_passes_every_size(stores: Stores) -> None:
    assert first_line(_ran(stores([(3, 40, 0, 40)]), 3).out) == (TOO_SMALL, "the range still reaches a 3-fold fall")
    # nothing failed before, and the low end is above one over the size: only a rise is left
    assert first_line(_ran(stores([(0, 40, 3, 40)]), 3).out) == (TOO_SMALL, "the range still reaches a 3-fold rise")


@pytest.mark.parametrize("either_way", [False, True], ids=["a fall alone", "either way"])
def test_cr_22_by_one_last_digit(stores: Stores, either_way: bool) -> None:
    """The size one float under one over the low end, where one over that size is the low end itself."""
    found = 0
    for before, after, n in (
        ((8, 9, 20), (6, 8, 20), (8, 9, 22), (6, 8, 24), (8, 9, 28), (8, 9, 31))
        if either_way
        else ((22, 20, 40), (21, 20, 40), (23, 20, 40), (22, 21, 41), (22, 20, 42), (23, 21, 43), (24, 22, 44), (25, 23, 45))
    ):
        root = stores([(before, n, after, n)])
        lo, hi = (_comparison(root, 9)[k] for k in ("hazard_ratio_lo", "hazard_ratio_hi"))
        size = math.nextafter(1.0 / lo, 0.0)
        if 1.0 / size != lo:
            continue
        found += 1
        assert (hi > size) is either_way
        c = _comparison(root, size)
        assert (c["verdict"], c["decided_by"]) == (TOO_SMALL, "range")
        said = first_line(_ran(root, size).out)[1]
        assert said == f"the range still reaches a {size:g}-fold " + ("change either way" if either_way else "fall")
    assert found


# ---------- CR.32 ----------


@pytest.mark.parametrize(("tables", "met"), [
    ([(20, 30, 20, 30)], True), ([(19, 30, 20, 30)], False), ([(20, 30, 19, 30)], False),
    ([(21, 30, 20, 30)], False), ([(20, 30, 21, 30)], False), ([(20, 30, 0, 0), (20, 30, 20, 30)], True),
    ([(10, 15, 10, 15)] * 2, True), ([(10, 15, 10, 15), (9, 15, 10, 15)], False), ([(100, 150, 20, 30)], True),
    ([(100, 150, 19, 29)], False), ([(95, 150, 20, 30)], False),
], ids=str)
@pytest.mark.parametrize("alpha", ["0.05", "0.01", "0.2"])
def test_cr_32_twenty_failures_and_ten_that_did_not_fail(stores: Stores, tables: list[Table], met: bool, alpha: str) -> None:
    tables = [t for t in tables if t[1] and t[3]]
    assert floor(tables).met is met
    c = _comparison(stores(tables), 9, "--alpha", alpha)
    assert (c["verdict"], c["decided_by"]) == ((NO_DIFFERENCE, "range") if met else (TOO_SMALL, "floor"))
    assert met or c["guidance"]["accepts_at"] is None


def test_cr_32_each_step_counts_at_the_smaller_number_of_tries(stores: Stores) -> None:
    assert sum(t[0] for t in FLOORED) >= 20 and sum(t[2] for t in FLOORED) >= 20  # the runs' totals would do
    c = _comparison(stores(FLOORED), 4)
    assert f"{c['hazard_ratio_lo']:.4f} {c['hazard_ratio_hi']:.4f} {c['p']:.3f}" == "0.3143 3.1751 0.508"
    assert (c["verdict"], c["decided_by"]) == (TOO_SMALL, "floor")


def test_cr_32_tries_outside_the_counted_steps_do_not_count(tmp_path: Path) -> None:
    # 19 failures a side on the shared input, and 40 more on inputs only one run holds
    shared = [("s", 1, j < 19) for j in range(30)]
    for run, own in (("a", "x"), ("b", "y")):
        write_run(tmp_path, run, [*shared, *[(own, 1, j < 40) for j in range(80)]])
    c = _comparison(tmp_path, 9)
    assert (c["verdict"], c["decided_by"]) == (TOO_SMALL, "floor")


def test_cr_32_a_step_that_only_one_version_reached_does_not_count(tmp_path: Path) -> None:
    # 19 failures a side at step 1, where each input had 20 tries of both; the 20th fails at step 9, where on
    # that input only its own version was still going, with one more try that ends there without failing
    def tries(cell: str, at_one: int, at_nine: int) -> list[tuple[str, int, bool]]:
        late = [(cell, 9, True), (cell, 9, False)] * at_nine
        return [(cell, 1, True)] * at_one + late + [(cell, 1, False)] * (20 - at_one - len(late))

    a = [*tries("s", 10, 0), *tries("t", 9, 1)]
    b = [*tries("s", 10, 1), *tries("t", 9, 0)]
    write_run(tmp_path, "a", a)
    write_run(tmp_path, "b", b)
    counts = floor(tables_of(a, b))
    assert counts.failed == (19, 19) and counts.went_on == (21, 21) and not counts.unequal
    c = _comparison(tmp_path, 9)
    assert (c["verdict"], c["decided_by"]) == (TOO_SMALL, "floor")
    out = _ran(tmp_path, 9).out
    assert "these runs count for 19 and 19 failures, and 21 and 21 that did not fail" in out
    # every step that counts had the same number of tries in both versions
    assert "smaller number of tries" not in out


def test_cr_32_it_touches_no_different_and_no_range_that_is_not_inside(stores: Stores) -> None:
    c = _comparison(stores([(2, 30, 15, 30)]), 9)
    assert not floor([(2, 30, 15, 30)]).met and (c["verdict"], c["decided_by"]) == (DIFFERENT, "test")
    c = _comparison(stores([(6, 20, 6, 20)]), 2)
    assert not floor([(6, 20, 6, 20)]).met and (c["verdict"], c["decided_by"]) == (TOO_SMALL, "range")


# ---------- CR.33 and CR.36: what is refused ----------

SIZES = ("1", "0.8", "0", "-2", "0.9999999999999999", "nan", "inf")
OUTSIDE = (0.0, 5e-324, math.nextafter(0.000001, 0.0), math.nextafter(0.5, 1.0), 0.6, 0.0000001, 0.9999999999999999, 1.0, 1.5, math.inf, math.nan)


def _before_anything(tmp_path: Path, argv: list[str], words: str) -> None:
    """Refused in one line with exit code 1, on a store that is not there, saving nothing."""
    for extra in ([], ["--json"], ["--save"], ["--out", "bundle"]):
        with chdir(tmp_path):
            got = run_cli(["compare", "a", "b", "--store", "no-such-store", "--event", "fail", *argv, *extra])
        assert (got.code, got.out, got.err) == (1, "", f"error: {words}\n"), (argv, extra)
        assert list(tmp_path.iterdir()) == []


def _called(tmp_path: Path, **kw: float) -> tuple[int, str]:
    from poisson_trace import api

    with pytest.raises(api.Refusal) as refused:
        api.compare(str(tmp_path / "no-such-store"), "a", "b", event=["fail"], **kw)  # type: ignore[arg-type]
    assert list(tmp_path.iterdir()) == []
    return refused.value.exit_code, refused.value.message


@pytest.mark.parametrize("size", SIZES)
def test_cr_33_the_command_and_the_python_call_refuse_a_size_that_is_none(tmp_path: Path, size: str) -> None:
    words = f"--max-mde-hr takes a number above 1, such as 1.5, not {size}"
    _before_anything(tmp_path, [f"--max-mde-hr={size}"], words)
    assert _called(tmp_path, max_mde_hr=float(size)) == (1, words)


@pytest.mark.parametrize("size", ["1", "0.8", "nan", "inf"])
def test_cr_33_the_config_file_refuses_it_in_the_same_words(tmp_path: Path, size: str) -> None:
    (tmp_path / "trace.toml").write_text(f"version = 1\n\n[check]\nmax_mde_hr = {size}\n", encoding="utf-8")
    with chdir(tmp_path):
        got = run_cli(["compare", "a", "b", "--store", "no-such-store", "--event", "fail"])
    assert got.code == 1 and got.out == ""
    assert f"a number above 1, such as 1.5, not {size}" in got.err, got.err
    assert sorted(p.name for p in tmp_path.iterdir()) == ["trace.toml"]


def test_cr_33_a_size_just_above_one_is_taken(stores: Stores) -> None:
    assert _comparison(stores(LEVEL), 1.0000000000000002)["verdict"] == TOO_SMALL


@pytest.mark.parametrize("alpha", OUTSIDE)
def test_cr_36_compare_refuses_an_alpha_outside_its_span(tmp_path: Path, alpha: float) -> None:
    got = _called(tmp_path, max_mde_hr=1.5, alpha=alpha)
    assert got[0] == 1 and got[1].startswith("--alpha takes a number from 0.000001 to 0.5, not "), got
    shown = got[1].rsplit(" ", 1)[1]
    assert math.isnan(alpha) and shown == "nan" or float(shown) == alpha
    _before_anything(tmp_path, ["--max-mde-hr", "1.5", f"--alpha={alpha!r}"], got[1])


@pytest.mark.parametrize("alpha", ["0.6", "0", "1.5", "nan"])
def test_cr_36_the_line_as_it_is_written(tmp_path: Path, alpha: str) -> None:
    _before_anything(tmp_path, ["--max-mde-hr", "1.5", "--alpha", alpha], f"--alpha takes a number from 0.000001 to 0.5, not {alpha}")


@pytest.mark.parametrize("alpha", ["0.000001", "0.5", "0.0000011", "0.4999"])
def test_cr_36_compare_takes_both_ends_of_the_span_and_between(stores: Stores, alpha: str) -> None:
    from poisson_trace import api

    c = _comparison(stores(SHORT), 1.5, "--alpha", alpha)
    want = ends(SHORT, float(alpha))
    assert (c["hazard_ratio_lo"], c["hazard_ratio_hi"]) == pytest.approx(want, rel=1e-9)
    called = api.compare(str(stores(SHORT)), "a", "b", event=["fail"], max_mde_hr=1.5, alpha=float(alpha))
    assert called.comparison["hazard_ratio_lo"] == c["hazard_ratio_lo"]


@pytest.mark.parametrize("verb", ["fix-check", "changes"])
def test_cr_36_the_other_two_verbs_keep_their_rule(stores: Stores, verb: str) -> None:
    argv = [verb, "a", "b", "--store", str(stores(LEVEL)), "--event", "fail"]
    argv += ["--inputs", "all", "--max-mde", "0.3"] if verb == "fix-check" else []
    for alpha in ("0.6", "0.0000001"):
        assert run_cli([*argv, "--alpha", alpha]).code == 0, alpha
    for alpha in ("0", "1", "1.5"):
        got = run_cli([*argv, "--alpha", alpha])
        assert (got.code, got.out, got.err) == (1, "", "error: --alpha must be strictly between 0 and 1\n"), alpha


# ---------- CR.34 ----------


@pytest.mark.parametrize(("tables", "size", "verdict"), [
    ([(6, 20, 6, 20)], 2, TOO_SMALL),
    ([(1, 1, 0, 1000)] * 25 + [(0, 1000, 1, 1)] * 25, 1.5, NO_DIFFERENCE),
    ([(1, 1, 0, 1)] * 5, 1.5, DIFFERENT),
], ids=["too small to tell", "no significant difference", "different"])
def test_cr_34_a_null_limit_is_never_called_no_information(tmp_path: Path, tables: list[Table], size: float, verdict: str) -> None:
    from poisson_trace import api

    root = store_of(tmp_path, tables)
    result = api.compare(str(root), "a", "b", event=["fail"], max_mde_hr=size)
    c = result.comparison
    assert (c["verdict"], c["mde_hazard_ratio"]) == (verdict, None) and c["variance"] > 0
    out = result.to_markdown()
    text = norm(out)
    for words in ("no information", "no detection limit", "would not be caught", "would be missed", "could not have detected a hazard",
                  "could not have detected any", "no way to tell"):
        assert words not in text, words
    assert (
        "no limit: by Trace's estimate these tries are too few to put a size on what they would catch 4 times in 5"
        in out.splitlines()
    )
    assert bold_line(out).startswith(verdict)
