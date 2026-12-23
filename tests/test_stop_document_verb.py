"""Ctrl-C while the parsers are built names the verb the parsers would, and prints JSON for
``--json`` alone.

The stop document of that first stretch is chosen from the words of the command line. It took the
first word that spells a verb, so ``--store runs where ... --json`` printed the document of
``runs``, whose name is the value of ``--store``; and wherever the word ``conversation`` stood it
printed a JSON document, ``--json`` or not. An option's value is now never read as the verb, and
without ``--json`` the plain ``stopped`` line is printed by every command."""

from __future__ import annotations

import importlib
import json
from typing import Any

import pytest
from look_support import Ran, trace, trace_import

from poisson_trace import look

PLAIN = "stopped  interrupted"
KEYS = ["schema", "verdict", "sentence", "next"]
#: Command lines whose options' values spell a verb, and the schema of the verb they run.
VERB = {
    "a store named runs": (["--store", "runs", "where", "r"], "poisson-trace.where/1"),
    "a store named conversation": (["--store", "conversation", "compare", "a", "b"], "poisson-trace.compare/1"),
    "a config named import": (["--config", "import", "changes", "a", "b"], "poisson-trace.changes/2"),
    "a cause named where": (["--event", "where", "--store", "s", "runs"], "poisson-trace.runs/1"),
    "a joined value": (["--store=runs", "where", "r"], "poisson-trace.where/1"),
    "a run named runs": (["where", "runs", "--store", "s"], "poisson-trace.where/1"),
    "a case column named runs": (["--case-column", "runs", "import", "table", "t.csv"], "poisson-trace.import/1"),
    "a flag before the verb": (["--debug", "where", "r"], "poisson-trace.where/1"),
    "conversation after an id": (["--conversation", "where", "conversation", "otel", "f"], "poisson-trace.conversation/1"),
    "conversation": (["conversation", "otel", "f", "--conversation", "x", "--with-text"], "poisson-trace.conversation/1"),
}


def _stopped(monkeypatch: pytest.MonkeyPatch, words: list[str], at: str = "poisson_trace.cli:_build_parser",
             run: Any = trace) -> Ran:
    def stop(*args: object, **kwargs: object) -> Any:
        raise KeyboardInterrupt

    module, name = at.split(":")
    monkeypatch.setattr(importlib.import_module(module), name, stop)
    ran: Ran = run(words)
    assert ran.code == 130 and ran.err == "", ran.text
    return ran


def _document(ran: Ran) -> dict[str, Any]:
    held: dict[str, Any] = json.loads(ran.out)
    assert list(held) == KEYS and held["verdict"] == "stopped", held
    return held


@pytest.mark.parametrize("name", list(VERB))
def test_the_document_is_the_verb_s_and_not_a_value_s(monkeypatch: pytest.MonkeyPatch, name: str) -> None:
    words, schema = VERB[name]
    assert _document(_stopped(monkeypatch, [*words, "--json"]))["schema"] == schema


@pytest.mark.parametrize("name", list(VERB))
def test_without_json_the_plain_line_is_printed(monkeypatch: pytest.MonkeyPatch, name: str) -> None:
    ran = _stopped(monkeypatch, VERB[name][0])
    assert ran.out.startswith(PLAIN) and len(ran.out.splitlines()) == 1, ran.out


@pytest.mark.parametrize("words", [
    ["conversation", "--help"],
    ["conversation", "otel", "--help"],
    ["conversation"],
    ["conversation", "otel", "f", "--conversation", "--json"],  # the id is spelt --json
    ["conversation", "otel", "--", "--json"],
    ["where", "r", "--store", "s", "--", "--json"],
])
def test_a_line_that_asks_for_no_json_gets_none(monkeypatch: pytest.MonkeyPatch, words: list[str]) -> None:
    ran = _stopped(monkeypatch, words)
    assert ran.out.startswith(PLAIN) and len(ran.out.splitlines()) == 1, ran.out


@pytest.mark.parametrize("words,asked", [
    (["conversation", "otel", "f", "--with-text", "--json"], True),
    (["conversation", "otel", "f", "--with-text"], False),
    (["conversation", "--help"], False),
    (["conversation", "otel", "f", "--conversation", "--json"], False),
])
def test_conversation_s_own_parsers_stop_the_same_way(monkeypatch: pytest.MonkeyPatch, words: list[str],
                                                     asked: bool) -> None:
    from poisson_trace.ingest import cli

    # the first call finds the verb; the stop comes in the command's own
    built = cli.conversation_parsers()
    calls: list[int] = []

    def second() -> Any:
        calls.append(1)
        if len(calls) > 1:
            raise KeyboardInterrupt
        return built

    monkeypatch.setattr(cli, "conversation_parsers", second)
    ran = trace(words)
    assert ran.code == 130 and len(calls) == 2, ran.text
    if asked:
        assert _document(ran)["schema"] == "poisson-trace.conversation/1"
    else:
        assert ran.out.startswith(PLAIN) and len(ran.out.splitlines()) == 1, ran.out


def test_the_import_s_own_command_reads_the_words_the_same_way(monkeypatch: pytest.MonkeyPatch) -> None:
    line = ["table", "t.csv", "--store", "s", "--case-column", "case", "--run"]
    at = "poisson_trace.ingest.cli:parsers"
    ran = _stopped(monkeypatch, [*line, "r", "--json"], at, trace_import)
    assert _document(ran)["schema"] == "poisson-trace.import/1"
    assert _stopped(monkeypatch, [*line, "--json"], at, trace_import).out.startswith(PLAIN)


def test_the_options_said_to_take_a_value_are_the_parsers_own() -> None:
    """The words are read before a parser is built, so the options that take a value are written
    down; this holds the list to every parser of the command."""
    from poisson_trace import cli
    from poisson_trace.ingest import cli as importer

    top, verbs = cli.parsers()
    imports, tools, _ = importer.parsers()
    conversations, readers = importer.conversation_parsers()
    every = [top, *verbs.values(), imports, *tools.values(), conversations, *readers.values()]
    valued = look.takes_value(every)
    assert look.VALUED == {option for option in valued if option.startswith("-")}
    # and none of them is a flag to another parser, where the word after it would be no value
    flags = {o for parser in every for action in parser._actions if action.nargs == 0 for o in action.option_strings}
    assert not look.VALUED & flags
