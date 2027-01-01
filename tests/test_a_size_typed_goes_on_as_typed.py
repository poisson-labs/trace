"""A size goes on a next command, and into a refusal, as it was given.

It was written to six digits: ``compare --max-mde-hr 1.000001`` printed a command that asks for 1,
which is refused, and a longer one was asked again a little off. A call from Python whose
``max_change`` has more digits was rebuilt as another command in the same way."""

from __future__ import annotations

import json
import shlex
from pathlib import Path

import pytest

from look_support import trace
from poisson_trace import api, look
from test_where_offers_a_pair_that_compares import _run

SIZES = ["1.000001", "1.23456789", "1.5", "2", "1234567.25"]


@pytest.fixture
def pair(tmp_path: Path) -> list[str]:
    for day, name in enumerate(("one", "two"), start=1):
        _run(tmp_path, name, day, "a", scenario="late")
    return ["one", "two", "--store", str(tmp_path), "--event", "fail"]


def _next(text: str) -> list[str]:
    line = next(ln.strip() for ln in text.splitlines() if ln.strip().startswith("next: poisson-trace "))
    return shlex.split(line.removeprefix("next: poisson-trace "))


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("more", [["--scenario", "absent"], ["--timings-of", "3f9c0a1b2d4e5f60:0", "--json"]], ids=["a scenario", "a timing"])
def test_the_command_compare_refuses_with_asks_for_the_same_size(pair: list[str], size: str, more: list[str]) -> None:
    ran = trace(["compare", *pair, "--max-mde-hr", size, *more])
    assert ran.code == 1, ran.text
    argv = _next(ran.text)
    assert argv[argv.index("--max-mde-hr") + 1] == size
    assert trace(argv).code in (0, 1)


def test_a_refusal_names_the_number_given(tmp_path: Path) -> None:
    for flag, size in (("--max-mde-hr", "0.99999999"), ("--max-mde", "1.00000001")):
        ran = trace(["init", "--store", str(tmp_path), "--event", "fail", flag, size])
        assert ran.code != 0 and f"not {size}" in ran.err, ran.text


@pytest.mark.parametrize(("share", "said"), [(0.123456789, "12.3456789"), (0.1, "10"), (0.07, "7"), (1 / 3, "33.33333333333333"),
                                             (1e-9, "0.0000001")])
def test_a_ceiling_given_in_python_is_the_command_s(share: float, said: str) -> None:
    (word,) = api._words_of("max_change", [("wall_time_s", share)])
    given = shlex.split(word)[-1].removeprefix("--max-change=")
    assert given == f"wall_time_s={said}%"
    assert api._max_change_word(given) == ("wall_time_s", pytest.approx(share, rel=1e-15))


@pytest.mark.parametrize(("x", "said"), [(0.07, "7"), (0.145, "14.5"), (0.2, "20"), (1e-7, "0.00001"), (0.3333333333, "33.33333333")])
def test_a_share_is_said_in_points(x: float, said: str) -> None:
    assert look.points_typed(x) == said


def test_the_json_holds_the_size_whole(pair: list[str]) -> None:
    doc = json.loads(trace(["compare", *pair, "--max-mde-hr", "1.23456789", "--json"]).out)
    assert doc["comparison"]["max_mde_hr"] == 1.23456789
