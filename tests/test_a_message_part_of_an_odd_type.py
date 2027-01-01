"""``conversation`` passes over a part of a message whose ``type`` is no text.

A part's type is looked up among the types of a tool call, and a list or an object cannot be looked
up, so one such part ended the command in an internal error with the rest of the text unread."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from conversation_support import conversation, document

ODD: list[Any] = [[], ["text"], {}, {"type": "text"}, None, 1, True]
STATUS = ["--case-from", "none", "--outcome-from", "status"]


def _otel(folder: Path, messages: Any) -> list[Any]:
    span = {"traceId": "1" * 32, "spanId": "1" * 16, "name": "run", "kind": 1, "startTimeUnixNano": "1798000000000000000",
            "endTimeUnixNano": "1798000000000500000", "status": {"code": 1},
            "attributes": [{"key": "gen_ai.input.messages", "value": {"stringValue": json.dumps(messages)}}]}
    path = folder / "t.json"
    path.write_text(json.dumps({"resourceSpans": [{"resource": {"attributes": []}, "scopeSpans": [
        {"scope": {"name": "s"}, "spans": [span]}]}]}), encoding="utf-8")
    return ["otel", path, "--episode-from", "trace", *STATUS, "--conversation", "1" * 32]


def _langsmith(folder: Path, messages: Any) -> list[Any]:
    path = folder / "t.jsonl"
    path.write_text(json.dumps({
        "id": "u", "trace_id": "u", "name": "run", "parent_run_id": None, "run_type": "chain", "status": "success",
        "start_time": "2026-12-24T13:00:00Z", "end_time": "2026-12-24T14:00:00Z", "inputs": {"messages": messages}}), encoding="utf-8")
    return ["langsmith", path, *STATUS, "--conversation", "u"]


READERS = {"otel": _otel, "langsmith": _langsmith}


@pytest.mark.parametrize("odd", ODD, ids=json.dumps)
@pytest.mark.parametrize("reader", list(READERS))
def test_the_part_is_passed_over_and_the_text_beside_it_is_read(tmp_path: Path, reader: str, odd: Any) -> None:
    messages = [{"role": "user", "content": [{"type": odd, "text": "odd"}, {"type": "text", "text": "hello"}]}]
    doc = document(conversation(tmp_path, *READERS[reader](tmp_path, messages), "--with-text", "--json"))
    assert doc["turns"] == ["hello"] and doc["note"] == []


@pytest.mark.parametrize("reader", list(READERS))
def test_a_tool_part_after_it_is_still_seen(tmp_path: Path, reader: str) -> None:
    messages = [{"role": "user", "content": "hi"}, {"role": "assistant", "content": [{"type": []}, {"type": "tool_use", "name": "f"}]}]
    doc = document(conversation(tmp_path, *READERS[reader](tmp_path, messages), "--with-text", "--json"))
    assert len(doc["note"]) == 1 and "model messages name tool calls" in doc["note"][0]
