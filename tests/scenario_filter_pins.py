"""The public keys under ``scenario`` of each document ``tests/test_scenario_filter_promise.py``
reads with ``--scenario``, by ``test_json_promise.public_keys``: what ``where/1`` and
``compare/1`` promise of the key. A removed or renamed key is one the module finds missing here;
an added key is not pinned and passes. These change only with the schema number they are listed
under.
"""

from __future__ import annotations

#: Each document's schema id.
SCHEMA: dict[str, str] = {
    "where": "poisson-trace.where/1",
    "compare": "poisson-trace.compare/1",
}

#: Each document's public keys under ``/scenario``, the containers included.
KEYS: dict[str, tuple[str, ...]] = {
    "where": (
        "/scenario",
        "/scenario/name",
        "/scenario/rows",
        "/scenario/run_rows",
    ),
    "compare": (
        "/scenario",
        "/scenario/a",
        "/scenario/a/rows",
        "/scenario/a/run_rows",
        "/scenario/b",
        "/scenario/b/rows",
        "/scenario/b/run_rows",
        "/scenario/name",
    ),
}
