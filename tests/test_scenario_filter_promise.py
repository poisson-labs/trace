"""SF.22: the promise ``tests/test_json_promise.py`` holds, for the keys under ``scenario``:
within one schema number none of them is renamed or removed, and keys are only added. Without
``--scenario`` no public key is under ``scenario``.

Each case is a document of the scenario filter fixture's runs ``M`` and ``M2``
(``scenario_filter_support``), printed with ``--json`` or written as a bundle's
``result.json``, with and without ``--timings`` and ``--timings-of``. Its public keys under
``/scenario``, found by the promise test's own ``public_keys``, are held to those pinned in
``scenario_filter_pins``. The rest of each document is the promise test's to hold.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from scenario_filter_pins import KEYS, SCHEMA
from scenario_filter_support import COMPLAINT, bundled, compare_argv, doc, fresh, pair_of, result_of, where_argv
from test_json_promise import public_keys

GOLD = {"scenario": COMPLAINT, "tier": "gold"}


def _argv(verb: str, *extra: str) -> list[str]:
    return where_argv("M", *extra) if verb == "where" else compare_argv("M", "M2", *extra)


#: Each case: its verb, the words after the runs (``{pair}`` a placed conversation of the
#: scenario) and whether its document is the bundle's ``result.json``.
CASES: dict[str, tuple[str, tuple[str, ...], bool]] = {
    f"{verb} {label} {form}": (verb, extra, form == "--out")
    for verb in ("where", "compare")
    for label, extra in (("plain", ()), ("--timings", ("--timings",)), ("--timings-of", ("--timings-of", "{pair}")))
    for form in ("--json", "--out")
}


def _document(tmp: Path, case: str, scenario: bool) -> Any:
    verb, extra, out = CASES[case]
    config, replicate = GOLD, 0
    words = [pair_of("M", config, replicate) if w == "{pair}" else w for w in extra]
    if scenario:
        words += ["--scenario", COMPLAINT]
    argv = _argv(verb, *words)
    if out:
        return result_of(bundled(fresh(tmp), argv))
    return doc(argv)


def _under(document: Any) -> frozenset[str]:
    return frozenset(k for k in public_keys(document) if k.split("/")[1] == "scenario")


def test_sf_22_every_document_is_pinned() -> None:
    assert sorted(SCHEMA) == sorted(KEYS) == ["compare", "where"]


@pytest.mark.parametrize("case", list(CASES))
def test_sf_22_every_pinned_key_under_scenario_is_there(tmp_path: Path, case: str) -> None:
    verb = CASES[case][0]
    held = _document(tmp_path, case, scenario=True)
    assert held["schema"] == SCHEMA[verb]
    gone = sorted(frozenset(KEYS[verb]) - _under(held))
    assert not gone, f"{case}: {held['schema']} no longer holds these public keys: {gone}"


@pytest.mark.parametrize("case", list(CASES))
def test_sf_22_without_scenario_no_key_is_under_it(tmp_path: Path, case: str) -> None:
    held = _document(tmp_path, case, scenario=False)
    assert _under(held) == frozenset(), json.dumps(sorted(_under(held)))
