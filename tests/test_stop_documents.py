"""DH.1 to DH.4: what Ctrl-C prints, under ``--json`` and without it.

Under ``--json`` a verb stopped by Ctrl-C prints one document and exits 130: ``schema``, the id
its own completed document carries; ``verdict`` ``stopped``; ``sentence``; ``next``; in that
order and no other key. Nothing was read or computed, so the document holds no ``prove`` and no
``trace``. Without ``--json`` the stop is one line on stdout.

The interrupt is raised in-process, through the command line's ``main``, by replacing one
function the verb calls with one that raises ``KeyboardInterrupt``. ``STOPS`` names that
function for each verb. Each completed call and each interrupted call runs in a copy of the
suite's workspace of its own (``api_support.workspace``), on the same words.

- **DH.1** ``fix-check … --json``, stopped from ``paired.none_failed``: exit 130, one document,
  exactly ``schema``, ``verdict``, ``sentence``, ``next`` in that order, the schema
  ``poisson-trace.fix-check/2`` and the verdict ``stopped``.
- **DH.2** The same for ``changes``, stopped from ``core._changes_block``:
  ``poisson-trace.changes/2``.
- **DH.3** For each of the nine verbs that print a ``--json`` document, the stop document's
  ``schema`` equals the ``schema`` of that verb's completed document. Every verb whose parser
  takes ``--json`` is in ``STOPS``, ``import`` through its own command.
- **DH.4** Plain Ctrl-C is unchanged: one line ``stopped  interrupted…`` on stdout, exit 130, no
  JSON.
- **DH.8** (its stop clause) No stop document has a ``trace`` key, nor a ``prove`` key.

Lane: PR (each call reads the committed Prove 0.1.3 store through Prove).
"""

from __future__ import annotations

import importlib
import json
from pathlib import Path
from typing import Any

import pytest
from api_support import IMPORT_ARGV, VERBS_ARGV, cli, cli_import, cli_parsers, workspace
from look_support import Ran

#: The keys of a stop document, in their order.
STOP_KEYS = ["schema", "verdict", "sentence", "next"]

#: Each verb that prints a ``--json`` document: its words (``--json`` added below), the command
#: it runs through, and the one function its command calls, by module and name, that the
#: interrupt is raised from.
STOPS: dict[str, tuple[list[str], str, tuple[str, str]]] = {
    "where": (VERBS_ARGV["where"], "trace", ("poisson_trace.api", "where")),
    "compare": (VERBS_ARGV["compare"], "trace", ("poisson_trace.api", "compare")),
    "runs": (VERBS_ARGV["runs"], "trace", ("poisson_trace.api", "runs")),
    "fix-check": (VERBS_ARGV["fix-check"], "trace", ("poisson_trace.api", "fix_check")),
    "changes": (VERBS_ARGV["changes"], "trace", ("poisson_trace.api", "changes")),
    "doctor": (["doctor", "--config", "conf/trace.toml"], "trace", ("poisson_trace.commands", "doctor")),
    "init": (["init", "--yes", "--store", "store", "--event", "violated", "--event", "timeout"], "trace",
             ("poisson_trace.commands", "init")),
    "ui": (["ui", "--store", "store"], "trace", ("poisson_trace.api", "build_pages")),
    "import": (IMPORT_ARGV["table"], "import", ("poisson_trace.api", "import_run")),
}


def _stop(*args: object, **kwargs: object) -> Any:
    raise KeyboardInterrupt


def _run(work: Path, argv: list[str], command: str) -> Ran:
    return (cli_import if command == "import" else cli)(work, argv)


def _stopped(tmp: Path, monkeypatch: pytest.MonkeyPatch, argv: list[str], command: str,
             at: tuple[str, str]) -> Ran:
    work = workspace(tmp, "stopped")
    module, name = at
    monkeypatch.setattr(importlib.import_module(module), name, _stop)
    return _run(work, argv, command)


def _one_document(ran: Ran) -> dict[str, Any]:
    """The one JSON document stdout holds, and nothing else."""
    assert ran.code == 130, ran.text
    held = json.loads(ran.out)
    assert isinstance(held, dict), ran.out
    assert "Traceback" not in ran.text and "KeyboardInterrupt" not in ran.text
    return held


def _is_stop_document(held: dict[str, Any], schema: str) -> None:
    assert list(held) == STOP_KEYS, list(held)
    assert held["schema"] == schema, held
    assert held["verdict"] == "stopped", held
    assert isinstance(held["sentence"], str) and held["sentence"], held


def test_dh_1_fix_check_stopped_under_json_prints_its_own_schema(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    ran = _stopped(tmp_path, monkeypatch, [*VERBS_ARGV["fix-check"], "--json"], "trace",
                   ("poisson_trace.paired", "none_failed"))
    _is_stop_document(_one_document(ran), "poisson-trace.fix-check/2")


def test_dh_2_changes_stopped_under_json_prints_its_own_schema(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    ran = _stopped(tmp_path, monkeypatch, [*VERBS_ARGV["changes"], "--json"], "trace",
                   ("poisson_trace.core", "_changes_block"))
    _is_stop_document(_one_document(ran), "poisson-trace.changes/2")


@pytest.mark.parametrize("verb", list(STOPS))
def test_dh_3_a_stop_document_carries_the_schema_of_the_verbs_own_document(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, verb: str
) -> None:
    words, command, at = STOPS[verb]
    argv = [*words, "--json"]
    done = _run(workspace(tmp_path, "done"), argv, command)
    assert done.code == 0, done.text
    completed = json.loads(done.out)
    assert list(completed)[0] == "schema", list(completed)[:3]
    held = _one_document(_stopped(tmp_path, monkeypatch, argv, command, at))
    _is_stop_document(held, completed["schema"])


def test_dh_3_every_verb_that_takes_json_has_a_stop_entry() -> None:
    _top, verbs = cli_parsers()
    with_json = {verb for verb, parser in verbs.items()
                 if any("--json" in action.option_strings for action in parser._actions)}
    assert with_json | {"import"} == set(STOPS), sorted(with_json ^ (set(STOPS) - {"import"}))


@pytest.mark.parametrize("verb", list(STOPS))
def test_dh_8_no_stop_document_carries_trace_or_prove(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, verb: str) -> None:
    words, command, at = STOPS[verb]
    held = _one_document(_stopped(tmp_path, monkeypatch, [*words, "--json"], command, at))
    assert "trace" not in held and "prove" not in held, list(held)


#: The plain stop: the verdict word, two spaces, and the sentence, which starts so.
PLAIN_STOP = "stopped  interrupted"

#: Plain verbs stopped as DH.1 to DH.3 stop them under ``--json``.
PLAIN: dict[str, tuple[list[str], tuple[str, str]]] = {
    "where": (VERBS_ARGV["where"], ("poisson_trace.api", "where")),
    "fix-check": (VERBS_ARGV["fix-check"], ("poisson_trace.paired", "none_failed")),
    "changes": (VERBS_ARGV["changes"], ("poisson_trace.core", "_changes_block")),
}


@pytest.mark.parametrize("verb", list(PLAIN))
def test_dh_4_plain_ctrl_c_prints_one_line_and_no_json(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, verb: str) -> None:
    words, at = PLAIN[verb]
    ran = _stopped(tmp_path, monkeypatch, list(words), "trace", at)
    assert ran.code == 130, ran.text
    lines = ran.out.splitlines()
    assert len(lines) == 1 and lines[0].startswith(PLAIN_STOP), ran.out
    assert "{" not in ran.out and "schema" not in ran.text, ran.text
    assert "Traceback" not in ran.text
