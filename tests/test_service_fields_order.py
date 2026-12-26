"""What an import does with the order of the spans it reads, for a service and for memory calls.

- Two copies of one span that differ only in their service: the row and the stored span hold the
  same one whichever copy is read first.
- Two copies that differ in more than their service: the copy kept is the one that is kept where
  neither names a service.
- The memory calls are in the order they started, where their spans' ids are in another order.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from otel_support import write_jsonl
from service_fields_support import CHAT, NAME, VERSION, Planted, child, group, request, root, written_rows

COPIES = ({NAME: "agent", VERSION: "1.0.0"}, {NAME: "agent", VERSION: "1.1.0"})


def _rows(folder: Path, *requests: dict[str, Any]) -> list[tuple[dict[str, Any], list[dict[str, Any]]]]:
    folder.mkdir()
    return written_rows(folder, Planted(write_jsonl(folder / "in.jsonl", *requests)))


def test_copies_of_a_span_under_two_services_resolve_the_same_way_in_any_order(tmp_path: Path) -> None:
    held = []
    for k, order in enumerate((COPIES, COPIES[::-1])):
        [(record, spans)] = _rows(tmp_path / str(k), *(request(group([root(1)], service)) for service in order))
        [span] = spans
        assert record["service_version"] == span["attrs"][VERSION]
        assert record["service_version"] is not None
        held.append((record, spans))
    assert held[0] == held[1]


@pytest.mark.parametrize("services", [COPIES, COPIES[::-1]], ids=["the earlier version first", "the later version first"])
def test_a_service_does_not_choose_between_copies_that_differ_in_more(tmp_path: Path, services: Any) -> None:
    copies = [root(1), child(1, 1, {**CHAT, "gen_ai.tool.type": "a"}), child(1, 1, {**CHAT, "gen_ai.tool.type": "b"})]

    def kept(name: str, *named: dict[str, Any]) -> Any:
        [(_, spans)] = _rows(tmp_path / name, *(
            request(group([span], service)) for span, service in zip(copies, ({}, *named), strict=True)))
        return next(s["attrs"]["gen_ai.tool.type"] for s in spans if s["parent_id"] is not None)

    assert kept("named", *services) == kept("plain", {}, {})


def test_the_memory_calls_are_in_start_order_where_the_ids_are_not(tmp_path: Path) -> None:
    words = ("create_memory", "update_memory", "search_memory", "delete_memory")
    spans = [child(1, 9 - k, {"gen_ai.operation.name": word}, start=100 * (k + 1)) for k, word in enumerate(words)]
    [(record, _)] = _rows(tmp_path / "in", request(group([root(1), *spans], {NAME: "agent"})))
    assert [call["operation"] for call in record["memory_calls"]] == list(words)
