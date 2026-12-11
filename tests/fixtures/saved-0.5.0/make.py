"""The verdicts poisson-trace 0.5.0 saved, kept so a later Trace can be held to reading them back.

Run with poisson-trace 0.5.0 and poisson-prove 0.4.0 installed from PyPI, in an environment of
their own, from the repository's root:

    python tests/fixtures/saved-0.5.0/make.py tests/fixtures/saved-0.5.0

It copies the committed Prove store ``tests/fixtures/prove-stores/prove-0.1.3`` into a temporary
folder, saves into it, as the command line does, ``where "agent after" --event violated --event
timeout --at 3 --out bw`` and ``compare "agent before" "agent after" --event violated --event
timeout --max-mde-hr 1.5 --out bc``, and writes what 0.5.0 put under the store's
``.poisson/artifacts/where/`` and ``.poisson/artifacts/compare/`` and its ``.poisson/store.json`` into
``store/`` under the folder named, in place of what is there. (The store's ``comparison/`` folder is
Prove's, committed with the store.) The clock Trace stamps a save with reads one fixed instant, so a second run
writes the same bytes. The pages a save also builds are left out: ``poisson-trace ui`` builds
them from the store.
"""

from __future__ import annotations

import contextlib
import io
import os
import shutil
import sys
import tempfile
from importlib.metadata import version
from pathlib import Path

HERE = Path(__file__).resolve().parent
STORE = HERE.parent / "prove-stores" / "prove-0.1.3"
#: The instant every save is stamped with: the day 0.5.0 was released.
NOW = "2026-12-10T00:00:00Z"
EV = ["--event", "violated", "--event", "timeout"]
CALLS = (
    ["where", "agent after", "--store", "store", *EV, "--at", "3", "--out", "bw", "--json"],
    ["compare", "agent before", "agent after", "--store", "store", *EV, "--max-mde-hr", "1.5",
     "--out", "bc", "--json"],
)


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        sys.exit("usage: make.py OUT")
    target = Path(argv[0]).resolve() / "store"
    if version("poisson-trace") != "0.5.0" or version("poisson-prove") != "0.4.0":
        sys.exit("needs poisson-trace 0.5.0 and poisson-prove 0.4.0, each from PyPI")
    from poisson_trace import cli, saved

    saved.utc_now = lambda: NOW  # type: ignore[assignment]
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        shutil.copytree(STORE, work / "store")
        here = Path.cwd()
        os.chdir(work)
        try:
            for argv in CALLS:
                out = io.StringIO()
                with contextlib.redirect_stdout(out):
                    code = cli.main(list(argv))
                if code != 0:
                    sys.exit(f"{argv[0]} exited {code}")
        finally:
            os.chdir(here)
        shutil.rmtree(target, ignore_errors=True)
        (target / ".poisson").mkdir(parents=True)
        for verb in ("where", "compare"):
            shutil.copytree(work / "store" / ".poisson" / "artifacts" / verb, target / ".poisson" / "artifacts" / verb)
        shutil.copy2(work / "store" / ".poisson" / "store.json", target / ".poisson" / "store.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
