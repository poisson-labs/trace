"""An import refused once it has begun to write leaves the store as it found it.

A refused command exits 1 with nothing written (``docs/commands.md``, exit codes). An import can
be refused after Prove has made the run's folder: Prove's ``create_run`` makes the folder and then
writes the run's manifest, and the disk can fill in between; the store's descriptor, the rows and
the closing manifest come after it. Each such refusal takes back what the import made: the run's
folder, the store's ``.poisson`` folder and its descriptor where the import made them, the
descriptor as it was where the import added itself to it, and the store's folder itself, with any
folder above it, where the import made them. The next import of the same name is then written.

An import stopped with Ctrl-C is not refused: it keeps the run it began, with a log that says so
(``test_import_stopped_before_its_rows.py``).
"""

from __future__ import annotations

import errno
import json
import os
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from poisson_prove.store import Store
from run_record_support import READERS
from signals_support import run_import

from poisson_trace import saved

FULL = os.strerror(errno.ENOSPC)


def _argv(root: Path, run: str = "r") -> list[str]:
    _, argv = READERS["junit-a"]
    return argv(root, run)


def _full(*_: Any, **__: Any) -> Any:
    raise OSError(errno.ENOSPC, FULL)


#: Each write after the run's folder is made that can fail, and the words of its refusal.
FAILS: dict[str, tuple[Callable[[pytest.MonkeyPatch], None], str]] = {
    "Prove's manifest, after the run's folder": (
        lambda mp: mp.setattr(Store, "_write_manifest", _full), "nothing was written"),
    "the store's descriptor": (
        lambda mp: mp.setattr(saved, "_write_descriptor_file", _full), "nothing was written"),
    "the rows": (lambda mp: mp.setattr(Store, "append", _full), "nothing was kept"),
    "the run marked complete": (lambda mp: mp.setattr(Store, "mark_complete", _full), "nothing was kept"),
}


def _older_store(root: Path) -> None:
    """A store holding a run another import wrote, whose descriptor names an older Trace only,
    so that the next import adds itself to it."""
    assert run_import(_argv(root, "other")).code == 0
    path = saved.descriptor_path(root)
    doc = json.loads(path.read_text(encoding="utf-8"))
    for writer in doc["writers"]:
        writer["version"] = "0.1.0"
    path.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")


#: The store as the import finds it.
STORES: dict[str, Callable[[Path], None]] = {
    "no folder, nor the one above it": lambda root: None,
    "an empty folder": lambda root: root.mkdir(parents=True),
    "a store an older Trace wrote": _older_store,
}


def _tree(top: Path) -> dict[str, bytes | None]:
    """Every folder and file under ``top``, a file with its bytes."""
    return {str(p.relative_to(top)): (p.read_bytes() if p.is_file() else None) for p in top.rglob("*")}


@pytest.mark.parametrize("store", list(STORES))
@pytest.mark.parametrize("fails", list(FAILS))
def test_ri_1_a_refused_import_leaves_the_store_as_it_was(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fails: str, store: str) -> None:
    root = tmp_path / "above" / "store"
    STORES[store](root)
    before = _tree(tmp_path)
    with monkeypatch.context() as mp:
        patch, said = FAILS[fails]
        patch(mp)
        result = run_import(_argv(root))
    assert result.code == 1, result.out + result.err
    assert FULL in result.err and said in result.err, result.err
    assert _tree(tmp_path) == before, sorted(set(_tree(tmp_path)) ^ set(before))


@pytest.mark.parametrize("fails", list(FAILS))
def test_ri_2_the_same_import_is_then_written(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fails: str) -> None:
    root = tmp_path / "store"
    with monkeypatch.context() as mp:
        FAILS[fails][0](mp)
        assert run_import(_argv(root)).code == 1
    result = run_import(_argv(root))
    assert result.code == 0, result.out + result.err
    assert (root / "r" / "manifest.json").is_file()
