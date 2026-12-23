"""``conversation`` prints a value nested as deep as a file is read, on every Python.

A LangSmith line is read to 512 levels of arrays and objects. A tool run's inputs nested so that
its line is 512 deep were imported, and ``conversation`` then failed on Python 3.11, where the walk
over the value took two frames a level. The walks a reader takes over a value that deep no longer
call themselves, so what they can walk does not depend on how far a Python lets a function recurse:
the tests here leave them far fewer frames than the value has levels."""

from __future__ import annotations

import json
import sys
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest
from conversation_support import P_LS_DECLARATIONS, conversation, document, import_in, ls_run, run_uuid

from poisson_trace.ingest.conversation import finite

LEVELS = 512
#: The frames a walk may take below the test: a tenth of the levels.
FRAMES = LEVELS // 10


@contextmanager
def _few_frames() -> Iterator[None]:
    depth, frame = 0, sys._getframe()
    while frame is not None:
        depth, frame = depth + 1, frame.f_back  # type: ignore[assignment]
    limit = sys.getrecursionlimit()
    sys.setrecursionlimit(depth + FRAMES)
    try:
        yield
    finally:
        sys.setrecursionlimit(limit)


def _nested(levels: int, inmost: Any, wrap: Callable[[Any], Any]) -> Any:
    value = inmost
    for _ in range(levels):
        value = wrap(value)
    return value


def _unwrapped(value: Any) -> tuple[int, Any]:
    """How many levels a value nests, each holding one value, and the value inside them."""
    levels = 0
    while isinstance(value, (dict, list, tuple)):
        assert len(value) == 1, value
        value = next(iter(value.values())) if isinstance(value, dict) else value[0]
        levels += 1
    return levels, value


@pytest.mark.parametrize("wrap", [lambda v: {"k": v}, lambda v: [v], lambda v: (v,), lambda v: {"k": [v]}],
                         ids=["objects", "arrays", "tuples", "both"])
def test_a_value_is_made_printable_in_few_frames(wrap: Callable[[Any], Any]) -> None:
    value = _nested(LEVELS, float("inf"), wrap)
    with _few_frames():
        got = finite(value)
    assert _unwrapped(got) == (_unwrapped(value)[0], "Infinity")


def test_the_value_made_printable_is_the_one_given() -> None:
    nan, inf = float("nan"), float("inf")
    value = {"b": [1, {"x": nan, "y": [-inf, inf, ()]}, "text", None, True, 1.5], "a": {}, 3: [], "c": (0.0, "NaN")}
    want = {"b": [1, {"x": "NaN", "y": ["-Infinity", "Infinity", []]}, "text", None, True, 1.5], "a": {}, "3": [],
            "c": [0.0, "NaN"]}
    got = finite(value)
    assert got == want
    assert list(got) == list(want) and list(got["b"][1]) == ["x", "y"]  # the keys in the order given
    assert value["c"] == (0.0, "NaN") and value["b"][1]["y"][0] == -inf  # and the value itself as it was
    for same in (1, 1.5, "text", None, True, [], {}):
        assert finite(same) == same


def test_a_weave_scorer_s_output_is_read_in_few_frames() -> None:
    from poisson_trace.ingest.weave import leaves

    value = _nested(LEVELS, 1.0, lambda v: {"k": v})
    with _few_frames():
        found = list(leaves(value, ("scorer",)))
    assert found == [(("scorer", *["k"] * LEVELS), 1.0)]


def test_a_weave_scorer_s_values_are_found_in_the_order_written() -> None:
    from poisson_trace.ingest.weave import leaves

    value = {"b": {"y": 1, "x": {"deep": [1, 2]}}, "a": 2, "none": {}, 3: None}
    assert list(leaves(value)) == [(("b", "y"), 1), (("b", "x", "deep"), [1, 2]), (("a",), 2), (("3",), None)]
    assert list(leaves(7.0, ("s",))) == [(("s",), 7.0)]


def test_a_line_of_512_levels_that_imports_prints(tmp_path: Path) -> None:
    root = run_uuid(1)
    rows = [ls_run(root, root, None, "agent", "chain", 0.0, 5.0, metadata={"ls_example_case": "c1"}),
            ls_run(run_uuid(2), root, root, "search", "tool", 1.0, 2.0)]
    rows[1]["inputs"] = "DEEP"
    text = "".join(json.dumps(row) + "\n" for row in rows)
    # the line's own object is the first level
    deep = '{"k":' * (LEVELS - 1) + "1" + "}" * (LEVELS - 1)
    path = tmp_path / "runs.jsonl"
    path.write_text(text.replace('"DEEP"', deep), encoding="utf-8")
    ran = import_in(tmp_path, "langsmith", path, "--store", tmp_path / "st", "--run", "r", *P_LS_DECLARATIONS)
    assert ran.code == 0, ran.text
    doc = document(conversation(tmp_path, "langsmith", path, *P_LS_DECLARATIONS, "--conversation", root,
                                "--with-text", "--json"))
    (call,) = doc["tool_calls"]
    assert call["name"] == "search"
    assert _unwrapped(call["arguments"]) == (LEVELS - 1, 1)
