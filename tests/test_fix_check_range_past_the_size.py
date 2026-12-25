"""What ``fix-check``'s caveat says of the size asked about is true of the range beside it.

A range of drops can hold the size asked about, stop short of it, or lie wholly past it: from 5.2 to
11 fewer failures in 100 does not include a 5-point drop, and a 5-point drop is not too large for
it either."""

from __future__ import annotations

from pathlib import Path

import pytest

from fixcheck_support import fix_check, pair_store

#: 24 inputs, 100 tries each: 50 fail in one version and 42 in the other, 5.2 to 11 fewer in 100.
FEWER, MORE = [(50, 100, 42, 100)] * 24, [(42, 100, 50, 100)] * 24


@pytest.mark.parametrize(("table", "asked", "said"), [
    (FEWER, "0.02", "which is more than a 2-point drop from end to end."),
    (FEWER, "0.05", "which is more than a 5-point drop from end to end."),
    (FEWER, "0.08", "which includes an 8-point drop."),
    (FEWER, "0.2", "which does not include a 20-point drop."),
    (MORE, "0.05", "which does not include a 5-point drop."),
])
def test_the_caveat_is_true_of_the_range(tmp_path: Path, table: list[tuple[int, int, int, int]], asked: str, said: str) -> None:
    ran = fix_check(pair_store(tmp_path, table), "old", "new", ["fail"], "--inputs", "all", "--max-mde", asked)
    assert ran.code == 0, ran.text
    (line,) = [line for line in ran.out.splitlines() if "the results fit anything" in line]
    assert "from 5.2 to 11 " in line, line
    assert line.endswith(said), line
