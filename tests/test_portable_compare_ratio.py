"""CR.25: the ratio, the ends of its range and the size these tries would catch are the same bits on
every platform and on every numpy the package allows.

The golden table (``tests/fixtures/portable/golden.json``) holds them on its 50 seeded pairs of
runs. This runs on macOS and on Linux, on the oldest numpy and on the newest, and asks each for the
table's own strings; and it holds the table itself to ``compare_ratio_support``, so that a wrong
number is not frozen as a right one."""

from __future__ import annotations

from typing import Any

import pytest

from compare_ratio_support import ends, limit, ratio, sums, tables_of
from portable_support import cell_sets, golden

ROWS = range(50)


def _held(value: Any) -> float | None:
    return None if value is None else float.fromhex(value)


def _near(got: list[float | None], want: list[float | None], within: float) -> None:
    for g, w in zip(got, want, strict=True):
        assert (g is None) == (w is None), (got, want)
        assert g is None or g == pytest.approx(w, rel=within), (got, want)


@pytest.mark.parametrize("i", ROWS)
def test_cr_25_the_golden_table_s_bits(i: int) -> None:
    from poisson_trace.survival import information_limit, logrank_stratified, pooled_ratio

    want = golden()["survival"][i]
    a, b, _ = cell_sets()[i]
    lr = logrank_stratified(a, b)
    size, found = information_limit(lr, alpha=0.05), pooled_ratio(lr, alpha=0.05)
    assert want["information_limit"] == (None if size is None else size.hex())
    assert want["pooled_ratio"] == (None if found is None else [None if x is None else float(x).hex() for x in found])


def test_cr_25_the_golden_table_holds_the_right_numbers() -> None:
    held = golden()["survival"]
    assert len(held) == len(ROWS)
    ranges = limits = 0
    for row, (a, b, _) in zip(held, cell_sets(), strict=True):
        tables = tables_of(a, b)
        _near([_held(row["information_limit"])], [limit(tables)], 1e-9)
        if sums(tables).v == 0:
            assert row["pooled_ratio"] is None
            continue
        r, lo, hi = (_held(x) for x in row["pooled_ratio"])
        _near([r, lo, hi], [ratio(tables), *ends(tables)], 1e-7)
        ranges += lo != 0.0 and hi is not None
        limits += row["information_limit"] is not None
    assert ranges >= 25 and limits >= 10, (ranges, limits)
