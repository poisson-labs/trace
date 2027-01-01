"""A store's earlier pages stay where a rebuild of them stops, whatever stops it and when.

The last step of a build moves the earlier pages aside and the new ones in. Ctrl-C between the two
moves left the store with no pages: the earlier ones stood beside ``ui/`` under a name nothing reads,
and the next build deleted them as a dead build's leavings before it had pages of its own."""

from __future__ import annotations

import os
import shutil
from pathlib import Path

import pytest

from poisson_trace import core, pages
from test_pages_beside_a_prove_rebuild import _nothing_left, _pages, _ui, store

__all__ = ["store"]
DEAD = ".trace-old-999999999"


def _stop_at(monkeypatch: pytest.MonkeyPatch, move: str, *, done: bool, error: BaseException) -> list[str]:
    """``error`` is raised at the first move of a folder whose name starts ``move``, before it or once it is done."""
    rename, met = os.replace, list[str]()

    def replace(source: os.PathLike[str], target: os.PathLike[str]) -> None:
        first = Path(source).name.startswith(move) and not met
        if first:
            met.append(Path(source).name)
        if not first or done:
            rename(source, target)
        if first:
            raise error

    monkeypatch.setattr(core.os, "replace", replace)
    return met


@pytest.mark.parametrize("error", [KeyboardInterrupt(), MemoryError(), PermissionError(13, "Permission denied")],
                         ids=["Ctrl-C", "no memory", "not permitted"])
@pytest.mark.parametrize("done", [False, True], ids=["before it", "after it"])
@pytest.mark.parametrize("move", ["trace", ".trace-new-"], ids=["the earlier pages' move", "the new pages' move"])
def test_a_build_stopped_at_either_move_leaves_pages(store: Path, monkeypatch: pytest.MonkeyPatch, move: str, done: bool,
                                                     error: BaseException) -> None:
    before = _pages(store)
    met = _stop_at(monkeypatch, move, done=done, error=error)
    ran = _ui(store)
    assert met and ran.code != 0, ran.text
    assert before and _pages(store) == before
    _nothing_left(store)


def _died_between_the_moves(store: Path) -> None:
    (store / ".poisson" / "ui" / "trace").rename(store / ".poisson" / DEAD)


def test_the_pages_a_dead_build_set_aside_go_back_before_the_next_one_builds(store: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A build that was killed puts nothing back. The next one does, and may itself fail."""
    before = _pages(store)
    _died_between_the_moves(store)

    def stopped() -> dict[str, bytes]:
        raise KeyboardInterrupt

    monkeypatch.setattr(pages, "bundle_files", stopped)
    assert _ui(store).code == 130
    assert _pages(store) == before
    _nothing_left(store)


def test_the_newest_of_two_is_the_one_put_back(store: Path) -> None:
    ui = store / ".poisson" / "ui"
    newest = _pages(store)
    shutil.copytree(ui / "trace", ui / ".trace-old-999999998")
    (ui / ".trace-old-999999998" / "index.html").write_text("older", encoding="utf-8")
    os.utime(ui / ".trace-old-999999998", (1, 1))
    _died_between_the_moves(store)
    core._clean_dead_page_builds(store / ".poisson", ui)
    assert _pages(store) == newest
    _nothing_left(store)


def test_pages_that_stand_are_not_replaced_by_a_dead_build_s(store: Path) -> None:
    before = _pages(store)
    aside = store / ".poisson" / DEAD
    aside.mkdir()
    (aside / "index.html").write_text("older", encoding="utf-8")
    core._clean_dead_page_builds(store / ".poisson", store / ".poisson" / "ui")
    assert _pages(store) == before
    _nothing_left(store)
