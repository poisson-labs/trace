"""The kind of the step a failed conversation failed at, read by one rule in both readers.

A failed conversation's step kind (``error_span_kind``) is what a ``when_span_kind`` rule reads,
"the kind of step the error happened at" (``docs/config.md``), and what the built-in
``guardrail_blocked``, ``tool_error``, ``retrieval_error`` and ``format_error`` rules read. Its
error type is read from "the last step that failed" where the root says none
(``docs/integrations/otel.md``, Errors). So the step kind is the kind of the last step, a leaf
span, that ended in error; where no step did, the kind of the span whose error is read: the last
that ended in error on the conversation's ending (its last leaf and that leaf's ancestors), else
the first. A handoff's kind is ``agent``.

``import otel`` and a run Prove swept read the same spans the same way. Each conversation here is
read both ways and each way is held to the table, not only to the other.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from poisson_prove.store import EpisodeRecord, RunManifest, Store, config_hash
from poisson_prove.trace import from_otel

from conftest import run_cli
from otel_support import MS, batch, exception, jsonl, otel_argv, request, sid, span, tid, write

OI = "openinference.span.kind"
T0 = 1_780_000_000_000 * MS

#: A span: its number, its parent's number (0 for none), its OpenInference kind, and the error
#: type it ended with, or None for a span that ended well. Spans start in the order written.
Shape = tuple[int, int, str, str | None]

#: Each conversation, and the step kind and failure kind both readers give it. Where the failure
#: kinds differ, by the readers' own rules for the error type, they are given as (``import otel``,
#: a run Prove swept): ``import otel`` reads an error type from the root, else from the last step
#: that failed, and a run Prove swept from the span whose error is read.
CASES: dict[str, tuple[list[Shape], str, str | tuple[str, str]]] = {
    "a retrieval error gone past, then the last model call failed": (
        [(1, 0, "AGENT", None), (2, 1, "RETRIEVER", "RetrievalError"), (3, 1, "LLM", None),
         (4, 1, "LLM", "ModelError")],
        "llm", "crash"),
    "only the root agent span errored": (
        [(1, 0, "AGENT", "AgentError"), (2, 1, "LLM", None)],
        "agent", "crash"),
    "two steps failed and were gone past: the later is read": (
        [(1, 0, "AGENT", None), (2, 1, "GUARDRAIL", "Blocked"), (3, 1, "RETRIEVER", "RetrievalError"),
         (4, 1, "LLM", None)],
        "retrieval", "retrieval_error"),
    "a failed tool gone past, the root errored at the end": (
        [(1, 0, "AGENT", "ToolFailed"), (2, 1, "TOOL", "ToolFailed"), (3, 1, "LLM", None)],
        "tool", "tool_error"),
    "no step failed, a span above the last step did": (
        [(1, 0, "AGENT", None), (2, 1, "CHAIN", "ChainError"), (3, 2, "LLM", None)],
        "agent", ("unclassified_error", "crash")),
    "the last step failed under a root that errored": (
        [(1, 0, "AGENT", "ParseError"), (2, 1, "LLM", None), (3, 1, "TOOL", "ParseError")],
        "tool", "tool_error"),
}


def _payload(shapes: list[Shape]) -> dict[str, Any]:
    t = tid(1)
    spans = []
    for i, (n, parent, kind, error) in enumerate(shapes):
        start = T0 + i * 10 * MS
        attrs: dict[str, Any] = {OI: kind}
        if parent == 0:
            attrs.update({"case.id": "c01", "eval.outcome": "fail"})
        if error is not None:
            attrs["error.type"] = error
        end = T0 + 1_000 * MS - i * MS if parent == 0 else start + 5 * MS
        spans.append(span(t, sid(1, n), f"step {n}", start, end, parent=sid(1, parent) if parent else None,
                          attrs=attrs, status="error" if error else "ok",
                          events=[exception(start + MS, error)] if error else []))
    return request(batch(spans))


def _imported(tmp_path: Path, payload: dict[str, Any]) -> Any:
    from poisson_trace.ingest.prove import read_rows

    path = write(tmp_path / "otel.jsonl", jsonl(payload))
    root = tmp_path / "imported"
    got = run_cli(["import", *otel_argv(path, root, "r", "--failed", "fail", outcome="attr:eval.outcome")])
    assert got.code == 0, got.err
    (row,) = read_rows(root, "r", ("missed",))
    return row


def _swept(tmp_path: Path, payload: dict[str, Any]) -> Any:
    """The same spans as a run Prove swept stores them, in a run of one failed try."""
    from poisson_trace.ingest.prove import read_rows

    root = tmp_path / "swept"
    store = Store(root)
    store.create_run(RunManifest(run_id="r", target_id="r", t_unit="steps", run_salt="s",
                                 axis_types={"row": "categorical"}, backend="local", environment={},
                                 created_at="2026-12-16T10:00:00Z", name="r"))
    config = {"row": "c01"}
    store.append("r", [EpisodeRecord(run_id="r", config_hash=config_hash(config), config=config, seed=0,
                                     replicate_index=0, outcome="unresolved", t=2.0, horizon=8.0, confidence=None,
                                     meta={"trace": from_otel(payload).to_dict()}, error=None, wall_time=1.0,
                                     backend_meta={})])
    store.mark_complete("r")
    (row,) = read_rows(root, "r", ("unresolved",))
    return row


@pytest.mark.parametrize("label", list(CASES))
@pytest.mark.parametrize("way", ["import otel", "a run Prove swept"])
def test_fk_1_the_step_kind_is_the_last_failed_step_s(tmp_path: Path, label: str, way: str) -> None:
    shapes, kind, failures = CASES[label]
    payload = _payload(shapes)
    row = _imported(tmp_path, payload) if way == "import otel" else _swept(tmp_path, payload)
    failure = failures if isinstance(failures, str) else failures[way != "import otel"]
    assert row.result == "fail", (label, way)
    assert (row.error_span_kind, row.failure_kind) == (kind, failure), (label, way)

