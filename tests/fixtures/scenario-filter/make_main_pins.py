"""Takes the pins of what main prints and saves without ``--scenario``, for the scenario filter
tests (``tests/test_scenario_filter.py``): run on main (the commit ``MAIN`` names), from the
repository's root, with the package installed with its development extra::

    python tests/fixtures/scenario-filter/make_main_pins.py

It writes ``tests/fixtures/scenario-filter/main-pins.json``, holding:

- ``lab``: the two unfiltered readings a caller makes of a whole run and of two whole runs,
  ``where RUN --json --by step --store S`` and ``compare A B --json --by step --store S``, run on
  the fixture's ``M`` and ``M2`` by their run ids from a folder whose ``trace.toml`` names the
  failure and the hazard-ratio ceiling: each step's exit code and the SHA-256 of its stdout and its stderr, the workspace's
  path written ``<WORK>`` and the installed Prove's version written as ``pin_support.as_pinned``
  writes it.
- ``settings``: for each save and bundle case of ``test_api_unchanged.py``, the settings of every
  ``artifact.json`` of Trace's the case leaves, by its path in the workspace with the id written ``<ID>``.
- ``charts``: the SHA-256 of the charts an unfiltered reading of the fixture draws, the Prove
  version written as the pins': the ``--svg`` file of ``where M``, the saved ``charts/curve.svg`` of ``where M`` and the saved
  ``charts/curves.svg`` and ``charts/hazard-ratio.svg`` of ``compare M M2``.

It refuses to run when the checkout is not main's tree as committed.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

TESTS = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(TESTS))

from api_support import cli  # noqa: E402
from scenario_filter_support import CHARTS, LAB, SAVING, artifact_settings, chart_digest, chart_path, digest, fresh  # noqa: E402
from test_api_unchanged import run_case  # noqa: E402

MAIN = "1548adb"
REPO = TESTS.parent
PINS = Path(__file__).resolve().parent / "main-pins.json"


def lab_pins(tmp: Path) -> dict[str, list[object]]:
    work = fresh(tmp)
    out: dict[str, list[object]] = {}
    for label, argv in LAB.items():
        got = cli(work / "lab", argv)
        out[label] = [got.code, digest(got.out, work), digest(got.err, work)]
    return out


def main() -> None:
    head = subprocess.run(["git", "rev-parse", "--short=7", "HEAD"], cwd=REPO, capture_output=True, text=True, check=True).stdout.strip()
    assert head == MAIN, f"take the pins on main {MAIN}, not {head}"
    dirty = subprocess.run(["git", "status", "--porcelain", "--untracked-files=no"], cwd=REPO, capture_output=True, text=True, check=True).stdout
    assert dirty == "", "take the pins on main's tree as committed"
    pins: dict[str, object] = {"main": MAIN, "python": sys.version.split()[0]}
    with tempfile.TemporaryDirectory() as tmp:
        pins["lab"] = lab_pins(Path(tmp))
    settings = {}
    for label in SAVING:
        with tempfile.TemporaryDirectory() as tmp:
            _got, work = run_case(Path(tmp), label)
            settings[label] = artifact_settings(work)
        print(label, file=sys.stderr)
    pins["settings"] = settings
    charts = {}
    for label, (argv, written) in CHARTS.items():
        with tempfile.TemporaryDirectory() as tmp:
            work = fresh(Path(tmp))
            got = cli(work, argv)
            assert got.code == 0, got.text
            charts[label] = chart_digest(chart_path(work, written))
    pins["charts"] = charts
    PINS.write_text(json.dumps(pins, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {PINS.relative_to(REPO)}", file=sys.stderr)


if __name__ == "__main__":
    main()
