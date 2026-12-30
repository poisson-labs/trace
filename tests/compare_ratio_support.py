"""What the tests of ``compare``'s ratio check it against: the same quantities worked out another way.

Nothing here reads ``poisson_trace``. The sums are exact fractions, the score is the textbook
quadratic at 60 digits, the range is read off a plain grid of ratios 0.05% apart and then closed in
on by halving, the detection limit is found by halving its own equation, and the expected sums are
binomial sums term by term. The package does each of these differently, so a number the two agree on
is not a number checked against itself.

A **step table** is ``(dA, nA, dB, nB)``: at one step of one input, the tries still going before the
change and how many of them failed there, then the same after it.
"""

from __future__ import annotations

import hashlib
import math
from collections.abc import Iterator, Mapping, Sequence
from decimal import Decimal, localcontext
from fractions import Fraction
from pathlib import Path
from statistics import NormalDist
from typing import Any, NamedTuple

import numpy as np
from conftest import Row, build_store, roots

Table = tuple[int, int, int, int]
Try = tuple[str, int, bool]
Fit = Mapping[str, tuple[int, float, float]]

DIFFERENT, NO_DIFFERENCE, TOO_SMALL = "different", "no significant difference", "too small to tell"
METHOD = "pooled per-step rate ratio, stratified Miettinen-Nurminen score range"
SAME_INPUT = "where both versions still had tries on the same input"
FEWEST_FAILED, FEWEST_NOT_FAILED = 20, 10


# ---------- quantiles and the test ----------


def z_of(alpha: float) -> float:
    """The normal's upper ``alpha / 2`` point."""
    return -NormalDist().inv_cdf(alpha / 2.0)


Z_80 = NormalDist().inv_cdf(0.8)


class Sums(NamedTuple):
    up: Fraction  # R: failed after, weighed by the share of the tries before
    down: Fraction  # S: failed before, weighed by the share of the tries after
    p: Fraction
    q: Fraction

    @property
    def v(self) -> Fraction:
        return self.p - self.q


def counted_tables(tables: Sequence[Table]) -> list[Table]:
    """The tables the test counts: both versions still have tries, and one failed."""
    return [t for t in tables if t[1] > 0 and t[3] > 0 and t[0] + t[2] > 0]


def sums(tables: Sequence[Table]) -> Sums:
    up = down = p = q = Fraction(0)
    for da, na, db, nb in counted_tables(tables):
        n, d = na + nb, da + db
        w = Fraction(na * nb, n)
        up += Fraction(db * na, n)
        down += Fraction(da * nb, n)
        p += w * Fraction(d, n)
        if n > 1:
            q += w * Fraction(d * (d - 1), n * (n - 1))
    return Sums(up, down, p, q)


def level(s: Sums) -> bool:
    return abs(s.up - s.down) <= Fraction(1, 10**12) * (s.up + s.down)


def ratio(tables: Sequence[Table]) -> float | None:
    s = sums(tables)
    if s.v <= 0 or s.down == 0:
        return None
    return 1.0 if level(s) else float(s.up / s.down)


def direction(tables: Sequence[Table]) -> int:
    """1 where tries fail more often after, -1 where less often, 0 where the two are level."""
    s = sums(tables)
    return 0 if level(s) else 1 if s.up > s.down else -1


def p_value(tables: Sequence[Table]) -> float | None:
    s = sums(tables)
    if s.v <= 0:
        return None
    return math.erfc(math.sqrt(float((s.up - s.down) ** 2 / s.v) / 2.0))


# ---------- the score and the range ----------


def score(tables: Sequence[Table], theta: float) -> Decimal:
    """How far ``theta`` is from what the tables show, in standard errors, at 60 digits. Each table's
    failure rate before is the smaller root of its likelihood's quadratic."""
    with localcontext() as c:
        c.prec = 60
        t = Decimal(theta)
        top = var = Decimal(0)
        for da, na, db, nb in counted_tables(tables):
            n, d = Decimal(na + nb), Decimal(da + db)
            w = na * nb / n
            top += (db * na - t * da * nb) / n
            a, b = t * n, na + db + t * (nb + da)
            p = min((b - max(b * b - 4 * a * d, Decimal(0)).sqrt()) / (2 * a), Decimal(1))
            q = min(t * p, Decimal(1))
            var += w * w * n / (n - 1) * (q * (1 - q) / nb + t * t * p * (1 - p) / na)
        return top / var.sqrt()


STEP = math.log(1.0005)
GRID = np.exp(np.arange(-18_000, 18_001) * STEP)


def grid_scores(tables: Sequence[Table], thetas: np.ndarray = GRID) -> np.ndarray:
    """The score at every ratio of the grid, in floats."""
    top = np.zeros(len(thetas))
    var = np.zeros(len(thetas))
    seen: dict[Table, int] = {}
    for t in counted_tables(tables):
        seen[t] = seen.get(t, 0) + 1
    for (da, na, db, nb), times in seen.items():
        n, d = na + nb, da + db
        b = na + db + thetas * (nb + da)
        root = np.sqrt(np.maximum(b * b - 4.0 * thetas * n * d, 0.0))
        p = np.minimum(2.0 * d / (b + root), 1.0)
        q = np.minimum(thetas * p, 1.0)
        w = na * nb / n
        top += times * (db * na - thetas * (da * nb)) / n
        var += times * w * w * n / (n - 1) * (q * (1.0 - q) / nb + thetas**2 * p * (1.0 - p) / na)
    with np.errstate(divide="ignore", invalid="ignore"):
        return top / np.sqrt(var)


class Bracket(NamedTuple):
    """Two neighbours on the grid, the outer one not fitting and the inner one fitting."""

    outer: float
    inner: float


def grid_ends(
    tables: Sequence[Table], alpha: float, scores: np.ndarray | None = None
) -> tuple[Bracket | None, Bracket | None]:
    """Where the range at ``1 - alpha`` ends, by the grid: the stretch that holds the ratio where the
    test says different, else the outermost ends. None for an end that is 0 or has no upper end."""
    s = sums(tables)
    p = p_value(tables)
    assert p is not None
    z = z_of(alpha)
    fits = np.abs(grid_scores(tables) if scores is None else scores) < z
    last = len(GRID) - 1
    if p < alpha:
        if s.down == 0:
            here = last
        elif s.up == 0:
            here = 0
        else:
            here = int(np.argmin(np.abs(np.log(GRID) - math.log(float(s.up / s.down)))))
        assert fits[here], "the ratio fits its own tables"
        out = np.flatnonzero(~fits)
        below, above = out[out < here], out[out > here]
        i = int(below[-1]) + 1 if len(below) else 0
        j = int(above[0]) - 1 if len(above) else last
    else:
        inside = np.flatnonzero(fits)
        i, j = int(inside[0]), int(inside[-1])
    lo = None if s.up == 0 else Bracket(float(GRID[i - 1]), float(GRID[i]))
    hi = None if s.down == 0 else Bracket(float(GRID[j + 1]), float(GRID[j]))
    assert (lo is None or i > 0) and (hi is None or j < last), "an end past the grid"
    return lo, hi


def _close(tables: Sequence[Table], b: Bracket, z: float) -> float:
    out, inn = b
    for _ in range(60):
        mid = math.sqrt(out * inn)
        if mid in (out, inn):
            break
        if abs(score(tables, mid)) < Decimal(z):
            inn = mid
        else:
            out = mid
    return inn


def ends(tables: Sequence[Table], alpha: float = 0.05) -> tuple[float, float | None]:
    """The range's two ends to the last few digits: the low one 0 where nothing failed after, the
    high one None where nothing failed before."""
    lo, hi = grid_ends(tables, alpha)
    z = z_of(alpha)
    return (
        0.0 if lo is None else _close(tables, lo, z),
        None if hi is None else _close(tables, hi, z),
    )


# ---------- the floor, the limit and the rule ----------


class Floor(NamedTuple):
    failed: tuple[Fraction, Fraction]
    went_on: tuple[Fraction, Fraction]
    unequal: bool

    @property
    def met(self) -> bool:
        return min(self.failed) >= FEWEST_FAILED and min(self.went_on) >= FEWEST_NOT_FAILED


def floor(tables: Sequence[Table]) -> Floor:
    """What each version's tries count for, every step at the smaller number of tries."""
    fa = fb = ga = gb = Fraction(0)
    unequal = False
    for da, na, db, nb in counted_tables(tables):
        m = min(na, nb)
        fa += Fraction(da * m, na)
        ga += Fraction((na - da) * m, na)
        fb += Fraction(db * m, nb)
        gb += Fraction((nb - db) * m, nb)
        unequal |= na != nb
    return Floor((fa, fb), (ga, gb), unequal)


def limit_of(p: float, q: float, alpha: float = 0.05) -> float | None:
    """The limit from the two sums: one over the ``x`` between 0 and 1 that solves
    ``P (1 - x) = z' sqrt(P y - Q y^2)`` with ``y = (1 + x) / 2``, by halving."""
    z = z_of(alpha) + Z_80

    def over(x: float) -> float:
        y = (1.0 + x) / 2.0
        return p * (1.0 - x) - z * math.sqrt(max(p * y - q * y * y, 0.0))

    if not p > 0.0 or not over(0.0) > 0.0:
        return None
    lo, hi = 0.0, 1.0
    for _ in range(200):
        mid = (lo + hi) / 2.0
        lo, hi = (mid, hi) if over(mid) > 0.0 else (lo, mid)
    return 1.0 / lo


def limit(tables: Sequence[Table], alpha: float = 0.05) -> float | None:
    s = sums(tables)
    return None if s.v <= 0 else limit_of(float(s.p), float(s.q), alpha)


class Decision(NamedTuple):
    verdict: str
    decided_by: str | None
    reach: float | None  # the larger of the high end and one over the low end


def decide(tables: Sequence[Table], size: float, alpha: float = 0.05) -> Decision:
    p = p_value(tables)
    if p is None:
        return Decision(TOO_SMALL, None, None)
    lo, hi = ends(tables, alpha)
    reach = None if hi is None or lo == 0.0 else max(hi, 1.0 / lo)
    if p < alpha:
        return Decision(DIFFERENT, "test", reach)
    if reach is None or reach > size:
        return Decision(TOO_SMALL, "range", reach)
    return Decision(NO_DIFFERENCE, "range", reach) if floor(tables).met else Decision(TOO_SMALL, "floor", reach)


# ---------- the tries a design needs ----------


def expected_sums(fit: Fit, tries: int) -> tuple[float, float]:
    """The mean of the two sums over runs of ``tries`` per input drawn from ``fit``: at each step the
    tries still going are two binomials, summed over every pair of counts."""
    from scipy.stats import binom

    k = np.arange(tries + 1)
    with np.errstate(divide="ignore", invalid="ignore"):
        w = np.where(k[:, None] + k > 0, np.multiply.outer(k, k) / np.maximum(k[:, None] + k, 1), 0.0)
    p = q = 0.0
    for _, failing, ending in fit.values():
        rate = failing + ending
        if failing <= 0.0:
            continue
        h = -math.expm1(-rate) * failing / rate
        step, left = 0, 1.0
        while left * tries > 1e-9:
            going = binom.pmf(k, tries, left)
            here = float(going @ w @ going)
            p, q = p + h * here, q + h * h * here
            step += 1
            left = math.exp(-rate * step)
    return p, q


# ---------- step tables from tries, and tries from step tables ----------


def tables_of(a: Sequence[Try], b: Sequence[Try]) -> list[Table]:
    """The step tables of two runs' tries, ``(input, step, failed)``, over the inputs both hold."""
    out: list[Table] = []
    for cell in sorted({c for c, _, _ in a} & {c for c, _, _ in b}):
        ra, rb = ([(s, d) for c, s, d in run if c == cell] for run in (a, b))
        for at in sorted({s for s, d in [*ra, *rb] if d}):
            out.append((
                sum(1 for s, d in ra if d and s == at), sum(1 for s, _ in ra if s >= at),
                sum(1 for s, d in rb if d and s == at), sum(1 for s, _ in rb if s >= at),
            ))
    return out


def tries_of(tables: Sequence[Table]) -> tuple[list[Try], list[Try]]:
    """Two runs whose step tables are these, each table an input of its own with one step."""
    a: list[Try] = []
    b: list[Try] = []
    for i, (da, na, db, nb) in enumerate(tables):
        cell = f"i{i:05d}"
        a += [(cell, 1, j < da) for j in range(na)]
        b += [(cell, 1, j < db) for j in range(nb)]
    return a, b


def swapped(tables: Sequence[Table]) -> list[Table]:
    return [(db, nb, da, na) for da, na, db, nb in tables]


def write_run(root: Path, run: str, tries: Sequence[Try]) -> None:
    """A stored run of these tries: a failed one ends ``fail``, any other ``ok``."""
    held: dict[str, int] = {}
    rows = []
    for cell, step, failed in tries:
        held[cell] = held.get(cell, 0) + 1
        rows.append(Row({"input": cell}, "fail" if failed else "ok", roots(["llm"] * step), replicate_index=held[cell] - 1))
    build_store(root, run, rows)


def store_of(root: Path, tables: Sequence[Table]) -> Path:
    """A store of two runs, ``a`` and ``b``, whose step tables are these."""
    for run, tries in zip(("a", "b"), tries_of(tables), strict=True):
        write_run(root, run, tries)
    return root


# ---------- drawn runs ----------


def seed_of(name: str) -> int:
    return int.from_bytes(hashlib.sha256(name.encode()).digest()[:8], "big")


#: how many of the tries still going end at a step, low and high, and how alike an input's tries are
LENGTHS = {"short": (0.30, 0.48), "middle": (0.12, 0.24), "long": (0.06, 0.15), "nearly always fails": (0.80, 0.98)}
FAILING = {"nearly always fails": (0.9, 0.3)}
_ORDINARY = (0.555, 0.53)

#: length of the traces, inputs, tries per input in each version, the size asked
DESIGNS = (
    ("short", 50, 8, 1.3), ("short", 20, 9, 1.5), ("short", 8, 10, 2.0),
    ("middle", 50, 10, 1.3), ("middle", 20, 11, 1.5), ("middle", 8, 11, 2.0),
    ("long", 50, 10, 1.3), ("long", 20, 12, 1.5), ("long", 8, 12, 2.0),
)


class Blocks(NamedTuple):
    """Many pairs of runs at once: ``pair`` is the pair each step table belongs to."""

    pair: np.ndarray
    da: np.ndarray
    na: np.ndarray
    db: np.ndarray
    nb: np.ndarray
    pairs: int

    def tables(self, i: int) -> list[Table]:
        at = np.flatnonzero(self.pair == i)
        return [(int(self.da[k]), int(self.na[k]), int(self.db[k]), int(self.nb[k])) for k in at]


def drawn_rates(rng: np.random.Generator, pairs: int, inputs: int, length: str) -> tuple[np.ndarray, np.ndarray]:
    """Each input's chance that a try still going fails at a step before, and that one which does not
    fail there finishes there, the second the same in both versions."""
    mean, alike = FAILING.get(length, _ORDINARY)
    k = (1.0 - alike) / alike
    lo, hi = LENGTHS[length]
    share = np.clip(rng.beta(mean * k, (1.0 - mean) * k, (pairs, inputs)), 1e-6, 1.0 - 1e-6)
    failing = share * rng.uniform(lo, hi, (pairs, inputs))
    ending = np.maximum(failing + 1e-9, rng.uniform(lo, hi, (pairs, inputs)))
    return failing, np.clip((ending - failing) / (1.0 - failing), 0.0, 1.0)


def drawn_tries(rng: np.random.Generator, failing: np.ndarray, finishing: np.ndarray, tries: int) -> list[Try]:
    """One run's tries, ``tries`` on each input, every one followed to the step it ends at."""
    ends_at = 1.0 - (1.0 - failing) * (1.0 - finishing)
    steps = rng.geometric(ends_at[:, None], (len(failing), tries))
    failed = rng.random(steps.shape) < (failing / ends_at)[:, None]
    return [(f"i{i:05d}", int(s), bool(d)) for i in range(len(failing)) for s, d in zip(steps[i], failed[i], strict=True)]


def draw(
    rng: np.random.Generator, before: np.ndarray, after: np.ndarray, finishing: np.ndarray, na: Any, nb: Any
) -> Blocks:
    """Pairs of runs drawn step by step: the tries still going fail, or finish, or go on."""
    pairs, inputs = before.shape
    pair = np.repeat(np.arange(pairs), inputs)
    ha, hb, g = before.ravel(), after.ravel(), finishing.ravel()
    a = np.broadcast_to(na, (pairs, inputs)).ravel().copy()
    b = np.broadcast_to(nb, (pairs, inputs)).ravel().copy()
    parts = []
    while len(pair):
        x, y = rng.binomial(a, ha), rng.binomial(b, hb)
        some = x + y > 0
        parts.append((pair[some], x[some], a[some], y[some], b[some]))
        a, b = rng.binomial(a - x, 1.0 - g), rng.binomial(b - y, 1.0 - g)
        on = (a > 0) & (b > 0)
        pair, ha, hb, g, a, b = pair[on], ha[on], hb[on], g[on], a[on], b[on]
    return Blocks(*(np.concatenate(c) for c in zip(*parts, strict=True)), pairs)


class Read(NamedTuple):
    p: np.ndarray  # the test's, nan where the variance is 0
    ratio: np.ndarray
    floor: np.ndarray  # met or not


def read(b: Blocks) -> Read:
    """The test and the floor of every pair at once, in floats."""
    n, d = b.na + b.nb, b.da + b.db
    w = b.na * b.nb / n
    m = np.minimum(b.na, b.nb)

    def total(x: np.ndarray) -> np.ndarray:
        return np.bincount(b.pair, weights=x, minlength=b.pairs)

    up, down = total(b.db * b.na / n), total(b.da * b.nb / n)
    v = total(w * d * (n - d) / (n * np.maximum(n - 1.0, 1.0)))
    with np.errstate(divide="ignore", invalid="ignore"):
        half = np.where(v > 0.0, (up - down) ** 2 / v / 2.0, np.nan)
        r = up / down
    p = np.array([math.erfc(math.sqrt(x)) if x == x else math.nan for x in half.tolist()])
    failed = np.minimum(total(b.da * m / b.na), total(b.db * m / b.nb))
    went_on = np.minimum(total((b.na - b.da) * m / b.na), total((b.nb - b.db) * m / b.nb))
    met = (failed >= FEWEST_FAILED - 1e-9) & (went_on >= FEWEST_NOT_FAILED - 1e-9)
    return Read(p, r, met)


class Shape(NamedTuple):
    """One row of the drawn check on a wrong no significant difference."""

    name: str
    size: float
    blocks: Any  # (rng, pairs) -> Blocks


def _design(length: str, inputs: int, tries: int, size: float, way: str) -> Shape:
    def blocks(rng: np.random.Generator, pairs: int) -> Blocks:
        h, g = drawn_rates(rng, pairs, inputs, length)
        return draw(rng, h, h * (size if way == "rise" else 1.0 / size), g, tries, tries)

    return Shape(f"{length} traces, {inputs} inputs x {tries}, a {way} of {size:g}", size, blocks)


def _one_big_input(rng: np.random.Generator, pairs: int) -> Blocks:
    h = rng.uniform(0.05, 0.40, (pairs, 20))
    h[:, 0] = 0.9
    na, nb = np.full(20, 4), np.full(20, 4)
    na[0], nb[0] = 200, 20
    return draw(rng, h, h / 1.5, np.ones_like(h), na, nb)


def _nearly_always_fails(rng: np.random.Generator, pairs: int) -> Blocks:
    h, g = drawn_rates(rng, pairs, 50, "nearly always fails")
    return draw(rng, h, h / 1.3, g, 1, 4)


def _uneven_both_ways(rng: np.random.Generator, pairs: int) -> Blocks:
    h = np.full((pairs, 8), 0.4)
    return draw(rng, h, h * 1.5, np.ones_like(h), np.array([50] * 4 + [5] * 4), np.array([5] * 4 + [50] * 4))


SHAPES = (
    *(_design(*d, way) for d in DESIGNS for way in ("rise", "fall")),
    Shape("one big input beside nineteen small ones", 1.5, _one_big_input),
    Shape("nearly always fails, 1 try against 4", 1.3, _nearly_always_fails),
    Shape("uneven both ways, eight inputs", 1.5, _uneven_both_ways),
)


def splitting_tables(rng: np.random.Generator, shape: str) -> list[Table]:
    """A pair of runs of one of three shapes whose fitting ratios can lie in more than one stretch."""
    out: list[Table] = []
    if shape == "wide":
        for _ in range(int(rng.integers(1, 7))):
            na, nb = (int(v) for v in rng.integers(1, 41, 2))
            out.append((int(rng.integers(0, na + 1)), na, int(rng.integers(0, nb + 1)), nb))
    elif shape == "mostly always fails":
        for _ in range(int(rng.integers(1, 6))):
            na, nb = (int(v) for v in rng.integers(1, 21, 2))
            out.append((na, na, nb, nb))
        na, nb = (int(v) for v in rng.integers(1, 21, 2))
        out.append((int(rng.integers(0, na + 1)), na, int(rng.integers(0, nb + 1)), nb))
    else:  # every try fails before on one input, and after on another
        m, n = int(rng.integers(5, 25)), int(rng.integers(1, 4))
        out.append((m, m, int(rng.integers(0, n)), n))
        m, n = int(rng.integers(5, 25)), int(rng.integers(1, 4))
        out.append((int(rng.integers(0, 2)), m, n, n))
    return out


SPLITTING = ("wide", "mostly always fails", "every try fails, one way and the other")


def seeded_tables(shape: str, count: int, alpha: float = 0.05) -> Iterator[list[Table]]:
    """``count`` pairs of the shape with something to test, the same ones each time."""
    rng = np.random.default_rng(seed_of(f"{shape} {alpha}"))
    while count:
        t = splitting_tables(rng, shape)
        if sums(t).v > 0:
            count -= 1
            yield t


# ---------- one input, one step, every outcome ----------


def wrong_by_exact_sum(na: int, nb: int, before: float, after: float, said: np.ndarray) -> float:
    """The chance of an outcome of ``said``, a ``(na + 1, nb + 1)`` table of true and false."""
    from scipy.stats import binom

    a, b = binom.pmf(np.arange(na + 1), na, before), binom.pmf(np.arange(nb + 1), nb, after)
    return float(a @ said.astype(float) @ b)


def inside_by_outcome(na: int, nb: int, size: float, failed: int, not_failed: int, alpha: float = 0.05) -> np.ndarray:
    """Over every outcome of one step table: whether it is not *different*, its range lies inside one
    over ``size`` to ``size``, and the floor given is met. With one table the score falls as the ratio
    rises, so the range lies inside exactly where neither edge fits."""
    x, y = np.indices((na + 1, nb + 1)).astype(float)
    m, n, d = min(na, nb), na + nb, x + y
    z = z_of(alpha)
    met = (np.minimum(x * m / na, y * m / nb) >= failed - 1e-9) & (
        np.minimum((na - x) * m / na, (nb - y) * m / nb) >= not_failed - 1e-9
    )

    def scores(theta: float) -> np.ndarray:
        b = na + y + theta * (nb + x)
        p = np.minimum(2.0 * d / (b + np.sqrt(np.maximum(b * b - 4.0 * theta * n * d, 0.0))), 1.0)
        q = np.minimum(theta * p, 1.0)
        var = (na * nb / n) ** 2 * n / (n - 1) * (q * (1 - q) / nb + theta**2 * p * (1 - p) / na)
        return (y * na - theta * x * nb) / n / np.sqrt(var)

    with np.errstate(divide="ignore", invalid="ignore"):
        return met & (np.abs(scores(1.0)) <= z) & (scores(1.0 / size) >= z) & (scores(size) <= -z)
