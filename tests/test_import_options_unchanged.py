"""An import leaves the options it was given as they were.

``prepare`` turns a store's name into its path and reads the config's field mappings into the
options, for the import that follows. It does so on a copy: a caller that imports twice with the
same options gives the second import what it gave the first.
"""

from __future__ import annotations

import argparse
from pathlib import Path
from types import SimpleNamespace


def test_the_options_given_are_left_as_they_were(tmp_path: Path) -> None:
    from poisson_trace.ingest.importing import prepare

    given = argparse.Namespace(tool="otel", store="mine", run="r", files=["x"])
    settings = SimpleNamespace(names_from="target", signals={"model": "llm.name"}, rules=(), budgets=None,
                               store=str(tmp_path / "default"), named={"mine": str(tmp_path / "named")},
                               shown="trace.toml", flags=lambda: [])
    before = dict(vars(given))
    ns = prepare(given, settings)[0]
    assert vars(given) == before
    assert (ns.store, ns.signals, ns.run) == (str(tmp_path / "named"), {"model": "llm.name"}, "r")
