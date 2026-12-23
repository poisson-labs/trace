"""After ``--`` every word is a file, for ``import`` and for ``conversation``.

``--`` ends the options of a command line. The word ``--config=other.toml`` after it was still read
as the option, and its file opened; the flags ``[signals]`` stands in for were written after it,
where they were read as files; and a reader given after it was not found."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from conversation_support import conversation, document, import_in, ls_run, run_uuid

ROOT = run_uuid(1)
READ = ["--case-from", "none", "--outcome-from", "status"]
SCORED = ["--case-from", "none", "--outcome-from", "feedback:score"]
PRINT = ["--conversation", ROOT, "--with-text", "--json"]
#: Names a file or a folder can have that spell an option of the command.
FILES = ["--config=other.jsonl", "--run=x.jsonl", "--cut=0.9.jsonl", "--case-from=x.jsonl", "-runs.jsonl"]
FOLDERS = ["--json", "--help", "--config=other.jsonl", "--conversation", "langsmith"]


def _file(folder: Path, name: str) -> None:
    row = ls_run(ROOT, ROOT, None, "agent", "chain", 0.0, 5.0)
    row["feedback_stats"] = {"score": {"n": 1, "avg": 0.2}}
    (folder / name).write_text(json.dumps(row) + "\n", encoding="utf-8")


def _imported(work: Path, *argv: Any) -> dict[str, Any]:
    ran = import_in(work, *argv)
    assert ran.code == 0, ran.text
    doc: dict[str, Any] = ran.json()
    return doc


def _store(run: str = "r") -> list[str]:
    return ["--store", "st", "--run", run, "--json"]


@pytest.fixture
def work(tmp_path: Path) -> Path:
    # a file that is no config: a command that opens it as one fails
    (tmp_path / "other.jsonl").write_text("not toml [", encoding="utf-8")
    return tmp_path


@pytest.mark.parametrize("name", FILES)
def test_a_file_after_it_is_read(work: Path, name: str) -> None:
    _file(work, name)
    doc = _imported(work, "langsmith", *READ, *_store(), "--", name)
    assert [f["name"] for f in doc["files"]] == [name]
    assert (doc["run"], doc["rows"], doc["declared"]["outcome_from"]) == ("r", 1, "status")
    assert document(conversation(work, "langsmith", *READ, *PRINT, "--", name))["id"] == ROOT


@pytest.mark.parametrize("name", FOLDERS)
def test_a_folder_after_it_is_read(work: Path, name: str) -> None:
    (work / name).mkdir()
    _file(work / name, "runs.jsonl")
    doc = _imported(work, "langsmith", *READ, *_store(), "--", name)
    assert (doc["run"], doc["rows"]) == ("r", 1)
    assert document(conversation(work, "langsmith", *READ, *PRINT, "--", name))["id"] == ROOT


@pytest.mark.parametrize("verb", ["import", "conversation"])
def test_a_file_that_is_not_there_is_refused_as_one(work: Path, verb: str) -> None:
    given = ["langsmith", *READ, *(_store() if verb == "import" else PRINT), "--", "--config=other.jsonl"]
    ran = import_in(work, *given) if verb == "import" else conversation(work, *given)
    assert ran.code == 1 and ran.out == "", ran.text
    assert "TOML" not in ran.err and "--config=other.jsonl" in ran.err


@pytest.mark.parametrize("verb", ["import", "conversation"])
def test_signals_stands_in_before_it(work: Path, verb: str) -> None:
    (work / "trace.toml").write_text("version = 1\n[signals]\ncut = 0.5\n", encoding="utf-8")
    _file(work, "-runs.jsonl")
    if verb == "conversation":
        assert document(conversation(work, "langsmith", *SCORED, *PRINT, "--", "-runs.jsonl"))["id"] == ROOT
        return
    doc = _imported(work, "langsmith", *SCORED, *_store(), "--", "-runs.jsonl")
    assert doc["outcomes"] == {"met": 0, "missed": 1}
    # as without it
    _file(work, "runs.jsonl")
    plain = _imported(work, "langsmith", "runs.jsonl", *SCORED, *_store("plain"))
    assert (plain["outcomes"], plain["declared"]) == (doc["outcomes"], doc["declared"])


@pytest.mark.parametrize("verb", ["import", "conversation"])
def test_what_an_outcome_is_read_from_is_not_read_after_it(work: Path, verb: str) -> None:
    # the config's cut stands in only where the line reads a score
    (work / "trace.toml").write_text("version = 1\n[signals]\ncut = 0.5\n", encoding="utf-8")
    name = "--outcome-from=status.jsonl"
    _file(work, name)
    if verb == "conversation":
        assert document(conversation(work, "langsmith", *SCORED, *PRINT, "--", name))["id"] == ROOT
        return
    assert _imported(work, "langsmith", *SCORED, *_store(), "--", name)["outcomes"] == {"met": 0, "missed": 1}


@pytest.mark.parametrize("verb", ["import", "conversation"])
def test_a_flag_s_name_after_it_does_not_keep_a_stand_in_out(work: Path, verb: str) -> None:
    (work / "trace.toml").write_text("version = 1\n[signals]\ncut = 0.5\n", encoding="utf-8")
    _file(work, "--cut=0.1.jsonl")
    if verb == "conversation":
        assert document(conversation(work, "langsmith", *SCORED, *PRINT, "--", "--cut=0.1.jsonl"))["id"] == ROOT
    else:
        assert _imported(work, "langsmith", *SCORED, *_store(), "--", "--cut=0.1.jsonl")["outcomes"] == {"met": 0, "missed": 1}


def test_the_reader_is_the_first_word_after_it(work: Path) -> None:
    _file(work, "runs.jsonl")
    _file(work, "--config=other.jsonl")
    for name in ("runs.jsonl", "--config=other.jsonl"):
        doc = _imported(work, *READ, *_store(f"r-{len(name)}"), "--", "langsmith", name)
        assert doc["tool"] == "langsmith" and [f["name"] for f in doc["files"]] == [name]
        assert document(conversation(work, *READ, *PRINT, "--", "langsmith", name))["id"] == ROOT


@pytest.mark.parametrize("folder", ["exports", "-exports"])
def test_a_folder_in_the_tool_s_place_after_it_is_read_by_its_own_tool(work: Path, folder: str) -> None:
    (work / folder).mkdir()
    _file(work / folder, "runs.jsonl")
    doc = _imported(work, *READ, *_store(), "--", folder)
    assert doc["tool"] == "langsmith" and doc["rows"] == 1


def test_a_word_after_it_that_is_no_reader_is_refused_by_name(work: Path) -> None:
    ran = import_in(work, *READ, *_store(), "--", "nothing", "runs.jsonl")
    assert (ran.code, ran.out) == (1, "") and ran.err.startswith("error: unknown tool nothing;"), ran.text
    ran = conversation(work, *READ, *PRINT, "--", "junit", "runs.jsonl")
    assert (ran.code, ran.out) == (1, "") and ran.err.startswith("error: junit reads no conversations;"), ran.text
