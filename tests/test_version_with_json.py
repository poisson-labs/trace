"""``--version`` given with ``--json`` is a wrong command line.

``--json`` makes stdout exactly one JSON document, and an option that would print something else
as the result is refused with exit 2 when given with it. ``--version`` prints one line of text:
with ``--json`` the command exits 2, prints nothing on stdout and one ``error:`` line on stderr,
on the command, on a verb and on the import. ``--version`` alone prints its line as before."""

from __future__ import annotations

import pytest
from look_support import trace, trace_import

LINE = "error: --version prints one line of text and --json one JSON document; give --version alone"
#: Each command line through ``poisson-trace``, and the command its ``next:`` line names.
TRACE = {
    ("--version", "--json"): "poisson-trace --version",
    ("--json", "--version"): "poisson-trace --version",
    ("where", "--version", "--json"): "poisson-trace --version",
    ("fix-check", "a", "b", "--json", "--version"): "poisson-trace --version",
    ("import", "--version", "--json"): "poisson-trace import --version",
    ("import", "--json", "--version"): "poisson-trace import --version",
    ("import", "otel", "--version", "--json"): "poisson-trace import --version",
    ("import", "table", "t.csv", "--json", "--version"): "poisson-trace import --version",
}
#: The same through ``poisson-trace-import``.
IMPORT = (("--version", "--json"), ("--json", "--version"), ("otel", "--version", "--json"))


@pytest.mark.parametrize("argv", list(TRACE), ids=" ".join)
def test_the_command_refuses_version_with_json(argv: tuple[str, ...]) -> None:
    ran = trace(argv)
    assert ran.code == 2, ran.text
    assert ran.out == "", ran.out
    assert ran.err.splitlines() == [LINE, f"  next: {TRACE[argv]}"], ran.err


@pytest.mark.parametrize("argv", IMPORT, ids=" ".join)
def test_the_import_s_own_command_refuses_version_with_json(argv: tuple[str, ...]) -> None:
    ran = trace_import(argv)
    assert ran.code == 2, ran.text
    assert ran.out == "", ran.out
    assert ran.err.splitlines() == [LINE, "  next: poisson-trace import --version"], ran.err


@pytest.mark.parametrize("argv", [("--version",), ("where", "--version"), ("import", "--version"),
                                  ("import", "otel", "--version")], ids=" ".join)
def test_version_alone_prints_its_line(argv: tuple[str, ...]) -> None:
    ran = trace(argv)
    assert ran.code == 0 and ran.err == "", ran.text
    (line,) = ran.out.splitlines()
    assert line.startswith("poisson-trace "), line


def test_the_next_command_runs() -> None:
    assert trace(["--version"]).code == 0
    assert trace(["import", "--version"]).code == 0


def test_json_as_a_value_is_not_the_option() -> None:
    # --store takes a value: a store named --json is not a request for JSON
    ran = trace(["--store", "--json", "--version"])
    assert ran.code == 0, ran.text
    assert ran.out.startswith("poisson-trace "), ran.out
