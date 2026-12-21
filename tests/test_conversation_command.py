"""The ``conversation`` verb as a command: where it is named, its options, its listing of the
conversation readers, the config's stand-ins, and its help.

- CV.1: the top help, ``docs/commands.md``'s help block and the "no verb" and "not a verb"
  sentences name ``conversation`` after ``import``; ``conversation --help`` lists
  ``--conversation ID``, ``--with-text``, ``--json`` and ``--readers``; the help of
  ``--conversation`` and of ``--with-text`` holds "no default", that of ``--json`` "required", and
  no other of the four holds either word.
- CV.2: each conversation reader's ``conversation READER --help`` has every option of its
  ``import READER --help`` but ``--store``, ``--run`` and ``--debug``, with the same metavar, and
  only ``--conversation``, ``--with-text`` and ``--json`` beside them; ``--readers`` is on
  ``conversation --help`` and on no reader's.
- CV.3: ``conversation --readers --json`` prints ``schema`` and ``readers`` alone, the readers of
  ``READERS``' order that read conversations, exit 0; the same bytes from a folder holding only a
  ``trace.toml`` that cannot be read, and with ``poisson_prove`` unimportable; ``trace.toml`` is
  never opened.
- CV.5: a declaration ``[signals]`` stands in for (``trace.toml`` in the current folder, or
  ``--config PATH``) gives the bytes of the same declaration typed; ``--config A --config B``
  reads ``B``; ``--verdicts`` naming a missing file and ``--started`` change no byte.
- CV.42: every help form exits 0 with the help on standard output and nothing on standard error,
  and opens no file but Python's own.
- CV.43: ``--with-text`` and ``--json`` given twice are as given once; ``--readers --readers
  --json`` prints the listing; ``--plain`` changes nothing; ``--conversation`` twice is refused.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

import pytest
from conversation_support import (
    READERS,
    SCHEMA,
    audit_failures,
    audited,
    child,
    conversation,
    document,
    opened,
    p_ls,
    p_otel,
    printed,
    refusal,
)
from look_support import help_entries, trace, trace_import

REPO = Path(__file__).resolve().parent.parent
COMMANDS_MD = REPO / "docs" / "commands.md"
FOUR = ("--conversation ID", "--with-text", "--json", "--readers")


def _verbs_of_help(text: str) -> list[str]:
    """The verbs the ``verbs:`` paragraph of a help lists, in order."""
    block = text.split("\nverbs:\n", 1)[1].split("\n\n", 1)[0]
    return re.findall(r"^    (\S+)", block, flags=re.M)


def _verbs_of_sentence(err: str) -> list[str]:
    said = re.search(r"the verbs are (.+)$", err.splitlines()[0])
    assert said, err
    return re.split(r", | and ", said.group(1))


def _after_import(verbs: list[str]) -> None:
    assert "conversation" in verbs, verbs
    assert verbs.index("conversation") == verbs.index("import") + 1, verbs


# ---------- CV.1 ----------


def test_cv_1_the_top_help_names_conversation_after_import() -> None:
    ran = trace(["--help"])
    assert ran.code == 0, ran.err
    _after_import(_verbs_of_help(ran.out))


def test_cv_1_the_docs_help_block_names_conversation_after_import() -> None:
    _after_import(_verbs_of_help(COMMANDS_MD.read_text(encoding="utf-8")))


@pytest.mark.parametrize("argv", [[], ["not-a-verb"]], ids=["no verb", "not a verb"])
def test_cv_1_the_verbs_sentence_names_conversation_after_import(argv: list[str]) -> None:
    ran = trace(argv)
    assert ran.code == 2, ran.out + ran.err
    _after_import(_verbs_of_sentence(ran.err))


def test_cv_1_conversation_help_lists_its_four_options_and_their_words() -> None:
    ran = trace(["conversation", "--help"])
    assert ran.code == 0, ran.err
    entries = dict(help_entries(ran.out))
    for invocation in FOUR:
        assert invocation in entries, (invocation, list(entries))
    assert "no default" in entries["--conversation ID"]
    assert "no default" in entries["--with-text"]
    assert "required" in entries["--json"]
    for invocation in FOUR:
        words = entries[invocation]
        if invocation not in ("--conversation ID", "--with-text"):
            assert "no default" not in words, invocation
        if invocation != "--json":
            assert "required" not in words, invocation


# ---------- CV.2 ----------


def _options(text: str) -> dict[str, str]:
    """``{flag: invocation}`` of every option of a help (``-h, --help`` read as ``--help``)."""
    out = {}
    for invocation, _words in help_entries(text):
        if not invocation.startswith("-"):
            continue
        flag = invocation.split(",")[-1].strip().split(" ")[0]
        out[flag] = invocation.split(",")[-1].strip()
    return out


@pytest.mark.parametrize("reader", READERS)
def test_cv_2_a_reader_s_conversation_options_are_its_import_options(reader: str) -> None:
    imp = trace_import([reader, "--help"])
    conv = trace(["conversation", reader, "--help"])
    assert imp.code == 0 and conv.code == 0, conv.err
    kept = {f: inv for f, inv in _options(imp.out).items() if f not in ("--store", "--run", "--debug")}
    have = _options(conv.out)
    for flag, invocation in kept.items():
        assert have.get(flag) == invocation, (flag, invocation, have.get(flag))
    added = {f: inv for f, inv in have.items() if f not in kept}
    assert added == {"--conversation": "--conversation ID", "--with-text": "--with-text"}, added
    assert "--json" in have and "--readers" not in have
    positional = [inv for inv, _w in help_entries(conv.out) if not inv.startswith("-")]
    assert positional == [inv for inv, _w in help_entries(imp.out) if not inv.startswith("-")]


def test_cv_2_readers_is_an_option_of_conversation_alone() -> None:
    ran = trace(["conversation", "--help"])
    assert ran.code == 0
    assert "--readers" in _options(ran.out)


# ---------- CV.3 ----------


def _readers_expected() -> list[str]:
    from poisson_trace.ingest.importing import READERS as ALL

    return [r for r in ALL if r in READERS]


def test_cv_3_readers_prints_the_listing_alone(tmp_path: Path) -> None:
    ran = conversation(tmp_path, "--readers", "--json")
    assert ran.code == 0 and ran.err == "", ran.err
    doc = json.loads(ran.out)
    assert list(doc) == ["schema", "readers"]
    assert doc == {"schema": SCHEMA, "readers": _readers_expected()}
    assert ran.out == printed(doc)


@pytest.mark.parametrize("prove", ["present", "absent"])
def test_cv_3_readers_opens_no_config_and_needs_no_prove(tmp_path: Path, prove: str) -> None:
    folder = tmp_path / "here"
    folder.mkdir()
    toml = folder / "trace.toml"
    toml.write_text('[signals]\ncase_field = "attr:case.id"\n', encoding="utf-8")
    os.chmod(toml, 0)
    try:
        run = audited(["--readers", "--json"], cwd=folder, prove=prove)
        plain = child(["--readers", "--json"], cwd=folder, prove=prove)
    finally:
        os.chmod(toml, 0o644)
    expected = printed({"schema": SCHEMA, "readers": _readers_expected()}).encode("utf-8")
    assert (run.code, run.out, run.err) == (0, expected, b""), run.err
    assert plain == (0, expected, b"")
    assert not opened(run, toml)
    assert audit_failures(run) == []


# ---------- CV.5 ----------


def _planted(tmp_path: Path, reader: str):  # type: ignore[no-untyped-def]
    p = p_otel(tmp_path / "files") if reader == "otel" else p_ls(tmp_path / "files")
    return p, next(iter(p.conversations))


SIGNALS = {"otel": 'version = 1\n[signals]\ncase_field = "attr:case.id"\noutcome_field = "status"\n',
           "langsmith": 'version = 1\n[signals]\ncase_field = "metadata:ls_example_case"\noutcome_field = "status"\n'}
WRONG = 'version = 1\n[signals]\ncase_field = "attr:no.such.key"\noutcome_field = "attr:no.such.outcome"\n'


def _left_off(argv: list[str]) -> list[str]:
    """The command line with ``--case-from`` and ``--outcome-from`` and their values taken off."""
    out, skip = [], False
    for word in argv:
        if skip:
            skip = False
            continue
        if word in ("--case-from", "--outcome-from"):
            skip = True
            continue
        out.append(word)
    return out


@pytest.mark.parametrize("reader", READERS)
def test_cv_5_signals_in_the_current_folder_stand_in(tmp_path: Path, reader: str) -> None:
    p, cid = _planted(tmp_path, reader)
    typed = document(conversation(tmp_path, *p.argv(cid)))
    here = tmp_path / "with-config"
    here.mkdir()
    (here / "trace.toml").write_text(SIGNALS[reader], encoding="utf-8")
    stood = conversation(here, *_left_off(p.argv(cid)))
    assert stood.code == 0, stood.err
    assert stood.out == printed(typed)


@pytest.mark.parametrize("reader", READERS)
def test_cv_5_config_path_stands_in_and_the_last_is_read(tmp_path: Path, reader: str) -> None:
    p, cid = _planted(tmp_path, reader)
    typed = conversation(tmp_path, *p.argv(cid))
    assert typed.code == 0, typed.err
    right, wrong = tmp_path / "right.toml", tmp_path / "wrong.toml"
    right.write_text(SIGNALS[reader], encoding="utf-8")
    wrong.write_text(WRONG, encoding="utf-8")
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    one = conversation(elsewhere, *_left_off(p.argv(cid)), "--config", str(right))
    two = conversation(elsewhere, *_left_off(p.argv(cid)), "--config", str(wrong), "--config", str(right))
    assert (one.code, one.out) == (0, typed.out), one.err
    assert (two.code, two.out) == (0, typed.out), two.err


@pytest.mark.parametrize("reader", READERS)
@pytest.mark.parametrize("extra", [["--verdicts", "no-such-verdicts.csv"], ["--started", "2026-11-30T15:00:00Z"],
                                   ["--started", "not-a-time"]],
                         ids=["verdicts not there", "started a time", "started not a time"])
def test_cv_5_verdicts_and_started_change_no_byte(tmp_path: Path, reader: str, extra: list[str]) -> None:
    p, cid = _planted(tmp_path, reader)
    plain = conversation(tmp_path, *p.argv(cid))
    given = conversation(tmp_path, *p.argv(cid, *extra))
    assert plain.code == 0, plain.err
    assert (given.code, given.out, given.err) == (0, plain.out, ""), given.err


# ---------- CV.42 ----------

HELPS = {
    "conversation --help": ["--help"],
    "conversation -h": ["-h"],
    "conversation otel --help": ["otel", "--help"],
    "conversation langsmith -h": ["langsmith", "-h"],
    "conversation --readers --help": ["--readers", "--help"],
    "conversation otel --help, no --json": ["otel", "--help"],
}


@pytest.mark.parametrize("name", list(HELPS))
def test_cv_42_every_help_form_prints_help_and_opens_nothing(tmp_path: Path, name: str) -> None:
    run = audited(HELPS[name], cwd=tmp_path)
    assert run.code == 0, run.err
    assert run.err == b""
    assert run.out.startswith(b"usage: poisson-trace conversation"), run.out[:200]
    assert audit_failures(run) == []
    reads = [e for e in run.events if e.get("event") == "open" and isinstance(e["args"][0], str)]
    start = run.start
    own = [os.path.realpath(p) for p in [*start["prefixes"], *start["path"]] if p and os.path.isdir(p)]
    for e in reads:
        full = os.path.realpath(os.path.join(e.get("cwd") or "", e["args"][0]))
        assert any(full == o or full.startswith(o + os.sep) for o in own), full


def test_cv_42_readers_help_is_conversation_s_help(tmp_path: Path) -> None:
    a = conversation(tmp_path, "--readers", "--help")
    b = conversation(tmp_path, "--help")
    assert (a.code, a.out) == (0, b.out)


# ---------- CV.43 ----------


@pytest.mark.parametrize("flag", ["--with-text", "--json"])
def test_cv_43_a_flag_given_twice_is_as_given_once(tmp_path: Path, flag: str) -> None:
    p, cid = _planted(tmp_path, "otel")
    once = conversation(tmp_path, *p.argv(cid))
    twice = conversation(tmp_path, *p.argv(cid, flag))
    assert once.code == 0, once.err
    assert (twice.code, twice.out, twice.err) == (0, once.out, "")


def test_cv_43_readers_twice_prints_the_listing(tmp_path: Path) -> None:
    ran = conversation(tmp_path, "--readers", "--readers", "--json")
    assert (ran.code, ran.err) == (0, "")
    assert ran.out == printed({"schema": SCHEMA, "readers": _readers_expected()})


def test_cv_43_plain_changes_nothing(tmp_path: Path) -> None:
    ran = conversation(tmp_path, "--readers", "--json", "--plain")
    assert (ran.code, ran.err) == (0, "")
    assert ran.out == printed({"schema": SCHEMA, "readers": _readers_expected()})


def test_cv_43_conversation_given_twice_is_refused(tmp_path: Path) -> None:
    p, cid = _planted(tmp_path, "otel")
    ran = conversation(tmp_path, *p.argv(cid), "--conversation", cid)
    assert (ran.code, ran.out, ran.err) == (2, "", refusal(6))
