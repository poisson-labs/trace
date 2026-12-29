"""CR.26 to CR.28 and CR.35 (the math lane): how often the ratio's range, the words *no significant
difference* and the size these tries would catch are right, on drawn runs and by exact sums.

- CR.26: on 50 inputs of 4 tries with short traces and a true change of 1.5, the typical ratio is
  within 2% of 1.5 and the 95% range holds it between 94 and 97 times in 100.
- CR.27: at a true change of exactly the size asked, *no significant difference* is said of at most
  3.5 in 100 of all pairs drawn, on nine designs with a rise and a fall and on three uneven shapes,
  10,000 pairs a row, each row seeded by its name. Two one-step cases are exact sums, and one of
  them is over the target with the floor off.
- CR.28: a change of the size the limit prints, either way, is caught at least 76 times in 100.
- CR.35: on one input and one step the chance of the wrong words is an exact sum over every
  outcome, at most 3.5 in 100 on 314 pairs of numbers of tries at seven sizes; with the floor at 16
  and 8 one of them is over.

The runs are drawn, and the sums taken, by ``compare_ratio_support``; the ratio, its range and the
limit are the code's own.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np
import pytest

from compare_ratio_support import (
    DESIGNS, FEWEST_FAILED, FEWEST_NOT_FAILED, SHAPES, Blocks, Shape, Table, draw, drawn_rates, floor, inside_by_outcome, p_value,
    read, seed_of, tries_of, wrong_by_exact_sum,
)

pytestmark = pytest.mark.math

PAIRS = 10_000
#: pairs of numbers of tries, 60 to 200 times as many in one version as in the other, each way round
CORNER = [
    pair for m in range(16, 61) for t in (60, 100, 150, 200) if (m * t + 1) * (m + 1) <= 420_000 for pair in ((m * t, m), (m, m * t))
]
SIZES = (1.3, 1.6, 1.8, 1.9, 2.0, 2.1, 2.3)


def _log_rank(tables: list[Table]) -> Any:
    from poisson_trace.survival import logrank_stratified

    return logrank_stratified(*tries_of(tables))


def _range(tables: list[Table], alpha: float = 0.05) -> tuple[float | None, float, float]:
    from poisson_trace.survival import pooled_ratio

    found = pooled_ratio(_log_rank(tables), alpha=alpha)
    assert found is not None
    r, lo, hi = found
    return r, lo, math.inf if hi is None else hi


# ---------- CR.26 ----------


def test_cr_26_the_typical_ratio_is_right_and_the_range_holds_the_truth() -> None:
    rng = np.random.default_rng(seed_of("50 inputs x 4, short traces, 1.5"))
    pairs = 4_000
    h, g = drawn_rates(rng, pairs, 50, "short")
    drawn = draw(rng, h, h * 1.5, g, 4, 4)
    got = [_range(drawn.tables(i)) for i in range(pairs)]
    middle = float(np.median([math.inf if r is None else r for r, _, _ in got]))
    held = sum(lo <= 1.5 <= hi for _, lo, hi in got) / pairs
    assert abs(middle / 1.5 - 1.0) <= 0.02, middle
    assert 0.94 <= held <= 0.97, held


# ---------- CR.27 ----------


def _wrong(shape: Shape, drawn: Blocks) -> int:
    """Of the pairs drawn, those said to be no significant difference: the test and the floor of
    all at once, and the code's range on each of the pairs they leave open."""
    seen = read(drawn)
    open_ = np.flatnonzero((seen.p >= 0.05) & seen.floor)
    said = 0
    for i in open_:
        _, lo, hi = _range(drawn.tables(int(i)))
        said += lo > 0.0 and max(hi, 1.0 / lo) <= shape.size
    return said


@pytest.mark.parametrize("shape", SHAPES, ids=[s.name for s in SHAPES])
def test_cr_27_the_wrong_words_are_said_of_at_most_three_and_a_half_in_100(shape: Shape) -> None:
    wrong = _wrong(shape, shape.blocks(np.random.default_rng(seed_of(shape.name)), PAIRS))
    assert wrong <= 0.035 * PAIRS, wrong


def test_cr_27_by_exact_sums() -> None:
    held = (FEWEST_FAILED, FEWEST_NOT_FAILED)
    for (na, nb), (before, after), fewest, want in (
        ((180, 45), (0.72, 0.48), held, "2.417"),
        # what the floor is for: five tries that happen to look alike
        ((200, 5), (0.81, 0.54), (0, 0), "4.029"),
        ((200, 5), (0.81, 0.54), held, "0.000"),
    ):
        said = inside_by_outcome(na, nb, 1.5, *fewest)
        assert f"{100.0 * wrong_by_exact_sum(na, nb, before, after, said):.3f}" == want


def test_cr_27_the_code_says_the_words_on_the_outcomes_summed() -> None:
    """180 tries against 45 at 1.5: over a net of outcomes, and every one beside the edge."""
    said = inside_by_outcome(180, 45, 1.5, FEWEST_FAILED, FEWEST_NOT_FAILED)
    _held_to_the_code(180, 45, 1.5, said, [(x, y) for x in range(80, 171, 6) for y in range(0, 46)])


# ---------- CR.28 ----------


@pytest.mark.parametrize("way", ["rise", "fall"])
@pytest.mark.parametrize("design", DESIGNS, ids=[f"{d[0]} traces, {d[1]} inputs x {d[2]}" for d in DESIGNS])
def test_cr_28_a_change_of_the_printed_limit_s_size_is_caught(design: tuple[str, int, int, float], way: str) -> None:
    """Runs with no change print a limit, half of them this or less; then pairs of runs on inputs
    drawn alike, changed by exactly that size."""
    from poisson_trace.survival import information_limit

    length, inputs, tries, _ = design
    rng = np.random.default_rng(seed_of(f"limit, {length} {inputs} x {tries}"))
    h, g = drawn_rates(rng, 600, inputs, length)
    level = draw(rng, h, h, g, tries, tries)
    printed = [information_limit(_log_rank(level.tables(i)), alpha=0.05) for i in range(level.pairs)]
    size = float(np.median([math.inf if x is None else x for x in printed]))
    rng = np.random.default_rng(seed_of(f"limit, {length} {inputs} x {tries}, {way}"))
    h, g = drawn_rates(rng, 6_000, inputs, length)
    after = h * size if way == "rise" else h / size
    assert after.max() < 1.0, size
    caught = float((read(draw(rng, h, after, g, tries, tries)).p < 0.05).mean())
    assert caught >= 0.76, (size, caught)


# ---------- CR.35 ----------


def _held_to_the_code(na: int, nb: int, size: float, said: np.ndarray, outcomes: list[tuple[int, int]]) -> None:
    for x, y in outcomes:
        table = [(x, na, y, nb)]
        p = p_value(table)
        if p is None or p < 0.05 or not floor(table).met:
            assert not said[x, y], (na, nb, size, x, y)
            continue
        _, lo, hi = _range(table)
        inside = lo > 0.0 and max(hi, 1.0 / lo) <= size
        assert inside == bool(said[x, y]), (na, nb, size, x, y, lo, hi)


def _worst(na: int, nb: int, size: float, said: np.ndarray) -> float:
    """The largest chance of the words where the change is exactly ``size``, a fall from each rate
    from 0.30 to 1.00 or a rise to it."""
    from scipy.stats import binom

    rates = np.arange(30, 101)[:, None] / 100.0
    high = [binom.pmf(np.arange(n + 1), n, rates) for n in (na, nb)]
    low = [binom.pmf(np.arange(n + 1), n, rates / size) for n in (na, nb)]
    counted = said.astype(float)
    return max(float(((before @ counted) * after).sum(axis=1).max()) for before, after in ((high[0], low[1]), (low[0], high[1])))


@pytest.mark.parametrize("size", SIZES)
def test_cr_35_every_pair_of_numbers_of_tries_by_exact_sums(size: float) -> None:
    assert len(CORNER) == 314
    over, held = {}, 0
    for k, (na, nb) in enumerate(CORNER):
        said = inside_by_outcome(na, nb, size, FEWEST_FAILED, FEWEST_NOT_FAILED)
        worst = _worst(na, nb, size, said)
        if worst > 0.035:
            over[na, nb] = worst
        if k % 12 == 0 and said.any():
            # the outcomes on either side of the edge, on a few rows of the table
            rows = np.flatnonzero(said.any(axis=1))
            edge = [(int(x), int(y) + d) for x in rows[:: max(1, len(rows) // 3)] for y in np.flatnonzero(said[x])[[0, -1]] for d in (-1, 0, 1)]
            _held_to_the_code(na, nb, size, said, [(x, y) for x, y in edge if 0 <= y <= nb])
            held += len(edge)
    assert over == {} and held >= 100, (over, held)


def test_cr_35_a_lower_floor_lets_one_row_over() -> None:
    """The check can fail: of the same rows, 9,000 tries against 45 at 2.1 is over with 16 failures
    and 8 tries that did not fail in place of 20 and 10."""
    assert (9_000, 45) in CORNER and 2.1 in SIZES
    low, held = (
        100.0 * _worst(9_000, 45, 2.1, inside_by_outcome(9_000, 45, 2.1, *fewest)) for fewest in ((16, 8), (FEWEST_FAILED, FEWEST_NOT_FAILED))
    )
    assert f"{low:.2f}" == "3.51" and held < 3.5, (low, held)
