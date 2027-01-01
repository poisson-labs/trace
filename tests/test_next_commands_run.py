"""Every ``next:`` command a verb prints on its report runs as printed.

``where`` once ended with a ``compare`` that was refused for want of ``--max-mde-hr``; ``compare``
and ``changes`` with a ``fix-check`` refused for want of ``--max-mde``; ``runs``, given no failures,
with a ``where`` refused for want of ``--event``; and ``doctor``, once the config's files are
imported, with a ``fix-check`` given neither ``--inputs`` nor ``--max-mde``. Each test here runs a
verb on a copy of a committed store, takes the command of its last ``next:`` line, and runs it as
printed, in the same folder.

- A size the command must be given is on the line: ``--max-mde-hr 1.5`` for ``compare`` and
  ``--max-mde 0.2`` for ``fix-check``, the sizes their refusals and the README show. Where the
  config the command reads sets the size in ``[check]``, the line leaves it out, since a flag
  would win over the config.
- ``runs`` with no failures given ends with ``where --help``: which outcomes are failures is the
  reader's to say, so the line names none.
- ``--json``'s ``next`` is the same command as the text's.
- The report's Summary still leaves the size to the reader, as ``X``.
- An import's line holds the places only its reader can fill (``OLD``, ``NEW`` and ``X``), and says
  so above it: it runs once they are filled. So does ``doctor``'s where the files give no start.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from conftest import CS, CS_EVENTS, FIXTURES, events_args
from look_support import Ran, chdir, trace
from names_support import shell_words
from pin_support import RECORDED
from setup_agent_support import config_text, ragas_entry, ragas_pair, write_toml
from setup_support import doctor, init_yes, work

EVENTS = events_args(CS_EVENTS)
JUNIT = FIXTURES / "ingest" / "junit"
STORE = FIXTURES / "prove-stores" / f"prove-{RECORDED}"
SIZED = {"compare": ("--max-mde-hr", "1.5"), "fix-check": ("--max-mde", "0.2")}

#: Each verb that reads a store, as typed with flags, and the verb its next command runs.
VERBS = {
    "runs": (["runs"], "where"),
    "runs with the failures": (["runs", *EVENTS], "where"),
    "where": (["where", "latest", *EVENTS], "compare"),
    "where with no run before": (["where", "previous", *EVENTS], "compare"),
    "compare": (["compare", "previous", "latest", *EVENTS, "--max-mde-hr", "2"], "fix-check"),
    "changes": (["changes", "previous", "latest", *EVENTS], "fix-check"),
    "name": (["name", "latest", "mine"], "runs"),
    "name --list": (["name", "--list"], "runs"),
}


def _next(ran: Ran) -> str:
    """The command of the last line of the report, which opens ``next:``."""
    assert ran.code == 0, ran.text
    last = ran.out.rstrip("\n").split("\n")[-1]
    assert last.startswith("next: "), ran.out[-400:]
    return last.removeprefix("next: ")


def _runs(command: str) -> Ran:
    words = shell_words(command)
    assert words[0] == "poisson-trace", command
    followed = trace(words[1:])
    assert followed.code == 0, (command, followed.text[-600:])
    return followed


@pytest.fixture
def folder(tmp_path: Path):  # type: ignore[no-untyped-def]
    shutil.copytree(CS, tmp_path / "prove-runs")
    with chdir(tmp_path):
        yield tmp_path


@pytest.mark.parametrize("name", list(VERBS))
def test_the_next_command_runs_as_printed(folder: Path, name: str) -> None:
    argv, verb = VERBS[name]
    command = _next(trace([*argv, "--store", "prove-runs"]))
    assert shell_words(command)[1] == verb, command
    _runs(command)


@pytest.mark.parametrize("name", ["runs", "where", "compare", "changes"])
def test_the_json_s_next_is_the_text_s(folder: Path, name: str) -> None:
    argv = [*VERBS[name][0], "--store", "prove-runs"]
    held = trace([*argv, "--json"])
    assert held.code == 0, held.text
    assert json.loads(held.out)["next"] == _next(trace(argv))


@pytest.mark.parametrize(("name", "verb"), [("where", "compare"), ("compare", "fix-check"), ("changes", "fix-check")])
def test_the_size_is_on_the_line_and_the_summary_leaves_it_to_the_reader(folder: Path, name: str, verb: str) -> None:
    ran = trace([*VERBS[name][0], "--store", "prove-runs"])
    flag, size = SIZED[verb]
    words = shell_words(_next(ran))
    assert words.count(flag) == 1 and words[words.index(flag) + 1] == size, words
    (summary,) = [line for line in ran.out.split("\n") if line.startswith("- Next: ")]
    assert f"{flag} {size}" not in summary, summary
    if f"poisson-trace {verb} " in summary:
        assert f"{flag} X`" in summary, summary


def test_a_config_s_own_sizes_are_left_to_it(folder: Path) -> None:
    made = trace(["init", "--yes", "--store", "prove-runs", "--max-mde", "0.3", "--max-mde-hr", "2.5"])
    assert made.code == 0, made.text
    _runs(_next(made))
    after_where = _next(trace(["where", "latest"]))
    assert shell_words(after_where)[1] == "compare" and "--max-mde" not in after_where, after_where
    assert "2.5-fold" in _runs(after_where).out
    after_compare = _next(trace(["compare", "previous", "latest"]))
    assert shell_words(after_compare)[1] == "fix-check" and "--max-mde" not in after_compare, after_compare
    assert "30-point" in _runs(after_compare).out


def test_a_config_with_no_sizes_gets_them_on_the_line(folder: Path) -> None:
    assert trace(["init", "--yes", "--store", "prove-runs"]).code == 0
    command = _next(trace(["where", "latest"]))
    while shell_words(command)[1] in SIZED:
        verb = shell_words(command)[1]
        assert " ".join(SIZED[verb]) in command or "--help" in command, command
        followed = _runs(command)
        if verb == "fix-check":
            break
        command = _next(followed)


def test_runs_with_no_failures_named_chooses_none(folder: Path) -> None:
    listed = trace(["runs", "--store", "prove-runs"])
    assert _next(listed) == "poisson-trace where --help"
    assert json.loads(trace(["runs", "--store", "prove-runs", "--json"]).out)["next"] == _next(listed)
    named = _next(trace(["runs", "--store", "prove-runs", *EVENTS]))
    assert shell_words(named)[1] == "where" and "--help" not in named, named


@pytest.mark.parametrize("pair", [("agent before", "agent after"), ("agent after", "agent before")], ids=" to ".join)
def test_the_next_command_after_a_fix_check_that_finds_a_difference(tmp_path: Path, pair: tuple[str, str]) -> None:
    shutil.copytree(STORE, tmp_path / "store")
    with chdir(tmp_path):
        ran = trace(["fix-check", *pair, "--store", "store", "--event", "violated", "--inputs", "all", "--max-mde", "0.2"])
        assert ran.out.startswith("different  "), ran.out[:200]
        # what is left to do is to run the agent again, so the line says that and no help page
        side_by_side = "run both versions side by side on these inputs, then poisson-trace fix-check on the two new runs"
        newer = "check which run is newer, then poisson-trace fix-check with the older one first"
        assert _next(ran) == (side_by_side if pair[0] == "agent before" else newer)


@pytest.mark.parametrize("size", [None, 0.3])
def test_doctor_s_first_fix_check_runs_once_the_files_are_imported(tmp_path: Path, size: float | None) -> None:
    folder = work(tmp_path)
    old, new = ragas_pair(folder)
    text = config_text(ragas_entry(old, "old"), ragas_entry(new, "new"), store=None, events=("missed",))
    write_toml(folder, text if size is None else f"{text}\n[check]\nmax_mde = {size}\n")
    assert init_yes(folder).code == 0
    command = _next(doctor(folder))
    words = shell_words(command)
    assert words[1:4] == ["fix-check", "OLDER", "NEWER"], command  # the files give no start
    assert words[-4:] == ["--inputs", "all", "--max-mde", "0.2"] if size is None else words[-2:] == ["--inputs", "all"], command
    filled = [{"OLDER": "old", "NEWER": "new"}.get(w, w) for w in words[1:]]
    with chdir(folder):
        followed = trace(filled)
    assert followed.code == 0, followed.text


@pytest.fixture
def imported(tmp_path: Path):  # type: ignore[no-untyped-def]
    """Two runs with no traces, imported from JUnit files, and what each import printed."""
    with chdir(tmp_path):
        said = []
        for day, half in enumerate("ab", start=1):
            shutil.copy2(JUNIT / f"humaneval-{half}.xml", tmp_path / f"suite-{half}.xml")
            said.append(trace(["import", "junit", f"suite-{half}.xml", "--store", "st", "--run", f"suite {half}",
                               "--case", "name", "--started", f"2026-12-0{day}T10:00:00Z"]))
        yield said


def test_where_on_a_run_with_no_traces(imported: list[Ran]) -> None:
    command = _next(trace(["where", "latest", "--store", "st", "--event", "missed"]))
    words = shell_words(command)
    assert words[1] == "fix-check" and words[-2:] == ["--max-mde", "0.2"], command
    _runs(command)


def test_an_import_s_line_runs_once_its_places_are_filled(imported: list[Ran]) -> None:
    _runs(_next(imported[1]))  # the second names the two runs: nothing in it is left to fill
    ran = imported[0]
    command = _next(ran)
    assert "in place of OLD and NEW" in ran.out and "X is the largest" in ran.out, ran.out[-900:]
    words = shell_words(command)
    assert words[1] == "fix-check", command
    filled = [{"OLD": "suite a", "NEW": "suite b", "X": "0.2"}.get(w, w) for w in words[1:]]
    assert filled != words[1:]
    followed = trace(filled)
    assert followed.code == 0, followed.text
