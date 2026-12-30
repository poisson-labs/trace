"""The estimators: Aalen-Johansen with competing ends and a band from resampling inputs, the
stratified log-rank, the pooled per-step rate ratio with its score range, the size a pair of
runs would catch and the tries it takes, and Benjamini-Hochberg. Kaplan-Meier, the try-level
bootstrap and Schoenfeld's formula stay as functions; no report prints them.

numpy, with every number computed by arithmetic that gives the same bits on every platform
(``poisson_trace.stats.portable``): float sums by ``math.fsum`` or added in a fixed order, and
no function of the platform's math library.
"""

from __future__ import annotations

import math
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, field

import numpy as np

from poisson_trace.stats import portable

_Z95 = 1.96


@dataclass(frozen=True)
class KMCurve:
    steps: np.ndarray
    at_risk: np.ndarray
    deaths: np.ndarray
    survival: np.ndarray
    var: np.ndarray

    def at(self, step: int) -> tuple[float, float]:
        """``(S, var)`` at ``step``: the right-continuous value, ``(1, 0)`` before the first
        death."""
        i = int(np.searchsorted(self.steps, step, side="right")) - 1
        if i < 0:
            return 1.0, 0.0
        return float(self.survival[i]), float(self.var[i])

    def median(self) -> int | None:
        hits = np.flatnonzero(self.survival <= 0.5)
        return None if len(hits) == 0 else int(self.steps[hits[0]])


@dataclass(frozen=True)
class AJCurve:
    steps: np.ndarray
    causes: tuple[str, ...]
    incidence: Mapping[str, np.ndarray]
    survival: np.ndarray


@dataclass(frozen=True)
class LogRank:
    cells: int
    observed_a: float
    expected_a: float
    variance: float
    statistic: float
    p: float
    # One row per step table the test counts, where both arms still have tries and one died:
    # ``(d_a, n_a, d_b, n_b)``, cells sorted and steps rising.
    tables: tuple[tuple[int, int, int, int], ...] = field(default=(), repr=False, compare=False)


def _band(s: float, var: float) -> tuple[float, float]:
    """The plain Greenwood 95% band, clipped to ``[0, 1]``."""
    half = _Z95 * math.sqrt(var)
    return max(0.0, s - half), min(1.0, s + half)


def kaplan_meier(index: np.ndarray, died: np.ndarray) -> KMCurve:
    idx = np.asarray(index, dtype=np.int64)
    obs = np.asarray(died, dtype=bool)
    steps = np.unique(idx[obs])
    at_risk = np.array([np.sum(idx >= x) for x in steps], dtype=np.int64)
    deaths = np.array([np.count_nonzero((idx == x) & obs) for x in steps], dtype=np.int64)
    n = at_risk.astype(np.float64)
    d = deaths.astype(np.float64)
    survival = np.cumprod((n - d) / n, dtype=np.float64)
    # Greenwood: sum d / (n (n - d)); the n == d term is taken as 0, which holds the sum at
    # its last finite value.
    with np.errstate(divide="ignore", invalid="ignore"):
        term = np.where(n > d, d / (n * (n - d)), 0.0)
    var = survival * survival * np.cumsum(term)
    return KMCurve(steps=steps, at_risk=at_risk, deaths=deaths, survival=survival, var=var)


def _incidence(
    idx: np.ndarray, obs: np.ndarray, code: np.ndarray, k: int
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """``(steps, F, S)``: ``F`` is ``k`` rows of cumulative incidence, one per cause code,
    and ``S`` the all-cause survival, both over the distinct death steps."""
    steps = np.unique(idx[obs])
    m = len(steps)
    if m == 0:
        return steps, np.zeros((k, 0), dtype=np.float64), np.zeros(0, dtype=np.float64)
    n = (len(idx) - np.searchsorted(np.sort(idx), steps, side="left")).astype(np.float64)
    pos = np.searchsorted(steps, idx[obs])
    d_total = np.bincount(pos, minlength=m).astype(np.float64)
    tracked = obs & (code >= 0)
    flat = code[tracked] * m + np.searchsorted(steps, idx[tracked])
    d_k = np.bincount(flat, minlength=k * m).reshape(k, m).astype(np.float64)
    survival = np.cumprod((n - d_total) / n, dtype=np.float64)
    s_prev = np.concatenate([[1.0], survival[:-1]])
    incidence = np.cumsum(s_prev * d_k / n, axis=1)
    return steps, incidence, survival


def _codes(cause: np.ndarray, causes: Sequence[str]) -> np.ndarray:
    lookup = {c: i for i, c in enumerate(causes)}
    return np.array([lookup.get(c, -1) for c in cause], dtype=np.int64)


def aalen_johansen(
    index: np.ndarray, died: np.ndarray, cause: np.ndarray, causes: Sequence[str]
) -> AJCurve:
    idx = np.asarray(index, dtype=np.int64)
    obs = np.asarray(died, dtype=bool)
    keys = tuple(dict.fromkeys(causes))
    steps, incidence, survival = _incidence(idx, obs, _codes(np.asarray(cause), keys), len(keys))
    return AJCurve(
        steps=steps,
        causes=keys,
        incidence={key: incidence[i] for i, key in enumerate(keys)},
        survival=survival,
    )


def _value_at(steps: np.ndarray, values: np.ndarray, at: Sequence[int]) -> np.ndarray:
    """The right-continuous step function ``values`` over ``steps``, at each of ``at``; 0 before
    the first step."""
    positions = np.searchsorted(steps, np.asarray(at, dtype=np.int64), side="right") - 1
    out = np.zeros(len(at), dtype=np.float64)
    hit = positions >= 0
    out[hit] = values[positions[hit]]
    return out


def bootstrap_band(
    index: np.ndarray,
    died: np.ndarray,
    cause: np.ndarray,
    causes: Sequence[str],
    at: Sequence[int],
    *,
    b: int,
    seed: int,
) -> Mapping[str, tuple[np.ndarray, np.ndarray]]:
    idx = np.asarray(index, dtype=np.int64)
    obs = np.asarray(died, dtype=bool)
    keys = tuple(dict.fromkeys(causes))
    code = _codes(np.asarray(cause), keys)
    n = len(idx)
    rng = np.random.default_rng(seed)
    draws = np.zeros((b, len(keys), len(at)), dtype=np.float64)
    for r in range(b):
        pick = rng.integers(0, n, n)
        steps, incidence, _ = _incidence(idx[pick], obs[pick], code[pick], len(keys))
        for i in range(len(keys)):
            draws[r, i] = _value_at(steps, incidence[i], at)
    return {
        key: (np.percentile(draws[:, i], 2.5, axis=0), np.percentile(draws[:, i], 97.5, axis=0))
        for i, key in enumerate(keys)
    }


def _by_cell(rows: Sequence[tuple[str, int, bool]]) -> dict[str, tuple[np.ndarray, np.ndarray]]:
    cells: dict[str, tuple[list[int], list[bool]]] = {}
    for cell, index, died in rows:
        t, o = cells.setdefault(cell, ([], []))
        t.append(int(index))
        o.append(bool(died))
    return {
        cell: (np.array(t, dtype=np.int64), np.array(o, dtype=bool))
        for cell, (t, o) in cells.items()
    }


def logrank_stratified(
    a: Sequence[tuple[str, int, bool]], b: Sequence[tuple[str, int, bool]]
) -> LogRank:
    """The two-sample log-rank stratified by cell over the cells both arms carry: within each
    cell, at each distinct death step, the observed deaths in ``a`` minus the expected under a
    common hazard, and the hypergeometric variance, summed over steps and cells."""
    arm_a, arm_b = _by_cell(a), _by_cell(b)
    cells = sorted(set(arm_a) & set(arm_b))
    observed = expected = variance = 0.0
    tables: list[tuple[int, int, int, int]] = []
    for cell in cells:
        t_a, o_a = arm_a[cell]
        t_b, o_b = arm_b[cell]
        for x in np.unique(np.concatenate([t_a[o_a], t_b[o_b]])):
            n_a = int(np.sum(t_a >= x))
            n_b = int(np.sum(t_b >= x))
            n = n_a + n_b
            d_a = int(np.count_nonzero((t_a == x) & o_a))
            d_b = int(np.count_nonzero((t_b == x) & o_b))
            d = d_a + d_b
            if n == 0 or d == 0:
                continue
            observed += d_a
            expected += n_a * d / n
            if n > 1:
                variance += n_a * n_b * d * (n - d) / (n * n * (n - 1))
            if n_a > 0 and n_b > 0:
                tables.append((d_a, n_a, d_b, n_b))
    if variance <= 0.0:
        statistic, p = 0.0, 1.0
    else:
        statistic = (observed - expected) * (observed - expected) / variance
        p = portable.chi2_sf_1(statistic)
    return LogRank(
        cells=len(cells),
        observed_a=observed,
        expected_a=expected,
        variance=variance,
        statistic=float(statistic),
        p=p,
        tables=tuple(tables),
    )


def mde_hazard_ratio(
    deaths: int, share_a: float, *, alpha: float = 0.05, power: float = 0.8
) -> float:
    """Schoenfeld: the smallest hazard ratio a two-sample log-rank with ``deaths`` deaths and a
    share ``share_a`` of rows in arm A detects at ``power``, two-sided at ``alpha``."""
    if deaths <= 0:
        raise ValueError("the minimum detectable hazard ratio needs at least one death")
    if not 0.0 < share_a < 1.0:
        raise ValueError("share_a must be strictly between 0 and 1")
    z = _z(alpha, power)
    return float(portable.exp(z / math.sqrt(deaths * share_a * (1.0 - share_a))))


def bh(p: np.ndarray, q: float) -> np.ndarray:
    """Benjamini-Hochberg adjusted q-values, the same shape as ``p``. ``q`` names the level the
    caller reports against; the adjusted values do not depend on it."""
    arr = np.asarray(p, dtype=np.float64)
    m = arr.size
    if m == 0:
        return np.empty(0, dtype=np.float64)
    flat = arr.reshape(-1)
    order = np.argsort(flat, kind="stable")
    ranked = flat[order]
    raw = ranked * m / np.arange(1, m + 1, dtype=np.float64)
    adjusted = np.minimum.accumulate(raw[::-1])[::-1]
    adjusted = np.minimum(adjusted, 1.0)
    out = np.empty(m, dtype=np.float64)
    out[order] = adjusted
    return out.reshape(arr.shape)


def deaths_needed(
    max_mde_hr: float, share_a: float, *, alpha: float = 0.05, power: float = 0.8
) -> int:
    """Schoenfeld inverted: the smallest number of deaths whose minimum detectable hazard
    ratio is at most ``max_mde_hr``. The closed form gives the neighbourhood and
    ``mde_hazard_ratio`` itself settles the integer, so the two cannot disagree."""
    if not max_mde_hr > 1.0:
        raise ValueError("no number of deaths detects a hazard ratio of 1 or below")
    if not 0.0 < share_a < 1.0:
        raise ValueError("share_a must be strictly between 0 and 1")
    z = _z(alpha, power)
    root = z / float(portable.log(max_mde_hr))
    deaths = max(1, math.ceil(root * root / (share_a * (1.0 - share_a))))
    while mde_hazard_ratio(deaths, share_a, alpha=alpha, power=power) > max_mde_hr:
        deaths += 1
    while deaths > 1 and mde_hazard_ratio(deaths - 1, share_a, alpha=alpha, power=power) <= (
        max_mde_hr
    ):
        deaths -= 1
    return deaths


# ---------- where: competing ends, banded by resampling inputs ----------

# How a placed try ended, beside the kinds of step it failed at: finishing without failing and
# timing out are ends of their own; a try at the cap is censored at its step.
DIED, FINISHED, TIMED_OUT, CAPPED = "died", "ended", "timed out", "capped"
# A share within this of one half counts as one half.
_HALF_TOLERANCE = 1e-9
# Bootstrap resamples are summed this many at a time.
_BOOT_BLOCK = 1_000

# One placed try: its input, its step, how it ended, and the kind of step it failed at.
Try = tuple[str, int, str, str]


@dataclass(frozen=True)
class _Ends:
    """One run's tries as counts per input and step: ``at_risk[c, t]`` tries of input ``c`` at
    or past ``steps[t]``, ``ends[c, j, t]`` of them ending there by end ``j`` (the failure kinds
    in order, then timed out, then finished). A capped try is at risk up to its step and ends
    nowhere."""

    steps: np.ndarray
    at_risk: np.ndarray
    ends: np.ndarray
    kinds: int


def _ends(cells: Sequence[str], rows: Sequence[Try], causes: Sequence[str]) -> _Ends:
    kinds = len(causes)
    code = {c: i for i, c in enumerate(causes)}
    steps = np.unique(np.array([r[1] for r in rows], dtype=np.int64))
    where_cell = {c: i for i, c in enumerate(cells)}
    at_risk = np.zeros((len(cells), len(steps)), dtype=np.float64)
    ends = np.zeros((len(cells), kinds + 2, len(steps)), dtype=np.float64)
    for cell, step, end, cause in rows:
        c = where_cell[cell]
        t = int(np.searchsorted(steps, step))
        at_risk[c, : t + 1] += 1.0
        if end == DIED:
            ends[c, code[cause], t] += 1.0
        elif end == TIMED_OUT:
            ends[c, kinds, t] += 1.0
        elif end == FINISHED:
            ends[c, kinds + 1, t] += 1.0
        elif end != CAPPED:
            raise ValueError(f"unknown end {end!r}")
    return _Ends(steps=steps, at_risk=at_risk, ends=ends, kinds=kinds)


def _added_over(values: np.ndarray, axis: int) -> np.ndarray:
    """``values`` summed over one axis, the slices added elementwise one after another in their
    order, so that the order of the additions is fixed."""
    moved = np.moveaxis(values, axis, 0)
    if moved.shape[0] == 0:
        return np.zeros(moved.shape[1:], dtype=values.dtype)
    out: np.ndarray = moved[0].copy()
    for part in moved[1:]:
        out = out + part
    return out


def _cumulative(at_risk: np.ndarray, ends: np.ndarray) -> np.ndarray:
    """Aalen-Johansen from counts summed over inputs: ``at_risk`` is ``(..., T)`` and ``ends``
    ``(..., J, T)``; each end's cumulative incidence, ``(..., J, T)``."""
    risk = at_risk[..., None, :]
    with np.errstate(divide="ignore", invalid="ignore"):
        hazard = np.where(risk > 0, ends / np.where(risk > 0, risk, 1.0), 0.0)
    going = np.cumprod(1.0 - _added_over(hazard, -2), axis=-1)
    before = np.concatenate([np.ones_like(going[..., :1]), going[..., :-1]], axis=-1)
    out: np.ndarray = np.cumsum(before[..., None, :] * hazard, axis=-1)
    return out


def _at(steps: np.ndarray, values: np.ndarray, at: Sequence[int], start: float) -> np.ndarray:
    """The right-continuous step function ``values`` (last axis over ``steps``) at each of
    ``at``; ``start`` before the first step."""
    # a step asked beyond a machine word reads as the far end; no try's step comes near it
    held = [min(max(int(q), -(2**62)), 2**62) for q in at]
    positions = np.searchsorted(steps, np.asarray(held, dtype=np.int64), side="right") - 1
    if values.shape[-1] == 0:
        return np.full(values.shape[:-1] + (len(positions),), start)
    out = np.take(values, np.maximum(positions, 0), axis=-1)
    return np.where(positions >= 0, out, start)


def _not_failed(incidence: np.ndarray, kinds: int) -> np.ndarray:
    out: np.ndarray = 1.0 - _added_over(incidence[..., :kinds, :], -2)
    return out


@dataclass(frozen=True)
class Competing:
    """The share of tries not yet failed, by step, with finishing and timing out as ends of
    their own and only capped tries censored (Aalen-Johansen). ``steps`` are the steps where a
    try failed; ``final`` holds each kind's share failed by the run's last step, and
    ``timed_out`` the share that timed out."""

    steps: np.ndarray
    at_risk: np.ndarray
    failed: np.ndarray
    share: np.ndarray
    causes: tuple[str, ...]
    incidence: Mapping[str, np.ndarray]
    final: Mapping[str, float]
    timed_out: float
    grid: np.ndarray
    not_failed: np.ndarray

    def at(self, steps: Sequence[int]) -> np.ndarray:
        """The share not yet failed at each of ``steps``."""
        return _at(self.grid, self.not_failed, steps, 1.0)

    def half(self) -> int | None:
        """The first step by which half of all tries had failed, or ``None``."""
        hits = np.flatnonzero(1.0 - self.share >= 0.5 - _HALF_TOLERANCE)
        return None if len(hits) == 0 else int(self.steps[hits[0]])


def competing(rows: Sequence[Try], causes: Sequence[str]) -> Competing:
    """Aalen-Johansen over ``rows``, the failure kinds ``causes`` in order."""
    keys = tuple(dict.fromkeys(causes))
    e = _ends(sorted({r[0] for r in rows}), rows, keys)
    at_risk, ends = _added_over(e.at_risk, 0), _added_over(e.ends, 0)
    incidence = _cumulative(at_risk, ends)
    not_failed = _not_failed(incidence, e.kinds)
    failed = _added_over(ends[: e.kinds], 0)
    hit = failed > 0
    last = incidence[:, -1] if len(e.steps) else np.zeros(e.kinds + 2)
    return Competing(
        steps=e.steps[hit],
        at_risk=at_risk[hit].astype(np.int64),
        failed=failed[hit].astype(np.int64),
        share=not_failed[hit],
        causes=keys,
        incidence={k: incidence[i, hit] for i, k in enumerate(keys)},
        final={k: float(last[i]) for i, k in enumerate(keys)},
        timed_out=float(last[e.kinds]),
        grid=e.steps,
        not_failed=not_failed,
    )


def _percentiles(draws: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    return np.percentile(draws, 2.5, axis=0), np.percentile(draws, 97.5, axis=0)


def _resampled(cells: int, b: int, seed: int) -> Iterator[np.ndarray]:
    """``b`` resamples of the inputs, with replacement, as counts per input, a block at a
    time."""
    rng = np.random.default_rng(seed)
    left = b
    while left > 0:
        block = min(_BOOT_BLOCK, left)
        yield rng.multinomial(cells, np.full(cells, 1.0 / cells), size=block).astype(np.float64)
        left -= block


def _resampled_incidence(e: _Ends, weights: np.ndarray) -> np.ndarray:
    # A product of whole counts far below 2**53 is exact, so it can set no real floating-point
    # flag. The Accelerate library behind NumPy 2.1.0 to 2.3.0 on macOS 26 leaves the divide,
    # overflow, invalid and underflow flags set after it all the same, and NumPy would print the
    # first three as warnings.
    with np.errstate(all="ignore"):
        drawn = weights @ e.at_risk
    return _cumulative(drawn, np.einsum("bc,cjt->bjt", weights, e.ends))


@dataclass(frozen=True)
class CompetingBand:
    """95% percentile bands from resampling inputs: the share not yet failed at the curve's
    failure steps and at the steps asked, and each kind's share, and timed out's, at the
    end."""

    curve: tuple[np.ndarray, np.ndarray]
    at: tuple[np.ndarray, np.ndarray]
    final: Mapping[str, tuple[float, float]]
    timed_out: tuple[float, float]


def competing_band(
    rows: Sequence[Try], causes: Sequence[str], at: Sequence[int], *, b: int, seed: int
) -> CompetingBand:
    """The bootstrap that resamples inputs: each input drawn brings all its tries."""
    keys = tuple(dict.fromkeys(causes))
    cells = sorted({r[0] for r in rows})
    e = _ends(cells, rows, keys)
    hit = np.flatnonzero(np.count_nonzero(e.ends[:, : e.kinds] > 0, axis=(0, 1)) > 0)
    curve, asked, final = [], [], []
    for weights in _resampled(len(cells), b, seed):
        incidence = _resampled_incidence(e, weights)
        not_failed = _not_failed(incidence, e.kinds)
        curve.append(not_failed[:, hit])
        asked.append(_at(e.steps, not_failed, at, 1.0))
        final.append(incidence[:, :, -1] if len(e.steps) else np.zeros((len(weights), e.kinds + 2)))
    lo_f, hi_f = _percentiles(np.concatenate(final))
    return CompetingBand(
        curve=_percentiles(np.concatenate(curve)),
        at=_percentiles(np.concatenate(asked)),
        final={k: (float(lo_f[i]), float(hi_f[i])) for i, k in enumerate(keys)},
        timed_out=(float(lo_f[e.kinds]), float(hi_f[e.kinds])),
    )


def difference_band(
    a: Sequence[Try],
    b: Sequence[Try],
    causes: Sequence[str],
    at: Sequence[int],
    *,
    draws: int,
    seed: int,
) -> tuple[np.ndarray, np.ndarray]:
    """The 95% band of ``b``'s share not yet failed minus ``a``'s at each of ``at``, from
    resampling the inputs of the two runs together: an input drawn brings both runs' tries on
    it, so an input the runs share is drawn for both at once."""
    keys = tuple(dict.fromkeys(causes))
    cells = sorted({r[0] for r in a} | {r[0] for r in b})
    e_a, e_b = _ends(cells, a, keys), _ends(cells, b, keys)
    out = []
    for weights in _resampled(len(cells), draws, seed):
        share_a = _at(
            e_a.steps, _not_failed(_resampled_incidence(e_a, weights), e_a.kinds), at, 1.0
        )
        share_b = _at(
            e_b.steps, _not_failed(_resampled_incidence(e_b, weights), e_b.kinds), at, 1.0
        )
        out.append(share_b - share_a)
    return _percentiles(np.concatenate(out))


# ---------- compare: the pooled ratio, its score range, and what a pair would catch ----------

# Two sums within this share of their total are level: the ratio is exactly 1.
TIE = 1e-12
# A score this near the line may be counted on either side of it. In the score's own units, and
# over a hundred times the most its arithmetic is off.
TOUCH = 1e-9
# An interval of ratios no wider than this share of its lower edge is not halved again: one part
# in 2 to the power 24.
_NARROW = 1.0 / 16_777_216.0
# The most intervals the search for one end of the range looks at.
MOST = 1_000_000
# What each arm's tries must count for before a range inside the size asked is believed.
FEWEST_FAILED, FEWEST_NOT_FAILED = 20, 10
_FLOOR_SLACK = 1e-9


class RangeNotSettled(ArithmeticError):
    """The search for one end of the range looked at ``MOST`` intervals without settling."""


def _z(alpha: float, power: float) -> float:
    return portable.norm_isf(alpha / 2.0) + portable.norm_ppf(power)


def _columns(lr: LogRank) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """The step tables as four columns of floats: ``d_a``, ``n_a``, ``d_b``, ``n_b``."""
    held = np.array(lr.tables, dtype=np.float64).reshape(-1, 4)
    return held[:, 0], held[:, 1], held[:, 2], held[:, 3]


def _fsum(values: np.ndarray) -> float:
    return math.fsum(values.tolist())


def rate_sums(lr: LogRank) -> tuple[float, float, float, float]:
    """``(R, S, P, Q)`` over the step tables, each with ``n = n_a + n_b`` tries going, ``d`` of
    them dying there, and ``w = n_a n_b / n``: ``R`` the deaths in B weighed by A's share of the
    tries, ``S`` the deaths in A weighed by B's, ``P = sum w d / n`` and
    ``Q = sum w d (d - 1) / (n (n - 1))``. The log-rank's numerator is ``R - S`` and its
    variance ``P - Q``."""
    d_a, n_a, d_b, n_b = _columns(lr)
    n, d = n_a + n_b, d_a + d_b
    w = n_a * n_b / n
    return (
        _fsum(d_b * n_a / n),
        _fsum(d_a * n_b / n),
        _fsum(w * d / n),
        _fsum(w * d * (d - 1.0) / (n * (n - 1.0))),
    )


def leaning(lr: LogRank) -> int:
    """1 where tries still going die more often in B, -1 where less often, 0 where the two sums
    are level within ``TIE`` of their total. The ratio and the direction are both read here."""
    up, down, _, _ = rate_sums(lr)
    if abs(up - down) <= TIE * (up + down):
        return 0
    return 1 if up > down else -1


class _Score:
    """The stratified score of a trial ratio ``theta`` of B's rate to A's (Miettinen-Nurminen):
    ``Z(theta) = (R - theta S) / sqrt(sum c [q (1 - q) / n_b + theta^2 p (1 - p) / n_a])``, with
    ``c = w^2 n / (n - 1)`` and each table's rates ``p`` and ``q = theta p`` fitted under
    ``theta``. As ``theta`` rises ``p`` only falls and ``q`` only rises."""

    def __init__(
        self, columns: tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray], up: float, down: float
    ) -> None:
        d_a, n_a, d_b, n_b = columns
        n = n_a + n_b
        w = n_a * n_b / n
        c = w * w * n / (n - 1.0)
        self.up, self.down = up, down
        # each table's weight on its two parts of the variance, B's rate and A's
        self.c_b, self.c_a = c / n_b, c / n_a
        self.two_d = 2.0 * (d_a + d_b)
        self.u = n_a + d_b
        self.k = n_b + d_a
        self.left = (n_a - d_a) * (n_b - d_b)
        self._edges: dict[float, tuple[np.ndarray, np.ndarray]] = {}

    def rates(self, theta: float) -> tuple[np.ndarray, np.ndarray]:
        """Each table's fitted rates ``(p, q)``. The root is a sum of two numbers that are never
        negative, so nothing cancels where nearly every try dies."""
        held = self._edges.get(theta)
        if held is None:
            v = theta * self.k
            gap = self.u - v
            root = np.sqrt(gap * gap + 4.0 * theta * self.left)
            p = np.minimum(self.two_d / (self.u + v + root), 1.0)
            held = self._edges[theta] = (p, np.minimum(theta * p, 1.0))
        return held

    def at(self, theta: float) -> float:
        p, q = self.rates(theta)
        variance = _fsum(self.c_b * (q * (1.0 - q)) + self.c_a * (theta * theta * p * (1.0 - p)))
        return (self.up - theta * self.down) / math.sqrt(variance)

    def bounds(self, a: float, b: float) -> tuple[float, float]:
        """The least and the most the score's variance can be over ``[a, b]``."""
        (p_a, q_a), (p_b, q_b) = self.rates(a), self.rates(b)
        f_a, f_b = q_a * (1.0 - q_a), q_b * (1.0 - q_b)
        top = np.where((q_a < 0.5) & (q_b > 0.5), 0.25, np.maximum(f_a, f_b))
        least = _fsum(self.c_b * np.minimum(f_a, f_b) + self.c_a * (a * q_a * (1.0 - p_a)))
        most = _fsum(self.c_b * top + self.c_a * (b * q_b * (1.0 - p_b)))
        return least, most

    def floor(self, start: float, z: float) -> float:
        """A ratio at or under ``start`` below which every ratio is too low: ``start`` halved
        until the score's numerator passes ``z`` times the most its variance can be there.
        It does so before the halving reaches 0 wherever the sums are numbers; where it has
        not, or the start is no finite number, the search has not settled."""
        first = _fsum(self.c_b)
        second = _fsum(self.c_a) / 4.0
        theta = start
        if not math.isfinite(theta):
            raise RangeNotSettled
        while not self.up - theta * self.down > (z + TOUCH) * math.sqrt(
            theta * first + theta * theta * second
        ):
            theta /= 2.0
            if not theta > 0.0:
                raise RangeNotSettled
        return theta

    def ceiling(self, z: float) -> float:
        """Where nothing died in A: the first of 1, 2, 4, ... from which every ratio up fits.
        One that is found by no finite ratio leaves the search unsettled."""
        theta = 1.0
        while math.isfinite(theta):
            p, _ = self.rates(theta)
            second = _fsum(self.c_a * (theta * theta * p * (1.0 - p)))
            if self.up < (z - TOUCH) * math.sqrt(second):
                return theta
            theta *= 2.0
        raise RangeNotSettled


def _low_end(score: _Score, z: float, different: bool) -> float:
    """The low end of the range: a ratio is too low where its score is at or above ``z``. Where
    the test says different it is the first ratio too low going down from the estimate, so the
    stretch that holds the estimate; otherwise the first ratio that fits going up from one below
    which nothing fits, so the outermost end.

    The search has no step size. An interval of ratios is proved to hold only ratios too low, or
    none, from bounds on the score over the whole of it, and is halved where neither is proved.
    One no wider than ``_NARROW`` of itself is settled by the score at its two edges."""
    up, down = score.up, score.down
    if up == 0.0:
        return 0.0
    above = different and up > down
    if above:
        bottom, top = 1.0, (up / down if down > 0.0 else score.ceiling(z))
    else:
        top = min(1.0, up / down) if down > 0.0 else 1.0
        bottom = score.floor(top, z)

    def too_low(theta: float) -> bool:
        # with a difference found and more deaths in B, 1 is too low: that is the test itself
        return (above and theta == 1.0) or score.at(theta) >= z

    found: float | None = None
    waiting = [(bottom, top)]
    looked = 0
    while waiting:
        a, b = waiting.pop()
        if looked >= MOST:
            raise RangeNotSettled
        looked += 1
        least, most = score.bounds(a, b)
        all_low = up - b * down > (z + TOUCH) * math.sqrt(most)
        none_low = up - a * down < (z - TOUCH) * math.sqrt(least)
        if none_low if different else all_low:
            continue
        if b <= a * (1.0 + _NARROW):
            if too_low(a) and not too_low(b):
                found = portable.bisect_root(score.at, a, b, z)
                break
            continue
        middle = math.sqrt(a * b)
        # the stretch nearest the start is looked at first: the highest where the test says
        # different, the lowest otherwise
        waiting += [(a, middle), (middle, b)] if different else [(middle, b), (a, middle)]
    if found is None:
        found = bottom if different else top
    if above:
        return max(found, 1.0)
    if not different and found >= 1.0:
        return math.nextafter(1.0, 0.0)
    return found


def pooled_ratio(lr: LogRank, *, alpha: float) -> tuple[float | None, float, float | None] | None:
    """The rate ratio of arm B against arm A and its range at ``1 - alpha``: of the tries still
    going at a step, the share that dies in B over the share that dies in A, pooled over steps
    and cells as ``R / S``, with the stratified score range. ``(ratio, low, high)``: the ratio
    is ``None`` where nothing died in A over the step tables, and the high end with it; the low
    end is 0 where nothing died in B. ``None`` where the log-rank's variance is not positive.

    The ratios that fit are not always one stretch, and two ends are given: where the test says
    different (``p < alpha``) those of the stretch that holds the ratio, otherwise the outermost.
    So 1 is outside the range exactly where the test says different."""
    if not lr.variance > 0.0:
        return None
    d_a, n_a, d_b, n_b = _columns(lr)
    up, down, _, _ = rate_sums(lr)
    z = portable.norm_isf(alpha / 2.0)
    different = lr.p < alpha
    if down == 0.0:
        ratio = None
    elif abs(up - down) <= TIE * (up + down):
        ratio = 1.0
    else:
        ratio = up / down
    low = _low_end(_Score((d_a, n_a, d_b, n_b), up, down), z, different)
    turned = _low_end(_Score((d_b, n_b, d_a, n_a), down, up), z, different)
    return ratio, low, (None if turned == 0.0 else 1.0 / turned)


def floor_counts(lr: LogRank) -> tuple[tuple[float, float], tuple[float, float], bool]:
    """What each arm's tries count for over the step tables, every step as if both arms had had
    the smaller number of tries there: the deaths ``(A, B)``, the tries still going there that
    did not die there ``(A, B)``, and whether any step had unequal tries."""
    d_a, n_a, d_b, n_b = _columns(lr)
    m = np.minimum(n_a, n_b)
    return (
        (_fsum(d_a * m / n_a), _fsum(d_b * m / n_b)),
        (_fsum((n_a - d_a) * m / n_a), _fsum((n_b - d_b) * m / n_b)),
        bool(np.any(n_a != n_b)),
    )


def floor_met(lr: LogRank) -> bool:
    """At least ``FEWEST_FAILED`` deaths and ``FEWEST_NOT_FAILED`` tries that did not die, in
    each arm, as ``floor_counts`` counts them."""
    died, went_on, _ = floor_counts(lr)
    return (
        min(died) >= FEWEST_FAILED - _FLOOR_SLACK
        and min(went_on) >= FEWEST_NOT_FAILED - _FLOOR_SLACK
    )


def _catchable(p: float, q: float, z: float) -> float | None:
    """The fall to ``x`` times the old rate that solves ``P (1 - x) = z sqrt(P y - Q y^2)``,
    ``y = (1 + x) / 2``, as the ratio ``1 / x``; ``None`` where no fall above 0 solves it. The
    one half in ``y`` stands for equal tries in the two arms."""
    if not p > 0.0:
        return None
    b = 8.0 * p * p + z * z * p
    # the root of b^2 - 16 (4 P^2 + z^2 Q) P^2, written out as z^2 P^2 (16 (P - Q) + z^2): the
    # two terms in P^4 are never formed, so no digits go where they would meet
    root = z * p * math.sqrt(max(16.0 * (p - q) + z * z, 0.0))
    x = 16.0 * p * p / (b + root) - 1.0
    return 1.0 / x if x > 0.0 else None


def information_limit(lr: LogRank, *, alpha: float = 0.05, power: float = 0.8) -> float | None:
    """By estimate, the smallest change in the per-step rate, as a ratio above 1, that the
    stratified log-rank on these tries catches at ``power`` whichever way it goes, two-sided at
    ``alpha``. A fall leaves fewer deaths to count than a rise of the same size, so it is the
    fall's. ``None`` where the variance is not positive, and where the estimate gives no size."""
    if not lr.variance > 0.0:
        return None
    _, _, p, q = rate_sums(lr)
    return _catchable(p, q, _z(alpha, power))


def fit_cells(rows: Sequence[tuple[str, int, bool]]) -> dict[str, tuple[int, float, float]]:
    """The per-input model the tries guidance reads: each input an offset one below its
    smallest step and two exponential clocks per step after it, failing and ending otherwise,
    their rates fitted from ``rows`` (``(cell, step, died)``, both runs pooled)."""
    cells: dict[str, list[tuple[int, bool]]] = {}
    for cell, step, died in rows:
        cells.setdefault(cell, []).append((int(step), bool(died)))
    fit = {}
    for cell, tries in cells.items():
        offset = min(s for s, _ in tries) - 1
        exposure = portable.isum(s - offset for s, _ in tries)
        failed = portable.isum(1 for _, d in tries if d)
        fit[cell] = (offset, failed / exposure, (len(tries) - failed) / exposure)
    return fit


# The sum over steps in the expected sums stops where what is left is below this.
_TAIL = 1e-13
_MOST_STEPS = 1_000_000


def _expected(
    fit: Mapping[str, tuple[int, float, float]], repeats: int
) -> Iterator[tuple[float, float]]:
    """For each input that can fail, ``(h, G)``: the chance ``h`` that a try still going fails
    at a step, and the expected sum over steps of ``w = n_a n_b / (n_a + n_b)`` with ``repeats``
    tries per input in each run drawn from ``fit``, each try's step rounded up to a whole step
    after its input's offset. In closed form: at the ``k``-th step after the offset each run's
    tries still going are binomial with ``p = q^(k-1)``, ``q = exp(-(failing + ending))``;
    ``h = (1 - q) failing / (failing + ending)``; and the term there has expectation
    ``R / (2 (2R - 1)) (2Rp - 1 + (1 - p)^(2R))``."""
    if repeats < 1:
        raise ValueError("repeats must be at least 1")
    r = float(repeats)
    for _, failing, ending in fit.values():
        rate = failing + ending
        if not failing > 0.0 or not rate > 0.0:
            continue
        q = float(portable.exp(-rate))
        h = (1.0 - q) * failing / rate
        if q > 0.0:
            # what is left after k steps is below (2R q^k)^2 / (2 (1 - q^2))
            log_q = float(portable.log(q))
            gone = max(-float(portable.expm1(2.0 * log_q)), 1e-300)
            room = float(portable.log(_TAIL * 2.0 * gone)) / 2.0
            k = math.ceil((room - float(portable.log(2.0 * r))) / log_q) + 1
            k = min(_MOST_STEPS, max(1, k))
        else:
            k = 1
        # q^j as e^(-rate j), elementwise
        p = portable.exp(-rate * np.arange(k, dtype=np.float64))
        terms = 2.0 * r * p + portable.expm1(2.0 * r * portable.log1p(-p))
        yield h, r / (2.0 * (2.0 * r - 1.0)) * math.fsum(terms.tolist())


def expected_information(fit: Mapping[str, tuple[int, float, float]], repeats: int) -> float:
    """The stratified log-rank's expected variance under no change, ``repeats`` tries per input
    in each run drawn from ``fit``: the sum over inputs of ``h (1 - h) G`` (``_expected``)."""
    total = 0.0
    for h, g in _expected(fit, repeats):
        total += h * (1.0 - h) * g
    return total


def expected_sums(fit: Mapping[str, tuple[int, float, float]], repeats: int) -> tuple[float, float]:
    """The expected ``(P, Q)`` of ``rate_sums`` under no change, ``repeats`` tries per input in
    each run drawn from ``fit``: ``P = sum h G`` and ``Q = sum h^2 G`` over inputs."""
    held = list(_expected(fit, repeats))
    return math.fsum(h * g for h, g in held), math.fsum(h * h * g for h, g in held)


_TRIES_CEILING = 2**30


def tries_needed(
    fit: Mapping[str, tuple[int, float, float]],
    ratio: float,
    *,
    alpha: float = 0.05,
    power: float = 0.8,
) -> int | None:
    """The smallest number of tries per input per run at which, by the expected sums under no
    change, a change of ``ratio`` either way is caught at ``power``; ``None`` where no number
    does, and for a ratio of 1 or below."""
    if not ratio > 1.0:
        return None
    z = _z(alpha, power)

    def reaches(n: int) -> bool:
        size = _catchable(*expected_sums(fit, n), z)
        return size is not None and size <= ratio

    hi = 1
    while not reaches(hi):
        hi *= 2
        if hi > _TRIES_CEILING:
            return None
    lo = hi // 2
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if reaches(mid):
            hi = mid
        else:
            lo = mid
    return hi
