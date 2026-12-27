"""At a terminal the four reports longer than a screen, ``fix-check``, ``compare``, ``where`` and
``changes``, print their first line once more just above ``next:``, so the answer is on the screen
when the command ends. Nothing is taken away, and what goes to a pipe, a file or ``--json`` is the
report as it was."""

from __future__ import annotations

from pathlib import Path

import pytest

from terminal_support import CORPUS, ESCAPE, Item, SGR, Run, piped, plain_on_terminal, pretty, shared_base, strip

LONG = [i for i in CORPUS if i.argv[0] in ("where", "compare", "fix-check", "changes") and i.expect == 0 and "--help" not in i.argv]
OTHERS = [i for i in CORPUS if i.label in ("runs", "doctor, not ready", "init", "import")]
WIDTHS = [60, 80, 120]


@pytest.fixture(scope="module")
def base(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return shared_base(tmp_path_factory)


def _words(lines: list[str]) -> str:
    return " ".join(" ".join(lines).split())


def _above_next(out: str) -> tuple[str, str]:
    """The paragraph just above the last ``next:`` and what stands above that, as words."""
    lines = strip(out).rstrip("\n").splitlines()
    at = max(n for n, line in enumerate(lines) if line.startswith("next: "))
    start = max((n + 1 for n in range(at) if not lines[n].strip()), default=0)
    return _words(lines[start:at]), _words(lines[:start])


def test_every_one_of_the_four_is_read_here() -> None:
    assert {i.argv[0] for i in LONG} == {"where", "compare", "fix-check", "changes"}


@pytest.mark.parametrize("cols", WIDTHS)
@pytest.mark.parametrize("item", LONG, ids=lambda i: i.label)
@pytest.mark.parametrize("shown", [pretty, plain_on_terminal], ids=["pretty", "plain"])
def test_the_first_line_stands_again_above_next(base: Path, shown: object, item: Item, cols: int) -> None:
    ran: Run = shown(base, item, cols)  # type: ignore[operator]
    first = _words(piped(base, item).out.splitlines()[:1])
    again, above = _above_next(ran.out)
    assert again == first
    assert _words(strip(ran.out).splitlines()).count(first) >= 2 and first in above


@pytest.mark.parametrize("item", LONG, ids=lambda i: i.label)
def test_it_is_drawn_in_the_colour_of_the_first(base: Path, item: Item) -> None:
    lines = pretty(base, item).out.splitlines()
    word = piped(base, item).out.split("  ")[0]
    drawn = [line for line in lines if strip(line).startswith(word + "  ")]
    assert len(drawn) >= 2 and SGR.search(drawn[0])
    end = drawn[0].index(word) + len(word)
    assert drawn[-1][:end] == drawn[0][:end]


@pytest.mark.parametrize("item", LONG, ids=lambda i: i.label)
def test_a_pipe_gets_the_first_line_once(base: Path, item: Item) -> None:
    out = piped(base, item).out
    first = out.splitlines()[0]
    assert out.splitlines().count(first) == 1 and not ESCAPE.search(out)


@pytest.mark.parametrize("item", OTHERS, ids=lambda i: i.label)
def test_a_command_that_fits_a_screen_says_it_once(base: Path, item: Item) -> None:
    first = _words(piped(base, item).out.splitlines()[:1])
    # read as words: a second one would be wrapped
    assert _words(strip(plain_on_terminal(base, item).out).splitlines()).count(first) == 1
