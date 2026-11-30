"""The OpenTelemetry captures hold what the reader's tests take them to hold. These read the
files alone, by ``otel_support``'s own reading of OTLP, and need no reader.

- Every data file under ``ingest/otel/`` has its line in ``SHA256SUMS`` and its folder in
  ``PROVENANCE.md``; every tool folder has its primary pair (OR-50's precondition).
- The task's answer key is the one the tests hold, and every primary file of every tool gives
  it: eight cases, two repeats, in each version (OR-51's precondition).
- Every span of every capture carries its case; the planted text is in every capture that
  recorded content, and in none that did not (OR-37's precondition).
- What the tests compute from the captures agrees with the task: the conversation's input text
  is the case's prompt (as written on OpenLLMetry's root, the call's arguments); c06's tool fails
  once and is tried again from the same place; c08's last model call stops on the content
  filter where the framework does not raise; the crash leaves c03 with no root.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from otel_support import (
    ANSWER_KEY, C08_RAISES, CASE_KEY, CASES, CREWAI_SENTINELS, FOLDERS, OTEL, REPEATS, ROOT_RAISES, SENTINELS, TOOLS,
    VERSIONS, answers, data_files, error_type, exception_type, finish_word, input_text, otlp, primary, root_of,
    task_module, tool_calls, trace_files, traces_of,
)

FIXTURES = OTEL.parent.parent
SUMS = (FIXTURES / "SHA256SUMS").read_text(encoding="utf-8")
PROVENANCE = (FIXTURES / "PROVENANCE.md").read_text(encoding="utf-8")
PAIRS = [(tool, version) for tool in TOOLS for version in VERSIONS]


def test_every_data_file_has_its_checksum_line_and_its_folder_a_provenance() -> None:
    files = data_files()
    assert len(files) >= 60
    for path in files:
        name = path.relative_to(FIXTURES).as_posix()
        assert re.search(rf"^[0-9a-f]{{64}} [ *]\.?/?{re.escape(name)}$", SUMS, re.M), name
    for folder in FOLDERS:
        assert (OTEL / folder).is_dir(), folder
        assert f"{folder}/" in PROVENANCE, folder
    for tool in TOOLS:
        assert primary(tool, "old").is_file() and primary(tool, "new").is_file(), tool


def test_the_answer_key_is_the_task_s() -> None:
    task = task_module()
    assert task.ANSWER_KEY == ANSWER_KEY and tuple(task.CASES) == CASES and task.REPEATS == REPEATS
    assert task.VERSIONS == VERSIONS and task.CASE_KEY == CASE_KEY
    for version, raised in ROOT_RAISES.items():
        assert {c: t for c, t in task.ROOT_ERRORS[version].items() if c in raised} == raised


@pytest.mark.parametrize(("tool", "version"), PAIRS)
def test_every_primary_file_gives_the_answer_key(tool: str, version: str) -> None:
    key = ANSWER_KEY[VERSIONS[version]]
    assert answers(primary(tool, version)) == sorted((case, key[case]) for case in CASES for _ in range(REPEATS))
    for root in (root_of(t) for t in traces_of(otlp(primary(tool, version))).values()):
        assert root is not None and root.get("service.version") in (VERSIONS[version], None)


@pytest.mark.parametrize("path", [p for p in trace_files() if p.suffix in (".json", ".jsonl")], ids=lambda p: p.relative_to(OTEL).as_posix())
def test_every_span_carries_its_case(path: Path) -> None:
    spans = otlp(path)
    assert spans and all(isinstance(s.attrs.get(CASE_KEY), str) for s in spans)


@pytest.mark.parametrize(("tool", "version"), PAIRS)
def test_the_planted_text_is_in_every_capture_with_content(tool: str, version: str) -> None:
    text = primary(tool, version).read_text(encoding="utf-8")
    absent = [s for s in SENTINELS if s not in text]
    # OpenLIT records no input messages on a model call that failed (the stand-in's 429)
    allowed = {"PLANTED-PROMPT-c05"} if version == "old" and tool in ("openlit",) else set()
    assert set(absent) <= allowed, absent
    if tool == "crewai":
        assert all(s in text for s in CREWAI_SENTINELS)


def test_the_capture_with_content_off_holds_only_the_error_text() -> None:
    for version in VERSIONS:
        text = (OTEL / "datadog" / f"content-off-{version}.jsonl").read_text(encoding="utf-8")
        assert [s for s in SENTINELS if s in text] == ["PLANTED-ERROR"], version


@pytest.mark.parametrize(("tool", "version"), PAIRS)
def test_what_the_tests_compute_agrees_with_the_task(tool: str, version: str) -> None:
    task = task_module()
    ver = VERSIONS[version]
    for spans in traces_of(otlp(primary(tool, version))).values():
        root = root_of(spans)
        assert root is not None
        case, failed = str(root.attrs[CASE_KEY]), root.attrs["eval.outcome"] == "fail"
        text = input_text(spans)
        if tool == "openllmetry":
            assert text is not None and task.prompt(case) in text and text != task.prompt(case)
        elif text is not None:
            assert text == task.prompt(case), (case, text)
        else:
            assert (tool, version, case) in (("logfire", "old", "c05"), ("openlit", "old", "c05")), (tool, case)
        calls = tool_calls(spans)
        if case == "c06":
            tries = [c for c in calls if c["name"] == "check_stock"]
            assert [(c["status"], c["attempt"]) for c in tries] == [("error", 1), ("ok", 2)], tries
        if case in ROOT_RAISES[ver]:
            assert exception_type(root) == ROOT_RAISES[ver][case]
        if case == "c08":
            if tool in C08_RAISES:
                assert exception_type(root) is not None and failed
            else:
                assert exception_type(root) is None and finish_word(spans) == "content_filter"
                assert error_type(spans, failed) == "content_filter"


def test_the_crash_leaves_c03_with_no_root() -> None:
    traces = traces_of(otlp(OTEL / "crash" / "crash.jsonl"))
    by_case = {}
    for spans in traces.values():
        by_case.setdefault(spans[0].attrs[CASE_KEY], []).append(spans)
    assert sorted(by_case) == ["c01", "c02", "c03"]
    assert all(root_of(s) is not None and root_of(s).end is not None for case in ("c01", "c02") for s in by_case[case])  # type: ignore[union-attr]
    (c03,) = by_case["c03"]
    assert root_of(c03) is None
    tops = [s for s in c03 if s.parent not in {x.span_id for x in c03}]
    assert tops and all(s.flags == 256 for s in tops), "each top span's flags say its parent is local"
