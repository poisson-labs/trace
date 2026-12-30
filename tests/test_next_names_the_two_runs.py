"""With two runs of one set of inputs in a store, ``runs`` and the second import end on a
``fix-check`` line that names both and runs as printed. The older run is first; where the start
times cannot tell which is older, one sentence says so and asks for the older one first, and the
line holds OLDER and NEWER in place of the two."""

from __future__ import annotations

import os
import shlex
from pathlib import Path

import pytest
from poisson_prove.store import Store

from conftest import run_cli
from fixcheck_support import Obs, build_run, pair_store
from look_support import chdir, trace

CANNOT_TELL = "Trace can't tell which of after and before is older: put the older one first."
IN_YOUR_ORDER = '  # OLDER and NEWER are "after" and "before", in the order you know'
LATER = "The command below compares before with after, the version that ran later."
ASKED = "--event missed --inputs all --max-mde 0.2"


def _report(path: Path, failing: int, day: int | None, tests: int = 30) -> None:
    stamp = "" if day is None else f' timestamp="2026-12-{day}T09:30:00.000000+00:00"'
    cases = "".join(
        f'<testcase classname="t" name="case_{i}">{"<failure message=" + chr(34) + "x" + chr(34) + "/>" if i < failing else ""}</testcase>'
        for i in range(tests))
    path.write_text(f'<testsuites><testsuite name="s"{stamp}>{cases}</testsuite></testsuites>', encoding="utf-8")


def _imported(tmp_path: Path, stamped: bool, *more: str) -> list[str]:
    """What the import of ``before`` and then of ``after`` prints."""
    said = []
    for name, failing, day in (("before", 15, 20), ("after", 5, 21)):
        _report(tmp_path / f"{name}.xml", failing, day if stamped else None)
        os.utime(tmp_path / f"{name}.xml", (1_700_000_000 + day, 1_700_000_000 + day))
        with chdir(tmp_path):
            ran = trace(["import", "junit", f"{name}.xml", "--store", "st", "--run", name, *more])
        assert ran.code == 0, ran.text
        said.append(ran.out)
    return said


def _next(out: str) -> str:
    return out.rstrip("\n").splitlines()[-1].removeprefix("next: ")


def _fix_check(tmp_path: Path, command: str) -> str:
    """The line runs as printed: a report with a verdict."""
    words = shlex.split(command)
    assert words[:2] == ["poisson-trace", "fix-check"], command
    with chdir(tmp_path):
        ran = trace(words[1:])
    assert ran.code == 0, (command, ran.text)
    return ran.out


# ---------- the second import ----------


def test_the_second_import_ends_on_the_fix_check_of_the_two(tmp_path: Path) -> None:
    first, second = _imported(tmp_path, stamped=True)
    assert "OLD and NEW are this run" in first and "fix-check OLD NEW" in _next(first)
    assert _next(second) == f"poisson-trace fix-check before after --store st {ASKED}"
    assert second.splitlines()[-3] == LATER and "OLD" not in second
    assert f"- Next: Compare the two versions: `{_next(second)}`." in second
    assert _fix_check(tmp_path, _next(second)).startswith("different  the new version failed less often")


def test_the_older_is_first_whichever_is_imported_last(tmp_path: Path) -> None:
    _report(tmp_path / "late.xml", 5, 21)
    _report(tmp_path / "early.xml", 15, 20)
    with chdir(tmp_path):
        for name in ("late", "early"):
            ran = trace(["import", "junit", f"{name}.xml", "--store", "st", "--run", name])
    assert _next(ran.out) == f"poisson-trace fix-check early late --store st {ASKED}"


def test_an_import_whose_order_is_not_known_says_so(tmp_path: Path) -> None:
    _, second = _imported(tmp_path, stamped=False)
    assert _next(second) == f"poisson-trace fix-check OLDER NEWER --store st {ASKED}{IN_YOUR_ORDER}"
    assert second.splitlines()[-3] == CANNOT_TELL
    assert LATER not in second
    _fix_check(tmp_path, _next(second).replace("OLDER NEWER", "before after", 1).removesuffix(IN_YOUR_ORDER))


def test_the_json_says_the_same_command(tmp_path: Path) -> None:
    _imported(tmp_path, stamped=True)
    _report(tmp_path / "third.xml", 4, 22)
    with chdir(tmp_path):
        doc = trace(["import", "junit", "third.xml", "--store", "st", "--run", "third", "--json"]).json()
    assert doc["next"] == f"poisson-trace fix-check after third --store st {ASKED}"


def test_a_run_of_other_inputs_is_no_other_version(tmp_path: Path) -> None:
    """A run that shares no input with this one cannot be compared with it: the form stays."""
    _imported(tmp_path, stamped=True)
    (tmp_path / "other.xml").write_text(
        '<testsuites><testsuite name="s"><testcase classname="z" name="alone"/></testsuite></testsuites>', encoding="utf-8")
    with chdir(tmp_path):
        ran = trace(["import", "junit", "other.xml", "--store", "st", "--run", "other"])
    assert "fix-check OLD NEW" in _next(ran.out) and "OLD and NEW are this run" in ran.out


def test_two_tools_files_are_not_two_versions(tmp_path: Path) -> None:
    """A table's run of the same cases, imported beside two JUnit runs, has no other version yet;
    and ``runs`` names the two that are one tool's, though the table's is the newest."""
    _imported(tmp_path, stamped=True)
    rows = "".join(f"t::case_{i},{'fail' if i < 3 else 'pass'}\n" for i in range(30))
    (tmp_path / "t.csv").write_text("id,result\n" + rows, encoding="utf-8")
    with chdir(tmp_path):
        table = trace(["import", "table", "t.csv", "--store", "st", "--run", "t", "--case-column", "id", "--outcome-column", "result",
                       "--failed", "fail", "--started", "2026-12-25T00:00:00Z"])
        listed = trace(["runs", "--store", "st"])
    assert table.code == 0, table.text
    store = Store(tmp_path / "st")
    held = [set(store.read(run, meta=False, trace="none")["config_hash"]) for run in ("before", "t")]
    assert held[0] == held[1] and len(held[0]) == 30
    assert "fix-check OLD NEW" in _next(table.out)
    assert _next(listed.out) == f"poisson-trace fix-check before after --store st {ASKED}"


def test_the_config_s_size_is_not_given_again(tmp_path: Path) -> None:
    (tmp_path / "trace.toml").write_text(
        'version = 1\n[store]\npath = "st"\n[events]\nfailed = ["missed"]\n[check]\nmax_mde = 0.3\n', encoding="utf-8")
    _, second = _imported(tmp_path, stamped=True)
    assert "--max-mde" not in _next(second)
    assert "30-point" in _fix_check(tmp_path, _next(second))


# ---------- runs ----------


def test_runs_ends_on_the_fix_check_of_the_two_newest(tmp_path: Path) -> None:
    _imported(tmp_path, stamped=True)
    with chdir(tmp_path):
        ran = trace(["runs", "--store", "st"])
    assert _next(ran.out.split("\nnote: ")[0]) == f"poisson-trace fix-check before after --store st {ASKED}"
    assert "can't tell" not in ran.text
    _fix_check(tmp_path, _next(ran.out))


def test_runs_whose_order_is_not_known_says_so_once(tmp_path: Path) -> None:
    _imported(tmp_path, stamped=False)
    with chdir(tmp_path):
        ran = trace(["runs", "--store", "st", "--event", "missed"])
        doc = trace(["runs", "--store", "st", "--event", "missed", "--json"])
    assert _next(ran.out) == f"poisson-trace fix-check OLDER NEWER --store st {ASKED}{IN_YOUR_ORDER}"
    assert ran.out.splitlines()[-3] == CANNOT_TELL and ran.text.count(CANNOT_TELL) == 1
    assert doc.json()["next"] == _next(ran.out) and f"note: {CANNOT_TELL}\n" in doc.err
    _fix_check(tmp_path, _next(ran.out).replace("OLDER NEWER", "before after", 1).removesuffix(IN_YOUR_ORDER))


def test_two_runs_of_one_moment_have_no_known_order(tmp_path: Path) -> None:
    at = "2026-01-01T00:00:00.000000Z"
    pair_store(tmp_path / "st", [(3, 4, 1, 4)] * 6, old_created=at, new_created=at)
    out = run_cli(["runs", "--store", str(tmp_path / "st"), "--event", "fail"]).out
    assert "Trace can't tell which of " in out


def test_runs_with_the_failures_given_keeps_them_in_the_line(tmp_path: Path) -> None:
    store = pair_store(tmp_path / "st", [(3, 4, 1, 4)] * 6)
    ran = run_cli(["runs", "--store", str(store), "--event", "fail"])
    line = _next(ran.out)
    assert line.endswith(" --event fail --inputs all --max-mde 0.2"), line
    assert run_cli(shlex.split(line)[1:]).code == 0


@pytest.mark.parametrize("why", ["one run", "no failures named", "no input shared"])
def test_where_no_pair_can_be_named_it_is_the_help(tmp_path: Path, why: str) -> None:
    store, events = tmp_path / "st", ["--event", "fail"]
    build_run(store, "old", [Obs("a", "fail"), Obs("b", "ok")])
    if why != "one run":
        shared = "a" if why == "no failures named" else "z"
        build_run(store, "new", [Obs(shared, "ok")], created_at="2026-01-02T00:00:00.000000Z")
    if why == "no failures named":
        events = []
    ran = run_cli(["runs", "--store", str(store), *events])
    assert _next(ran.out) == "poisson-trace fix-check --help", ran.text
