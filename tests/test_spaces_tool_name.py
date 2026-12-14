"""A tool span whose name is only spaces names no tool, as a blank one does.

Prove stores ``record("tool", "  ")`` with the name as given, and its ``from_otel`` keeps such a
name too. A name of only spaces carries no name, so both of Trace's readers read it as blank:

- the Prove store reader names the call ``tool``, as it names a call with a blank name;
- ``import otel`` names the call ``tool`` and stores the span with a blank name, so a store it
  wrote is read back the same way;
- the step is ``unnamed`` under ``--by step`` through either reader, as a blank name's is.

A name with spaces around letters is a name, kept as before: its digest, the same through both
readers. A blank name is unchanged: ``tool``.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from conftest import compare, run_cli, where
from test_blank_tool_name import EVENTS, call_names, otel_raw, recorded, stored, two_runs

SPACES = ("  ", " ", "\t ")
AROUND = "  look up  "
#: ``AROUND`` as both readers have written it since the names were digested.
AROUND_DIGEST = "sha256:702dd4e69749adbf"


# ---------- the Prove store reader ----------


@pytest.mark.parametrize("name", SPACES)
def test_prove_stores_the_name_as_given(tmp_path: Path, name: str) -> None:
    from poisson_trace.ingest.rows import is_handoff, tool_name

    root = two_runs(tmp_path / "st", lambda failed: recorded(name, failed=failed))
    (span,) = stored(root, "a")
    assert span["kind"] == "tool" and span["name"] == name
    assert not is_handoff(span)
    assert tool_name(span) is None


@pytest.mark.parametrize("name", SPACES)
def test_a_call_of_only_spaces_is_named_tool_from_a_prove_store(tmp_path: Path, name: str) -> None:
    from poisson_trace.ingest.prove import read_rows

    root = two_runs(tmp_path / "st", lambda failed: recorded(name, failed=failed))
    assert call_names(root, "a") == [["tool"]] * 6
    for r in read_rows(root, "b", EVENTS):
        status = "error" if r.result == "fail" else "ok"
        assert [(c.name, c.status) for c in r.tool_calls or ()] == [("tool", status)]


@pytest.mark.parametrize("name", SPACES)
def test_the_step_of_only_spaces_is_unnamed_from_a_prove_store(tmp_path: Path, name: str) -> None:
    root = two_runs(tmp_path / "st", lambda failed: recorded(name, failed=failed))
    found = where(root, "a", EVENTS, "--by", "step", "--json")
    assert found.code == 0, found.text
    assert [c["cause"] for c in found.json()["causes"]] == ["unnamed"]
    result = compare(root, "a", "b", EVENTS, 2.0, "--by", "step", "--json")
    assert result.code == 0, result.text
    assert [c["cause"] for c in result.json()["per_cause"]] == ["unnamed"]


def test_a_name_with_spaces_around_letters_is_kept_from_a_prove_store(tmp_path: Path) -> None:
    root = two_runs(tmp_path / "st", lambda failed: recorded(AROUND, failed=failed))
    assert call_names(root, "a") == [[AROUND_DIGEST]] * 6
    found = where(root, "a", EVENTS, "--by", "step", "--json")
    assert found.code == 0, found.text
    assert [c["cause"] for c in found.json()["causes"]] == [AROUND_DIGEST]


def test_a_blank_name_is_still_tool_from_a_prove_store(tmp_path: Path) -> None:
    root = two_runs(tmp_path / "st", lambda failed: recorded("", failed=failed))
    assert call_names(root, "a") == [["tool"]] * 6


# ---------- import otel ----------


def _otel(tmp_path: Path, name: str | None) -> Path:
    """Four OpenInference ``TOOL`` spans named ``name`` (no name at all for None), with no tool
    attribute, imported by ``import otel`` as run ``spans``; the store."""
    raw = []
    for i in range(4):
        span = otel_raw(f"d00000000000000{i}", failed=i % 2 == 0, trace_id=f"{i + 1:032x}", at=i * 10_000)
        if name is not None:
            span["name"] = name
        raw.append(span)
    otlp = tmp_path / "spans.json"
    otlp.write_text(json.dumps({"resourceSpans": [{
        "resource": {"attributes": []},
        "scopeSpans": [{"scope": {"name": "agent"}, "spans": raw}],
    }]}))
    root = tmp_path / "otel"
    result = run_cli([
        "import", "otel", str(otlp), "--store", str(root), "--run", "spans",
        "--episode-from", "trace", "--case-from", "none", "--outcome-from", "status",
    ])
    assert result.code == 0, result.text
    return root


def _imported_calls(root: Path) -> tuple[list[str], list[str], list[str]]:
    """The tool calls' names as ``import otel`` recorded them in each row's signals record, as
    the Prove store reader reads them back, and the stored spans' names."""
    from poisson_prove.store import Store

    from poisson_trace.ingest.prove import read_rows

    frame = Store(root).read("spans", meta=True, trace="envelope")
    recorded_names = [c["name"] for meta in frame["meta"] for c in meta["trace_signals"]["tool_calls"]]
    read_back = [c.name for r in read_rows(root, "spans", ("missed",)) for c in r.tool_calls or ()]
    spans = [s["name"] for t in frame["trace"] for s in t["spans"]]
    return recorded_names, read_back, spans


@pytest.mark.parametrize("name", SPACES)
def test_a_call_of_only_spaces_is_named_tool_by_import_otel(tmp_path: Path, name: str) -> None:
    recorded_names, read_back, spans = _imported_calls(_otel(tmp_path, name))
    assert recorded_names == ["tool"] * 4
    assert read_back == ["tool"] * 4
    assert spans == [""] * 4


@pytest.mark.parametrize("name", SPACES)
def test_the_step_of_only_spaces_is_unnamed_by_import_otel(tmp_path: Path, name: str) -> None:
    root = _otel(tmp_path, name)
    found = where(root, "spans", ("missed",), "--by", "step", "--json")
    assert found.code == 0, found.text
    assert [c["cause"] for c in found.json()["causes"]] == ["unnamed"]


def test_a_name_with_spaces_around_letters_is_kept_by_import_otel(tmp_path: Path) -> None:
    root = _otel(tmp_path, AROUND)
    assert _imported_calls(root) == ([AROUND_DIGEST] * 4, [AROUND_DIGEST] * 4, [AROUND_DIGEST] * 4)
    found = where(root, "spans", ("missed",), "--by", "step", "--json")
    assert found.code == 0, found.text
    assert [c["cause"] for c in found.json()["causes"]] == [AROUND_DIGEST]


@pytest.mark.parametrize("name", ["", None])
def test_a_blank_name_is_still_tool_by_import_otel(tmp_path: Path, name: Any) -> None:
    assert _imported_calls(_otel(tmp_path, name)) == (["tool"] * 4, ["tool"] * 4, [""] * 4)


# ---------- the two readers agree ----------


@pytest.mark.parametrize("name", [*SPACES, AROUND, ""])
def test_the_two_readers_name_the_same_call_alike(tmp_path: Path, name: str) -> None:
    from_prove = {n for row in call_names(two_runs(tmp_path / "st", lambda failed: recorded(name, failed=failed)), "a") for n in row}
    recorded_names, read_back, _ = _imported_calls(_otel(tmp_path, name))
    assert from_prove == set(recorded_names) == set(read_back)
