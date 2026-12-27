"""The app in a folder whose ``trace.toml`` names no store, as ``init --yes`` leaves one where it
found no results: it opens on the screen a folder with no ``trace.toml`` opens on, says what is
missing, and names the commands that import results and set up again."""

from __future__ import annotations

from pathlib import Path

import pytest

from app_support import drive
from setup_support import doctor_doc, here, init_yes, scratch_home, work, write_config  # noqa: F401

NO_STORE = 'version = 1\n\n[events]\nfailed = ["missed"]\n'
SAID = "trace.toml names no store yet: import results, then set up again"


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    return work(tmp_path)


def _commands(rows: list[str]) -> list[str]:
    """The commands on the screen: what stands after the label on each line that holds one."""
    said = (row.lstrip(" ›").split() for row in rows)
    return [" ".join(words[1:]) for words in said if words[1:2] == ["poisson-trace"]]


def test_the_config_init_leaves_in_an_empty_folder_opens(folder: Path) -> None:
    assert init_yes(folder).code == 0
    said = drive(folder)
    assert said.code is None and SAID in " ".join(" ".join(said.last.rows).split())
    assert _commands(said.last.rows) == [
        "poisson-trace import --help", "poisson-trace init --force", "poisson-trace init --agent"]


def test_each_command_shown_runs(folder: Path) -> None:
    write_config(folder, NO_STORE)
    for command in _commands(drive(folder).last.rows):
        words = command.split()[1:]
        ran = here(folder, [*words, "--yes"] if words[:2] == ["init", "--force"] else words)
        assert ran.code == 0, (command, ran.text)


@pytest.mark.parametrize("key", ["up", "down", "enter", "y", "m", "question_mark", "escape", "tab", "slash", "r", "i", "c", "f", "s"])
def test_every_key_is_safe_there(folder: Path, key: str) -> None:
    write_config(folder, NO_STORE)
    said = drive(folder, [key, "escape"])
    assert said.code is None and SAID in " ".join(" ".join(said.last.rows).split())


def test_a_store_beside_the_config_is_the_one_set_up_names(folder: Path) -> None:
    """The setup line is the step ``doctor`` names, so a store that is there is given."""
    (folder / "r.xml").write_text(
        '<testsuites><testsuite name="s"><testcase classname="c" name="t"/></testsuite></testsuites>', encoding="utf-8")
    assert here(folder, ["import", "junit", "r.xml", "--store", "trace-store", "--run", "a"]).code == 0
    write_config(folder, NO_STORE)
    _, doc = doctor_doc(folder)
    assert doc["next"].startswith("poisson-trace init --force --store ")
    assert doc["next"] in _commands(drive(folder).last.rows)


def test_with_no_config_the_screen_is_as_it_was(folder: Path) -> None:
    rows = drive(folder).last.rows
    assert "no trace.toml here, and no store named" in " ".join(rows)
    assert _commands(rows) == ["poisson-trace init", "poisson-trace init --agent"]
