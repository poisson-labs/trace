"""``where`` on a folder of OpenTelemetry files read with ``--outcome-from verdicts`` is refused
in ``where``'s own words.

``where`` takes a folder in a run's place, read with the reader's flags, and takes no verdicts
file. The reader's own refusal says to give ``--verdicts FILE``, which ``where`` would then refuse
as an argument it does not know; so ``where`` says what can be done instead: import the folder
with its verdicts, then give ``where`` the run."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from folders_support import chdir, trace
from otel_support import MS, batch, jsonl, request, sid, span, tid, write

T0 = 1_780_000_000_000 * MS
OTEL = ("--episode-from", "trace", "--case-from", "attr:case.id")
WHERE = ["where", "old", "--event", "missed", *OTEL, "--outcome-from", "verdicts"]


@pytest.fixture
def here(tmp_path: Path) -> Iterator[Path]:
    """A folder ``old`` of eight one-span conversations, three ended in error, and a verdicts file,
    as the current folder."""
    payloads = [
        request(batch([span(tid(n + 1), sid(n + 1, 1), "agent", T0 + n * MS, T0 + n * MS + 5,
                            attrs={"openinference.span.kind": "AGENT", "case.id": f"c{n}"},
                            status="error" if n < 3 else "ok")]))
        for n in range(8)
    ]
    write(tmp_path / "old" / "traces.jsonl", jsonl(*payloads))
    write(tmp_path / "v.csv", "case,outcome\n" + "".join(f"c{n},{'fail' if n % 2 else 'pass'}\n" for n in range(8)))
    with chdir(tmp_path):
        yield tmp_path


def test_where_says_it_takes_no_verdicts_file_and_what_to_do(here: Path) -> None:
    ran = trace(*WHERE)
    assert ran.code == 2 and ran.out == "", ran.text
    error, *nexts = ran.err.splitlines()
    assert error.startswith("error: where takes no verdicts file"), ran.err
    assert "import the folder with --verdicts FILE, then give where the run" in error, ran.err
    # the advice it could not follow is gone
    assert "needs --verdicts FILE" not in ran.err
    assert nexts == ["  next: poisson-trace import otel --help"], ran.err


def test_the_way_on_it_names_works(here: Path) -> None:
    made = trace("import", "otel", "old", "--store", "st", *OTEL, "--outcome-from", "verdicts", "--verdicts", "v.csv")
    assert made.code == 0, made.text
    ran = trace("where", "old", "--store", "st", "--event", "missed", "--json")
    assert ran.code == 0, ran.text
    assert ran.json()["verdict"]


def test_where_still_does_not_know_the_flag(here: Path) -> None:
    ran = trace(*WHERE, "--verdicts", "v.csv")
    assert ran.code == 2 and ran.out == "", ran.text
    assert "takes no verdicts file" in ran.err or "unrecognized arguments: --verdicts v.csv" in ran.err, ran.err
    assert "needs --verdicts FILE" not in ran.err


def test_where_reads_the_folder_by_its_spans_status_as_before(here: Path) -> None:
    ran = trace("where", "old", "--event", "missed", *OTEL, "--outcome-from", "status", "--json")
    assert ran.code == 0, ran.text
    assert ran.json()["verdict"]
