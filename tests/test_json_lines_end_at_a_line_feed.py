"""A line of a JSON Lines file ends at a line feed and nowhere else.

A JSON string may hold a line separator (U+2028), a paragraph separator (U+2029) or a next line
(U+0085) as it is, and the raw copy a pull saves writes them so. Python's ``splitlines`` ends a line
at each of them, and every reader below refused such a file as "not JSON", the copies Trace writes
itself among them."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from conversation_support import conversation, document
from poisson_trace.ingest import pulling, verdicts
from poisson_trace.ingest.rows import Row
from signals_support import run_import

SEPARATORS = ["\u2028", "\u2029", "\x85"]
NAMED = ["a line separator", "a paragraph separator", "a next line"]
AT = "2026-12-01T00:00:00Z"


def _langsmith(said: str) -> tuple[list[Any], list[str]]:
    return [{"id": "one", "trace_id": "one", "name": "run", "parent_run_id": None, "run_type": "chain", "status": "success",
             "start_time": AT, "end_time": "2026-12-01T00:01:00Z", "inputs": {"messages": [{"role": "user", "content": said}]}}], [
                 "--case-from", "none", "--outcome-from", "status"]


def _braintrust(said: str) -> tuple[list[Any], list[str]]:
    return [{"id": "1", "root_span_id": "1", "span_id": "1", "is_root": True, "span_parents": None,
             "span_attributes": {"name": "eval", "type": "eval"}, "input": said, "output": "x", "expected": "x", "scores": {"m": 1.0},
             "created": AT, "experiment_id": "e", "project_id": "p", "metrics": {"start": 1796083200.0, "end": 1796083201.0}}], [
                 "--case-from", "none", "--outcome-from", "score:m", "--cut", "0.5", "--below"]


def _weave(said: str) -> tuple[list[Any], list[str]]:
    return [{"id": "1", "trace_id": "1", "parent_id": None, "op_name": "weave:///e/p/op/f:abc", "started_at": AT,
             "ended_at": "2026-12-01T00:00:01Z", "project_id": "e/p", "inputs": {"q": said}, "output": "x", "exception": None,
             "summary": {}, "attributes": {}}], ["--case-from", "none", "--outcome-from", "status"]


def _promptfoo(said: str) -> tuple[list[Any], list[str]]:
    return [{"promptIdx": 0, "testIdx": 0, "testCase": {"vars": {"q": said}}, "promptId": "p", "provider": {"id": "x", "label": ""},
             "prompt": {"raw": "r", "label": "r"}, "vars": {"q": said}, "response": {"output": "o"}, "success": True, "score": 1,
             "latencyMs": 1, "namedScores": {}, "failureReason": 0, "gradingResult": None}], ["--case", "test"]


def _openai_evals(said: str) -> tuple[list[Any], list[str]]:
    return [{"spec": {"completion_fns": ["m"], "eval_name": "e.v0", "created_at": AT, "run_id": "r"}},
            {"run_id": "r", "event_id": 1, "sample_id": "a", "type": "match", "created_by": "", "created_at": AT,
             "data": {"correct": True, "expected": said, "picked": "a", "sampled": "a"}}], []


def _table(said: str) -> tuple[list[Any], list[str]]:
    return [{"q": said, "result": "pass"}, {"q": "b", "result": "fail"}], [
        "--case-column", "q", "--outcome-column", "result", "--failed", "fail"]


READERS: dict[str, Callable[[str], tuple[list[Any], list[str]]]] = {
    "langsmith": _langsmith, "braintrust": _braintrust, "weave": _weave, "promptfoo": _promptfoo, "openai-evals": _openai_evals,
    "table": _table}


def _read(folder: Path, tool: str, said: str, *, escaped: bool) -> tuple[int, str]:
    records, flags = READERS[tool](said)
    folder.mkdir()
    path = folder / "export.jsonl"
    path.write_bytes("".join(json.dumps(r, ensure_ascii=escaped) + "\n" for r in records).encode("utf-8"))
    got = run_import([tool, path, "--store", folder / "s", "--run", "r", *flags])
    # what the import says first, but for the folder: the lines under it name the file's own digest
    return got.code, (got.out + got.err).replace(str(folder), "F").splitlines()[0]


@pytest.mark.parametrize("separator", SEPARATORS, ids=NAMED)
@pytest.mark.parametrize("tool", list(READERS))
def test_a_separator_in_a_text_does_not_end_the_line(tmp_path: Path, tool: str, separator: str) -> None:
    said = f"line{separator}break"
    as_it_is = _read(tmp_path / "literal", tool, said, escaped=False)
    assert "is not JSON" not in as_it_is[1], as_it_is[1]
    # the two files hold the same records, so the import says the same of them
    assert as_it_is == _read(tmp_path / "escaped", tool, said, escaped=True)


@pytest.mark.parametrize("separator", SEPARATORS, ids=NAMED)
def test_a_raw_copy_is_read_back_whole(tmp_path: Path, separator: str) -> None:
    said = f"line{separator}break"
    records, flags = _langsmith(said)
    path = tmp_path / "raw.jsonl"
    path.write_bytes(pulling._raw_copy(records))
    assert separator.encode("utf-8") in path.read_bytes(), "the copy holds the character as it is"
    doc = document(conversation(tmp_path, "langsmith", path, *flags, "--conversation", "one", "--with-text", "--json"))
    assert doc["turns"] == [said]


@pytest.mark.parametrize("separator", SEPARATORS, ids=NAMED)
def test_an_answer_in_json_lines_is_split_at_line_feeds(monkeypatch: pytest.MonkeyPatch, separator: str) -> None:
    sent = [{"q": f"a{separator}b"}, {"q": "c"}]
    raw = "".join(json.dumps(v, ensure_ascii=False) + "\r\n" for v in sent).encode("utf-8")
    service = object.__new__(pulling._Service)
    service._headers = {}
    monkeypatch.setattr(pulling._Service, "_answer", lambda *_: ("the calls", raw))
    assert service.ask_lines("POST", "/calls", {}) == sent


@pytest.mark.parametrize("separator", SEPARATORS, ids=NAMED)
def test_a_verdicts_file_is_split_at_line_feeds(tmp_path: Path, separator: str) -> None:
    path = tmp_path / "v.jsonl"
    sent = [{"case": "a", "input": f"a{separator}b", "outcome": "fail"}, {"case": "b", "outcome": "pass"}]
    path.write_text("".join(json.dumps(v, ensure_ascii=False) + "\n" for v in sent), encoding="utf-8")
    joined = verdicts.join([Row(case, None, None, None, None, {}) for case in ("a", "b")], path)
    assert [row.result for row in joined.rows] == ["fail", "pass"]


def test_a_line_that_is_not_json_is_named_by_its_number(tmp_path: Path) -> None:
    records, flags = _langsmith("a\u2028b")
    path = tmp_path / "export.jsonl"
    path.write_text(json.dumps(records[0], ensure_ascii=False) + "\r\n\r\nnot json\r\n", encoding="utf-8", newline="")
    got = run_import(["langsmith", path, "--store", tmp_path / "s", "--run", "r", *flags])
    assert got.code == 1 and "line 3 is not JSON" in got.err, got.err
