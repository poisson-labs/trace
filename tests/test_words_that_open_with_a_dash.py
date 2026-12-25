"""A value or a file name that opens with a dash is read as what it is.

- A ``[signals]`` value stands in for its flag joined by ``=``, so ``score_field = "-score"`` is a
  column's name and not an option.
- A command Trace prints writes such a file or folder ``./-old.xml``, so the command runs as printed
  wherever the name stands in it.
"""

from __future__ import annotations

import re
import shlex
from pathlib import Path

import pytest

from look_support import chdir, trace

SUITE = ('<testsuite name="s"><testcase classname="a" name="t1"/><testcase classname="a" name="t2"><failure message="x"/></testcase>'
         "</testsuite>")
TABLE = "id,result,-score,score\n" + "".join(f"c{i},{'pass' if i % 3 else 'fail'},{i / 10},{i / 10}\n" for i in range(9))


def _imports(text: str) -> list[list[str]]:
    """The words of each import a text prints for the reader to run, as a shell reads them."""
    return [shlex.split(line)[1:] for line in re.findall(r"poisson-trace import (?!--help)[^\n`]*", text)]


def _runs(work: Path, words: list[str], run: str) -> None:
    """The command runs as printed, but for the word in capitals that is the reader's to fill in."""
    with chdir(work):
        ran = trace([run if word == "RUN" else word for word in words])
    assert ran.code == 0, (words, ran.text)


# ---------- [signals] ----------


@pytest.mark.parametrize(("score", "cut", "failed"), [("-score", "0.5", 5), ("score", "-0.5", 0), ("score", "-1e-7", 0)])
def test_a_signals_value_that_opens_with_a_dash_stands_in(tmp_path: Path, score: str, cut: str, failed: int) -> None:
    (tmp_path / "r.csv").write_text(TABLE, encoding="utf-8")
    (tmp_path / "trace.toml").write_text(
        f'version = 1\n[signals]\ncase_field = "id"\nscore_field = "{score}"\ncut = {cut}\n', encoding="utf-8")
    with chdir(tmp_path):
        ran = trace(["import", "table", "r.csv", "--store", "st", "--run", "old", "--json"])
    assert ran.code == 0, ran.text
    doc = ran.json()
    assert (doc["declared"]["score_column"], doc["declared"]["cut"]) == (score, float(cut))
    assert doc["outcomes"].get("missed", 0) == failed


# ---------- the commands printed ----------


def test_init_prints_imports_that_run(tmp_path: Path) -> None:
    for name in ("-old.xml", "-new.xml"):
        (tmp_path / name).write_text(SUITE, encoding="utf-8")
    with chdir(tmp_path):
        ran = trace(["init", "--yes", "--no-import"])
    assert ran.code == 0, ran.text
    lines = _imports(ran.text)
    assert sorted(words[2] for words in lines) == ["./-new.xml", "./-old.xml"]
    for i, words in enumerate(lines):
        _runs(tmp_path, words, f"r{i}")


def test_a_config_s_imports_are_printed_as_they_ran(tmp_path: Path) -> None:
    entries = "".join(f'[[import]]\nname = "{n}"\ntool = "junit"\nfile = "-{n}.xml"\n' for n in ("old", "new"))
    (tmp_path / "trace.toml").write_text(f'version = 1\n[events]\nfailed = ["missed"]\n{entries}', encoding="utf-8")
    for name in ("-old.xml", "-new.xml"):
        (tmp_path / name).write_text(SUITE, encoding="utf-8")
    from poisson_trace import config, imports

    with chdir(tmp_path):
        held = config.load(None)
        assert held is not None
        lines = [imports.shell_line(imports.command(held, entry, "st")) for entry in held.imports]
    assert [shlex.split(line)[3] for line in lines] == ["./-old.xml", "./-new.xml"]
    for line in lines:
        _runs(tmp_path, shlex.split(line)[1:], "")


def test_a_folder_of_two_tools_is_named_in_each_import(tmp_path: Path) -> None:
    (tmp_path / "-res").mkdir()
    (tmp_path / "-res" / "a.xml").write_text(SUITE, encoding="utf-8")
    (tmp_path / "-res" / "b.csv").write_text(TABLE, encoding="utf-8")
    with chdir(tmp_path):
        ran = trace(["import", "--store", "st", "--run", "old", "--", "-res"])
    assert ran.code == 1, ran.text
    junit, table = _imports(ran.text)
    assert junit[2] == table[2] == "./-res"
    _runs(tmp_path, [*junit, "--store", "st", "--run", "j"], "")


def test_a_store_of_several_runs_is_listed_by_the_command_printed(tmp_path: Path) -> None:
    (tmp_path / "r.xml").write_text(SUITE, encoding="utf-8")
    with chdir(tmp_path):
        for run in ("a", "b"):
            assert trace(["import", "junit", "r.xml", "--store=-st", "--run", run]).code == 0
        ran = trace(["import", "--store", "z", "--run", "n", "--", "-st"])
        assert ran.code == 1, ran.text
        (line,) = re.findall(r"poisson-trace (runs [^\n]*)", ran.text)
        assert trace(shlex.split(line)).code == 0, line


@pytest.mark.parametrize(("path", "want"), [
    ("-old.xml", "./-old.xml"), ("--json", "./--json"), ("-a b.xml", '"./-a b.xml"'), ("old.xml", "old.xml"), ("dir/-old.xml", "dir/-old.xml"),
])
def test_a_file_s_word_on_a_command_line(path: str, want: str) -> None:
    from poisson_trace import look

    assert look.file_word(path) == want
