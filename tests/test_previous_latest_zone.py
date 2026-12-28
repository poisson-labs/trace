"""previous and latest where a start has no time zone.

A start with no zone may be hours off, so it can put the older of two runs last. Every verb that
takes the two words asks the rule that says which of two runs is older, and where that is not known
refuses the word and names the runs; the app's two pickers then choose neither. The rule is asked of
every run a word chooses among: the newest may be listed below the first two."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from app_support import drive
from look_support import Ran, chdir, trace

FIXTURES = Path(__file__).parent / "fixtures"
STORE = ["--store", "st"]
EVENT = [*STORE, "--event", "missed"]
SIZE = ["--inputs", "all", "--max-mde", "0.2"]
WAYS = ("import them again with --started (for example --started 2026-01-31T09:00:00Z, the time that run "
        "really started)")


def _junit(folder: Path, name: str, failing: int, stamp: str, *more: str) -> None:
    cases = "".join(f'<testcase classname="t" name="c{i}">{"<failure/>" if i < failing else ""}</testcase>'
                    for i in range(30))
    (folder / f"{name}.xml").write_text(
        f'<testsuites><testsuite name="s" timestamp="{stamp}">{cases}</testsuite></testsuites>', encoding="utf-8")
    assert _run(folder, "import", "junit", f"{name}.xml", *STORE, "--run", name, *more).code == 0


def _run(folder: Path, *argv: str) -> Ran:
    with chdir(folder):
        return trace(argv)


@pytest.fixture
def wrong_way(tmp_path: Path) -> Path:
    """``old`` ran at 10:00 UTC and failed 9 of 30; ``new``, an hour later on a clock five hours behind
    that wrote no zone, 3 of 30. Read as UTC, ``new`` starts first."""
    _junit(tmp_path, "old", 9, "2026-12-20T10:00:00Z")
    _junit(tmp_path, "new", 3, "2026-12-20T06:00:00")
    return tmp_path


def _cause(word: str) -> str:
    return (f'error: {word} goes by when each run started, and the start of "new" has no time zone and may be hours '
            'off, which is more than the time between "new" and "old", so Trace cannot tell which ')


@pytest.mark.parametrize("argv", [
    ["fix-check", "previous", "latest", *EVENT, *SIZE], ["changes", "previous", "latest", *EVENT],
    ["compare", "previous", "latest", *EVENT, "--max-mde-hr", "1.5"]])
def test_a_pair_in_no_known_order_is_refused_with_both_ways_out(wrong_way: Path, argv: list[str]) -> None:
    ran = _run(wrong_way, *argv)
    assert (ran.code, ran.out) == (1, "")
    lines = ran.err.splitlines()
    assert lines[0] == (_cause("previous") + "is the older version; you can: give the two by name, the older version "
                        f"first, or {WAYS}")
    rest = " ".join(argv[3:])
    assert lines[1] == (f'  next: poisson-trace {argv[0]} OLDER NEWER {rest}  # OLDER and NEWER are "new" and "old", '
                        "in the order you know")


@pytest.mark.parametrize("word", ["latest", "previous", "latest:import", "previous:import"])
@pytest.mark.parametrize("verb", [["where"], ["name"], ["fix-check"]])
def test_one_word_alone_is_refused_too(wrong_way: Path, verb: list[str], word: str) -> None:
    argv = {"where": ["where", word, *EVENT], "name": ["name", word, "mine", *STORE],
            "fix-check": ["fix-check", "old", "new", *EVENT, "--failing-from", word, "--max-mde", "0.2"]}[verb[0]]
    ran = _run(wrong_way, *argv)
    assert (ran.code, ran.out) == (1, "")
    assert ran.err.splitlines()[0] == (_cause(word) + f"run {word} means; you can: give the run you mean by name, or {WAYS}")
    assert not (wrong_way / "st" / "trace-names.toml").exists()


def test_named_the_pair_reads_as_it_is(wrong_way: Path) -> None:
    ran = _run(wrong_way, "fix-check", "old", "new", *EVENT, *SIZE)
    assert ran.code == 0 and ran.out.startswith("different  the new version failed less often")


def test_a_start_given_at_import_settles_it(tmp_path: Path) -> None:
    _junit(tmp_path, "old", 9, "2026-12-20T10:00:00Z")
    _junit(tmp_path, "new", 3, "2026-12-20T06:00:00", "--started", "2026-12-20T11:00:00Z")
    ran = _run(tmp_path, "fix-check", "previous", "latest", *EVENT, *SIZE)
    assert ran.code == 0 and ran.out.startswith("different  the new version failed less often")


def test_starts_days_apart_are_ordered_with_no_zone(tmp_path: Path) -> None:
    _junit(tmp_path, "old", 9, "2026-12-20T10:00:00")
    _junit(tmp_path, "new", 3, "2026-12-22T10:00:00")
    ran = _run(tmp_path, "fix-check", "previous", "latest", *EVENT, *SIZE)
    assert ran.code == 0 and ran.out.startswith("different  the new version failed less often")


def test_a_run_listed_below_the_two_may_be_the_newest(tmp_path: Path) -> None:
    _junit(tmp_path, "a", 9, "2026-12-20T10:00:00Z")
    _junit(tmp_path, "b", 3, "2026-12-20T11:00:00Z")
    _junit(tmp_path, "c", 6, "2026-12-20T09:00:00")
    for argv in (["where", "latest", *EVENT], ["fix-check", "previous", "latest", *EVENT, *SIZE]):
        ran = _run(tmp_path, *argv)
        assert ran.code == 1 and 'the start of "c" has no time zone' in ran.err, ran.text


def test_a_run_listed_far_below_with_no_zone_changes_nothing(tmp_path: Path) -> None:
    _junit(tmp_path, "a", 9, "2026-12-20T10:00:00Z")
    _junit(tmp_path, "b", 3, "2026-12-20T11:00:00Z")
    _junit(tmp_path, "c", 6, "2026-12-18T09:00:00")
    assert _run(tmp_path, "where", "latest", *EVENT).code == 0
    assert _run(tmp_path, "fix-check", "previous", "latest", *EVENT, *SIZE).code == 0


def test_two_times_from_file_names_are_a_guess_and_order_nothing_within_a_day(tmp_path: Path) -> None:
    """DeepEval writes when it saved a file in the file's name, on a clock whose zone it does not say."""
    for name, stamp in (("first", "20260905_185407"), ("second", "20260905_195009")):
        shutil.copy(FIXTURES / "ingest" / "deepeval" / "humaneval-a.json.gz", tmp_path / f"test_run_{stamp}.json.gz")
        assert _run(tmp_path, "import", "deepeval", f"test_run_{stamp}.json.gz", *STORE, "--run", name, "--metric", "Tests Passed",
                    "--cut", "recorded", "--case", "name").code == 0
    ran = _run(tmp_path, "changes", "previous", "latest", *EVENT)
    assert ran.code == 1 and 'the starts of "first" and "second" have no time zone and may be hours off' in ran.err, ran.text


# ---------- the app's pickers ----------

CONFIG = 'version = 1\n\n[store]\npath = "st"\n\n[events]\nfailed = ["missed"]\n'
NOTE = "choose before, then after, with space: Trace can't tell which of new and old is older"


def _screen(folder: Path, keys: list[str]) -> str:
    (folder / "trace.toml").write_text(CONFIG, encoding="utf-8")
    return " ".join(" ".join(drive(folder, keys).last.rows).split())


@pytest.mark.parametrize("picker", ["f", "c"])
@pytest.mark.parametrize("more", [[], ["l"]])
def test_a_picker_chooses_neither_where_the_order_is_not_known(wrong_way: Path, picker: str, more: list[str]) -> None:
    said = _screen(wrong_way, [picker, *more])
    assert "before none chosen" in said and "after none chosen" in said and NOTE in said, said


def test_the_picker_takes_the_two_in_the_order_space_gives(wrong_way: Path) -> None:
    """The first row is ``old`` and the second ``new``: before, then after."""
    said = _screen(wrong_way, ["f", "space", "down", "space"])
    assert "before old after new" in said, said


def test_the_picker_chooses_the_two_where_the_order_is_known(tmp_path: Path) -> None:
    _junit(tmp_path, "old", 9, "2026-12-20T10:00:00Z")
    _junit(tmp_path, "new", 3, "2026-12-20T11:00:00Z")
    said = _screen(tmp_path, ["f"])
    assert "before old after new" in said and "can't tell which" not in said, said


def test_a_picker_chooses_neither_of_two_files_own_times(tmp_path: Path) -> None:
    for name in ("one", "two", "three"):
        (tmp_path / f"{name}.csv").write_text("id,result\nc0,fail\nc1,ok\n", encoding="utf-8")
        assert _run(tmp_path, "import", "table", f"{name}.csv", *STORE, "--run", name, "--case-column", "id",
                    "--outcome-column", "result", "--failed", "fail").code == 0
    said = _screen(tmp_path, ["f"])
    assert "before none chosen" in said and "Trace can't tell which of one, three and two is older" in said, said
