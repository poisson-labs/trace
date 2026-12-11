"""Rule 16 of ``docs/cli-look.md`` on ``init``'s questions, with stdout and stderr on terminals of
their own: the pretty rendering, as a user at a terminal meets it.

stdin is given as a terminal holding the typed answers (``init`` asks only when stdin is one),
so the command runs as it does when a user answers at the keyboard, and the two output terminals
are read back by ``terminal_support.run``.

- **Questions and progress on stderr; a live display removed when the work ends.** The questions
  and the list they choose from are on stderr; stdout holds the summary alone, its verdict line
  first, drawn pretty; stderr carries no escape, so no live display is drawn there or left on
  screen.
- **A wrapped line is never broken inside a question's bracketed default.** At 24, 30 and 40
  columns, as at 80, each question is written as one line with its default in brackets: no line
  break inside the brackets or between the question and them.

Lane: PR (a pseudo-terminal, Prove present).
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from look_support import VERDICT_LINE
from setup_support import two_stores, work
from terminal_support import ESCAPE, SGR, run, strip

#: The answers typed: the second store, then Enter for the failures' default.
TYPED = "2\n\n"
PRELUDE = (
    "import io, sys\n"
    "class _Typed(io.StringIO):\n"
    "    def isatty(self):\n"
    "        return True\n"
    f"sys.stdin = _Typed({TYPED!r})\n"
)
#: The two questions this setup asks, each with its default in brackets.
QUESTIONS = (
    re.compile(r"Which results do you want to start with\? \[\d+\]"),
    re.compile(r"Enter the numbers of the failures, separated by commas \[[\d, ]+\]"),
)


def _init(tmp: Path, cols: int):  # type: ignore[no-untyped-def]
    folder = work(tmp, f"work-{cols}")
    two_stores(folder)
    ran = run(["init"], cwd=folder, home=tmp / f"home-{cols}", cols=cols, prelude=PRELUDE)
    assert ran.code == 0, (ran.out, ran.err)
    return ran


def test_init_asks_on_stderr_and_prints_its_summary_alone_on_stdout(tmp_path: Path) -> None:
    ran = _init(tmp_path, 80)
    assert SGR.search(ran.out), "the summary is not drawn pretty: the switch did not turn on"
    out = strip(ran.out).splitlines()
    assert VERDICT_LINE.match(out[0]) and out[0].startswith("ok  wrote trace.toml"), out[:2]
    for question in QUESTIONS:
        assert question.search(ran.err), question.pattern
        assert not question.search(strip(ran.out)), question.pattern
    assert "found 2 stores" in ran.err and "found 2 stores" not in strip(ran.out)
    assert not ESCAPE.search(ran.err), "stderr drew something: a live display or a style"


@pytest.mark.parametrize("cols", [24, 30, 40, 80])
def test_a_questions_bracketed_default_is_never_broken(tmp_path: Path, cols: int) -> None:
    ran = _init(tmp_path, cols)
    lines = ran.err.split("\n")
    for question in QUESTIONS:
        assert any(question.search(line) for line in lines), (cols, question.pattern, ran.err)
