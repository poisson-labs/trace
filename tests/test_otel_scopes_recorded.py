"""``import otel`` records an instrumentation scope only when it is named and holds a span.

The summary and ``--json`` list the scopes a file's spans came from. A scope with no name was listed
as an empty text, or as its version alone, and a scope with no span was listed too."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from otel_support import CASE_KEY, EPOCH, MS, OUTCOME_KEY, RUN, STARTED, batch, imported, otel_argv, request, sid, span, tid, write_jsonl


def _scopes(tmp_path: Path, scope: dict[str, Any], *beside: dict[str, Any]) -> list[str]:
    payload = request(batch([span(tid(1), sid(1, 1), "run_case", EPOCH, EPOCH + 9 * MS, attrs={CASE_KEY: "c01", OUTCOME_KEY: "fail"})],
                            {"service.name": "app"}))
    held = payload["resourceSpans"][0]["scopeSpans"]
    held[0]["scope"] = scope
    held.extend(beside)
    argv = otel_argv(write_jsonl(tmp_path / "t.jsonl", payload), tmp_path / "st", RUN, "--failed", "fail", outcome=f"attr:{OUTCOME_KEY}")
    found: list[str] = imported([*argv, "--started", STARTED])["declared"]["scopes"]
    return found


@pytest.mark.parametrize(("scope", "want"), [
    ({"name": "lib", "version": "1.0"}, ["lib 1.0"]),
    ({"name": "lib"}, ["lib"]),
    ({}, []),
    ({"name": ""}, []),
    ({"name": "  ", "version": "1.0"}, []),
    ({"version": "1.0"}, []),
])
def test_a_scope_is_recorded_when_it_is_named(tmp_path: Path, scope: dict[str, Any], want: list[str]) -> None:
    assert _scopes(tmp_path, scope) == want


@pytest.mark.parametrize("empty", [{"spans": []}, {}])
def test_a_scope_that_holds_no_span_is_not_recorded(tmp_path: Path, empty: dict[str, Any]) -> None:
    assert _scopes(tmp_path, {"name": "lib", "version": "1.0"}, {"scope": {"name": "idle", "version": "2"}, **empty}) == ["lib 1.0"]
