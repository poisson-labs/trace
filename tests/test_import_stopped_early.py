"""Ctrl-C under ``import --json`` prints the import's stop document from the first step.

The import reads a folder given in the tool's place, to find the tool whose files it holds, and
reads the config (the file ``--config`` names, or ``trace.toml`` here) before it parses the rest
of its command line. Ctrl-C during either step, with ``--json`` on the command line, prints the
stop document of ``poisson-trace.import/1`` and nothing else on stdout, exit 130: ``schema``,
``verdict`` ``stopped``, ``sentence``, ``next``, in that order. Without ``--json`` the stop is one
plain line, as before.

The interrupt is raised in-process by replacing the function each step calls with one that raises
``KeyboardInterrupt``: the folder resolver the import calls (``importing._resolved``) and the
config's reader (``config.load``). Each runs through both commands, ``poisson-trace import`` and
``poisson-trace-import``.

Lane: PR.
"""

from __future__ import annotations

import importlib
import json
from pathlib import Path
from typing import Any

import pytest
from api_support import IMPORT_ARGV, cli, cli_import, workspace

SCHEMA = "poisson-trace.import/1"
STOP_KEYS = ["schema", "verdict", "sentence", "next"]
PLAIN_STOP = "stopped  interrupted"

#: Each step the import takes before it parses its command line: the words that reach it, and
#: the function, by module and name, the interrupt is raised from.
STEPS: dict[str, tuple[list[str], tuple[str, str]]] = {
    "a folder in the tool's place, while its files are found": (
        IMPORT_ARGV["folder in the tool's place"], ("poisson_trace.ingest.importing", "_resolved")),
    "trace.toml looked for here, while it is read": (
        IMPORT_ARGV["table"], ("poisson_trace.config", "load")),
    "the config --config names, while it is read": (
        [*IMPORT_ARGV["table"], "--config", "conf/trace.toml"], ("poisson_trace.config", "load")),
    "a folder and --config, while the config is read": (
        [*IMPORT_ARGV["folder in the tool's place"], "--config", "conf/trace.toml"], ("poisson_trace.config", "load")),
}

COMMANDS = ("poisson-trace import", "poisson-trace-import")


def _stop(*args: object, **kwargs: object) -> Any:
    raise KeyboardInterrupt


def _stopped(tmp: Path, monkeypatch: pytest.MonkeyPatch, argv: list[str], command: str, at: tuple[str, str]) -> Any:
    work = workspace(tmp)
    module, name = at
    monkeypatch.setattr(importlib.import_module(module), name, _stop)
    if command == "poisson-trace import":
        return cli(work, ["import", *argv])
    return cli_import(work, argv)


@pytest.mark.parametrize("command", COMMANDS)
@pytest.mark.parametrize("step", list(STEPS))
def test_stopped_under_json_before_the_command_line_is_parsed_prints_the_stop_document(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, step: str, command: str
) -> None:
    words, at = STEPS[step]
    ran = _stopped(tmp_path, monkeypatch, [*words, "--json"], command, at)
    assert ran.code == 130, ran.text
    held = json.loads(ran.out)
    assert list(held) == STOP_KEYS, ran.out
    assert held["schema"] == SCHEMA and held["verdict"] == "stopped", held
    assert isinstance(held["sentence"], str) and held["sentence"], held
    assert "Traceback" not in ran.text and "KeyboardInterrupt" not in ran.text


@pytest.mark.parametrize("command", COMMANDS)
@pytest.mark.parametrize("step", list(STEPS))
def test_stopped_without_json_prints_one_plain_line(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, step: str, command: str
) -> None:
    words, at = STEPS[step]
    ran = _stopped(tmp_path, monkeypatch, list(words), command, at)
    assert ran.code == 130, ran.text
    lines = ran.out.splitlines()
    assert len(lines) == 1 and lines[0].startswith(PLAIN_STOP), ran.out
    assert "{" not in ran.out and "Traceback" not in ran.text
