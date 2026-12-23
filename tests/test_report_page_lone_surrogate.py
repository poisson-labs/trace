"""The HTML report of a verdict on an input that holds a lone surrogate.

A bundle's ``report.md`` writes half of a surrogate pair as its escape, ``\\ud800``, and
``result.json`` holds the character. ``handover --check`` compared the report's first line with the
character itself, so it refused a bundle whose verdict line names such an input, and ``report DIR``
with it; where the line names no input, the page held the character and could not be written. The
page now spells it as ``report.md`` does, and the check compares like with like."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from look_support import trace
from poisson_prove.store import EpisodeRecord, RunManifest, Store, config_hash

import poisson_trace.api as api

LONE = ["\ud800abc", "abc\udbff", "\ud800", "a\udc00b"]
VERBS: dict[str, list[str]] = {"fix-check": ["--inputs", "all", "--max-mde", "0.9"], "changes": []}


def _write(store: Path, run: str, cases: dict[str, str]) -> None:
    held = Store(store)
    held.create_run(RunManifest(run_id=run, target_id="agent", t_unit="steps", run_salt="t",
                                axis_types={"case": "categorical"}, backend="test", environment={},
                                created_at="2026-09-05T18:54:07Z"))
    held.append(run, [
        EpisodeRecord(run_id=run, config_hash=config_hash({"case": case}), config={"case": case}, seed=i,
                      replicate_index=i, outcome=outcome, t=1.0, horizon=1.0, confidence=None, meta={}, error=None,
                      wall_time=1.0, backend_meta={})
        for case, outcome in cases.items() for i in range(10)
    ])
    held.mark_complete(run)


@pytest.fixture
def store(request: pytest.FixtureRequest, tmp_path: Path) -> Path:
    case = getattr(request, "param", LONE[0])
    _write(tmp_path / "s", "good", {case: "solved", "x": "solved"})
    _write(tmp_path / "s", "bad", {case: "unsolved", "x": "solved"})
    return tmp_path / "s"


def _spelt(case: str) -> str:
    return json.dumps(case)[1:-1]


def _bundle(store: Path, verb: str) -> Path:
    out = store.parent / f"bundle-{verb}"
    ran = trace([verb, "good", "bad", "--store", store, "--event", "unsolved", *VERBS[verb], "--out", out])
    assert ran.code == 0, ran.text
    return out


@pytest.mark.parametrize("verb", list(VERBS))
@pytest.mark.parametrize("store,case", [(case, case) for case in LONE], indirect=["store"], ids=ascii)
def test_the_bundle_is_checked_and_its_page_written(store: Path, case: str, verb: str) -> None:
    out = _bundle(store, verb)
    checked = trace(["handover", "--check", out])
    assert checked.code == 0, checked.text
    for more in ([], ["--force"]):
        ran = trace(["report", out, *more])
        assert ran.code == 0, ran.text
        page = (out / "report.html").read_bytes().decode("utf-8")
        assert _spelt(case) in page
        checked = trace(["handover", "--check", out])
        assert checked.code == 0, checked.text


def test_one_of_the_verdict_lines_names_the_input(store: Path) -> None:
    # what makes the check above more than a page's writing: the line itself holds the character
    result = json.loads((_bundle(store, "changes") / "result.json").read_text(encoding="utf-8"))
    assert LONE[0] in result["sentence"]


@pytest.mark.parametrize("verb", list(VERBS))
def test_to_html_is_the_page_report_writes(store: Path, verb: str) -> None:
    call: Any = {"fix-check": api.fix_check, "changes": api.changes}[verb]
    more = {"inputs": "all", "max_mde": 0.9} if verb == "fix-check" else {}
    text = call(str(store), "good", "bad", event=["unsolved"], **more).to_html()
    assert _spelt(LONE[0]) in text
    text.encode("utf-8")
    out = _bundle(store, verb)
    assert trace(["report", out]).code == 0
    assert (out / "report.html").read_bytes() == text.encode("utf-8")


def test_the_page_is_known_as_the_one_trace_writes(store: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from poisson_trace import commands

    shown: list[str] = []
    monkeypatch.setattr(commands, "show_page", shown.append)
    out = _bundle(store, "changes")
    assert trace(["report", out]).code == 0
    ran = trace(["report", out, "--open"])
    assert (ran.code, ran.err) == (0, "") and len(shown) == 1, ran.text


@pytest.mark.parametrize("name,line", [
    ("report.md", "report.md's first line is not the verdict line result.json promises"),
    ("report.html", "report.html's first heading is not the verdict line result.json promises"),
])
def test_a_line_that_is_not_the_verdict_s_is_still_refused(store: Path, name: str, line: str) -> None:
    out = _bundle(store, "changes")
    assert trace(["report", out]).code == 0
    page = out / name
    text = page.read_text(encoding="utf-8")
    assert _spelt(LONE[0]) in text
    page.write_text(text.replace("\\ud800abc", "\\ud801abc"), encoding="utf-8")
    _relisted(out, name)
    ran = trace(["handover", "--check", out])
    assert ran.code == 4 and line in ran.text, ran.text


def _relisted(out: Path, name: str) -> None:
    """The bundle's lists brought to the file's new bytes, so that the check reaches its words."""
    import hashlib

    data = (out / name).read_bytes()
    for listing in ("artifact.json", "handover.json"):
        path = out / listing
        doc = json.loads(path.read_text(encoding="utf-8"))
        _set(doc, name, hashlib.sha256(data).hexdigest(), len(data))
        path.write_text(json.dumps(doc, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
        if listing == "artifact.json":
            data_of = path.read_bytes()
            hand = out / "handover.json"
            held = json.loads(hand.read_text(encoding="utf-8"))
            _set(held, "artifact.json", hashlib.sha256(data_of).hexdigest(), len(data_of))
            hand.write_text(json.dumps(held, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")


def _set(value: Any, name: str, digest: str, size: int) -> None:
    if isinstance(value, dict):
        if name in (value.get("name"), value.get("path")):
            value.update({k: v for k, v in (("sha256", digest), ("bytes", size)) if k in value})
        for held in value.values():
            _set(held, name, digest, size)
    elif isinstance(value, list):
        for held in value:
            _set(held, name, digest, size)
