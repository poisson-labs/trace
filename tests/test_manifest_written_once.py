"""An import names its writer when it creates the run, and never writes the manifest after the run
is complete.

Prove's artifact format lets a writer change a run's own ``manifest.json`` only while that run is
still going. An import creates the run with its ``produced_by`` (what made it: Trace's version, the
files it was read from, the tool, the reader and the import's options), appends its rows and marks
it complete; Prove's own writes of the manifest carry the key over, and nothing writes the manifest
after it is marked complete.

So a Ctrl-C at any point after the run's folder exists leaves a run that names its writer: Prove
keeps the run it was given, partial (or complete, when the stop comes after it was marked so), and
the import does not remove it. What the import prints and the manifest's bytes are as before.

Every import here is a real one, of a committed fixture, into a store Prove writes; a stop is a
``KeyboardInterrupt`` raised in process, as a Ctrl-C reaches the import.
"""

from __future__ import annotations

import json
import os
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from poisson_prove.store import Store
from run_record_support import (
    PRODUCED_BY_KEYS, READERS, TOOL, check_log, events, manifest_json, ok, stored_rows, trace_version,
)
from signals_support import run_import

from poisson_trace import saved

KEY = "junit-a"


def _argv(root: Path, *more: str) -> list[str]:
    _, argv = READERS[KEY]
    return [*argv(root, "r"), *more]


def _snapshot(path: Path) -> tuple[int, int, bytes]:
    """The file as it stands: which file it is, when it was last written, and its bytes."""
    st = os.stat(path)
    return st.st_ino, st.st_mtime_ns, path.read_bytes()


def _expected_produced_by(data: dict[str, Any]) -> dict[str, Any]:
    """The ``produced_by`` an import records, from what it printed with ``--json``."""
    return {
        "version": trace_version(),
        "from": [{"name": f["name"], "sha256": f["sha256"]} for f in data["files"]],
        "tool": TOOL,
        "reader": data["tool"],
        "options": data["declared"],
    }


def _full_import(tmp_path: Path) -> tuple[Path, dict[str, Any]]:
    root = tmp_path / "whole" / "store"
    data = json.loads(ok(run_import(_argv(root, "--json"))).out)
    return root, data


# ---------- a whole import ----------


def test_the_run_is_created_naming_its_writer(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    created: list[dict[str, Any]] = []
    real = Store.create_run

    def create_run(self: Store, manifest: Any, **kwargs: Any) -> None:
        real(self, manifest, **kwargs)
        created.append(manifest_json(self._root, manifest.run_id))

    monkeypatch.setattr(Store, "create_run", create_run)
    root = tmp_path / "store"
    data = json.loads(ok(run_import(_argv(root, "--json"))).out)
    (first,) = created
    assert first["status"] == "partial"
    assert first.get("produced_by") == _expected_produced_by(data), sorted(first)
    assert manifest_json(root, "r")["produced_by"] == first["produced_by"]


def test_the_manifest_is_not_written_after_the_run_is_complete(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    held: list[tuple[int, int, bytes]] = []
    real = Store.mark_complete

    def mark_complete(self: Store, run_id: str) -> None:
        real(self, run_id)
        held.append(_snapshot(self._manifest_path(run_id)))

    monkeypatch.setattr(Store, "mark_complete", mark_complete)
    root = tmp_path / "store"
    data = json.loads(ok(run_import(_argv(root, "--json"))).out)
    (at_completion,) = held
    after = _snapshot(root / "r" / "manifest.json")
    assert after[0] == at_completion[0], "the manifest was replaced after the run was complete"
    assert after[1] == at_completion[1], "the manifest was written after the run was complete"
    assert after[2] == at_completion[2]
    doc = json.loads(after[2])
    assert doc["status"] == "complete"
    assert doc["produced_by"] == _expected_produced_by(data)


def test_the_manifest_holds_produced_by_once_with_its_bytes_as_before(tmp_path: Path) -> None:
    root, data = _full_import(tmp_path)
    text = (root / "r" / "manifest.json").read_text(encoding="utf-8")
    doc = json.loads(text)
    got = doc["produced_by"]
    assert set(got) == PRODUCED_BY_KEYS
    assert got == _expected_produced_by(data)
    # as Prove writes a manifest, and as the import wrote it before: Prove's record, the key
    # beside it, sorted, two spaces, one closing line break
    record = Store(root).manifest("r").to_dict()
    assert {k: v for k, v in doc.items() if k != "produced_by"} == record
    assert text == json.dumps({**record, "produced_by": got}, indent=2, sort_keys=True) + "\n"
    assert not [p.name for p in (root / "r").iterdir() if p.name.endswith(".tmp")]


# ---------- a Ctrl-C after the run's folder exists ----------


def _stop(*_: Any, **__: Any) -> Any:
    raise KeyboardInterrupt


def _stop_after_complete(self: Store, run_id: str) -> None:
    _REAL_MARK_COMPLETE(self, run_id)
    raise KeyboardInterrupt


_REAL_MARK_COMPLETE = Store.mark_complete

#: Each point after the run's folder exists where a Ctrl-C can reach the import: what to stop,
#: and the status the run is left with.
STOPS: dict[str, tuple[Callable[[pytest.MonkeyPatch], None], str]] = {
    "while the store descriptor is written": (
        lambda mp: mp.setattr(saved, "write_store_descriptor", _stop), "partial"),
    "while the rows are appended": (lambda mp: mp.setattr(Store, "append", _stop), "partial"),
    "while the run is marked complete": (
        lambda mp: mp.setattr(Store, "mark_complete", _stop), "partial"),
    "just after the run is marked complete": (
        lambda mp: mp.setattr(Store, "mark_complete", _stop_after_complete), "complete"),
}


@pytest.mark.parametrize("where", list(STOPS))
def test_a_ctrl_c_leaves_a_run_that_names_its_writer(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, where: str) -> None:
    _, whole = _full_import(tmp_path)
    stop, status = STOPS[where]
    stop(monkeypatch)
    root = tmp_path / "stopped" / "store"
    result = run_import(_argv(root))
    assert result.code == 130, result.out + result.err
    # Prove keeps the run it was given, and the import leaves it
    doc = manifest_json(root, "r")
    assert doc["status"] == status
    assert doc.get("produced_by") == _expected_produced_by(whole), sorted(doc)
    assert not [p.name for p in (root / "r").iterdir() if p.name.endswith(".tmp")]


@pytest.mark.parametrize("where", ["while the rows are appended", "while the run is marked complete"])
def test_a_ctrl_c_still_ends_the_log_interrupted_with_what_prove_holds(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, where: str) -> None:
    stop, _ = STOPS[where]
    stop(monkeypatch)
    root = tmp_path / "store"
    result = run_import(_argv(root))
    assert result.code == 130, result.out + result.err
    log = events(root, "r")
    by = check_log(log, "r", log[0]["detail"]["rows"], ending="interrupted")
    held = stored_rows(root, "r")
    assert by["interrupted"]["detail"] == {"kept": held, "status": "partial"}
