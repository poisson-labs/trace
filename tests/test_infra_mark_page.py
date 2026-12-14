"""``docs/how-it-decides.md``, "A try the harness failed", held to the code that reads the mark.

Prove marks a try its harness failed with an error that begins ``infra: ``. The package reads
that mark in three places, each a module constant one function reads (``PLACES``), and in no
other: no other string constant in the package begins ``infra:``. The page names each place by
its function and its file, and says which form of the mark each takes.

What the page says the code does, the code does:

- the tally counts a try with no outcome as a harness failure when its error begins ``infra: ``,
  with the space, as Prove's own tally does; a try with an outcome is counted with the outcomes,
  whatever its error;
- the failures by kind put a try under ``crash`` for an error beginning ``infra:`` only when no
  earlier rule gave it a kind: the page's example, a try of a run Prove recorded with the error
  ``infra: sandbox timed out``, is a harness failure in the tally and a ``timeout`` by kind;
- an error beginning ``infra:`` with no space is a ``crash`` by kind and no harness failure in the
  tally;
- the last line of an error that begins ``infra:`` gives no exception class.

The page no longer says the mark is read in two places, that the marks differ on one string
only, or that the two agree on a run Prove recorded.

Lane: NP.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

import pandas as pd
import pytest

REPO = Path(__file__).resolve().parent.parent
PACKAGE = REPO / "src" / "poisson_trace"
PAGE = REPO / "docs" / "how-it-decides.md"
CHANGELOG = REPO / "CHANGELOG.md"

#: Each place the package reads the mark: its file under the package, the constant, the mark it
#: holds, and the one function that reads it.
PLACES = (
    ("core.py", "_INFRA_MARK", "infra: ", "_tally_of"),
    ("ingest/taxonomy.py", "INFRA", "infra:", "_built_in"),
    ("ingest/prove.py", "INFRA", "infra:", "_class_of"),
)

EXAMPLE = "infra: sandbox timed out"


def flat(text: str) -> str:
    return " ".join(text.split())


def section() -> str:
    text = PAGE.read_text(encoding="utf-8")
    start = text.index("## A try the harness failed\n")
    rest = text[start + 3:]
    end = re.search(r"^## ", rest, re.M)
    return flat(rest[: end.start()] if end else rest)


def _constants() -> list[tuple[str, str]]:
    """Every string constant in the package that begins ``infra:``, with its file."""
    found = []
    for path in sorted(PACKAGE.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value.startswith("infra:"):
                found.append((path.relative_to(PACKAGE).as_posix(), node.value))
    return found


def _readers(file: str, constant: str) -> list[str]:
    """The functions of ``file`` that read ``constant`` by name."""
    tree = ast.parse((PACKAGE / file).read_text(encoding="utf-8"))
    out = []
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef):
            names = {n.id for n in ast.walk(node) if isinstance(n, ast.Name)}
            if constant in names:
                out.append(node.name)
    return out


def test_the_mark_is_read_in_the_three_places_and_no_other() -> None:
    assert sorted(_constants()) == sorted((file, mark) for file, _c, mark, _f in PLACES)
    for file, constant, _mark, function in PLACES:
        assert _readers(file, constant) == [function], (file, constant)


@pytest.mark.parametrize(("file", "constant", "mark", "function"), PLACES, ids=[p[3] for p in PLACES])
def test_the_page_names_each_place_by_its_function_and_file(file: str, constant: str, mark: str, function: str) -> None:
    text = section()
    assert f"`{function}` in `{file}`" in text, (function, file, text[:400])


def test_the_page_says_three_places_and_none_of_the_old_claims() -> None:
    text = section()
    assert "in three places" in text, text[:300]
    for old in ("in two places", "on one string only", "the two agree"):
        assert old not in text, old
    assert "`infra:`" in text and "`infra: `" in text and re.search(r"\bdiffer|\bdisagree", text)


def test_the_page_names_the_rules_that_come_before_crash() -> None:
    text = section()
    for kind in ("timeout", "rate_limit", "context_overflow", "loop_detected", "step_limit",
                 "guardrail_blocked", "tool_error", "retrieval_error", "format_error"):
        assert f"`{kind}`" in text, kind
    assert "`trace.toml`" in text and "recorded" in text


def test_the_page_gives_the_example_and_its_two_answers() -> None:
    text = section()
    assert f"`{EXAMPLE}`" in text
    at = text.index(f"`{EXAMPLE}`")
    window = text[at: at + 240]
    assert "harness failure" in window and "`timeout`" in window, window


# ---------- what the page says, run on the code ----------


def _tally(outcome: str | None, error: str | None) -> object:
    from poisson_trace import core

    return core._tally_of(pd.DataFrame({"outcome": [outcome], "error": [error]}))


def _kind(outcome: str | None, error: str | None) -> str | None:
    from poisson_trace.ingest import prove, taxonomy

    record = {"config_hash": "c", "outcome": outcome, "error": error, "replicate_index": 0}
    row, recovered = prove._swept(record, ["violated"])
    return taxonomy.kind_of(row, recovered=recovered)


def test_prove_s_own_tally_takes_the_mark_with_the_space() -> None:
    from poisson_prove import store

    assert store._INFRA_MARK == "infra: "


def test_the_example_is_a_harness_failure_in_the_tally_and_a_timeout_by_kind() -> None:
    tally = _tally(None, EXAMPLE)
    assert (tally.infra, tally.timed_out, tally.other) == (1, 0, 0)  # type: ignore[attr-defined]
    assert _kind(None, EXAMPLE) == "timeout"


def test_with_no_earlier_rule_the_mark_is_a_crash() -> None:
    assert _tally(None, "infra: worker lost").infra == 1  # type: ignore[attr-defined]
    assert _kind(None, "infra: worker lost") == "crash"


@pytest.mark.parametrize("error", ["infra:", "infra:boom"])
def test_no_space_is_a_crash_by_kind_and_no_harness_failure(error: str) -> None:
    tally = _tally(None, error)
    assert (tally.infra, tally.other) == (0, 1)  # type: ignore[attr-defined]
    assert _kind(None, error) == "crash"


def test_a_try_with_an_outcome_is_counted_with_the_outcomes() -> None:
    tally = _tally("violated", "infra: worker lost")
    assert (tally.with_outcome, tally.infra) == (1, 0)  # type: ignore[attr-defined]
    assert _kind("violated", "infra: worker lost") == "crash"


def test_the_last_line_of_the_mark_gives_no_exception_class() -> None:
    from poisson_trace.ingest import prove

    assert prove._class_of("Traceback (most recent call last):\ninfra: worker lost") is None
    assert prove._class_of("Traceback (most recent call last):\nValueError: bad") == "ValueError"


def test_the_changelog_line_says_three_places() -> None:
    text = flat(CHANGELOG.read_text(encoding="utf-8"))
    head = text.index("## 0.5.1")
    entry = text[head: text.index("## 0.5.0")]
    at = entry.index("infra mark")
    line = entry[at: at + 300]
    assert "three places" in line and "one string" not in line, line
