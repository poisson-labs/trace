"""Takes the pins of what main reads on the older stores and writes on an import, for
``tests/test_reader_follow_up_rules.py``: run on main (the commit ``MAIN`` names) with this folder
and ``tests/reader_follow_up_support.py`` beside it, from the repository's root, with the package
installed with its development extra::

    python tests/fixtures/reader-follow-up/make_main_pins.py

It writes ``tests/fixtures/reader-follow-up/main-pins.json``, holding:

- ``counted``: for each run of ``reader_follow_up_support.PINNED_STORES``, its rows.
- ``rows``: for each such run, each row's failure kind, error type and error span kind as
  ``read_rows`` gives them, by ``HASH:REPLICATE``, every outcome word the run carries but the pass
  words read as a failure; a row with none of the three is left out.
- ``row_fields``: the names of a row's fields.
- ``record``: the keys of an imported record's ``meta``, of its ``poisson.trace-signals/1``
  record, and of the import's block of the run's manifest, on an import of
  ``otlp/limit-interior.jsonl``.

It refuses to run when the package's source is not main's as committed.
"""

from __future__ import annotations

import dataclasses
import json
import subprocess
import sys
import tempfile
from pathlib import Path

TESTS = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(TESTS))

from reader_follow_up_support import (  # noqa: E402
    PINNED_STORES,
    PINS,
    imported,
    read_fields,
    runs_of,
)

MAIN = "63fd9fc"
REPO = TESTS.parent


def main() -> None:
    changed = subprocess.run(["git", "diff", "--name-only", MAIN, "--", "src"], cwd=REPO,
                             capture_output=True, text=True, check=True).stdout
    assert changed == "", f"take the pins on main {MAIN}'s source, not with {changed.split()}"
    from poisson_trace.ingest.rows import Row

    pins: dict[str, object] = {"main": MAIN, "python": sys.version.split()[0]}
    rows, counted = {}, {}
    for folder in PINNED_STORES:
        for run in runs_of(folder):
            read = read_fields(folder, run)
            counted[f"{folder} {run}"] = len(read)
            rows[f"{folder} {run}"] = {key: held for key, held in read.items() if held != [None, None, None]}
    pins["counted"] = counted
    pins["rows"] = rows
    pins["row_fields"] = sorted(f.name for f in dataclasses.fields(Row))
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        imported(work, "limit-interior.jsonl", "pin")
        from poisson_trace.ingest.writer import stored

        frame = stored(work / "imp", "pin")
        meta = frame.to_dict("records")[0]["meta"]
        manifest = json.loads(next((work / "imp").glob("pin/manifest.json")).read_text(encoding="utf-8"))
        pins["record"] = {
            "meta": sorted(meta),
            "trace_signals": list(meta["trace_signals"]),
            "import": sorted(manifest["environment"]["import"]),
        }
    PINS.write_text(json.dumps(pins, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {PINS.relative_to(REPO)}", file=sys.stderr)


if __name__ == "__main__":
    main()
