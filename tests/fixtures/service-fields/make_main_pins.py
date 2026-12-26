"""Takes the pins of what main prints and stores before an import records a service or a memory
call (``service_fields_support.pinned``), for ``tests/test_service_fields_*.py``: run on a checkout
whose package is main's (``src/`` as the commit ``service_fields_support.MAIN`` has it), from the
repository's root, with the package installed with its development extra::

    python tests/fixtures/service-fields/make_main_pins.py

It writes ``tests/fixtures/service-fields/main-pins.json``:

- ``import``: of every committed capture, and of one export of every other reader, the digests of
  the import's summary as printed and as JSON; ``left out``, the summary's count of attribute keys
  left out;
- ``conversation``: of every capture, the digest of what ``conversation`` prints of each of its
  conversations; ``counted``, the digest of what its rows count of their steps and calls;
- ``refused``: the refusals of files that hold two versions, whole;
- ``memory``: of the planted run of memory calls, what its rows count, each span's kind, and what
  the verbs print; ``store-0.6.0``, what they print of the store 0.6.0 wrote.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

TESTS = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(TESTS))

from pin_support import installed  # noqa: E402
from service_fields_support import MAIN, PINS, pinned  # noqa: E402


def main() -> None:
    import poisson_trace

    repo = TESTS.parent
    assert Path(poisson_trace.__file__).resolve().is_relative_to(repo / "src"), "take the pins with this checkout's package"
    moved = subprocess.run(["git", "diff", "--name-only", MAIN, "--", "src"], cwd=repo, capture_output=True, text=True, check=True).stdout
    assert moved == "", f"take the pins with main's package: src/ differs from {MAIN} in {moved.split()}"
    with tempfile.TemporaryDirectory() as tmp:
        held = pinned(Path(tmp).resolve())
    head = {"main": MAIN, "python": sys.version.split()[0], "prove": installed()}
    PINS.write_text(json.dumps({**head, **held}, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
