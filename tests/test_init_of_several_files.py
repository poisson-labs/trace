"""``init`` makes one run of each result file. With more than two it says so, and gives the
``import`` line that reads the files of one version as one run; which files belong together is the
user's to say. What a failure is, is asked once: an import's runs carry ``missed`` and ``met``,
Trace's own two words, so ``init`` says what they mean and asks nothing more."""

from __future__ import annotations

import shlex
from pathlib import Path

import pytest

from setup_support import config, here, init_yes, scratch_home, tty, work  # noqa: F401

ONE_EACH = "  init makes one run of each file, as if each were a version.\n"
WORDS = "Failures: missed. An import writes missed for a try its file counts as failed, and met for any other.\n"
FORM = "    poisson-trace import junit FILE FILE --store trace-store --run VERSION --case classname-name"


def _junit(path: Path, failing: int, hour: int) -> None:
    cases = "".join(
        f'<testcase classname="t" name="c{i}" time="0.1">{"<failure/>" if i < failing else ""}</testcase>' for i in range(20))
    path.write_text(f'<testsuite name="s" tests="20" timestamp="2026-12-20T{hour:02d}:00:00">{cases}</testsuite>', encoding="utf-8")


def _files(folder: Path, n: int) -> None:
    for i in range(n):
        _junit(folder / f"{'before' if i < n / 2 else 'after'}-{i}.xml", 4 + i, i)


def test_three_files_or_more_are_said_to_be_a_run_each(tmp_path: Path) -> None:
    folder = work(tmp_path)
    _files(folder, 4)
    ran = init_yes(folder)
    assert ran.code == 0, ran.text
    assert ONE_EACH in ran.err and FORM in ran.out.splitlines()
    assert ran.out.index("a run of its own, as if it were a version") < ran.out.index(FORM)


def test_the_line_given_reads_several_files_as_one_version(tmp_path: Path) -> None:
    folder = work(tmp_path)
    _files(folder, 4)
    init_yes(folder)
    for name, files in (("v1", ["before-0.xml", "before-1.xml"]), ("v2", ["after-2.xml", "after-3.xml"])):
        words = shlex.split(FORM.replace("FILE FILE", " ".join(files)).replace("VERSION", name))[1:]
        assert here(folder, words).code == 0
    ran = here(folder, ["fix-check", "v1", "v2", "--inputs", "all", "--max-mde", "0.2"])
    assert ran.code == 0 and "on the same 20 inputs: 40 tries of each" in ran.out, ran.text


@pytest.mark.parametrize("n", [1, 2])
def test_one_file_or_two_get_no_such_line(tmp_path: Path, n: int) -> None:
    folder = work(tmp_path)
    _files(folder, n)
    ran = init_yes(folder)
    assert ran.code == 0 and ONE_EACH not in ran.err and "FILE" not in ran.out, ran.text


def test_what_a_failure_is_is_asked_once(tmp_path: Path) -> None:
    folder = work(tmp_path)
    for name in ("before.csv", "after.csv"):
        rows = "".join(f"q{i},{'bad' if i < 5 else 'good'}\n" for i in range(20))
        (folder / name).write_text("case,result\n" + rows, encoding="utf-8")
    ran = tty(["init"], ["", "case", "", "bad"], cwd=folder)
    assert ran.code == 0, ran.text
    assert "Which outcomes count as a failure?" not in ran.err and WORDS in ran.err
    assert config(folder)["events"]["failed"] == ["missed"]


def test_an_import_where_nothing_failed_is_asked_about_as_before(tmp_path: Path) -> None:
    folder = work(tmp_path)
    _junit(folder / "one.xml", 0, 1)
    ran = tty(["init"], ["", ""], cwd=folder)
    assert ran.code == 0 and "Which outcomes count as a failure?" in ran.err, ran.text
    assert WORDS not in ran.err
