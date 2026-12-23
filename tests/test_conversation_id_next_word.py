"""The word after ``--conversation`` is the id, whatever it begins with.

An id is whatever the files hold, and an imported row's ``source_id`` is written as it is when it is
printable and short: ``-conv-1``, or a word that spells an option of the command. Such an id was
refused as the word after ``--conversation`` and taken only as ``--conversation=ID``."""

from __future__ import annotations

from pathlib import Path

import pytest
from conversation_support import conversation, document, imported_records, p_otel_ids

IDS = ["-conv-1", "-", "--", "--json", "--with-text", "--conversation", "--conversation=x", "--plain", "--help", "-h",
       "--version", "--readers", "--config=other.toml", "--store", "--run", "--debug", "conversation", "otel", "where"]


@pytest.fixture(scope="module")
def files(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, list[str]]:
    return p_otel_ids(tmp_path_factory.mktemp("ids"), IDS)


@pytest.mark.parametrize("cid", IDS)
def test_the_next_word_is_the_id(tmp_path: Path, files: tuple[Path, list[str]], cid: str) -> None:
    path, decl = files
    joined = conversation(tmp_path, "otel", path, *decl, "--with-text", "--json", f"--conversation={cid}")
    assert document(joined)["id"] == cid
    for words in (["otel", path, *decl, "--with-text", "--json", "--conversation", cid],
                  ["--conversation", cid, "otel", path, *decl, "--with-text", "--json"],
                  ["otel", "--conversation", cid, *decl, "--with-text", "--json", "--", path]):
        ran = conversation(tmp_path, *words)
        assert (ran.code, ran.err) == (0, "") and ran.out == joined.out, (words, ran.err)


def test_a_row_s_source_id_is_the_word_the_command_takes(tmp_path: Path, files: tuple[Path, list[str]]) -> None:
    path, decl = files
    held = [rec["source_id"] for rec in imported_records(tmp_path, "otel", [path], decl)]
    assert sorted(held) == sorted(IDS)


def test_an_id_before_the_verb_is_not_the_verb(tmp_path: Path, files: tuple[Path, list[str]]) -> None:
    from look_support import trace

    path, decl = files
    for cid in ("where", "-conv-1", "--json"):
        ran = trace(["--conversation", cid, "conversation", "otel", path, *decl, "--with-text", "--json"])
        assert document(ran)["id"] == cid


def test_an_id_spelt_like_a_flag_does_not_give_the_flag(tmp_path: Path, files: tuple[Path, list[str]]) -> None:
    path, decl = files
    ran = conversation(tmp_path, "otel", path, *decl, "--with-text", "--conversation", "--json")
    assert (ran.code, ran.out) == (2, "") and "give --json" in ran.err
    ran = conversation(tmp_path, "otel", path, *decl, "--json", "--conversation", "--with-text")
    assert (ran.code, ran.out) == (1, "") and "give --with-text" in ran.err


def test_no_word_after_it_or_an_empty_one_is_refused(tmp_path: Path, files: tuple[Path, list[str]]) -> None:
    path, decl = files
    base = ["otel", path, *decl, "--with-text", "--json"]
    for more in (["--conversation"], ["--conversation", ""], ["--conversation="], [],
                 ["--conversation", "-conv-1", "--conversation", "-conv-1"]):
        ran = conversation(tmp_path, *base, *more)
        assert (ran.code, ran.out) == (2, ""), (more, ran.text)
        assert ran.err.startswith("error: --conversation takes one conversation's source id, once"), ran.err
        assert "-conv-1" not in ran.err
