"""The resampled bands print no floating-point warning, and their one matrix product hides no real one.

The competing-risks bands resample inputs and add up each resample's counts with one matrix product
(``weights @ at_risk`` in ``survival._resampled_incidence``). On macOS 26 the Accelerate library
behind NumPy 2.1.0 to 2.3.0 leaves the divide, overflow, invalid and underflow flags set after a
product of plain counts, and NumPy prints three ``RuntimeWarning`` lines for the first three; NumPy
2.3.1 and later clear them. The product is of whole counts far below 2**53, so it is exact and none
of the flags can be real.

- The bands run with every floating-point error raised and every warning an error: nothing in them
  sets a flag that is let through, on any NumPy the package declares.
- The product itself, on the same counts, run with every floating-point error raised: it raises
  nothing and equals the product worked out in whole numbers, so the flags let through around it
  are none that a real divide, overflow, invalid value or underflow would set on these counts.
  Where the running NumPy sets the flags on any product (the platform above), this cannot be told
  apart from a real one, and the test says so and does not run.
"""

from __future__ import annotations

import warnings
from collections.abc import Iterator

import numpy as np
import pytest

from poisson_trace import survival
from poisson_trace.survival import CAPPED, DIED, FINISHED, TIMED_OUT

CAUSES = ("tool", "model")
INPUTS = 40
ENDS = (DIED, DIED, TIMED_OUT, FINISHED, CAPPED)


def _tries() -> list[survival.Try]:
    """Three tries of each of 40 inputs, ending at steps 1 to 12 in each of the ways a try ends."""
    rows: list[survival.Try] = []
    for c in range(INPUTS):
        for k in range(3):
            end = ENDS[(c + k) % len(ENDS)]
            rows.append((f"c{c:02d}", 1 + (5 * c + 7 * k) % 12, end, CAUSES[(c + k) % 2]))
    return rows


def _draws() -> Iterator[np.ndarray]:
    """The resamples the bands draw: a block of 1,000 and one of 200."""
    return survival._resampled(INPUTS, 1_200, 1)


def _flags_on_any_product() -> bool:
    """Whether the running NumPy reports a floating-point error on a product of ones."""
    try:
        with np.errstate(all="raise"):
            np.ones((16, 16)) @ np.ones((16, 16))
    except FloatingPointError:
        return True
    return False


def test_the_bands_run_with_every_floating_point_error_raised() -> None:
    rows = _tries()
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        with np.errstate(all="raise"):
            band = survival.competing_band(rows, CAUSES, [3, 6, 12], b=1_200, seed=1)
            low, high = survival.difference_band(rows, rows[::-1], CAUSES, [3, 6, 12], draws=1_200, seed=1)
    assert all(np.all(np.isfinite(side)) for side in band.curve)
    assert np.all(np.isfinite(low)) and np.all(np.isfinite(high))


def test_the_product_raises_nothing_and_is_exact() -> None:
    if _flags_on_any_product():
        pytest.skip(f"NumPy {np.__version__} on this platform reports floating-point errors on a "
                    "product of ones, so a real one cannot be told apart here")
    e = survival._ends(sorted({r[0] for r in _tries()}), _tries(), CAUSES)
    whole = e.at_risk.astype(np.int64)
    for weights in _draws():
        with np.errstate(all="raise"):
            product = weights @ e.at_risk
        assert np.array_equal(product, weights.astype(np.int64) @ whole)
