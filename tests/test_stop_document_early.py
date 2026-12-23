"""Under ``--json``, Ctrl-C while a command is still building its parsers prints the stop document.

``--json`` makes stdout one JSON document at every exit that prints, a stop (exit 130) among
them. Whether JSON was asked for is read from the words of the command line before any parser
is built, so a stop in that first stretch prints the verb's stop document and not the plain
``stopped`` line. Without ``--json`` the plain line is printed as before."""

from __future__ import annotations

import importlib
import json
from typing import Any

import pytest
from look_support import Ran, trace, trace_import

STOP_KEYS = ["schema", "verdict", "sentence", "next"]
PLAIN = "stopped  interrupted"
#: Each command line (``--json`` added below), and the schema its stop document carries.
TRACE = {
    "where": (["where", "r", "--store", "s", "--event", "missed"], "poisson-trace.where/1"),
    "compare": (["compare", "a", "b", "--store", "s", "--event", "missed", "--max-mde-hr", "2"],
                "poisson-trace.compare/1"),
    "fix-check": (["fix-check", "a", "b", "--store", "s", "--event", "missed", "--inputs", "all"],
                  "poisson-trace.fix-check/2"),
    "changes": (["changes", "a", "b", "--store", "s", "--event", "missed"], "poisson-trace.changes/2"),
    "runs": (["runs", "--store", "s"], "poisson-trace.runs/1"),
    "an option before the verb": (["--store", "s", "where", "r", "--event", "missed"], "poisson-trace.where/1"),
    "import": (["import", "table", "t.csv", "--store", "s", "--run", "r", "--case-column", "case"],
               "poisson-trace.import/1"),
}
IMPORT = ["table", "t.csv", "--store", "s", "--run", "r", "--case-column", "case"]


def _stop(*args: object, **kwargs: object) -> Any:
    raise KeyboardInterrupt


def _stopped_in(monkeypatch: pytest.MonkeyPatch, module: str, name: str) -> None:
    monkeypatch.setattr(importlib.import_module(module), name, _stop)


def _is_stop_document(ran: Ran, schema: str) -> None:
    assert ran.code == 130, ran.text
    held = json.loads(ran.out)
    assert list(held) == STOP_KEYS, ran.out
    assert held["schema"] == schema and held["verdict"] == "stopped", held
    assert isinstance(held["sentence"], str) and held["sentence"], held
    assert "Traceback" not in ran.text and "KeyboardInterrupt" not in ran.text


@pytest.mark.parametrize("name", list(TRACE))
def test_stopped_while_the_command_s_parsers_are_built_prints_the_stop_document(
        monkeypatch: pytest.MonkeyPatch, name: str) -> None:
    words, schema = TRACE[name]
    _stopped_in(monkeypatch, "poisson_trace.cli", "_build_parser")
    _is_stop_document(trace([*words, "--json"]), schema)


@pytest.mark.parametrize("command", ["poisson-trace import", "poisson-trace-import"])
def test_stopped_while_the_import_s_parsers_are_built_prints_the_stop_document(
        monkeypatch: pytest.MonkeyPatch, command: str) -> None:
    _stopped_in(monkeypatch, "poisson_trace.ingest.cli", "parsers")
    ran = trace(["import", *IMPORT, "--json"]) if command == "poisson-trace import" else trace_import([*IMPORT, "--json"])
    _is_stop_document(ran, "poisson-trace.import/1")


def test_the_conversation_command_prints_its_stop_document_under_json_alone(monkeypatch: pytest.MonkeyPatch) -> None:
    _stopped_in(monkeypatch, "poisson_trace.cli", "_build_parser")
    ran = trace(["conversation", "otel", "traces", "abc"])
    assert ran.code == 130 and ran.out.startswith(PLAIN), ran.text
    ran = trace(["conversation", "otel", "traces", "abc", "--json"])
    assert ran.code == 130, ran.text
    held = json.loads(ran.out)
    assert held["schema"] == "poisson-trace.conversation/1" and held["verdict"] == "stopped", held


@pytest.mark.parametrize("name", list(TRACE))
def test_without_json_the_plain_line_is_printed(monkeypatch: pytest.MonkeyPatch, name: str) -> None:
    words, _ = TRACE[name]
    _stopped_in(monkeypatch, "poisson_trace.cli", "_build_parser")
    ran = trace(words)
    assert ran.code == 130, ran.text
    assert ran.out.startswith(PLAIN) and len(ran.out.splitlines()) == 1, ran.out


def test_json_after_the_end_of_options_is_a_word_and_not_the_option(monkeypatch: pytest.MonkeyPatch) -> None:
    _stopped_in(monkeypatch, "poisson_trace.cli", "_build_parser")
    ran = trace(["where", "r", "--store", "s", "--", "--json"])
    assert ran.code == 130 and ran.out.startswith(PLAIN), ran.text


def test_once_the_command_line_is_parsed_a_value_spelt_json_asks_for_no_document(monkeypatch: pytest.MonkeyPatch) -> None:
    # --run takes a value: a run named --json is not a request for JSON, which the parsers know
    _stopped_in(monkeypatch, "poisson_trace.config", "load")
    ran = trace_import(["table", "t.csv", "--store", "s", "--case-column", "case", "--run", "--json"])
    assert ran.code == 130, ran.text
    assert ran.out.startswith(PLAIN), ran.out
