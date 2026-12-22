"""A verdict saved from a Prove run whose input holds a lone surrogate.

A Prove run's input (its condition, ``{"case": "\\ud800abc"}`` as Prove's store writes it) can hold
half of a surrogate pair. ``--json`` prints such text as JSON escapes it, ``"\\ud800abc"``. Saving
the verdict wrote the result as UTF-8 text with the surrogate itself, which has no UTF-8 bytes, so
``fix-check --save`` and ``changes --save`` ended in an unexpected failure. The saved files now
write it as ``--json`` does, and the ids taken over a condition are digests of the bytes the
surrogate would be written as; every condition and file that can be encoded is as it was."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest
from look_support import trace
from poisson_prove.store import EpisodeRecord, RunManifest, Store, config_hash

from poisson_trace import saved

LONE = ["\ud800abc", "abc\udbff", "\ud800", "a\udc00b"]
VERBS = {
    "fix-check": ["--inputs", "all", "--max-mde", "0.9"],
    "changes": [],
}


def _write(root: Path, run: str, case: str) -> None:
    store = Store(root)
    store.create_run(RunManifest(run_id=run, target_id="agent", t_unit="steps", run_salt="t",
                                 axis_types={"case": "categorical"}, backend="test", environment={},
                                 created_at="2026-09-05T18:54:07Z"))
    config = {"case": case}
    store.append(run, [
        EpisodeRecord(run_id=run, config_hash=config_hash(config), config=config, seed=i, replicate_index=i,
                      outcome="solved" if i < 3 else "unsolved", t=1.0, horizon=1.0, confidence=None,
                      meta={}, error=None, wall_time=1.0, backend_meta={})
        for i in range(6)
    ])
    store.mark_complete(run)


def _lone_texts(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value] if any(0xD800 <= ord(c) <= 0xDFFF for c in value) else []
    if isinstance(value, dict):
        return [t for k, v in value.items() for t in _lone_texts(k) + _lone_texts(v)]
    if isinstance(value, list):
        return [t for v in value for t in _lone_texts(v)]
    return []


@pytest.mark.parametrize("case", LONE, ids=ascii)
@pytest.mark.parametrize("verb", list(VERBS))
def test_a_verdict_on_such_an_input_is_saved(tmp_path: Path, verb: str, case: str) -> None:
    store = tmp_path / "s"
    for run in ("a", "b"):
        _write(store, run, case)
    ran = trace([verb, "a", "b", "--store", store, "--event", "unsolved", *VERBS[verb], "--save", "--json"])
    assert ran.code == 0, ran.text
    assert "UnicodeEncodeError" not in ran.text and "unexpected failure" not in ran.text
    printed = ran.json()
    folder = store / printed["saved"]
    for path in folder.rglob("*"):
        if path.is_file() and path.suffix in (".json", ".md", ".svg", ".csv", ".txt"):
            path.read_bytes().decode("utf-8")  # every saved text is UTF-8
    result = (folder / "result.json").read_text(encoding="utf-8")
    assert json.dumps(case)[1:-1] in result  # written as --json writes it: "\ud800abc"
    held = json.loads(result)
    assert case in _lone_texts(held)
    assert _lone_texts(held) == _lone_texts({k: v for k, v in printed.items() if k in held})
    # the report as the printed one spells it, and the store's pages, rebuilt by the save
    assert json.dumps(case)[1:-1] in (folder / "report.md").read_text(encoding="utf-8")
    pages = [path for path in (store / ".poisson" / "ui").rglob("*.html")]
    assert pages
    assert any(json.dumps(case)[1:-1] in path.read_bytes().decode("utf-8") for path in pages)


@pytest.mark.parametrize("case", LONE, ids=ascii)
def test_the_ids_of_such_a_condition_are_digests_of_its_surrogatepass_bytes(case: str) -> None:
    condition = {"case": case}
    text = saved.canonical(condition)
    assert saved.condition_hash(condition) == hashlib.sha256(text.encode("utf-8", "surrogatepass")).hexdigest()[:16]
    assert saved.artifact_id("fix-check", {"a": condition}, {}) != saved.artifact_id("fix-check", {"a": {"case": "x"}}, {})


@pytest.mark.parametrize("condition", [{"case": "c1"}, {"case": "naïve 名前"}, {"case": "line\nbreak", "n": 3}, {}])
def test_every_condition_that_can_be_encoded_keeps_its_id(condition: Any) -> None:
    text = saved.canonical(condition)
    assert saved.condition_hash(condition) == hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


@pytest.mark.parametrize("value", [{"case": "c1", "n": 1.5}, ["naïve", "名前", "\u2028", "line\nbreak", "\x00"], {"k": None}])
def test_a_document_that_can_be_encoded_is_written_as_it_was(value: Any) -> None:
    assert saved.document(value) == json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n"


@pytest.mark.parametrize("case", LONE, ids=ascii)
def test_a_document_holding_one_is_utf_8_and_reads_back_the_same(case: str) -> None:
    value = {"config": {"case": case, case: [case]}}
    written = saved.document(value)
    written.encode("utf-8")
    assert json.loads(written) == value
