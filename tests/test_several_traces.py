"""A conversation of several traces: its wall time, and a key only discarded spans carry.

Wall time. Whether a conversation ended is read from the agent's last trace; its wall time runs
from its first root span's start to the end of its last trace, a simulated user's among them.
The two agree:

- a conversation that never ended has no wall time, whatever trace came after the agent's;
- one that ended, whose last trace is a simulated user's turn that never ended, runs to the
  latest end of its traces that ended.

A key only discarded spans carry. A Logfire ``pending_span`` placeholder and a span with no
start are not spans of the run. A key that only they carry is carried by no span of the
files, and ``--episode-from attr:KEY`` and ``--outcome-from attr:KEY`` refuse with the line
that names it.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import pytest

from conftest import run_cli

T0 = 1_796_052_226_000_000_000
SEC = 1_000_000_000
BY_SESSION = ["--episode-from", "attr:session.id", "--case-from", "attr:case.id"]
STATUS = ["--outcome-from", "status"]
OUTCOME = ["--outcome-from", "attr:eval.outcome", "--failed", "fail"]


def _value(value: Any) -> dict[str, Any]:
    if isinstance(value, bool):
        return {"boolValue": value}
    if isinstance(value, str):
        return {"stringValue": value}
    return {"intValue": str(value)}


def _span(
    trace: int, n: str, parent: str | None, name: str, start: float | None, end: float | None,
    attrs: Mapping[str, Any],
) -> dict[str, Any]:
    out: dict[str, Any] = {
        "traceId": f"{trace:032x}",
        "spanId": f"{trace:015x}{n}",
        "name": name,
        "attributes": [{"key": k, "value": _value(v)} for k, v in attrs.items()],
        "status": {"code": 1},
    }
    if parent is not None:
        out["parentSpanId"] = f"{trace:015x}{parent}"
    if start is not None:
        out["startTimeUnixNano"] = str(T0 + int(start * SEC))
    if end is not None:
        out["endTimeUnixNano"] = str(T0 + int(end * SEC))
    return out


def agent(trace: int, start: float, end: float | None, session: str = "s1") -> list[Any]:
    """An agent's turn: a root and one model call under it, which ends a second in."""
    root = {"session.id": session, "case.id": f"case-{session}", "eval.outcome": "pass"}
    return [
        _span(trace, "a", None, "agent", start, end, root),
        _span(trace, "b", "a", "chat", start, start + 1, {"gen_ai.operation.name": "chat"}),
    ]


def user(trace: int, start: float, end: float | None) -> list[Any]:
    """A simulated user's turn."""
    marks = {"session.id": "s1", "poisson.simulated_user": True}
    return [_span(trace, "a", None, "simulated_user.turn", start, end, marks)]


def _import(tmp_path: Path, spans: Sequence[Any], *flags: str) -> Any:
    src = tmp_path / "spans.json"
    doc = {
        "resourceSpans": [
            {"resource": {"attributes": []}, "scopeSpans": [{"scope": {"name": "a"}, "spans": spans}]}
        ]
    }
    src.write_text(json.dumps(doc) + "\n")
    return run_cli(
        ["import", "otel", str(src), "--store", str(tmp_path / "st"), "--run", "r", *flags]
    )


def _walls(tmp_path: Path, spans: Sequence[Any], *flags: str) -> dict[str, Any]:
    from poisson_trace.ingest.prove import read_rows

    result = _import(tmp_path, spans, *BY_SESSION, *flags)
    assert result.code == 0, result.err
    store = tmp_path / "st"
    (run_dir,) = [p for p in store.iterdir() if (p / "manifest.json").is_file()]
    return {row.case: row.wall_time_s for row in read_rows(store, run_dir.name, ("missed",))}


#: The agent 0 to 10 s and 20 to 30 s, a simulated user 12 to 18 s between: then a last
#: simulated-user turn from 32 s.
BEFORE = [*agent(1, 0, 10), *user(2, 12, 18)]


# ---------- wall time ----------


def test_a_last_user_turn_that_never_ended_leaves_the_wall_time_of_an_ended_conversation(
    tmp_path: Path,
) -> None:
    spans = [*BEFORE, *agent(3, 20, 30), *user(4, 32, None)]
    assert _walls(tmp_path, spans, *STATUS) == {"case-s1": pytest.approx(30.0)}


def test_a_conversation_whose_agent_never_ended_has_no_wall_time_after_a_user_turn(
    tmp_path: Path,
) -> None:
    """The second conversation ends, so the run has an outcome to write."""
    spans = [*BEFORE, *agent(3, 20, None), *user(4, 32, 40), *agent(5, 50, 60, session="s2")]
    walls = _walls(tmp_path, spans, *OUTCOME)
    assert walls["case-s1"] is None
    assert walls["case-s2"] == pytest.approx(10.0)


def test_a_last_user_turn_that_ended_is_still_the_conversation_s_end(tmp_path: Path) -> None:
    spans = [*BEFORE, *agent(3, 20, 30), *user(4, 32, 40)]
    assert _walls(tmp_path, spans, *STATUS) == {"case-s1": pytest.approx(40.0)}


def test_a_conversation_of_one_trace_that_never_ended_has_no_wall_time(tmp_path: Path) -> None:
    spans = [*agent(1, 0, None), *agent(5, 50, 60, session="s2")]
    walls = _walls(tmp_path, spans, *OUTCOME)
    assert walls == {"case-s1": None, "case-s2": pytest.approx(10.0)}


# ---------- a key only discarded spans carry ----------


def _bare(trace: int) -> list[Any]:
    """A conversation that carries no session id and no outcome attribute."""
    return [
        _span(trace, "a", None, "agent", 0, 10, {"case.id": "c01"}),
        _span(trace, "b", "a", "chat", 0, 1, {"gen_ai.operation.name": "chat"}),
    ]


def _pending(attrs: Mapping[str, Any]) -> list[Any]:
    return [_span(9, "a", None, "agent", 0, 0, {"logfire.span_type": "pending_span", **attrs})]


def _no_start(attrs: Mapping[str, Any]) -> list[Any]:
    return [_span(9, "a", None, "agent", None, 1, attrs)]


DISCARDED = {"pending span": _pending, "span with no start": _no_start}
EPISODE_REFUSAL = (
    "no span of the files carries session.id, so --episode-from attr:session.id finds no "
    "conversation"
)
OUTCOME_REFUSAL = (
    "no span of the files carries eval.outcome, so --outcome-from attr:eval.outcome reads no "
    "outcome"
)


def test_no_span_carrying_the_episode_key_is_refused_by_name(tmp_path: Path) -> None:
    result = _import(tmp_path, _bare(1), *BY_SESSION, *STATUS)
    assert result.code == 1
    assert EPISODE_REFUSAL in " ".join(result.err.split())


@pytest.mark.parametrize("how", list(DISCARDED))
def test_an_episode_key_only_a_discarded_span_carries_is_refused_by_name(
    tmp_path: Path, how: str
) -> None:
    spans = [*_bare(1), *DISCARDED[how]({"session.id": "s1"})]
    result = _import(tmp_path, spans, *BY_SESSION, *STATUS)
    assert result.code == 1
    assert EPISODE_REFUSAL in " ".join(result.err.split())


@pytest.mark.parametrize("how", list(DISCARDED))
def test_an_outcome_key_only_a_discarded_span_carries_is_refused_by_name(
    tmp_path: Path, how: str
) -> None:
    spans = [*_bare(1), *DISCARDED[how]({"eval.outcome": "fail"})]
    flags = ["--episode-from", "trace", "--case-from", "attr:case.id", *OUTCOME]
    result = _import(tmp_path, spans, *flags)
    assert result.code == 1
    assert OUTCOME_REFUSAL in " ".join(result.err.split())


def test_a_key_a_kept_span_carries_beside_a_discarded_one_is_read(tmp_path: Path) -> None:
    spans = [*agent(1, 0, 10), *_pending({"session.id": "s1"})]
    assert _walls(tmp_path, spans, *STATUS) == {"case-s1": pytest.approx(10.0)}
