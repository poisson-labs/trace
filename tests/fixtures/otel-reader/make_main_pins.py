"""Takes the pins of what main prints for the three outputs the OpenTelemetry reader adds words of
its own to (``tests/otel_pins.py``), for ``tests/test_otel_unchanged.py``: run on a checkout
whose package is main's (``src/`` as the commit ``otel_pins.MAIN`` has it), from the repository's
root, with the package installed with its development extra and no OpenTelemetry reader in it::

    python tests/fixtures/otel-reader/make_main_pins.py

It writes ``tests/fixtures/otel-reader/main-pins.json``: for each of ``otel_pins.CHANGED``, each
step's exit code, stdout and stderr as text, the workspace's path written ``<ROOT>``.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

TESTS = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(TESTS))

from otel_pins import CHANGED, MAIN, PINS  # noqa: E402
from docs_pins import ran_case  # noqa: E402


def main() -> None:
    from importlib.util import find_spec

    repo = TESTS.parent
    assert find_spec("poisson_trace.ingest.otel") is None, "take the pins on main, with no OpenTelemetry reader in the install"
    moved = subprocess.run(["git", "diff", "--name-only", MAIN, "--", "src"], cwd=repo, capture_output=True, text=True, check=True).stdout
    assert moved == "", f"take the pins with main's package: src/ differs from {MAIN} in {moved.split()}"
    pins: dict[str, object] = {"main": MAIN, "python": sys.version.split()[0], "changed": {}}
    for label, (place, kind, steps) in CHANGED.items():
        with tempfile.TemporaryDirectory() as tmp:
            pins["changed"][label] = [list(step) for step in ran_case(Path(tmp), place, kind, steps)]  # type: ignore[index]
    PINS.parent.mkdir(parents=True, exist_ok=True)
    PINS.write_text(json.dumps(pins, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
