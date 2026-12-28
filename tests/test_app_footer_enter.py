"""The app's footer names Return only where it opens something."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from app_support import NAV_KEYS, app_world, copy_world, drive
from setup_support import scratch_home, work  # noqa: F401


@pytest.fixture(scope="module")
def world(tmp_path_factory: Any) -> Path:
    return app_world(tmp_path_factory)


def _footer(rows: list[str]) -> str:
    return [row for row in rows if row.strip()][-1]


@pytest.mark.parametrize("width", [120, 80])
@pytest.mark.parametrize("keys", [[], ["down"]])
def test_a_command_s_row_says_to_copy_it_and_not_to_press_return(tmp_path: Path, width: int, keys: list[str]) -> None:
    folder = work(tmp_path)
    rows = drive(folder, keys, size=(width, 24)).last.rows
    assert " ".join(_footer(rows).split()) == "↑↓ move y copy the command, to run after q ? help q quit"
    assert drive(folder, [*keys, "enter"], size=(width, 24)).last.rows == rows


@pytest.mark.parametrize("place", ["home", "runs", "run", "imports", "could not say"])
def test_return_is_named_exactly_where_it_opens_something(world: Path, tmp_path: Path, place: str) -> None:
    folder = copy_world(world, tmp_path)
    rows = drive(folder, NAV_KEYS[place]).last.rows
    pressed = drive(folder, [*NAV_KEYS[place], "enter"])
    opened = pressed.last.rows != rows or bool(pressed.fakes.opened)
    assert ("enter" in _footer(rows)) is opened, _footer(rows)


def test_a_link_in_focus_brings_return_back(world: Path, tmp_path: Path) -> None:
    folder = copy_world(world, tmp_path)
    rows, linked = (drive(folder, [*NAV_KEYS["run"], *keys]).last.rows for keys in ([], ["tab"]))
    assert "enter" not in _footer(rows) and "enter open" in _footer(linked)
