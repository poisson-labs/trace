"""CR.1 to CR.5, CR.9, CR.11, CR.12, CR.29, CR.31 and CR.37: the ratio ``compare`` estimates, its
range, its detection limit and the search that finds the range's ends.

- CR.1: the ratio is the after version's failures over the before version's, each step weighed by
  how many tries the other version had there, as worked out in exact fractions; exactly 1 where the
  two are level to rounding.
- CR.2: 2,500 and 3,750 of 10,000 is 1.50 (1.44 to 1.56).
- CR.3: the ratio is on the side of 1 the two sums are, and the direction says the same.
- CR.4: the range leaves out 1 exactly where the test says different.
- CR.5: the versions changed about turn the ratio and both ends over, and leave p.
- CR.9: each end is where the score meets the line, and the ratio lies between them.
- CR.11: the detection limit solves its equation, and is null where no fall does.
- CR.12: the same tries twice over never raise the limit nor widen the range.
- CR.29: the three take at most three times what the test takes on a large pair.
- CR.31: the range is one stretch: the one that holds the ratio where the test says different, else
  from the lowest ratio that fits to the highest.
- CR.37: the search ends, or says so in one line.

The expected numbers are ``compare_ratio_support``'s, which shares no code with the package.
"""

from __future__ import annotations

import json
import math
import time
from decimal import Decimal
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from compare_ratio_support import (
    SPLITTING, Table, direction, drawn_rates, drawn_tries, ends, grid_ends, grid_scores, level, limit, limit_of, p_value, ratio, score, seed_of,
    seeded_tables, store_of, sums, swapped, tables_of, tries_of, write_run, z_of,
)
from conftest import compare

ALPHAS = (0.01, 0.05, 0.1)
#: ten inputs of 1 try against 9, one failure each, one of them before: the two sums are level
TEN_LEVEL: list[Table] = [(1, 1, 0, 9), *[(0, 1, 1, 9)] * 9]
#: Two sums that are the same fraction, 41/22, and come out a last digit apart as floats.
LAST_DIGIT: list[Table] = [(20, 20, 1, 2), (1, 21, 1, 1)]
#: 327 inputs where every try fails beside one of 28 against 32
NEARLY_ALL: list[Table] = [*[(32, 32, 32, 32)] * 327, (28, 32, 32, 32)]
FIVE: list[Table] = [(0, 5, 1, 1), *[(5, 5, 1, 1)] * 4]
TWO: list[Table] = [(14, 14, 0, 1), (0, 18, 2, 2)]
GAP: list[Table] = [(1, 1, 9, 11), (1, 1, 1, 11)]
BESIDE: list[Table] = [(8, 8, 0, 1), (0, 2, 22, 22)]
HAND: list[list[Table]] = [
    [(60, 200, 90, 200)], [(20, 40, 20, 40)], [(100, 200, 2, 5)], [(1, 3, 2, 7), (4, 9, 1, 2), (3, 3, 5, 6)],
    [(160, 200, 1, 1), (0, 1, 32, 200)], TEN_LEVEL, FIVE, TWO, GAP, BESIDE,
]


def _lr(tables: list[Table]) -> Any:
    from poisson_trace.survival import logrank_stratified

    return logrank_stratified(*tries_of(tables))


def _ranged(tables: list[Table], alpha: float = 0.05) -> tuple[float | None, float, float | None]:
    from poisson_trace.survival import pooled_ratio

    found = pooled_ratio(_lr(tables), alpha=alpha)
    assert found is not None, tables
    return found


def _limit(tables: list[Table], alpha: float = 0.05) -> float | None:
    from poisson_trace.survival import information_limit

    found: float | None = information_limit(_lr(tables), alpha=alpha)
    return found


def _drawn(count: int, name: str, most: int = 40) -> list[list[Table]]:
    """Seeded pairs of up to eight tables, one in two with as many tries in each version."""
    rng = np.random.default_rng(seed_of(name))
    out: list[list[Table]] = []
    while len(out) < count:
        tables: list[Table] = []
        equal = bool(rng.integers(2))
        for _ in range(int(rng.integers(1, 9))):
            na = int(rng.integers(1, most + 1))
            nb = na if equal else int(rng.integers(1, most + 1))
            tables.append((int(rng.integers(0, na + 1)), na, int(rng.integers(0, nb + 1)), nb))
        if sums(tables).v > 0:
            out.append(tables)
    return out


def _comparison(root: Path, size: float = 1.5, *extra: str) -> dict[str, Any]:
    result = compare(root, "a", "b", ["fail"], size, "--json", *extra)
    assert result.code == 0, result.text
    found: dict[str, Any] = result.json()["comparison"]
    return found


# ---------- CR.1 ----------


@pytest.mark.parametrize("tables", HAND, ids=[f"hand {i}" for i in range(len(HAND))])
def test_cr_1_the_ratio_is_the_exact_one_on_hand_made_pairs(tables: list[Table]) -> None:
    assert _ranged(tables)[0] == pytest.approx(ratio(tables), rel=1e-12)


def test_cr_1_the_ratio_is_the_exact_one_on_drawn_pairs() -> None:
    pairs = _drawn(400, "exact ratio")
    assert sum(ratio(t) is not None for t in pairs) >= 380
    for tables in pairs:
        want, got = ratio(tables), _ranged(tables)[0]
        assert (got is None) == (want is None), tables
        assert want is None or got == pytest.approx(want, rel=1e-12), tables


def test_cr_1_the_command_s_ratio_is_the_exact_one_of_the_tries_it_read(tmp_path: Path) -> None:
    rng = np.random.default_rng(seed_of("stored tries"))
    a, b = ([(f"i{i}", int(rng.integers(1, 7)), bool(rng.random() < 0.6)) for i in range(9) for _ in range(n)] for n in (4, 7))
    write_run(tmp_path, "a", a)
    write_run(tmp_path, "b", b)
    tables = tables_of(a, b)
    c = _comparison(tmp_path)
    assert len(tables) > 20 and c["hazard_ratio"] == pytest.approx(ratio(tables), rel=1e-12)
    assert c["p"] == pytest.approx(p_value(tables), rel=1e-9)
    assert (c["hazard_ratio_lo"], c["hazard_ratio_hi"]) == pytest.approx(ends(tables), rel=1e-9)
    assert c["mde_hazard_ratio"] == pytest.approx(limit(tables), rel=1e-9)


def test_cr_1_two_level_sums_give_exactly_one() -> None:
    assert _ranged(TEN_LEVEL)[0] == 1.0
    # k of k + 1 against k + 1 of k + 2: apart by 5 parts in 10^13, inside the band
    k = 1_000_000
    near: list[Table] = [(k, k + 1, k + 1, k + 2)]
    s = sums(near)
    assert s.up != s.down and level(s)
    assert _ranged(near)[0] == 1.0


def test_cr_1_a_difference_past_the_band_is_one() -> None:
    k = 400_000  # apart by 3 parts in 10^12
    past: list[Table] = [(k, k + 1, k + 1, k + 2)]
    assert not level(sums(past))
    got = _ranged(past)[0]
    assert got is not None and got > 1.0 and got == pytest.approx(ratio(past), rel=1e-12)


# ---------- CR.2 ----------


def test_cr_2_one_step_of_ten_thousand_tries() -> None:
    r, lo, hi = _ranged([(2500, 10_000, 3750, 10_000)])
    assert r == pytest.approx(1.5, rel=1e-12) and hi is not None
    assert (f"{r:.2f}", f"{lo:.2f}", f"{hi:.2f}") == ("1.50", "1.44", "1.56")
    assert (lo, hi) == pytest.approx((1.4378956227791744, 1.5649583227757282), rel=1e-9)


# ---------- CR.3 ----------


def _side(said: str) -> int:
    if said == "no direction":
        return 0
    sooner, later = said.endswith("runs die earlier in B"), said.endswith("runs die later in B")
    assert sooner != later, said
    return 1 if sooner else -1


@pytest.mark.parametrize("tables", [TEN_LEVEL, swapped(TEN_LEVEL), LAST_DIGIT, swapped(LAST_DIGIT), *_drawn(6, "directions", 9)], ids=str)
def test_cr_3_the_ratio_and_the_direction_are_on_the_sums_side_of_one(tables: list[Table], tmp_path: Path) -> None:
    c = _comparison(store_of(tmp_path, tables))
    want = direction(tables)
    assert _side(c["direction"]) == want
    r = c["hazard_ratio"]
    assert (1 if r is None else (r > 1.0) - (r < 1.0)) == want
    if want == 0:
        assert r == 1.0


def test_cr_3_the_ratio_is_on_the_sums_side_of_one_on_every_drawn_pair() -> None:
    for tables in _drawn(300, "sides"):
        r = _ranged(tables)[0]
        assert (1 if r is None else (r > 1.0) - (r < 1.0)) == direction(tables), tables


# ---------- CR.4 ----------


def _leaves_out_one(lo: float, hi: float | None) -> bool:
    return lo >= 1.0 or (hi is not None and hi <= 1.0)


@pytest.mark.parametrize("alpha", ALPHAS)
def test_cr_4_the_range_leaves_out_one_exactly_where_the_test_says_different(alpha: float) -> None:
    pairs = [*_drawn(120, f"sides at {alpha}"), *(t for shape in SPLITTING for t in seeded_tables(shape, 60, alpha))]
    different = 0
    for tables in pairs:
        p = _lr(tables).p
        _, lo, hi = _ranged(tables, alpha)
        assert _leaves_out_one(lo, hi) == (p < alpha), (tables, p, lo, hi)
        different += p < alpha
    assert 20 < different < len(pairs) - 20


def test_cr_4_at_a_pair_s_own_p_and_at_the_float_above_it() -> None:
    held = 0
    for tables in [*_drawn(100, "own p"), *(t for shape in SPLITTING for t in seeded_tables(shape, 40))]:
        p = _lr(tables).p
        above = math.nextafter(p, 1.0)
        if not (0.000001 <= p and above <= 0.5):
            continue
        held += 1
        assert not _leaves_out_one(*_ranged(tables, p)[1:]), (tables, p)
        assert _leaves_out_one(*_ranged(tables, above)[1:]), (tables, above)
    assert held > 100


# ---------- CR.5 ----------


def test_cr_5_the_versions_changed_about_turn_the_ratio_and_its_ends_over() -> None:
    nones = zeros = 0
    for tables in [*HAND, *_drawn(80, "about"), [(0, 20, 5, 20)], [(5, 20, 0, 20)]]:
        (r, lo, hi), (r2, lo2, hi2) = _ranged(tables), _ranged(swapped(tables))
        assert _lr(tables).p == pytest.approx(_lr(swapped(tables)).p, rel=1e-9)
        for one, other in ((r, r2), (lo, hi2), (hi, lo2)):
            if one is None or other is None:
                nones += 1
                assert (one, other) in ((None, 0.0), (0.0, None)), (tables, one, other)
            else:
                zeros += one == 0.0
                assert one * other == pytest.approx(1.0, rel=1e-9), tables
    assert nones >= 4 and zeros == 0


# ---------- CR.9 ----------


def _at_the_line(tables: list[Table], alpha: float) -> None:
    r, lo, hi = _ranged(tables, alpha)
    z = Decimal(z_of(alpha))
    if lo != 0.0:
        assert abs(score(tables, lo) - z) < Decimal("1e-8"), (tables, alpha, lo)
    if hi is not None:
        assert abs(score(tables, hi) + z) < Decimal("1e-8"), (tables, alpha, hi)
    if r is None:
        assert hi is None
    elif r == 0.0:
        assert lo == 0.0
    else:
        assert lo < r and (hi is None or r < hi), (tables, lo, r, hi)


@pytest.mark.parametrize("alpha", [0.000001, *ALPHAS, 0.5])
def test_cr_9_the_score_at_each_end_is_on_the_line(alpha: float) -> None:
    for tables in [*HAND, *_drawn(60, "on the line"), *(t for shape in SPLITTING for t in seeded_tables(shape, 25, alpha))]:
        _at_the_line(tables, alpha)


def test_cr_9_where_nearly_every_try_fails() -> None:
    for alpha in ALPHAS:
        _at_the_line(NEARLY_ALL, alpha)
        _at_the_line(swapped(NEARLY_ALL), alpha)


# ---------- CR.11 ----------


@pytest.mark.parametrize("alpha", [0.000001, *ALPHAS, 0.5])
def test_cr_11_the_limit_solves_its_equation_or_is_null(alpha: float) -> None:
    none = some = 0
    for tables in [*HAND, *_drawn(300, "limits", 25)]:
        got, want = _limit(tables, alpha), limit(tables, alpha)
        assert (got is None) == (want is None), (tables, got, want)
        if got is None or want is None:
            none += 1
            continue
        some += 1
        assert got > 1.0 and got == pytest.approx(want, rel=1e-9), tables
        s = sums(tables)
        p, q, x = float(s.p), float(s.q), 1.0 / got
        y = (1.0 + x) / 2.0
        shown = (z_of(alpha) + 0.8416212335729143) * math.sqrt(p * y - q * y * y)
        assert p * (1.0 - x) == pytest.approx(shown, rel=1e-9), tables
    assert none > 5 and some > 100


def test_cr_11_the_limit_is_for_a_fall_and_a_rise() -> None:
    # tau2-like sums: a rise alone would give a smaller number, and the short 0.8416 another one
    assert _limit([(60, 200, 74, 200)]) == pytest.approx(limit_of(*(float(v) for v in sums([(60, 200, 74, 200)])[2:])), rel=1e-12)
    assert f"{_limit([(60, 200, 74, 200)]):.2f}" == "1.59"


# ---------- CR.12 ----------


def test_cr_12_the_same_tries_twice_over_never_widen_anything() -> None:
    held = limited = 0
    for tables in [*HAND, *_drawn(200, "twice")]:
        twice = [(2 * da, 2 * na, 2 * db, 2 * nb) for da, na, db, nb in tables]
        one, two = _limit(tables), _limit(twice)
        if one is not None:
            limited += 1
            assert two is not None and two <= one * (1 + 1e-12), tables
        (_, lo, hi), (_, lo2, hi2) = _ranged(tables), _ranged(twice)
        if lo > 0.0 and hi is not None:
            held += 1
            assert hi2 is not None and lo2 > 0.0
            assert math.log(hi2 / lo2) <= math.log(hi / lo) * (1 + 1e-9), tables
    assert held > 100 and limited > 100


# ---------- CR.29 ----------


@pytest.mark.parametrize("length", ["short", "long"])
def test_cr_29_the_ratio_the_range_and_the_limit_take_at_most_three_times_the_test(length: str) -> None:
    from poisson_trace.survival import information_limit, logrank_stratified, pooled_ratio

    rng = np.random.default_rng(seed_of(f"time {length}"))
    failing, finishing = (h[0] for h in drawn_rates(rng, 1, 328, length))
    a, b = drawn_tries(rng, failing, finishing, 32), drawn_tries(rng, failing, finishing, 32)

    def took(work: Any) -> float:
        best = math.inf
        for _ in range(7):
            start = time.perf_counter()
            work()
            best = min(best, time.perf_counter() - start)
        return best

    lr = logrank_stratified(a, b)
    test = took(lambda: logrank_stratified(a, b))
    added = took(lambda: (pooled_ratio(lr, alpha=0.05), information_limit(lr, alpha=0.05)))
    assert added <= 3.0 * test, (added, test)


# ---------- CR.31 ----------


def _held_to_the_grid(tables: list[Table], alpha: float, scores: np.ndarray) -> None:
    _, lo, hi = _ranged(tables, alpha)
    low, high = grid_ends(tables, alpha, scores)
    if low is None:
        assert lo == 0.0
    else:
        assert low.outer <= lo <= low.inner, (tables, alpha, lo, low)
    if high is None:
        assert hi is None
    else:
        assert hi is not None and high.inner <= hi <= high.outer, (tables, alpha, hi, high)


@pytest.mark.parametrize("part", range(4))
@pytest.mark.parametrize("shape", SPLITTING)
def test_cr_31_the_range_is_the_grid_s_on_seeded_tables(shape: str, part: int) -> None:
    pairs = list(seeded_tables(shape, 668))[167 * part : 167 * (part + 1)]
    assert len(pairs) == 167
    for tables in pairs:
        scores = grid_scores(tables)
        for alpha in ALPHAS:
            _held_to_the_grid(tables, alpha, scores)


def test_cr_31_the_seeded_tables_hold_ranges_in_more_than_one_stretch() -> None:
    split = {True: 0, False: 0}
    for tables in (t for shape in SPLITTING for t in seeded_tables(shape, 668)):
        fits = np.abs(grid_scores(tables)) < z_of(0.05)
        if np.count_nonzero(np.diff(fits.astype(int)) == 1) + bool(fits[0]) > 1:
            split[(p_value(tables) or 1.0) < 0.05] += 1
    assert split[True] >= 1 and split[False] >= 1, split


@pytest.mark.parametrize(("tables", "want"), [
    (FIVE, "1.2500 1.0191 1.7594"),
    (TWO, "1.9286 0.8412 3.9394"),
    (swapped(TWO), "0.5185 0.2538 1.1888"),
    (GAP, "0.4545 0.2440 1.1213"),
], ids=["five inputs", "two inputs", "two inputs turned round", "the gap"])
def test_cr_31_a_range_with_a_gap_beside_or_inside_it(tables: list[Table], want: str) -> None:
    got = _ranged(tables)
    assert " ".join(f"{v:.4f}" for v in got if v is not None) == want
    assert got == pytest.approx((ratio(tables), *ends(tables)), rel=1e-9)
    _held_to_the_grid(tables, 0.05, grid_scores(tables))


def test_cr_31_beside_the_line_either_side_is_told_apart() -> None:
    turn = 2.20398953487509  # the score's lowest point near the ratio 0.8112
    for off, low in ((1e-8, "0.81113"), (-1e-8, "0.89905")):
        lo = _ranged(BESIDE, math.erfc((turn + off) / math.sqrt(2.0)))[1]
        assert f"{lo:.5f}" == low
    alpha = 0.027525080076306944  # apart by 1e-15: either end is right
    lo = _ranged(BESIDE, alpha)[1]
    assert f"{lo:.4f}" in ("0.8112", "0.8990"), lo
    assert abs(score(BESIDE, lo) - Decimal(z_of(alpha))) < Decimal("1e-8")


# ---------- CR.37 ----------

NOT_SETTLED = (
    "error: the range of this ratio could not be worked out: its score stays too close to the line at "
    "this --alpha. Try another, such as 0.05\n"
)
HARD: tuple[list[Table], float] = ([(0, 1, 15, 15), (1, 1, 0, 23), (3, 5, 0, 24)], 0.0001722424587092499)


def test_cr_37_a_search_that_does_not_end_says_so_and_prints_no_verdict(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from poisson_trace import survival

    root = store_of(tmp_path / "st", FIVE)
    monkeypatch.setattr(survival, "MOST", 10)
    got = compare(root, "a", "b", ["fail"], 1.5)
    assert (got.code, got.out, got.err) == (3, "", NOT_SETTLED)


def test_cr_37_under_json_too_and_nothing_is_saved(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from poisson_trace import survival

    root = store_of(tmp_path / "st", FIVE)
    before = sorted(p.relative_to(tmp_path) for p in tmp_path.rglob("*"))
    monkeypatch.setattr(survival, "MOST", 10)
    for extra in (["--json"], ["--save"], ["--out", str(tmp_path / "bundle")]):
        got = compare(root, "a", "b", ["fail"], 1.5, *extra)
        assert got.code == 3 and got.err == NOT_SETTLED, (extra, got.text)
        for word in ("Traceback", "hazard_ratio", "too small", "significant", "0.05 to"):
            assert word not in got.out, (extra, got.out)
        assert "--json" not in extra or got.out == "" or "verdict" not in json.loads(got.out)
        assert sorted(p.relative_to(tmp_path) for p in tmp_path.rglob("*")) == before, extra


@pytest.mark.parametrize("turned", [False, True])
def test_cr_37_the_hardest_tables_end_under_a_tenth_of_the_most(turned: bool, monkeypatch: pytest.MonkeyPatch) -> None:
    from poisson_trace import survival

    tables, alpha = HARD
    tables = swapped(tables) if turned else tables
    assert survival.MOST == 1_000_000
    plain = _ranged(tables, alpha)
    monkeypatch.setattr(survival, "MOST", 100_000)
    assert _ranged(tables, alpha) == plain
    _at_the_line(tables, alpha)
