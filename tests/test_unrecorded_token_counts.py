"""A token count a model call did not record is not recorded, never zero, in the LangSmith and
Braintrust readers.

A trace's tokens in, tokens out and tokens in all are summed over its model calls. Each is known
only when every model call that recorded any of the three recorded it; when one such call left it
out, the trace's figure is not recorded. A call that recorded none of the three is not counted for
tokens. ``import otel`` and the reader of a run Prove swept count the same way.

Each test takes one committed export and adds a second model call to one trace, after the first,
recording what the case gives and nothing else.
"""

from __future__ import annotations

import copy
import uuid
from pathlib import Path
from typing import Any

import braintrust_support as bt
import langsmith_support as ls
import pytest

NOT = None
#: What the second call records (tokens in, out, in all; None where it records nothing), and the
#: trace's three figures then. The first call records 86 in; LangSmith's c09 3 out and 89 in all,
#: Braintrust's c02 7 out and 93 in all.
SECOND = {
    "in only": ((100, NOT, NOT), (186, NOT, NOT)),
    "out only": ((NOT, 5, NOT), (NOT, "out+5", NOT)),
    "total only": ((NOT, NOT, 300), (NOT, NOT, "total+300")),
    "all three": ((100, 5, 105), (186, "out+5", "total+105")),
    "none": ((NOT, NOT, NOT), (86, "out", "total")),
}


def _expected(first: tuple[int, int, int], wanted: tuple[Any, Any, Any]) -> tuple[Any, ...]:
    """The figures a case names, with ``out`` and ``total`` the first call's and ``+N`` added."""
    out = []
    for value in wanted:
        if isinstance(value, str):
            side, _, more = value.partition("+")
            value = (first[1] if side == "out" else first[2]) + (int(more) if more else 0)
        out.append(value)
    return tuple(out)


# ---------- LangSmith ----------


def _langsmith_second(rows: list[dict[str, Any]], kind: str, counts: tuple[Any, Any, Any]) -> tuple[int, int, int]:
    """Add the second model call to c09's trace; return what its first model call records."""
    key = "run_id" if kind == "cli-runs" else "id"
    root = ls.roots(rows)["c09"]
    first = next(r for r in rows if r["trace_id"] == root["trace_id"] and r["run_type"] == "llm")
    second = copy.deepcopy(first)
    second[key] = str(uuid.UUID(int=uuid.UUID(first[key]).int + 1))
    if second.get("dotted_order"):
        second["dotted_order"] = first["dotted_order"].rsplit(".", 1)[0] + "." + "20261109T235959000000Z" + second[key]
    second["start_time"] = first["end_time"]
    names = ("prompt_tokens", "completion_tokens", "total_tokens")
    if kind == "cli-runs":
        second["token_usage"] = {n: v for n, v in zip(names, counts, strict=True) if v is not None}
        held = first["token_usage"]
    else:
        second.update(zip(names, counts, strict=True))
        held = first
    rows.insert(rows.index(first) + 1, second)
    return held["prompt_tokens"], held["completion_tokens"], held["total_tokens"]


@pytest.mark.parametrize("kind", ["v1", "cli-runs"])
@pytest.mark.parametrize("case", list(SECOND))
def test_langsmith_a_count_one_call_left_out_is_not_recorded(tmp_path: Path, kind: str, case: str) -> None:
    counts, wanted = SECOND[case]
    first: list[tuple[int, int, int]] = []
    source = ls.export("candidate", kind)[0]
    path = ls.write_rows(tmp_path / f"edited{source.suffix}", source,
                         lambda rows: first.append(_langsmith_second(rows, kind, counts)))
    ls.imported(ls.by_status(path, tmp_path / "st", "r"))
    rec = ls.recs(tmp_path / "st", "r")["c09"]
    assert first == [(86, 3, 89)]
    assert (rec["input_tokens"], rec["output_tokens"], rec["total_tokens"]) == _expected(first[0], wanted)
    assert ls.metas(tmp_path / "st", "r")["c09"]["import"]["tokens_from"] == "llm runs"


# ---------- Braintrust ----------


def _braintrust_second(rows: list[dict[str, Any]], counts: tuple[Any, Any, Any]) -> tuple[int, int, int]:
    """Add the second model call to c02's trace; return what its first model call records."""
    first = next(r for r in bt.work_spans(rows, "c02") if bt.span_type(r) == "llm")
    second = copy.deepcopy(first)
    second["id"], second["span_id"] = first["id"][:-4] + "ffff", first["span_id"][:-4] + "ffff"
    second["metrics"]["start"] += 0.0001
    for name, value in zip(("prompt_tokens", "completion_tokens", "tokens"), counts, strict=True):
        second["metrics"].pop(name, None)
        if value is not None:
            second["metrics"][name] = value
    rows.append(second)
    held = first["metrics"]
    return held["prompt_tokens"], held["completion_tokens"], held["tokens"]


@pytest.mark.parametrize("case", list(SECOND))
def test_braintrust_a_count_one_call_left_out_is_not_recorded(tmp_path: Path, case: str) -> None:
    counts, wanted = SECOND[case]
    first: list[tuple[int, int, int]] = []
    path = bt.edited(tmp_path, "candidate", "fetch", lambda rows: first.append(_braintrust_second(rows, counts)))
    bt.imported(bt.by_error(path, tmp_path / "st", "r"))
    rec = bt.recs(tmp_path / "st", "r")["c02"]
    assert first == [(86, 7, 93)]
    assert (rec["input_tokens"], rec["output_tokens"], rec["total_tokens"]) == _expected(first[0], wanted)
    assert rec["llm_calls"] == 2
