"""DH.8, DH.9, DH.30, DH.40 and DH.42: the ``trace`` key of ``where`` and ``compare``.

A ``where/1`` or ``compare/1`` document names the Trace that answered it, right after the Prove:
``"trace": {"version": V}``. It is an added key, so the schema number stays; a reader must take
a document without it, and a ``result.json`` saved by an earlier Trace keeps the bytes it was
saved with.

- **DH.8** Every completed ``where/1`` and ``compare/1`` document of the promise test's cases,
  as ``--json`` and as the ``result.json`` of a fresh ``--out``, carries ``trace`` immediately
  after ``prove``, equal to exactly ``{"version": V}``. V is the installed distribution's
  version, ``poisson_trace.__version__`` and the second word of ``--version``; in a
  ``result.json`` it is also ``versions.trace``. No ``fix-check/2`` or ``changes/2`` document
  has a ``trace`` key. (No stop document has one either: ``test_stop_documents.py``.)
  Lanes: PR and FL.
- **DH.9** Read back. A saved verdict's id carries Trace's major.minor version, so the read back
  is held with that version at 0.5. A copy of the workspace holds a ``where`` and a ``compare``
  verdict saved by poisson-trace 0.5.0 (``tests/fixtures/saved-0.5.0``, made with 0.5.0 from PyPI on the
  workspace's store, with its provenance in ``tests/fixtures/PROVENANCE.md``). The same
  ``where`` and ``compare`` with ``--out B --json``: exit 0; stdout's document carries
  ``trace`` as DH.8 holds it; ``B/result.json`` is byte for byte the committed one, with no
  ``trace`` key and ``versions.trace`` ``0.5.0``; the saved folder's files are unchanged and
  there is still exactly one folder under that verb's artifacts; ``handover --check B``,
  ``report B``, ``ui`` and ``api.load_bundle(B)`` end as they do on a bundle saved today.
  Lane: PR.
- **DH.30** The saved-verdict ids of this release are its own: each verdict 0.5.0 saved has, at
  0.5, the id its folder is named by, and at this version the id pinned by
  ``tests/test_steps_timings.py`` (TS-15) and ``tests/pages_support.py``. Saved again by this
  version, in the workspace that holds 0.5.0's, it is a second folder under that id, and
  0.5.0's files are unchanged. Lane: PR.
- **DH.40** ``pin_support.as_pinned`` takes out a ``trace`` member that holds exactly the
  installed Trace's version, and nothing else: with another value it stays where it is, a
  ``versions`` object's ``"trace": "<version>"`` is untouched, and a text with no ``trace``
  member is returned as it was. Lane: NP.
- **DH.42** ``api.where`` and ``api.compare`` results have a ``trace`` attribute equal to the
  document's ``trace``; ``api.fix_check`` and ``api.changes`` results have none.
  ``docs/python.md`` names ``trace`` among ``WhereResult``'s and ``CompareResult``'s keys.
  Lane: PR.
"""

from __future__ import annotations

import hashlib
import importlib.metadata
import json
import re
import shutil
from pathlib import Path
from typing import Any

import pytest
from api_support import VERBS_ARGV, api, attempt, call_for, cli, workspace
from conftest import FIXTURES
from pin_support import as_pinned
from test_json_promise import CASES, SCHEMA, document

#: The repository's root.
ROOT = FIXTURES.parent.parent

#: The Trace under test, as its installed distribution states it.
VERSION = importlib.metadata.version("poisson-trace")

#: The two documents that name the Trace that answered.
NAMED = ("poisson-trace.where/1", "poisson-trace.compare/1")
#: The two that do not.
UNNAMED = ("poisson-trace.fix-check/2", "poisson-trace.changes/2")

#: What poisson-trace 0.5.0 saved, and the folder each verdict is in.
SAVED = FIXTURES / "saved-0.5.0" / "store" / ".poisson"
SAVED_IDS = {"where": "c8fb4d225786c661", "compare": "3d82ac9e57f13bfd"}


def _cases(schemas: tuple[str, ...]) -> list[str]:
    return [case for case in CASES if SCHEMA[case] in schemas]


def _holds_trace(held: dict[str, Any]) -> None:
    keys = list(held)
    assert "trace" in keys, keys
    assert keys.index("trace") == keys.index("prove") + 1, keys
    assert held["trace"] == {"version": VERSION}, held["trace"]


def test_dh_8_the_version_named_is_the_installed_one() -> None:
    import poisson_trace
    from look_support import trace

    assert poisson_trace.__version__ == VERSION
    ran = trace(["--version"])
    assert ran.code == 0 and ran.out.split()[:2] == ["poisson-trace", VERSION], ran.out


@pytest.mark.parametrize("case", _cases(NAMED))
def test_dh_8_where_and_compare_name_the_trace_that_answered(tmp_path: Path, case: str) -> None:
    held = document(tmp_path, case)
    _holds_trace(held)
    if CASES[case][1]:
        assert held["versions"]["trace"] == held["trace"]["version"], held["versions"]


@pytest.mark.parametrize("case", _cases(UNNAMED))
def test_dh_8_fix_check_and_changes_name_no_trace(tmp_path: Path, case: str) -> None:
    assert "trace" not in document(tmp_path, case)


# ---------- DH.9 and DH.30: a verdict 0.5.0 saved, read back ----------


def _files(root: Path) -> dict[str, str]:
    return {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(root.rglob("*")) if p.is_file()}


def _with_saved(tmp: Path, name: str) -> Path:
    """A copy of the workspace whose store holds what 0.5.0 saved there."""
    work = workspace(tmp, name)
    held = work / "store" / ".poisson"
    for verb in SAVED_IDS:
        shutil.copytree(SAVED / "artifacts" / verb, held / "artifacts" / verb)
    shutil.copy2(SAVED / "store.json", held / "store.json")
    return work


def _after(work: Path, bundle: str) -> list[tuple[int, str]]:
    """How ``handover --check``, ``report`` and ``ui`` end on a bundle: each exit code and the
    verdict word of its first line."""
    ended = []
    for argv in (["handover", "--check", bundle], ["report", bundle], ["ui", "--store", "store"]):
        ran = cli(work, argv)
        ended.append((ran.code, ran.out.split("  ")[0]))
    return ended


@pytest.mark.parametrize("verb", list(SAVED_IDS))
def test_dh_9_a_verdict_0_5_0_saved_is_read_back_as_it_was_saved(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, verb: str) -> None:
    from poisson_trace import saved

    monkeypatch.setattr(saved, "major_minor", lambda text: "0.5")
    work = _with_saved(tmp_path, "saved")
    folder = work / "store" / ".poisson" / "artifacts" / verb
    before = _files(folder)
    ran = cli(work, [*VERBS_ARGV[verb], "--out", "B", "--json"])
    assert ran.code == 0, ran.text
    _holds_trace(json.loads(ran.out))
    committed = (SAVED / "artifacts" / verb / SAVED_IDS[verb] / "result.json").read_bytes()
    written = (work / "B" / "result.json").read_bytes()
    assert written == committed, "the bundle's result.json is not the one 0.5.0 saved"
    held = json.loads(written)
    assert "trace" not in held and held["versions"]["trace"] == "0.5.0", held["versions"]
    assert _files(folder) == before, "the saved folder changed"
    assert sorted(p.name for p in folder.iterdir()) == [SAVED_IDS[verb]]
    # the same bundle, saved today, in a workspace of its own
    today = workspace(tmp_path, "today")
    assert cli(today, [*VERBS_ARGV[verb], "--out", "B"]).code == 0
    assert _after(work, "B") == _after(today, "B")
    loaded = attempt(lambda: api().load_bundle("B"), work)
    fresh = attempt(lambda: api().load_bundle("B"), today)
    assert loaded.refusal is None and fresh.refusal is None, (loaded.refusal, fresh.refusal)
    assert type(loaded.result) is type(fresh.result)
    assert loaded.result.verb == fresh.result.verb == verb


def _id_of(verb: str) -> str:
    """The id this Trace gives the verdict 0.5.0 saved, taken from what its folder records."""
    from poisson_trace import saved

    held = json.loads((SAVED / "artifacts" / verb / SAVED_IDS[verb] / "artifact.json").read_text(encoding="utf-8"))
    return saved.artifact_id(held["kind"], held["inputs"], held["settings"])


def test_dh_30_the_ids_pinned_are_this_versions_ids_of_what_0_5_0_saved(monkeypatch: pytest.MonkeyPatch) -> None:
    from poisson_trace import saved

    pinned = (ROOT / "tests" / "test_steps_timings.py").read_text(encoding="utf-8") + (
        ROOT / "tests" / "pages_support.py").read_text(encoding="utf-8")
    for verb, saved_id in SAVED_IDS.items():
        assert _id_of(verb) != saved_id
        assert _id_of(verb) in pinned, (verb, _id_of(verb))
        assert saved_id not in pinned, (verb, saved_id)
    monkeypatch.setattr(saved, "major_minor", lambda text: "0.5")
    assert {verb: _id_of(verb) for verb in SAVED_IDS} == SAVED_IDS


@pytest.mark.parametrize("verb", list(SAVED_IDS))
def test_dh_30_a_verdict_0_5_0_saved_is_saved_again_beside_it(tmp_path: Path, verb: str) -> None:
    work = _with_saved(tmp_path, "saved")
    folder = work / "store" / ".poisson" / "artifacts" / verb
    before = _files(folder)
    ran = cli(work, [*VERBS_ARGV[verb], "--out", "B", "--json"])
    assert ran.code == 0, ran.text
    assert sorted(p.name for p in folder.iterdir()) == sorted([SAVED_IDS[verb], _id_of(verb)])
    after = _files(folder)
    assert {name: after[name] for name in before} == before, "the folder 0.5.0 saved changed"
    held = json.loads((work / "B" / "result.json").read_text(encoding="utf-8"))
    assert held["versions"]["trace"] == VERSION, held["versions"]


# ---------- DH.40: the pin helper ----------


def _member(version: str) -> str:
    return f'"trace": {{"version": "{version}"}}, '


def test_dh_40_the_installed_trace_is_taken_out_whole() -> None:
    flat = '{"schema": "poisson-trace.where/1", "prove": {"x": 1}, ' + _member(VERSION) + '"run": {}}'
    assert as_pinned(flat) == '{"schema": "poisson-trace.where/1", "prove": {"x": 1}, "run": {}}'
    doc = {"schema": "poisson-trace.compare/1", "prove": {"x": 1}, "trace": {"version": VERSION}, "a": [1, 2]}
    pretty = json.dumps(doc, indent=2)
    without = {k: v for k, v in doc.items() if k != "trace"}
    assert as_pinned(pretty) == json.dumps(without, indent=2)


@pytest.mark.parametrize("other", ["0.0.9", "9.9.9", f"{VERSION}.1", "x"])
def test_dh_40_another_value_stays_in_place(other: str) -> None:
    text = '{"schema": "poisson-trace.where/1", ' + _member(other) + '"run": {}}'
    assert as_pinned(text) == text
    held = '{"schema": "poisson-trace.where/1", "trace": {"version": "' + VERSION + '", "more": 1}, "run": {}}'
    assert as_pinned(held) == held


def test_dh_40_a_versions_object_is_untouched() -> None:
    text = '{"versions": {"trace": "' + VERSION + '", "python": "3.12.13"}, "next": null}'
    assert as_pinned(text) == text
    pretty = json.dumps({"versions": {"trace": VERSION}}, indent=2)
    assert as_pinned(pretty) == pretty


def test_dh_40_a_text_with_no_trace_member_is_as_it_was() -> None:
    for text in ('{"schema": "poisson-trace.fix-check/2", "verdict": "different"}',
                 f"poisson-trace {VERSION} wrote this",
                 json.dumps({"trace_id": "t", "run": {"trace": None}}, indent=2)):
        assert as_pinned(text) == text


# ---------- DH.42: the API ----------


@pytest.mark.parametrize("verb", ["where", "compare"])
def test_dh_42_where_and_compare_results_carry_trace(tmp_path: Path, verb: str) -> None:
    work = workspace(tmp_path)
    got = attempt(call_for(VERBS_ARGV[verb]), work)
    assert got.refusal is None, got.refusal
    held = json.loads(got.result.to_json())
    assert got.result.trace == held["trace"] == {"version": VERSION}


@pytest.mark.parametrize("verb", ["fix-check", "changes"])
def test_dh_42_fix_check_and_changes_results_carry_none(tmp_path: Path, verb: str) -> None:
    work = workspace(tmp_path)
    got = attempt(call_for(VERBS_ARGV[verb]), work)
    assert got.refusal is None, got.refusal
    assert not hasattr(got.result, "trace")


def test_dh_42_the_python_page_names_trace_among_the_keys() -> None:
    text = (ROOT / "docs" / "python.md").read_text(encoding="utf-8")
    for name in ("WhereResult", "CompareResult"):
        said = next(p for p in text.split("\n\n") if f"`{name}` holds" in p)
        keys = re.search(rf"`{name}` holds[^.]*", said)
        assert keys and "`trace`" in keys.group(0), (name, said[:200])
