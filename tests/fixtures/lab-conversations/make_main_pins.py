"""Takes the pins of what main reads and prints on the lab conversations fixture and the older
stores, for ``tests/test_lab_conversations.py``: run on main (the commit ``MAIN`` names), from the
repository's root, with the package installed with its development extra and this folder and
``tests/lab_conversations_support.py`` copied in::

    python tests/fixtures/lab-conversations/make_main_pins.py

It writes ``tests/fixtures/lab-conversations/main-pins.json``, holding:

- ``plain``: ``where`` of run ``lc-plain`` and ``compare`` of it with ``lc-plain-b``, which hold no simulated customer, no
  handoff and no naming attribute (``lab_conversations_support.PLAIN``): each one's exit code and
  the SHA-256 of its stdout and its stderr, the folder's path written ``<WORK>``, the installed
  Prove's version as ``pin_support.as_pinned`` writes it and Trace's own written ``<TRACE>``.
- ``kinds``: each row's failure kind as ``read_rows`` gives it, by ``HASH:REPLICATE``, for each
  run of ``lab_conversations_support.KIND_STORES`` and each run of the Prove 0.1.3 store.
- ``taxonomy``: ``taxonomy_sha256`` of the three configs ``taxonomy_configs`` names.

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

from api_support import PROVE_013, cli  # noqa: E402
from conftest import FIXTURES  # noqa: E402
from lab_conversations_support import KIND_STORES, PINS, PLAIN, digest, fresh, kinds_of, taxonomy_configs  # noqa: E402

MAIN = "f125f8a"
REPO = TESTS.parent


def main() -> None:
    head = subprocess.run(["git", "rev-parse", "--short=7", "HEAD"], cwd=REPO, capture_output=True, text=True, check=True).stdout.strip()
    assert head == MAIN, f"take the pins on main {MAIN}, not {head}"
    dirty = subprocess.run(["git", "status", "--porcelain", "--untracked-files=no"], cwd=REPO, capture_output=True, text=True, check=True).stdout
    assert dirty == "", "take the pins on main's tree as committed"
    from poisson_trace.ingest.taxonomy import taxonomy_sha256

    pins: dict[str, object] = {"main": MAIN, "python": sys.version.split()[0]}
    plain = {}
    with tempfile.TemporaryDirectory() as tmp:
        work = fresh(Path(tmp))
        for label, argv in PLAIN.items():
            got = cli(work, argv)
            plain[label] = [got.code, digest(got.out, work), digest(got.err, work)]
    pins["plain"] = plain
    kinds = {}
    for label, folder, run_id, failed in KIND_STORES:
        kinds[label] = kinds_of(FIXTURES / folder, run_id, failed)
    for run_dir in sorted(p for p in PROVE_013.iterdir() if p.is_dir() and not p.name.startswith(".")):
        kinds[f"prove-0.1.3 {run_dir.name}"] = kinds_of(PROVE_013, run_dir.name, ("violated", "timeout"))
    pins["kinds"] = kinds
    pins["taxonomy"] = [taxonomy_sha256(rules, budgets, labels) for rules, budgets, labels in taxonomy_configs()]
    PINS.write_text(json.dumps(pins, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {PINS.relative_to(REPO)}", file=sys.stderr)


if __name__ == "__main__":
    main()
