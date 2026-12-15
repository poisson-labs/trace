"""An import stopped by Ctrl-C once its run's folder is there, and before any row is in it, leaves a
run whose log says it was interrupted.

``events.jsonl`` is the log of an import, and one stopped with Ctrl-C ends with ``interrupted`` in
place of ``finished`` (``docs/handover.md``, "Beside an imported run"). Between the moment Prove
makes the run's folder and the first row, the import writes the run's manifest and the store's
descriptor; a stop during either is one the log has to hold, as it holds a stop while the rows are
written (``test_run_record_events.py``, ``test_manifest_written_once.py``).

Every import here is a real one, of a committed fixture, into a store Prove writes; a stop is a
``KeyboardInterrupt`` raised in process, as a Ctrl-C reaches the import."""

from __future__ import annotations

import errno
import os
import shutil
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from poisson_prove.store import Store
from run_record_support import READERS, check_finished, check_log, descriptor_file, events, manifest_json, ok
from signals_support import run_import

from poisson_trace import saved


def _argv(root: Path) -> list[str]:
    _, argv = READERS["junit-a"]
    return argv(root, "r")


def _stop(*_: Any, **__: Any) -> Any:
    raise KeyboardInterrupt


_REAL_CREATE_RUN = Store.create_run
_REAL_DESCRIBE = saved.write_store_descriptor


def _stop_once_created(self: Store, manifest: Any, **kwargs: Any) -> None:
    _REAL_CREATE_RUN(self, manifest, **kwargs)
    raise KeyboardInterrupt


def _stop_once_described(root: Path) -> None:
    _REAL_DESCRIBE(root)
    raise KeyboardInterrupt


#: Each point between the run's folder and its first row where a Ctrl-C can reach the import.
STOPS: dict[str, Callable[[pytest.MonkeyPatch], None]] = {
    "before the run's manifest is written": lambda mp: mp.setattr(Store, "_write_manifest", _stop),
    "just after the run is created": lambda mp: mp.setattr(Store, "create_run", _stop_once_created),
    "before the store descriptor is written": lambda mp: mp.setattr(saved, "write_store_descriptor", _stop),
    "while the store descriptor is written": lambda mp: mp.setattr(saved, "document", _stop),
    "just after the store descriptor is written": lambda mp: mp.setattr(
        saved, "write_store_descriptor", _stop_once_described),
}


@pytest.mark.parametrize("where", list(STOPS))
def test_a_ctrl_c_before_the_first_row_ends_the_log_interrupted(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, where: str) -> None:
    STOPS[where](monkeypatch)
    root = tmp_path / "store"
    result = run_import(_argv(root))
    assert result.code == 130, result.out + result.err
    assert "the run r is partial; remove its folder" in result.out, result.out
    log = events(root, "r")
    total = log[0]["detail"]["rows"]
    by = check_log(log, "r", total, ending="interrupted")
    assert by["interrupted"]["detail"] == {"kept": 0, "status": "partial"}
    assert by["progress"]["detail"] == {"done": 0, "kept": 0, "errored": 0, "total": total}
    assert not list(root.rglob("*.parquet"))
    assert not list((root / ".poisson").glob(".*.tmp")), "a half-written descriptor is left"


def test_the_log_is_there_before_the_store_descriptor_is_written(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """So that an import killed outright while it writes the descriptor leaves the run's log too."""
    root = tmp_path / "store"
    held: list[list[str]] = []

    def describe(store: Path) -> None:
        held.append([e["kind"] for e in events(root, "r")])
        _REAL_DESCRIBE(store)

    monkeypatch.setattr(saved, "write_store_descriptor", describe)
    ok(run_import(_argv(root)))
    (kinds,) = held
    assert kinds[:2] == ["planned", "started"], kinds


def test_the_store_takes_the_import_again_once_the_stopped_run_is_removed(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = tmp_path / "store"
    with monkeypatch.context() as mp:
        mp.setattr(saved, "write_store_descriptor", _stop)
        assert run_import(_argv(root)).code == 130
    # a run of that name is refused until its folder is removed, as the stop's line says
    assert run_import(_argv(root)).code == 1
    shutil.rmtree(root / "r")
    ok(run_import(_argv(root)))
    assert manifest_json(root, "r")["status"] == "complete"
    check_finished(root, "r", events(root, "r")[0]["detail"]["rows"])
    assert descriptor_file(root).is_file()


def test_a_ctrl_c_before_the_run_has_a_folder_writes_nothing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(Store, "create_run", _stop)
    root = tmp_path / "store"
    result = run_import(_argv(root))
    assert result.code == 130, result.out + result.err
    assert "nothing was written" in result.out, result.out
    assert not root.exists() or not list(root.iterdir())


@pytest.mark.parametrize(("error", "said"), [
    (saved.Unwritable("store.json is in a newer format"), "store.json is in a newer format"),
    (OSError(errno.ENOSPC, os.strerror(errno.ENOSPC)), os.strerror(errno.ENOSPC)),
], ids=["not Trace's to write", "no space left"])
def test_a_descriptor_that_cannot_be_written_leaves_no_run_and_no_log(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, error: Exception, said: str) -> None:
    def broken(root: Path) -> None:
        raise error

    monkeypatch.setattr(saved, "write_store_descriptor", broken)
    root = tmp_path / "store"
    result = run_import(_argv(root))
    assert result.code == 1, result.out + result.err
    assert said in result.err and "nothing was written" in result.err, result.err
    assert not (root / "r").exists()
