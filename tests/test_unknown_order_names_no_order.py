"""Where Trace cannot tell which of two runs is older, no command it prints names an order.

``import``, ``runs``, ``where`` and ``doctor`` end on a command that compares two runs. Runs whose
starts tie are listed by name, so ``after`` came before ``before`` and ``new`` before ``old``, and
the command, run as printed, answered the opposite of what happened. Such a command now holds
OLDER and NEWER in place of the two names, says beside it which runs they are, and stops with an
error when it is run as it stands. Where the starts tell the order it names the two, the older
first."""

from __future__ import annotations

import html
import json
import os
import shlex
import shutil
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest
from poisson_prove.store import EpisodeRecord, Store

from app_support import drive
from look_support import Ran, chdir, trace
from otel_support import otel_argv, primary

STORE = ["--store", "st"]
EVENT = [*STORE, "--event", "missed"]
SIZE = "--inputs all --max-mde 0.2"
TABLE = ["--case-column", "id", "--outcome-column", "result", "--failed", "fail"]
AT, LATER = "2026-12-20T10:00:00Z", "2026-12-27T10:00:00Z"
#: Three ways two starts say nothing of an order: one moment, a file's own time, a time with no zone.
UNKNOWN = ("one moment", "a file's own time", "no zone")
NAMES = (("before", "after"), ("old", "new"))


def _run(folder: Path, *argv: str) -> Ran:
    with chdir(folder):
        return trace(argv)


def _file(folder: Path, name: str, failing: int, how: str, second: bool) -> list[str]:
    """One version's results of 75 inputs, and what names their tool to ``import``."""
    if how == "a file's own time":
        rows = "".join(f"c{i},{'fail' if i < failing else 'ok'}\n" for i in range(75))
        (folder / f"{name}.csv").write_text("id,result\n" + rows, encoding="utf-8")
        # the older version's file was written a day after the newer's, as an old one unpacked late is
        modified = 1_766_311_200 - 86_400 * second
        os.utime(folder / f"{name}.csv", (modified, modified))
        return ["table", f"{name}.csv", *TABLE]
    stamp = {"one moment": AT, "no zone": "2026-12-20T06:00:00" if second else AT, "known": LATER if second else AT}[how]
    cases = "".join(f'<testcase classname="t" name="c{i}">{"<failure/>" if i < failing else ""}</testcase>' for i in range(75))
    (folder / f"{name}.xml").write_text(
        f'<testsuites><testsuite name="s" timestamp="{stamp}">{cases}</testsuite></testsuites>', encoding="utf-8")
    return ["junit", f"{name}.xml"]


def _import(folder: Path, pair: tuple[str, str], how: str, *, last: str | None = None, more: tuple[str, ...] = ()) -> Ran:
    """Import the two versions, 38 of 75 failing and then 14, ``last`` second; what that one printed."""
    argv = {name: _file(folder, name, failing, how, second) for name, failing, second in ((pair[0], 38, False), (pair[1], 14, True))}
    for name in sorted(pair, key=lambda n: n == (last or pair[1])):
        ran = _run(folder, "import", *argv[name], *STORE, "--run", name, *(more if name == (last or pair[1]) else ()))
        assert ran.code == 0, ran.text
    return ran


def _next(out: str) -> str:
    return out.rstrip("\n").splitlines()[-1].removeprefix("next: ")


def _said(pair: tuple[str, str]) -> str:
    a, b = sorted(pair)
    return f"Trace can't tell which of {a} and {b} is older: put the older one first."


def _form(verb: str, rest: str, pair: tuple[str, str]) -> str:
    a, b = sorted(pair)
    return f'poisson-trace {verb} OLDER NEWER {rest}  # OLDER and NEWER are "{a}" and "{b}", in the order you know'


def _names_no_order(text: str, pair: tuple[str, str]) -> None:
    for verb in ("fix-check", "compare", "changes"):
        for a, b in (pair, pair[::-1]):
            assert f"{verb} {a} {b}" not in text, text


# ---------- import, runs and where ----------


@pytest.mark.parametrize("last", [0, 1])
@pytest.mark.parametrize("pair", NAMES)
@pytest.mark.parametrize("how", UNKNOWN)
def test_the_second_import_names_no_order(tmp_path: Path, how: str, pair: tuple[str, str], last: int) -> None:
    ran = _import(tmp_path, pair, how, last=pair[last])
    form = _form("fix-check", f"--store st --event missed {SIZE}", pair)
    assert _next(ran.out) == form
    assert ran.out.splitlines()[-3] == _said(pair)
    assert f"- Next: Compare the two versions: `{form}`." in ran.out
    _names_no_order(ran.text, pair)


@pytest.mark.parametrize("pair", NAMES)
@pytest.mark.parametrize("how", UNKNOWN)
def test_the_import_s_json_holds_the_same_command(tmp_path: Path, how: str, pair: tuple[str, str]) -> None:
    ran = _import(tmp_path, pair, how, more=("--json",))
    assert json.loads(ran.out)["next"] == _form("fix-check", f"--store st --event missed {SIZE}", pair)
    assert ran.err == f"note: {_said(pair)}\n"


@pytest.mark.parametrize("pair", NAMES)
@pytest.mark.parametrize("how", UNKNOWN)
def test_runs_names_no_order(tmp_path: Path, how: str, pair: tuple[str, str]) -> None:
    _import(tmp_path, pair, how)
    ran, doc = _run(tmp_path, "runs", *EVENT), _run(tmp_path, "runs", *EVENT, "--json")
    form = _form("fix-check", f"--store st --event missed {SIZE}", pair)
    assert _next(ran.out) == form == doc.json()["next"]
    assert ran.out.splitlines()[-3] == _said(pair) and doc.err == f"note: {_said(pair)}\n"
    _names_no_order(ran.text + doc.text, pair)


@pytest.mark.parametrize("asked", [0, 1])
@pytest.mark.parametrize("pair", NAMES)
@pytest.mark.parametrize("how", UNKNOWN)
def test_where_names_no_order(tmp_path: Path, how: str, pair: tuple[str, str], asked: int) -> None:
    """The run asked about has another before it where it is listed second, and none where first."""
    _import(tmp_path, pair, how)
    ran, doc = _run(tmp_path, "where", pair[asked], *EVENT), _run(tmp_path, "where", pair[asked], *EVENT, "--json")
    _names_no_order(ran.text + doc.text, pair)
    assert _next(ran.out) == doc.json()["next"]
    if _next(ran.out) == "poisson-trace fix-check --help":
        assert "can't tell which" not in ran.text
        return
    form = _form("fix-check", f"--store st --event missed {SIZE}", pair)
    assert _next(ran.out) == form
    assert ran.out.splitlines()[-3] == _said(pair) and doc.err == f"note: {_said(pair)}\n"
    assert "`" + form.replace("--max-mde 0.2", "--max-mde X") + "`" in ran.out


def test_where_offers_the_pair_from_one_of_the_two(tmp_path: Path) -> None:
    """The case above is not empty: of two runs, the one listed second has a run before it."""
    _import(tmp_path, ("before", "after"), "one moment")
    ends = {name: _next(_run(tmp_path, "where", name, *EVENT).out) for name in ("before", "after")}
    assert sorted(line.split()[2] for line in ends.values()) == ["--help", "OLDER"], ends


@pytest.fixture(scope="module")
def traced(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """One trace file imported twice, as the runs ``before`` and ``after``: both start with its
    earliest span."""
    folder = tmp_path_factory.mktemp("traced")
    for name in ("before", "after"):
        ran = _run(folder, "import", *otel_argv(primary("logfire", "old"), "st", name))
        assert ran.code == 0, ran.text
    return folder


def test_where_on_runs_with_traces_names_no_order(traced: Path) -> None:
    ran, doc = _run(traced, "where", "before", *EVENT), _run(traced, "where", "before", *EVENT, "--json")
    pair = ("before", "after")
    form = _form("compare", "--store st --event missed --max-mde-hr 1.5", pair)
    assert _next(ran.out) == form == doc.json()["next"]
    assert ran.out.splitlines()[-3] == _said(pair) and doc.err == f"note: {_said(pair)}\n"
    assert "`" + form.replace("--max-mde-hr 1.5", "--max-mde-hr X") + "`" in ran.out
    _names_no_order(ran.text + doc.text, pair)


def test_where_says_the_other_run_has_no_traces_and_not_that_it_ran_before(traced: Path, tmp_path: Path) -> None:
    """``a``, the same rows with no trace stored and the same start, is listed before ``before``."""
    shutil.copytree(traced / "st" / "before", tmp_path / "st" / "before")
    store = Store(tmp_path / "st")
    frame = store.read("before", meta=False, trace="none")
    store.create_run(replace(store.manifest("before"), run_id="a", status="partial"))
    store.append("a", [
        EpisodeRecord(run_id="a", config_hash=str(h), config=config, seed=int(seed), replicate_index=int(k), outcome=outcome,
                      t=1.0, horizon=10.0, confidence=None, meta={}, error=None, wall_time=1.0, backend_meta={})
        for h, config, seed, k, outcome in zip(frame["config_hash"], frame["config"], frame["seed"], frame["replicate_index"],
                                               frame["outcome"], strict=True)])
    store.mark_complete("a")
    ran = _run(tmp_path, "where", "before", *EVENT)
    form = _form("fix-check", f"--store st --event missed {SIZE}", ("a", "before"))
    assert _next(ran.out) == form
    shown = form.replace("--max-mde 0.2", "--max-mde X")
    assert f"The other run has no traces, so compare their failures alone: `{shown}`" in ran.out, ran.out
    assert "run before this one" not in ran.out


# ---------- the command, run as it is printed ----------


def _stops(folder: Path, line: str) -> None:
    """Read as a shell with comments reads it, and as one that passes on every word after the #."""
    ran = _run(folder, *shlex.split(line, comments=True)[1:])
    assert (ran.code, ran.out) == (1, ""), ran.text
    assert ran.err.startswith('error: unknown run "OLDER"; the store holds "'), ran.err
    ran = _run(folder, *shlex.split(line)[1:])
    assert (ran.code, ran.out) == (2, "") and ran.err.startswith("error: "), ran.text


@pytest.mark.parametrize("how", UNKNOWN)
def test_the_printed_command_stops_with_an_error(tmp_path: Path, how: str) -> None:
    second = _import(tmp_path, ("before", "after"), how)
    _stops(tmp_path, _next(second.out))
    _stops(tmp_path, _next(_run(tmp_path, "runs", *EVENT).out))


def test_the_printed_compare_stops_with_an_error(traced: Path) -> None:
    _stops(traced, _next(_run(traced, "where", "before", *EVENT).out))


@pytest.mark.parametrize(("shell", "code"), [
    (["bash", "--norc"], 1), (["bash", "--norc", "-i"], 1), (["zsh", "-f"], 1), (["zsh", "-f", "-i"], 2)])
def test_a_shell_runs_the_printed_command_into_an_error(tmp_path: Path, shell: list[str], code: int) -> None:
    """zsh at a prompt (``-i``) reads no comment, and hands the words after the # to the command."""
    if shutil.which(shell[0]) is None:
        pytest.skip(f"{shell[0]} is not installed")
    line = _next(_import(tmp_path, ("before", "after"), "one moment").out)
    (tmp_path / "bin").mkdir()
    command = tmp_path / "bin" / "poisson-trace"
    command.write_text(f'#!/bin/sh\nexec "{sys.executable}" -m poisson_trace "$@"\n', encoding="utf-8")
    command.chmod(0o755)
    typed = f'PATH="{tmp_path / "bin"}:$PATH"\n{line}\necho "ended $?"\n'
    ran = subprocess.run(shell, input=typed, cwd=tmp_path, capture_output=True, text=True, timeout=120,
                         env={**os.environ, "TERM": "dumb"})
    assert f"ended {code}" in ran.stdout and "failed " not in ran.stdout, ran.stdout + ran.stderr
    assert "error: " in ran.stderr


def test_a_name_a_shell_would_act_on_is_escaped_after_the_mark(tmp_path: Path) -> None:
    pair = ("a$(touch ran)", "b `touch ran`")
    line = _next(_import(tmp_path, pair, "one moment").out)
    assert line.endswith(r'  # OLDER and NEWER are "a\$(touch ran)" and "b \`touch ran\`", in the order you know'), line


# ---------- an order that is known ----------


@pytest.mark.parametrize("pair", NAMES)
def test_a_pair_whose_order_is_known_is_named_the_older_first(tmp_path: Path, pair: tuple[str, str]) -> None:
    older, newer = pair
    second = _import(tmp_path, pair, "known")
    line = f"poisson-trace fix-check {older} {newer} --store st --event missed {SIZE}"
    assert _next(second.out) == line
    assert second.out.splitlines()[-3] == f"The command below compares {older} with {newer}, the version that ran later."
    for argv in (["runs", *EVENT], ["where", newer, *EVENT]):
        ran = _run(tmp_path, *argv)
        assert _next(ran.out) == line == _run(tmp_path, *argv, "--json").json()["next"]
        assert "OLDER" not in ran.text and "can't tell which" not in ran.text
    assert _run(tmp_path, *shlex.split(line)[1:]).out.startswith("different  the new version failed less often")


# ---------- doctor ----------


def _set_up(folder: Path, pair: tuple[str, str], how: str, listed: tuple[str, str]) -> None:
    """A ``trace.toml`` that lists the two files in the order ``listed``, both imported."""
    text = 'version = 1\n[store]\npath = "trace-store"\n[events]\nfailed = ["missed"]\n'
    argv = {name: _file(folder, name, failing, how, second) for name, failing, second in ((pair[0], 38, False), (pair[1], 14, True))}
    for name in listed:
        tool, file = argv[name][:2]
        text += f'[[import]]\nfile = "{file}"\ntool = "{tool}"\nname = "{name}"\n'
        if tool == "table":
            text += 'case_column = "id"\noutcome_column = "result"\nfailed = ["fail"]\n'
    (folder / "trace.toml").write_text(text, encoding="utf-8")
    ran = _run(folder, "init", "--yes")
    assert ran.code == 0, ran.text


@pytest.mark.parametrize("listed", [0, 1])
@pytest.mark.parametrize("pair", NAMES)
@pytest.mark.parametrize("how", UNKNOWN)
def test_doctor_names_no_order(tmp_path: Path, how: str, pair: tuple[str, str], listed: int) -> None:
    _set_up(tmp_path, pair, how, pair if listed == 0 else pair[::-1])
    ran, doc = _run(tmp_path, "doctor"), _run(tmp_path, "doctor", "--json")
    form = _form("fix-check", SIZE, pair)
    assert (ran.code, doc.code) == (0, 0)
    assert _next(ran.out) == form == doc.json()["next"]
    assert ran.out.splitlines()[-2] == _said(pair) and ran.text.count(_said(pair)) == 1
    assert doc.err == f"note: {_said(pair)}\n"
    _names_no_order(ran.text + doc.text, pair)
    _stops(tmp_path, _next(ran.out))


@pytest.mark.parametrize("listed", [0, 1])
@pytest.mark.parametrize("pair", NAMES)
def test_doctor_puts_the_older_first_where_the_starts_tell(tmp_path: Path, pair: tuple[str, str], listed: int) -> None:
    """The order ``trace.toml`` lists the files in says nothing of which version ran first."""
    _set_up(tmp_path, pair, "known", pair if listed == 0 else pair[::-1])
    ran, doc = _run(tmp_path, "doctor"), _run(tmp_path, "doctor", "--json")
    line = f"poisson-trace fix-check {pair[0]} {pair[1]} {SIZE}"
    assert _next(ran.out) == line == doc.json()["next"]
    assert "can't tell which" not in ran.text + doc.text and doc.err == ""
    assert _run(tmp_path, *shlex.split(line)[1:]).out.startswith("different  the new version failed less often")


# ---------- what carries these lines on ----------


def _screen(folder: Path, keys: list[str]) -> str:
    return " ".join(" ".join(drive(folder, keys).last.rows).split())


def test_the_app_s_home_screen_names_no_order(tmp_path: Path) -> None:
    pair = ("before", "after")
    _set_up(tmp_path, pair, "one moment", pair)
    said = _screen(tmp_path, [])
    assert "fix-check OLDER NEWER" in said, said
    _names_no_order(said, pair)


def test_the_html_report_names_no_order(tmp_path: Path) -> None:
    pair = ("before", "after")
    _import(tmp_path, pair, "one moment")
    for name in pair:
        assert _run(tmp_path, "where", name, *EVENT, "--out", f"b-{name}").code == 0
        assert _run(tmp_path, "report", f"b-{name}").code == 0
    pages = [html.unescape((tmp_path / f"b-{name}" / "report.html").read_text(encoding="utf-8")) for name in pair]
    assert any("fix-check OLDER NEWER" in page for page in pages)
    for page in pages:
        _names_no_order(page, pair)
