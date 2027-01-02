"""A store's path longer than the header has room for is cut in its middle.

The header's right edge names the store the app was opened on. A path longer than the room the
screen's title leaves ran under the title and lost its own end, the folder's name among it. It is
cut in the middle with ``…``, so the title, the path's start and its end all stand.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from app_support import SNAP, Resize, drive
from setup_support import config_of, outcome_runs, scratch_home, work  # noqa: F401

LONG = "a-rather-long-folder-name-for-the-results-of-the-nightly-evaluation-of-the-order-desk-agent"


@pytest.mark.parametrize("width", [80, 100, 120])
@pytest.mark.parametrize(("keys", "title"), [([], "home"), (["r"], "runs"), (["f"], "fix-check")])
def test_the_header_keeps_the_title_and_both_ends_of_the_path(tmp_path: Path, keys: list[str], title: str, width: int) -> None:
    folder = work(tmp_path)
    store = f"{LONG}/and-one-more-folder/store"
    outcome_runs(folder / store, [["ok", "unsolved"], ["ok", "ok"]])
    header = drive(folder, [*keys, SNAP], size=(width, 24), store=store).grids[-1].rows[0].rstrip()
    assert len(header) == width, header
    assert header.startswith(f"poisson-trace · {title}  a-rather-long"), header
    assert "…" in header and header.endswith("/store"), header


def test_a_path_that_fits_is_whole(tmp_path: Path) -> None:
    folder = work(tmp_path)
    outcome_runs(folder / "results/store", [["ok", "unsolved"], ["ok", "ok"]])
    header = drive(folder, ["r", SNAP], size=(80, 24), store="results/store").grids[-1].rows[0].rstrip()
    assert header.startswith("poisson-trace · runs") and header.endswith("  results/store") and "…" not in header, header


def test_a_wider_window_shows_more_of_the_path(tmp_path: Path) -> None:
    """The cut is the window's, not the app's: at 160 columns the same path is whole."""
    folder = work(tmp_path)
    store = f"{LONG}/store"
    outcome_runs(folder / store, [["ok", "unsolved"], ["ok", "ok"]])
    narrow, wide = drive(folder, ["r", SNAP, Resize(160, 24), SNAP], size=(80, 24), store=store).grids
    assert "…" in narrow.rows[0] and store not in narrow.rows[0], narrow.rows[0]
    assert wide.rows[0].rstrip().endswith(f" {store}"), wide.rows[0]
