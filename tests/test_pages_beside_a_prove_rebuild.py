"""Trace's pages are built whole while Prove rebuilds its own in the same store.

Prove's rebuild renames the whole of ``.poisson/ui/`` aside, puts a new tree in its place, moves
``ui/trace/`` across and deletes the old tree. Trace staged its pages inside ``ui/``, so a rebuild
between its first file and its last rename took the staging folder with it, and the command ended in
an error. It stages in ``.poisson/``, beside ``ui/``, and tries its last rename again where it met
Prove's. Neither tool lists a folder a build left there, and the next build sweeps it."""

from __future__ import annotations

import os
import shutil
from collections.abc import Callable
from pathlib import Path

import pytest
from poisson_prove.core import _views

from conftest import CS
from look_support import Ran, chdir, trace
from poisson_trace import core, pages


@pytest.fixture
def store(tmp_path: Path) -> Path:
    shutil.copytree(CS, tmp_path / "prove-runs")
    _views.build_pages(tmp_path / "prove-runs")
    assert _ui(tmp_path / "prove-runs").code == 0
    return tmp_path / "prove-runs"


def _ui(store: Path) -> Ran:
    with chdir(store.parent):
        return trace(["ui", "--store", store.name])


def _pages(store: Path) -> dict[str, bytes]:
    held = store / ".poisson" / "ui" / "trace"
    return {p.relative_to(held).as_posix(): p.read_bytes() for p in sorted(held.rglob("*")) if p.is_file()}


def _nothing_left(store: Path) -> None:
    base = store / ".poisson"
    assert not [p.name for folder in (base, base / "ui") for p in folder.iterdir() if p.name.startswith((".trace-", ".ui-"))]


def test_prove_rebuilds_while_the_pages_are_being_written(store: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    before, bundle = _pages(store), pages.bundle_files

    def rebuilt() -> dict[str, bytes]:
        _views.build_pages(store)
        return bundle()

    monkeypatch.setattr(pages, "bundle_files", rebuilt)
    ran = _ui(store)
    assert ran.code == 0, ran.text
    assert _pages(store) == before and (store / ".poisson" / "ui" / "index.html").is_file()
    _nothing_left(store)


def _at_the_rename(monkeypatch: pytest.MonkeyPatch, act: Callable[[], None]) -> list[str]:
    """``act`` runs just before the new pages are first renamed into place."""
    rename, met = os.replace, list[str]()

    def replace(source: os.PathLike[str], target: os.PathLike[str]) -> None:
        if Path(source).name.startswith(".trace-new-"):
            met.append(Path(target).as_posix())
            if len(met) == 1:
                act()
        rename(source, target)

    monkeypatch.setattr(core.os, "replace", replace)
    return met


def test_prove_rebuilds_just_before_the_last_rename(store: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    before = _pages(store)
    _at_the_rename(monkeypatch, lambda: (_views.build_pages(store), None)[1])
    ran = _ui(store)
    assert ran.code == 0, ran.text
    assert _pages(store) == before
    _nothing_left(store)


def test_the_last_rename_is_tried_again_while_prove_swaps_its_folder(store: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """For an instant of Prove's rebuild there is no ``ui/`` at all."""
    before, ui = _pages(store), store / ".poisson" / "ui"
    aside = store / ".poisson" / "ui-aside"
    met = _at_the_rename(monkeypatch, lambda: (os.rename(ui, aside), None)[1])
    monkeypatch.setattr(core.time, "sleep", lambda seconds: aside.exists() and os.rename(aside, ui))
    ran = _ui(store)
    assert ran.code == 0, ran.text
    assert len(met) == 2 and _pages(store) == before
    _nothing_left(store)


def test_the_earlier_pages_stand_when_the_new_ones_cannot_go_in(store: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    before = _pages(store)

    def refused() -> None:
        raise PermissionError(13, "Permission denied")

    _at_the_rename(monkeypatch, refused)
    assert _ui(store).code == 1
    assert _pages(store) == before
    _nothing_left(store)


def test_a_folder_a_build_left_is_no_run_and_is_swept(store: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    left = store / ".poisson" / ".trace-new-999999999-abc"
    left.mkdir()
    (left / "index.html").write_text("left", encoding="utf-8")
    listed = trace(["runs", "--store", str(store), "--json"]).json()["runs"]
    assert len(listed) == len([p for p in CS.iterdir() if (p / "manifest.json").is_file()])
    _views.build_pages(store)
    assert left.is_dir(), "Prove's rebuild leaves what is not its own"
    assert _ui(store).code == 0
    _nothing_left(store)
