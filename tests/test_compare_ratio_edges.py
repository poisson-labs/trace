"""CR.10, CR.11, CR.17, CR.18, CR.21 and CR.23 at their edges: pairs of runs the other files of
``compare``'s ratio do not reach.

- CR.10: a range that passes the size asked is too small to tell, also where the limit is under it.
- CR.11: the limit solves its equation where thousands of tries fail every time; it is the common
  inputs' own where a run holds inputs the other does not; and the product's own limit from the
  expected sums never rises as the tries grow.
- CR.17, CR.18: the fix check with no range names the limit as what decided, and gives no reason
  for a rough range, as its report gives none.
- CR.21: an end of the range is printed on the side of the size asked that it is on, in the bold
  line and in the Answer; a ratio above 0 is never printed as 0, and none is printed long.
- CR.23: both ends of the drawn range are on the chart.
- CR.37: the halving that sets the search's bottom ends where it reaches 0, and at once where it
  starts from no finite number.

The expected numbers are ``compare_ratio_support``'s, which shares no code with the package.
"""

from __future__ import annotations

import json
import math
import re
import subprocess
import sys
from collections.abc import Callable
from decimal import Decimal, localcontext
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from compare_ratio_support import NO_DIFFERENCE, TOO_SMALL, Table, ends, floor, limit, limit_of, p_value, seed_of, store_of, swapped, tries_of, write_run, z_of
from conftest import compare, run_cli
from fixcheck_support import fix_check, pair_store
from summaries_support import bold_line, summary

Stores = Callable[[list[Table]], Path]

SHORT: list[Table] = [(60, 200, 74, 200)]
#: one step, 55 tries a side: the low end is 0.666650, a hair under 1 / 1.5
UNDER: list[Table] = [(40, 55, 35, 55)]
#: one step, 61 tries a side: the low end is 0.714587, a hair over 1 / 1.4
OVER: list[Table] = [(36, 61, 35, 61)]
#: a ratio of 55,005,000 whose range runs from 2,603.80 to over a million million
HUGE: list[Table] = [(1, 11_000, 0, 1), (0, 10_000, 10_000, 10_000)]
#: a ratio of 0.005 whose range starts at 0.00088
TINY: list[Table] = [(200, 200, 1, 200)]
#: no failure before: the range starts at 0.0046 and has no upper end
OPEN_UP: list[Table] = [(0, 1, 1, 100)]
#: no failure after: the range runs from 0 to 215.98
OPEN_DOWN: list[Table] = [(1, 100, 0, 1)]
LONGEST = 400
LEFT, RIGHT = 60.0, 640.0
Z_80 = 0.8416212335729143


@pytest.fixture(scope="module")
def stores(tmp_path_factory: pytest.TempPathFactory) -> Stores:
    made: dict[str, Path] = {}

    def store(tables: list[Table]) -> Path:
        if str(tables) not in made:
            made[str(tables)] = store_of(tmp_path_factory.mktemp("pair"), tables)
        return made[str(tables)]

    return store


def _comparison(store: Path, size: float, *extra: str) -> dict[str, Any]:
    got = compare(store, "a", "b", ["fail"], size, "--json", *extra)
    assert got.code == 0, got.text
    held: dict[str, Any] = got.json()["comparison"]
    return held


def _report(store: Path, size: float) -> str:
    got = compare(store, "a", "b", ["fail"], size)
    assert got.code == 0, got.text
    return got.out


def _ratio_line(out: str) -> str:
    (line,) = [line for line in out.splitlines() if line.startswith("hazard ratio, after against before: ")]
    return line


# ---------- CR.10 ----------


def test_cr_10_a_range_past_the_size_asked_is_too_small_though_the_limit_is_under_it(stores: Stores) -> None:
    c = _comparison(stores(SHORT), 1.6)
    p = p_value(SHORT)
    assert p is not None and p >= 0.05 and floor(SHORT).met
    assert c["mde_hazard_ratio"] == pytest.approx(1.594, abs=5e-4) and c["mde_hazard_ratio"] < 1.6
    assert c["hazard_ratio_hi"] == pytest.approx(1.632, abs=5e-4) and c["hazard_ratio_hi"] > 1.6
    assert (c["verdict"], c["decided_by"]) == (TOO_SMALL, "range")
    out = _report(stores(SHORT), 1.6)
    assert bold_line(out) == "too small to tell: the 95% range, 0.935 to 1.632, does not lie inside 0.625 to 1.6, which was asked for"
    assert summary(out)["Answer"].endswith("That range still reaches a 1.6-fold rise.")


# ---------- CR.11 ----------


def _exact_limit(p: Decimal, q: Decimal, z: Decimal) -> Decimal:
    """One over the root of ``P (1 - x) = z sqrt(P y - Q y^2)``, ``y = (1 + x) / 2``, at 60 digits."""
    with localcontext() as ctx:
        ctx.prec = 60
        b = 8 * p * p + z * z * p
        root = z * p * (16 * (p - q) + z * z).sqrt()
        return 1 / (16 * p * p / (b + root) - 1)


def test_cr_11_the_limit_holds_where_thousands_of_tries_fail_every_time() -> None:
    from poisson_trace.survival import information_limit, logrank_stratified, rate_sums

    # 50,000 tries a side that fail at the first step, beside one input of 1 of 1 against 0 of 1
    always = [("every time", 1, True)] * 50_000
    lr = logrank_stratified([*always, ("once", 1, True)], [*always, ("once", 2, False)])
    _, _, p, q = rate_sums(lr)
    assert (p, q) == (25000.25, 25000.0)
    got = information_limit(lr, alpha=0.05)
    z = z_of(0.05) + Z_80
    want = float(_exact_limit(Decimal(p), Decimal(q), Decimal(z)))
    assert want == pytest.approx(1.0001749390802108, rel=1e-13)
    assert got == pytest.approx(want, rel=1e-12)
    x = 1.0 / got
    y = (1.0 + x) / 2.0
    assert p * (1.0 - x) == pytest.approx(z * math.sqrt(p * y - q * y * y), rel=1e-9)


def test_cr_11_the_limit_is_the_common_inputs_own(tmp_path: Path) -> None:
    both_a, both_b = tries_of(SHORT)
    alone = store_of(tmp_path / "alone", SHORT)
    # the same pair, each run with one more input that the other does not hold: 30 tries, 20 failing
    write_run(tmp_path / "more", "a", [*both_a, *[("only before", 1, j < 20) for j in range(30)]])
    write_run(tmp_path / "more", "b", [*both_b, *[("only after", 1, j < 20) for j in range(30)]])
    c, own = _comparison(tmp_path / "more", 3.0), _comparison(alone, 3.0)
    assert (c["cells"], c["excluded_cells"]) == (1, {"a_only": 1, "b_only": 1})
    want = limit(SHORT)
    assert want is not None and c["mde_hazard_ratio"] == pytest.approx(want, rel=1e-9)
    for key in ("mde_hazard_ratio", "hazard_ratio", "hazard_ratio_lo", "hazard_ratio_hi", "variance", "p"):
        assert c[key] == own[key], key


@pytest.mark.parametrize("name", ["short", "middle", "long", "one input"])
def test_cr_11_the_limit_from_the_expected_sums_never_rises_as_the_tries_grow(name: str) -> None:
    """The product's own limit, from its own expected sums: at each number of tries it is the
    number the halved equation gives, and null exactly where that is null."""
    from poisson_trace.survival import _catchable, _z, expected_sums, fit_cells

    rng = np.random.default_rng(seed_of(f"expected sums, {name}"))
    inputs = 1 if name == "one input" else 12
    failing, ending = {"short": (0.4, 0.3), "middle": (0.2, 0.15), "long": (0.08, 0.06), "one input": (0.3, 0.2)}[name]
    rows: list[tuple[str, int, bool]] = []
    for i in range(inputs):
        for _ in range(8):
            fails_at, ends_at = rng.geometric(failing), rng.geometric(ending)
            rows.append((f"i{i}", int(min(fails_at, ends_at)), bool(fails_at <= ends_at)))
    fit = fit_cells(rows)
    z = _z(0.05, 0.8)
    limits = []
    for tries in range(1, 7):
        p, q = expected_sums(fit, tries)
        got, want = _catchable(p, q, z), limit_of(p, q)
        assert (got is None) == (want is None), (tries, p, q)
        if got is not None and want is not None:
            assert got == pytest.approx(want, rel=1e-9), (tries, p, q)
        limits.append(got)
    # one input never has tries enough for a size; twelve do by six tries each
    assert (limits[-1] is None) == (name == "one input"), limits
    for fewer, more in zip(limits, limits[1:], strict=False):
        if fewer is not None:
            assert more is not None and more <= fewer * (1 + 1e-9), limits


# ---------- CR.17, CR.18 ----------


@pytest.mark.parametrize(("tables", "size"), [([(4, 4, 4, 4)] * 5, "0.2"), ([(1, 1, 0, 1)], "0.5")], ids=["every try fails", "one try"])
def test_cr_18_the_fix_check_with_no_range_gives_no_reason_and_names_the_limit(tmp_path: Path, tables: list[Table], size: str) -> None:
    pair_store(tmp_path, tables)
    argv = (tmp_path, "old", "new", ["fail"], "--inputs", "all", "--max-mde", size)
    got = fix_check(*argv, "--json")
    assert got.code == 0, got.text
    d = got.json()
    held = d["difference"]
    assert held["lo"] is None and held["hi"] is None
    assert held["reliable"] is None and held["rough"] == [] and isinstance(held["rough"], list)
    assert d["decided_by"] == "limit"
    out = fix_check(*argv).out
    (line,) = [line for line in out.splitlines() if line.startswith("difference: ")]
    assert "; no range: " in line and "rough here" not in line, line
    # what the summary says of its own estimate of the tries is the tries', not a range's: it stays
    assert ("(one try per input on one version, so rough)" in out) == (tables == [(1, 1, 0, 1)])


# ---------- CR.21: an end beside the size asked ----------


@pytest.mark.parametrize(("tables", "size", "bold", "answer"), [
    (UNDER, 1.5, "too small to tell: the 95% range, 0.6666 to 1.134, does not lie inside 0.6667 to 1.5, which was asked for",
     "with a 95% range of 0.6666 to 1.13 times (counting tries as independent). That range still reaches a 1.5-fold fall."),
    (swapped(UNDER), 1.5, "too small to tell: the 95% range, 0.881 to 1.50004, does not lie inside 0.667 to 1.5, which was asked for",
     "with a 95% range of 0.88 to 1.50004 times (counting tries as independent). That range still reaches a 1.5-fold rise."),
    (OVER, 1.4, "no significant difference (p = 0.855); the 95% range, 0.715 to 1.320, lies inside 0.714 to 1.4",
     "with a 95% range of 0.715 to 1.32 times (counting tries as independent). A 1.4-fold change, either way, lies outside it."),
    # the fall's fraction is 0.8, which two decimals print whole: an end under it is not printed as 0.80
    ([(58, 120, 60, 120)], 1.25, "too small to tell: the 95% range, 0.799 to 1.341, does not lie inside 0.800 to 1.25, which was asked for",
     "with a 95% range of 0.799 to 1.34 times (counting tries as independent). That range still reaches a 1.25-fold change either way."),
], ids=["a hair under the fall", "a hair over the rise", "a hair inside the fall", "a hair under a fraction of two decimals"])
def test_cr_21_an_end_a_hair_from_the_size_asked_is_printed_on_its_own_side(stores: Stores, tables: list[Table], size: float, bold: str, answer: str) -> None:
    out = _report(stores(tables), size)
    assert bold_line(out) == bold
    assert summary(out)["Answer"].endswith(answer), summary(out)["Answer"]


@pytest.mark.parametrize("tables", [UNDER, OVER, SHORT, [(30, 80, 41, 80)], [(52, 90, 47, 90)], [(25, 70, 25, 70), (9, 30, 12, 30)]], ids=str)
def test_cr_21_a_printed_end_is_past_the_printed_size_exactly_where_the_end_is_past_the_size(stores: Stores, tables: list[Table]) -> None:
    lo, hi = ends(tables)
    assert hi is not None and lo > 0.0
    # sizes a third decimal from each end, either side of it, so that three decimals would print the end as the size
    sizes = sorted({round(round(v, 3) + d, 3) for v in (hi, 1.0 / lo) for d in (-0.001, 0.0, 0.001)} | {round(v, 2) for v in (hi, 1.0 / lo)})
    seen = 0
    for size in sizes:
        if not size > 1.0:
            continue
        c = _comparison(stores(tables), size)
        if c["decided_by"] == "test":
            continue
        out = _report(stores(tables), size)
        low, high, fraction, asked = re.search(r"range, ([\d.]+) to ([\d.]+),.* inside ([\d.]+) to ([\d.]+)", bold_line(out)).groups()  # type: ignore[union-attr]
        assert float(asked) == size
        assert (float(low) < float(fraction)) == (c["hazard_ratio_lo"] < 1.0 / size), (size, bold_line(out))
        assert (float(high) > size) == (c["hazard_ratio_hi"] > size), (size, bold_line(out))
        low, high = re.search(r"range of ([\d.]+) to ([\d.]+) times", summary(out)["Answer"]).groups()  # type: ignore[union-attr]
        assert (float(low) < 1.0 / size) == (c["hazard_ratio_lo"] < 1.0 / size), (size, summary(out)["Answer"])
        assert (float(high) > size) == (c["hazard_ratio_hi"] > size), (size, summary(out)["Answer"])
        inside = max(c["hazard_ratio_hi"], 1.0 / c["hazard_ratio_lo"]) <= size
        assert (c["verdict"] == NO_DIFFERENCE) == (inside and floor(tables).met)
        seen += 1
    assert seen >= 4, sizes


def test_cr_21_an_end_far_from_the_size_asked_keeps_its_usual_decimals(stores: Stores) -> None:
    out = _report(stores(SHORT), 1.3)
    assert "the 95% range, 0.935 to 1.632, does not lie inside 0.769 to 1.3" in bold_line(out)
    assert "with a 95% range of 0.93 to 1.63 times" in summary(out)["Answer"]


# ---------- CR.21: a ratio that is very large or very small ----------


def test_cr_21_a_ratio_of_millions_is_said_short_and_the_saved_result_passes_its_own_check(tmp_path: Path) -> None:
    store = store_of(tmp_path / "st", HUGE)
    got = compare(store, "a", "b", ["fail"], 1.5, "--out", str(tmp_path / "bundle"))
    assert got.code == 0, got.text
    answer = summary(got.out)["Answer"]
    assert answer.endswith("after against before, the per-step failure rate is over 10,000 times as high (2603.80 to over 10,000).")
    assert len(answer) <= LONGEST
    assert _ratio_line(got.out).startswith("hazard ratio, after against before: over 10,000 (2603.80 to over 10,000, 95%); ")
    result = json.loads((tmp_path / "bundle" / "result.json").read_text(encoding="utf-8"))
    assert dict(result["summary"])["Answer"] == answer
    checked = run_cli(["handover", "--check", str(tmp_path / "bundle")])
    assert checked.code == 0, checked.text
    # the document keeps the numbers whole
    c = _comparison(store, 1.5)
    assert c["hazard_ratio"] == pytest.approx(55_005_000.0, rel=1e-12)
    assert c["hazard_ratio_lo"] == pytest.approx(2603.8010422169395, rel=1e-9) and c["hazard_ratio_hi"] > 1e12


def test_cr_21_a_ratio_above_0_is_never_printed_as_0(stores: Stores) -> None:
    c = _comparison(stores(TINY), 1.5)
    assert c["hazard_ratio"] == pytest.approx(0.005, rel=1e-12) and 0.0 < c["hazard_ratio_lo"] < 0.001
    out = _report(stores(TINY), 1.5)
    assert summary(out)["Answer"].endswith("after against before, the per-step failure rate is 0.0050 times as high (0.00088 to 0.03).")
    assert _ratio_line(out).startswith("hazard ratio, after against before: 0.0050 (0.00088 to 0.03, 95%); ")
    c = _comparison(stores(OPEN_UP), 1.5)
    assert c["hazard_ratio"] is None and c["hazard_ratio_lo"] == pytest.approx(0.004629986901856, rel=1e-9)
    out = _report(stores(OPEN_UP), 1.5)
    assert "the 95% range starts at 0.0046 times as high after and has no upper end" in summary(out)["Answer"]
    assert "(from 0.0046 up, 95%)" in _ratio_line(out)


@pytest.mark.parametrize(("value", "said"), [
    (0.0, "0.00"), (0.00004, "under 0.0001"), (0.0000999, "under 0.0001"), (0.0001, "0.00010"), (0.00088, "0.00088"), (0.005, "0.0050"),
    (0.0099, "0.0099"), (0.00996, "0.01"), (0.01, "0.01"), (0.014, "0.01"), (1.5, "1.50"), (2603.801, "2603.80"), (9999.99, "9999.99"),
    (9999.996, "over 10,000"), (10_000.0, "over 10,000"), (1.2e12, "over 10,000"),
])
def test_cr_21_how_a_ratio_is_said_from_the_smallest_to_the_largest(value: float, said: str) -> None:
    from poisson_trace.report import _times

    assert _times(value) == said
    assert len(_times(value)) <= len("under 0.0001")
    if value > 0.0:
        assert not re.fullmatch(r"0(\.0*)?", _times(value))


# ---------- CR.23 ----------


def _stored(root: Path, tables: list[Table]) -> Path:
    """The pair's store; a run none of whose tries failed gets one failure on an input the other
    run does not hold, since a chart draws each run's own curve."""
    for run, held in zip("ab", tries_of(tables), strict=True):
        own = [] if any(died for _, _, died in held) else [(f"only in {run}", 1, True)]
        write_run(root, run, [*held, *own])
    return root


@pytest.mark.parametrize(("tables", "arrow"), [(OPEN_DOWN, "◀"), (OPEN_UP, "▶"), (HUGE, None), (swapped(HUGE), None), (SHORT, None)],
                         ids=["from 0 to 215.98", "from 0.0046 up", "2,603.80 and up", "under 0.0004", "inside the axis"])
def test_cr_23_both_ends_of_the_drawn_range_are_on_the_chart(tmp_path: Path, tables: list[Table], arrow: str | None) -> None:
    _stored(tmp_path / "st", tables)
    got = compare(tmp_path / "st", "a", "b", ["fail"], 1.5, "--out", str(tmp_path / "bundle"))
    assert got.code == 0, got.text
    drawn = (tmp_path / "bundle" / "charts" / "hazard-ratio.svg").read_text(encoding="utf-8")
    assert 'viewBox="0 0 700 124"' in drawn
    x1, x2 = (float(v) for v in re.search(r'<line class="line after" x1="(-?[\d.]+)" x2="(-?[\d.]+)"', drawn).groups())  # type: ignore[union-attr]
    assert LEFT <= x1 <= x2 <= RIGHT, (x1, x2)
    assert ("◀" in drawn, "▶" in drawn) == (arrow == "◀", arrow == "▶")
    # the end there is none of is the chart's edge; the other lies where its number falls on the axis
    if arrow == "◀":
        assert x1 == LEFT and x2 < RIGHT
    if arrow == "▶":
        assert LEFT < x1 and x2 == RIGHT


def _chart(root: Path, tables: list[Table]) -> str:
    _stored(root / "st", tables)
    got = compare(root / "st", "a", "b", ["fail"], 1.5, "--out", str(root / "bundle"))
    assert got.code == 0, got.text
    return (root / "bundle" / "charts" / "hazard-ratio.svg").read_text(encoding="utf-8")


def _ticks(drawn: str) -> list[str]:
    return re.findall(r'<text class="dimt" x="[\d.]+" y="98.0" text-anchor="middle">([\d.]+)</text>', drawn)


@pytest.mark.parametrize(("tables", "ticks", "at"), [
    ([(60, 60, 1, 60)], ["0.001", "0.01", "0.1", "1", "2"], "inside"),
    (TINY, ["0.0001", "0.001", "0.01", "0.1", "1", "2"], "inside"),
    ([(1, 1000, 1000, 1000)], ["0.5", "1", "10", "100", "1000", "10000"], "inside"),
    (HUGE, ["0.5", "1", "10", "100", "1000", "10000"], "right"),
    (swapped(HUGE), ["0.0001", "0.001", "0.01", "0.1", "1", "2"], "left"),
], ids=["0.017", "0.005", "1,000", "55 million", "under 0.0001"])
def test_cr_23_a_ratio_far_from_1_is_marked_on_the_chart_within_its_range(tmp_path: Path, tables: list[Table], ticks: list[str], at: str) -> None:
    drawn = _chart(tmp_path, tables)
    x1, x2 = (float(v) for v in re.search(r'<line class="line after" x1="(-?[\d.]+)" x2="(-?[\d.]+)"', drawn).groups())  # type: ignore[union-attr]
    mark = float(re.search(r'<circle class="mark after" cx="(-?[\d.]+)"', drawn).group(1))  # type: ignore[union-attr]
    # the range has a length, the mark is on it, and both are on the chart
    assert LEFT <= x1 < x2 <= RIGHT, (x1, x2)
    assert x1 <= mark <= x2, (x1, mark, x2)
    assert (mark == LEFT, mark == RIGHT) == (at == "left", at == "right")
    # the axis reaches the ratio by tens, with its two ends
    assert _ticks(drawn) == ticks
    # the ratio's number is written over the mark, and inward from an edge
    over = re.search(r'<text class="label after" x="(-?[\d.]+)" y="50.0"(?: text-anchor="(\w+)")?>[▲▼] ', drawn)
    assert over is not None and float(over.group(1)) == mark
    assert over.group(2) == {"inside": "middle", "left": None, "right": "end"}[at]
    # a size and its fraction stand too close on such an axis for a label each: they share one
    assert ">asked 0.667 and 1.5<" in drawn and ">asked 1.5<" not in drawn and ">asked 0.667<" not in drawn
    assert len(re.findall(r">limit [^<]*<", drawn)) in (1, 2)
    assert (">limit 0.960 and 1.041<" in drawn) == (tables in (HUGE, swapped(HUGE)))


def test_cr_23_a_chart_whose_numbers_lie_from_0_05_to_20_keeps_its_ticks_and_a_label_a_line(tmp_path: Path) -> None:
    drawn = _chart(tmp_path, SHORT)
    assert _ticks(drawn) == ["0.5", "1", "2"]
    for label in ("asked 1.5", "asked 0.667", "limit 1.594", "limit 0.627"):
        assert drawn.count(f">{label}<") == 1, label
    assert " and " not in "".join(re.findall(r">(?:asked|limit) [^<]*<", drawn))


# ---------- CR.21: a number above 0 where three decimals are given ----------


@pytest.mark.parametrize(("value", "places", "said"), [
    (0.0, 3, "0.000"), (0.00004, 3, "under 0.0001"), (0.00018, 3, "0.00018"), (0.00049, 3, "0.00049"), (0.00051, 3, "0.001"),
    (0.0056, 3, "0.006"), (1.5, 3, "1.500"), (2603.801, 3, "2603.801"), (0.00004, 5, "0.00004"), (0.000004, 5, "under 0.0001"),
])
def test_cr_21_three_decimals_never_say_0_of_a_number_above_0(value: float, places: int, said: str) -> None:
    from poisson_trace.report import _thousandths

    assert _thousandths(value, places) == said
    if value > 0.0:
        assert not re.fullmatch(r"0(\.0*)?", _thousandths(value, places))


def test_cr_21_an_end_under_0_0005_is_not_printed_as_0_000(stores: Stores, tmp_path: Path) -> None:
    from poisson_trace import pages

    # the bold line
    c = _comparison(stores([(0, 1, 1, 2000)]), 1.5)
    assert c["hazard_ratio_lo"] == pytest.approx(0.0002333359988761, rel=1e-9) and c["hazard_ratio_hi"] is None
    assert bold_line(_report(stores([(0, 1, 1, 2000)]), 1.5)) == (
        "too small to tell: the 95% range, from 0.00023 up, does not lie inside 0.667 to 1.5, which was asked for")
    tiny = _report(stores([(0, 1, 1, 30_000)]), 1.5)
    assert "the 95% range, under 0.0001 and up, does not" in bold_line(tiny) and "input (under 0.0001 and up, 95%)" in tiny
    # the page's table and the chart's titles
    c = _comparison(stores([(1000, 1000, 1, 1000)]), 1.5)
    assert c["hazard_ratio_lo"] == pytest.approx(0.00017648457285, rel=1e-9) and c["hazard_ratio_hi"] == pytest.approx(0.0056445235888, rel=1e-9)
    assert pages.hazard_rows(c)[1][:2] == ["0.001", "0.00018 to 0.006"]
    drawn = _chart(tmp_path, [(1000, 1000, 1, 1000)])
    assert "<title>95% range 0.00018 to 0.006</title>" in drawn and "<title>hazard ratio 0.001, after against before</title>" in drawn
    c = _comparison(stores(swapped(HUGE)), 1.5)
    assert pages.hazard_rows(c)[1][:2] == ["under 0.0001", "under 0.0001 to 0.00038"]
    # a range that starts at 0 says so
    assert "the 95% range, 0.000 to 215.983, does not" in bold_line(_report(stores(OPEN_DOWN), 1.5))


# ---------- CR.37 ----------


def test_cr_37_the_halving_that_sets_the_bottom_ends_at_0_and_takes_no_start_that_is_not_finite() -> None:
    from poisson_trace.survival import RangeNotSettled, _Score

    def score_of(tables: list[tuple[float, float, float, float]]) -> Any:
        d_a, n_a, d_b, n_b = (np.array(column, dtype=float) for column in zip(*tables, strict=True))
        n = n_a + n_b
        return _Score((d_a, n_a, d_b, n_b), float(np.sum(d_b * n_a / n)), float(np.sum(d_a * n_b / n)))

    # one failure after among 1e150 tries, beside 1e100 tries a side: no ratio above 0 is low enough for the halving to stop at
    score = score_of([(0.0, 1.0, 1.0, 1e150), (1.0, 1e100, 0.0, 1e100)])
    assert 0.0 < score.up < 1e-140 and score.down == pytest.approx(0.5)
    with pytest.raises(RangeNotSettled):
        score.floor(min(1.0, score.up / score.down), 1.96)
    with pytest.raises(RangeNotSettled):
        score.floor(math.nan, 1.96)
    # a start of infinity halves to infinity for ever: in a process of its own, so that a halving with no end fails here and does not hang
    asked = (
        "import numpy as np\n"
        "from poisson_trace.survival import RangeNotSettled, _Score\n"
        "one = np.array([1.0])\n"
        "score = _Score((one, 2 * one, one, 2 * one), 0.5, 0.5)\n"
        "for start in (float('inf'), float('-inf')):\n"
        "    try:\n"
        "        score.floor(start, 1.96)\n"
        "    except RangeNotSettled:\n"
        "        print('not settled')\n"
    )
    done = subprocess.run([sys.executable, "-c", asked], capture_output=True, text=True, timeout=60, check=False)
    assert (done.returncode, done.stdout.split("\n")) == (0, ["not settled", "not settled", ""]), done.stderr
    # an ordinary pair is as it was: the halving stops at a ratio above 0
    assert 0.0 < score_of([(60.0, 200.0, 74.0, 200.0)]).floor(1.0, 1.96) <= 1.0
