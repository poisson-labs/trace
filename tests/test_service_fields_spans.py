"""The service each stored span ran in, and how a service's four values are written.

- SF.7: a stored span holds the value found on the span, then its scope, then its resource; an
  empty value falls through to the next level and a value of only spaces does not.
- SF.8: the environment is stored under ``deployment.environment.name``, the older
  ``deployment.environment`` read only where the newer is on no level.
- SF.9: a stored span gains those four and nothing else of its scope or its resource.
- SF.10: a row's four are the four of the stored span they were read from.
- SF.11: Phoenix's span export, which has no resource, gives the four only where a span holds one.
- SF.12: the written form, on the row and on the span alike.
- SF.13: a value past that form is nowhere a run's import leaves anything.
- SF.22: a value of a resource is one text in memory, however many spans it is on.
- SF.23: a flag that names one of the four changes nothing of what is stored under it.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from conversation_support import R_OTEL, Capture
from look_support import chdir, trace, trace_import
from otel_support import CASE_KEY, otlp, stored_bytes, write_jsonl
from service_fields_support import (
    ATTRS,
    B_WANT,
    C_WANT,
    CHAT,
    EIGHTY_ONE,
    ENVIRONMENT,
    FIVE,
    FOUR,
    L_VERSIONS,
    LEFT_OUT,
    NAME,
    NAMESPACE,
    OLDER,
    PRICING,
    R_OPENLIT,
    R_PHOENIX_V1,
    SHOP,
    SVC,
    TABBED,
    VALUES,
    VERSION,
    Planted,
    as_capture,
    by_name,
    by_place,
    captured,
    child,
    digest,
    expected_rows,
    expected_spans,
    four_of,
    group,
    read_in_memory,
    request,
    root,
    run_in,
    svc_a,
    svc_b,
    svc_c,
    svc_f,
    svc_h,
    svc_i,
    svc_l,
    svc_value,
    written,
    written_rows,
)
from test_otel_content import KEPT_EXACT, KEPT_PREFIXES


def _places(work: Path, planted: Planted, *more: Any) -> dict[int, dict[str, Any]]:
    """The four, and the older environment, on each stored span of a one-conversation file."""
    ((_, spans),) = written_rows(work, planted, *more)
    return {place: four_of(span) for place, span in by_place(spans).items()}


# ---------- SF.7 ----------


def test_sf_7_each_span_holds_its_own_service(tmp_path: Path) -> None:
    held = _places(tmp_path, svc_a(tmp_path))
    # the agent's root and its model call; the tool's span in another service; the span whose
    # resource names no service
    assert held == {0: SHOP, 1: PRICING, 2: SHOP, 3: {}}


@pytest.mark.parametrize("key", ATTRS)
def test_sf_7_a_span_s_own_value_then_its_scope_s_then_its_resource_s(tmp_path: Path, key: str) -> None:
    held = _places(tmp_path, svc_b(tmp_path, key))
    assert held == {0: {key: "resource-1"}, **{place: {key: want} for place, want in B_WANT.items()}}


def test_sf_7_a_span_level_version_is_that_span_s_alone(tmp_path: Path) -> None:
    held = _places(tmp_path, svc_h(tmp_path))
    assert held == {0: SHOP, 1: {**SHOP, VERSION: "9.9.9"}, 2: SHOP}


def test_sf_7_a_value_of_only_spaces_does_not_fall_through(tmp_path: Path) -> None:
    held = _places(tmp_path, svc_i(tmp_path, second=False))
    assert held == {0: {NAME: "agent"}, 1: {NAME: "agent", VERSION: "1.1.0"}}


@pytest.mark.parametrize("capture", R_OTEL, ids=by_name)
def test_sf_7_every_span_of_a_capture_holds_what_its_file_does(tmp_path_factory: Any, capture: Capture) -> None:
    want = expected_spans(capture.files)
    seen = 0
    for _, spans in captured(tmp_path_factory, capture):
        for span in spans:
            assert four_of(span) == want[(span["attrs"]["otel.trace_id"], span["span_id"])], span["name"]
            seen += 1
    assert seen


# ---------- SF.8 ----------


def test_sf_8_the_environment_is_kept_under_its_newer_name(tmp_path: Path) -> None:
    held = _places(tmp_path, svc_c(tmp_path))
    assert {place: four.get(ENVIRONMENT) for place, four in held.items()} == {0: None, **C_WANT}
    assert not [place for place, four in held.items() if OLDER in four]


@pytest.mark.parametrize(("capture", "carrying"), list(zip(R_OPENLIT, (50, 44), strict=True)),
                         ids=[c.name for c in R_OPENLIT])
def test_sf_8_openlit_s_older_key_is_on_its_model_calls_alone(tmp_path_factory: Any, capture: Capture, carrying: int) -> None:
    theirs = {(s.trace_id, s.span_id) for s in otlp(capture.files[0]) if s.attrs.get(OLDER) == "capture"}
    assert len(theirs) == carrying
    stored = {}
    for record, spans in captured(tmp_path_factory, capture):
        assert record["deployment_environment"] is None
        stored.update({(s["attrs"]["otel.trace_id"], s["span_id"]): four_of(s) for s in spans})
    assert {key for key, four in stored.items() if four.get(ENVIRONMENT) == "capture"} == theirs
    assert not [four for key, four in stored.items() if key not in theirs and ENVIRONMENT in four]
    assert not [four for four in stored.values() if OLDER in four]


# ---------- SF.9 ----------


def _outside(spans: list[dict[str, Any]], declared: tuple[str, ...]) -> list[str]:
    kept = {*KEPT_EXACT, *ATTRS, *declared}
    return sorted({k for s in spans for k in s["attrs"] if k not in kept and not k.startswith(KEPT_PREFIXES)})


@pytest.mark.parametrize("capture", R_OTEL, ids=by_name)
def test_sf_9_a_stored_span_gains_the_four_alone(tmp_path_factory: Any, capture: Capture) -> None:
    named = tuple(word.removeprefix("attr:").partition("=")[0] for word in capture.declarations if word.startswith("attr:"))
    spans = [span for _, held in captured(tmp_path_factory, capture) for span in held]
    assert _outside(spans, named) == []
    assert any(NAME in span["attrs"] for span in spans)


@pytest.mark.parametrize("name", list(SVC))
def test_sf_9_nothing_else_of_a_scope_or_a_resource_is_stored(tmp_path: Path, name: str) -> None:
    held = written_rows(tmp_path, SVC[name](tmp_path / "in"))
    spans = [span for _, spans in held for span in spans]
    assert _outside(spans, (CASE_KEY, "session.id")) == []
    assert any(NAME in span["attrs"] for span in spans)
    stored = stored_bytes(tmp_path / "store")
    assert NAME.encode() in stored and b"PLANTED" not in stored
    assert b"host.name" not in stored and b"deployment.note" not in stored and b"scope.note" not in stored


# ---------- SF.10 ----------


def _agrees(rows: list[tuple[dict[str, Any], list[dict[str, Any]]]], capture: Capture) -> int:
    """Each of a row's four against the stored span it was read from; how many were read."""
    want = expected_rows(capture)
    seen = 0
    for record, spans in rows:
        started = want[record["source_id"]]
        held = {span["span_id"]: span["attrs"] for span in spans}
        for field, attr in zip(FOUR, ATTRS, strict=True):
            places = [started.at[field]] if field in started.at else [span.id for span in started.spans]
            for place in places:
                assert held[place].get(attr) == record[field], (record["source_id"], attr)
            seen += record[field] is not None
    return seen


@pytest.mark.parametrize("name", list(SVC))
def test_sf_10_a_planted_row_s_four_are_its_span_s(tmp_path: Path, name: str) -> None:
    planted = SVC[name](tmp_path / "in")
    assert _agrees(written_rows(tmp_path, planted), as_capture(planted)) >= 3


@pytest.mark.parametrize("capture", R_OTEL, ids=by_name)
def test_sf_10_a_capture_s_rows_four_are_their_span_s(tmp_path_factory: Any, capture: Capture) -> None:
    assert _agrees(captured(tmp_path_factory, capture), capture) > 0


@pytest.mark.parametrize("label", list(VALUES))
def test_sf_10_an_odd_value_is_written_once_for_both(tmp_path: Path, label: str) -> None:
    ((record, spans),) = written_rows(tmp_path, svc_value(tmp_path / "in", VALUES[label][0]))
    started = by_place(spans)[0]["attrs"]
    assert [record[field] for field in FOUR] == [started.get(attr) for attr in ATTRS]


# ---------- SF.11 ----------


def test_sf_11_a_phoenix_span_export_holds_the_spans_own(tmp_path: Path) -> None:
    ((record, spans),) = written_rows(tmp_path, svc_f(tmp_path / "in", own=True))
    assert [record[field] for field in FOUR] == ["agent", None, None, "production"]
    assert {place: four_of(span) for place, span in by_place(spans).items()} == {
        0: {NAME: "agent", ENVIRONMENT: "production"}, 1: {VERSION: "3.2.0"}, 2: {}, 3: {}}


def test_sf_11_with_none_there_are_none(tmp_path: Path) -> None:
    ((record, spans),) = written_rows(tmp_path, svc_f(tmp_path / "in", own=False))
    assert [record[field] for field in FOUR] == [None] * 4
    assert len(spans) == 4 and [four_of(span) for span in spans] == [{}] * 4


@pytest.mark.parametrize("capture", R_PHOENIX_V1, ids=by_name)
def test_sf_11_the_committed_exports_hold_none(tmp_path_factory: Any, capture: Capture) -> None:
    assert not [s.name for s in otlp(capture.files[0]) if any(key in s.attrs for key in FIVE)]
    for record, spans in captured(tmp_path_factory, capture):
        assert [record[field] for field in FOUR] == [None] * 4
        assert spans and not [span["name"] for span in spans if four_of(span)]


# ---------- SF.12 ----------


@pytest.mark.parametrize("label", list(VALUES))
def test_sf_12_the_written_form(tmp_path: Path, label: str) -> None:
    value, want = VALUES[label]
    assert written(value) == want, "the tests' own rule"
    planted = svc_value(tmp_path / "in", value)
    ran = run_in(tmp_path, planted.argv("store", "r"))
    assert ran.code == 0 and "Traceback" not in ran.err, ran.err
    ((record, spans),) = written_rows(tmp_path / "again", planted)
    assert {field: record[field] for field in FOUR} == dict.fromkeys(FOUR, want)
    for span in spans:
        assert four_of(span) == ({} if want is None else dict.fromkeys(ATTRS, want))
        assert all(type(held) is str for held in four_of(span).values())


# ---------- SF.13 ----------


@pytest.mark.parametrize(("value", "traces"), [(EIGHTY_ONE, [EIGHTY_ONE[:41]]), (TABBED, ["PLANTED", "\\tTAB", TABBED])],
                         ids=["81 characters", "a tab inside"])
def test_sf_13_a_value_past_the_rule_is_nowhere(tmp_path: Path, value: str, traces: list[str]) -> None:
    planted = svc_value(tmp_path / "in", value)
    left = []
    with chdir(tmp_path):
        for run, more in (("r", ()), ("s", ("--json",))):
            ran = trace_import([*planted.argv("store", run), *more])
            assert ran.code == 0, ran.err
            left += [ran.out, ran.err]
        ran = trace(["where", "r", "--store", "store", "--event", "met", "--json", "--timings"])
    assert ran.code == 0, ran.err
    left += [ran.out, ran.err]
    stored = stored_bytes(tmp_path / "store")
    assert digest(value).encode() in stored, "the value is written as its digest"
    for trace_of_it in traces:
        assert trace_of_it.encode() not in stored
        assert not [text for text in left if trace_of_it in text]


# ---------- SF.22 ----------


def test_sf_22_one_resource_s_values_are_one_text_each(tmp_path: Path) -> None:
    n = 20_000
    resource = {NAME: "n" * 81, NAMESPACE: "shop\tdesk", VERSION: "1.4.0 ", ENVIRONMENT: "e" * 81}
    spans = [root(1), *[child(1, k, CHAT, start=k, end=k + 1) for k in range(1, n)]]
    path = write_jsonl(tmp_path / "large.jsonl", request(group(spans, resource)))
    (row,) = read_in_memory(Planted(path).argv(tmp_path / "store", "r")).rows
    assert len(row.spans) == n
    first: dict[str, str] = {}
    for span in row.spans:
        held = {a["key"]: a["value"]["stringValue"] for a in span["attributes"] if a["key"] in ATTRS}
        first = first or held
        assert held == {key: digest(value) for key, value in resource.items()}
        assert all(held[key] is first[key] for key in ATTRS), "a new text for a value already read"


# ---------- SF.23 ----------


def test_sf_23_naming_the_version_changes_nothing_of_it(tmp_path: Path) -> None:
    held = {}
    for label, flags in (("plain", ()), ("named", ("--select", f"attr:{VERSION}=1.1.0"))):
        work = tmp_path / label
        ran = run_in(work, [*svc_l(work, *flags).argv("store", "r"), "--json"])
        assert ran.code == 0, ran.err
        assert json.loads(ran.out)["counts"][LEFT_OUT] == 0, label
        held[label] = _places(work / "read", svc_l(work, *flags))
        assert {place: held[label][place].get(VERSION) for place in L_VERSIONS} == L_VERSIONS, label
    assert held["named"] == held["plain"]


def test_sf_23_the_older_environment_is_kept_under_its_own_name_where_it_is_named(tmp_path: Path) -> None:
    held = {}
    for label, flags in (("plain", ()), ("named", ("--select", f"attr:{OLDER}=older-own"))):
        work = tmp_path / label
        ran = run_in(work, [*svc_l(work, *flags).argv("store", "r"), "--json"])
        assert ran.code == 0, ran.err
        assert json.loads(ran.out)["counts"][LEFT_OUT] == 0, label
        held[label] = _places(work / "read", svc_l(work, *flags))
        assert {four.get(ENVIRONMENT) for four in held[label].values()} == {"newer-resource"}, label
    assert not [place for place, four in held["plain"].items() if OLDER in four]
    assert {place: four[OLDER] for place, four in held["named"].items() if OLDER in four} == {0: "older-own", 4: "older-own"}
    rest = {place: {k: v for k, v in four.items() if k != OLDER} for place, four in held["named"].items()}
    assert rest == held["plain"]
