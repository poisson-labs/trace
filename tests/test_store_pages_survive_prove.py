"""Trace's pages in a store outlast Prove's own dashboard there.

``poisson-trace ui`` and ``--save`` write Trace's pages into ``.poisson/ui/trace/``, inside the
folder Prove builds its dashboard in. A Prove before 0.7.4 replaced that folder whole whenever it
built the dashboard, and Trace's pages went with it; Prove 0.7.4 names ``ui/trace/`` as kept.
Prove builds the dashboard in two ways, and the pages are the same files, byte for byte, after
each: ``poisson-prove ui``, and the refresh a ``sweep`` into the store does when the store has a
dashboard. The sweep is of Prove's own keyless mock agent.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from conftest import CS
from look_support import chdir, trace

SWEEP = """target_id = "mock-agent"
t_unit = "tool_calls"
replicates = 8

[axes.task_id]
type = "categorical"
values = ["search", "refund"]
"""


def _prove(folder: Path, *argv: str) -> None:
    env = {k: v for k, v in os.environ.items() if k != "POISSON_PROVE_STORE"}
    ran = subprocess.run(
        [sys.executable, "-m", "poisson_prove", *argv], cwd=folder, env=env, capture_output=True, text=True, timeout=300
    )
    assert ran.returncode == 0, ran.stdout + ran.stderr


def _held(ui: Path) -> dict[str, bytes]:
    pages = ui / "trace"
    return {p.relative_to(pages).as_posix(): p.read_bytes() for p in sorted(pages.rglob("*")) if p.is_file()}


@pytest.fixture
def store(tmp_path: Path) -> Path:
    shutil.copytree(CS, tmp_path / "prove-runs")
    with chdir(tmp_path):
        built = trace(["ui", "--store", "prove-runs"])
    assert built.code == 0, built.text
    return tmp_path / "prove-runs"


def test_the_pages_survive_poisson_prove_ui(store: Path) -> None:
    ui = store / ".poisson" / "ui"
    before = _held(ui)
    assert "index.html" in before
    _prove(store.parent, "ui", "--store", "prove-runs")
    assert (ui / "index.html").is_file(), "Prove built its dashboard"
    assert _held(ui) == before


def test_the_pages_survive_the_refresh_a_sweep_does(store: Path) -> None:
    ui = store / ".poisson" / "ui"
    before = _held(ui)
    (store.parent / "sweep.toml").write_text(SWEEP, encoding="utf-8")
    _prove(store.parent, "sweep", "sweep.toml", "--target", "poisson_prove.examples.mock_agent:rollout",
           "--name", "swept beside the pages", "--max-mde", "0.9", "--yes", "--store", "prove-runs")
    assert "swept beside the pages" in (ui / "index.html").read_text(encoding="utf-8"), "the sweep refreshed the dashboard"
    assert _held(ui) == before
