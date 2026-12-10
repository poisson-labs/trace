"""Make ``old-import/``: ``otlp/old.jsonl`` imported by poisson-trace 0.4.0, whose built-in rules
are ``poisson.trace-taxonomy/1``, and kept as it was written, so the tests can read a run whose
kinds and digest were decided by the rules before the turn-limit rule::

    python tests/fixtures/reader-follow-up/make_old_import.py

Run from the repository's root with poisson-trace 0.4.0 installed (the package at the commit
``MAIN`` names, its development extra installed) and ``make.py``'s files in place. It refuses
any other rule set. The import's run is ``rf-old``; its two conversations read ``crash`` (an
errored handoff the conversation went on past) and ``unclassified_error`` (the agent's turn
limit said only in a status message).
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

MAIN = "63fd9fc"
HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
SOURCE = HERE / "otlp" / "old.jsonl"
DEST = HERE / "old-import"
ARGV = [
    "otel", str(SOURCE.relative_to(REPO)), "--store", str(DEST.relative_to(REPO)), "--run", "rf-old",
    "--episode-from", "attr:poisson_prove.episode", "--case-from", "attr:case.id",
    "--outcome-from", "attr:eval.outcome", "--failed", "app_error", "--failed", "unresolved",
]


def main() -> None:
    from poisson_trace.ingest.taxonomy import SCHEMA

    if SCHEMA != "poisson.trace-taxonomy/1":
        sys.exit(f"the installed Trace's rules are {SCHEMA}; this recipe needs "
                 f"poisson.trace-taxonomy/1, the rules at {MAIN}")
    if DEST.exists():
        shutil.rmtree(DEST)
    done = subprocess.run([sys.executable, "-m", "poisson_trace.ingest.cli", *ARGV], cwd=REPO,
                          capture_output=True, text=True)
    if done.returncode != 0:
        sys.exit(done.stderr)
    print(f"made {DEST.relative_to(REPO)}", file=sys.stderr)


if __name__ == "__main__":
    main()
