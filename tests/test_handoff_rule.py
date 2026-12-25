"""One rule says what a handoff between agents is, and both readers keep it.

A handoff is one agent passing the conversation to another: a tool span that names no tool and is
named ``handoff`` or ``handoff to <Agent>`` (``docs/integrations/otel.md``, "Tool calls"; the
same in ``docs/handover.md``). It is a step and not a tool call; ``where`` and ``compare`` label
it ``handoff``; where it is the step that failed, the failure is one in an agent step.

The same span reads the same whether ``import otel`` reads it from the files or Prove captured it
into its store: a tool span is OpenInference's ``TOOL`` or the GenAI conventions'
``execute_tool``, and Prove reads the GenAI operation first where a span carries both, so a
handoff written in both conventions is still a handoff. The kind is read as Prove reads it, with
spaces at either end dropped, and a ``tool.name`` with no value names no tool.

Each span here is the last step of a conversation that failed on it. It is read both ways, and
each way is held to the answer the table gives, not only to the other way.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from poisson_prove.store import EpisodeRecord, RunManifest, Store, config_hash
from poisson_prove.trace import from_otel

from conftest import run_cli
from otel_support import MS, batch, exception, jsonl, otel_argv, request, sid, span, tid, write

OI = "openinference.span.kind"
OPERATION = "gen_ai.operation.name"
#: Written in place of a value, for an attribute that has none.
NO_VALUE = "\x00no value"
T0 = 1_780_000_000_000 * MS
NAME = "handoff to Billing Agent"

#: A span's attributes and name, and whether it is a handoff.
SPANS: dict[str, tuple[dict[str, Any], str, bool]] = {
    "OpenInference's handoff": ({OI: "TOOL"}, NAME, True),
    "named handoff alone": ({OI: "TOOL"}, "handoff", True),
    "both conventions": ({OI: "TOOL", OPERATION: "execute_tool"}, NAME, True),
    "the GenAI conventions alone": ({OPERATION: "execute_tool"}, NAME, True),
    "the kind with spaces": ({OI: " TOOL "}, NAME, True),
    "the kind in lower case": ({OI: "tool"}, NAME, True),
    "a tool.name with no value": ({OI: "TOOL", "tool.name": NO_VALUE}, NAME, True),
    "a tool.name": ({OI: "TOOL", "tool.name": "lookup"}, "handoff", False),
    "a gen_ai.tool.name": ({OPERATION: "execute_tool", "gen_ai.tool.name": "lookup"}, NAME, False),
    "both conventions and a gen_ai.tool.name": (
        {OI: "TOOL", OPERATION: "execute_tool", "gen_ai.tool.name": "lookup"}, NAME, False),
    "a model call": ({OI: "LLM"}, "handoff", False),
    "an agent": ({OI: "AGENT"}, NAME, False),
    "another name": ({OI: "TOOL"}, "handoffs", False),
    "an underscore": ({OI: "TOOL"}, "handoff_to_billing", False),
}


def _payload(attrs: dict[str, Any], name: str) -> dict[str, Any]:
    """A conversation that fails on its last step, the span under test, after a model call."""
    t, root = tid(1), sid(1, 1)
    spans = [
        span(t, root, "agent", T0, T0 + 100 * MS, attrs={OI: "AGENT", "case.id": "c01", "eval.outcome": "fail"},
             status="ok"),
        span(t, sid(1, 2), "chat", T0 + 10 * MS, T0 + 20 * MS, parent=root, attrs={OI: "LLM"}, status="ok"),
        span(t, sid(1, 3), name, T0 + 30 * MS, T0 + 40 * MS, parent=root, attrs=attrs, status="error",
             events=[exception(T0 + 35 * MS, "HandoffError")]),
    ]
    for one in spans:
        for attr in one["attributes"]:
            if attr["value"] == {"stringValue": NO_VALUE}:
                attr["value"] = {}
    return request(batch(spans))


def _imported(tmp_path: Path, payload: dict[str, Any]) -> tuple[Any, Path]:
    from poisson_trace.ingest.prove import read_rows

    path = write(tmp_path / "otel.jsonl", jsonl(payload))
    root = tmp_path / "imported"
    got = run_cli(["import", *otel_argv(path, root, "r", "--failed", "fail", outcome="attr:eval.outcome")])
    assert got.code == 0, got.err
    (row,) = read_rows(root, "r", ("missed",))
    return row, root


def _captured(tmp_path: Path, payload: dict[str, Any]) -> tuple[Any, Path]:
    """The same spans as Prove's capture stores them, in a run of one failed try."""
    from poisson_trace.ingest.prove import read_rows

    root = tmp_path / "captured"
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
    return row, root


def _said(root: Path, event: str) -> str:
    """What ``where`` says the failed try's last step was."""
    got = run_cli(["where", "r", "--store", str(root), "--event", event, "--by", "kind", "--plain"])
    assert got.code == 0, got.err
    return got.out.splitlines()[0]


@pytest.mark.parametrize("label", list(SPANS))
@pytest.mark.parametrize("way", ["import otel", "Prove's capture"])
def test_hr_1_a_handoff_is_a_step_and_no_tool_call(tmp_path: Path, label: str, way: str) -> None:
    attrs, name, handoff = SPANS[label]
    payload = _payload(attrs, name)
    if way == "import otel":
        row, root = _imported(tmp_path, payload)
        event = "missed"
    else:
        row, root = _captured(tmp_path, payload)
        event = "unresolved"
    calls = [call.name for call in row.tool_calls or ()]
    said = _said(root, event)
    if handoff:
        assert calls == [], (label, way)
        assert row.error_span_kind == "agent", (label, way)
        assert "its last step was a handoff" in said, (label, way, said)
    else:
        assert "its last step was a handoff" not in said, (label, way, said)
        assert row.error_span_kind != "agent" or attrs.get(OI) == "AGENT", (label, way)


@pytest.mark.parametrize("label", [label for label, (_, _, handoff) in SPANS.items() if handoff])
def test_hr_2_an_imported_handoff_is_stored_under_its_own_name(tmp_path: Path, label: str) -> None:
    from poisson_trace.ingest.writer import stored

    attrs, name, _ = SPANS[label]
    _, root = _imported(tmp_path, _payload(attrs, name))
    (trace,) = stored(root, "r")["meta"].tolist()
    trace = json.loads(trace) if isinstance(trace, str) else trace
    names = [s["name"] for s in trace["trace"]["spans"]]
    said = attrs.get("gen_ai.tool.name") or name
    assert said in names and ("handoff" in names) is (said == "handoff"), (label, names)


@pytest.mark.parametrize("label", list(SPANS))
def test_hr_3_the_two_readers_agree(tmp_path: Path, label: str) -> None:
    attrs, name, _ = SPANS[label]
    payload = _payload(attrs, name)
    imported, _ = _imported(tmp_path, payload)
    captured, _ = _captured(tmp_path, payload)
    assert imported.error_span_kind == captured.error_span_kind, label
    assert imported.failure_kind == captured.failure_kind, label
    assert len(imported.tool_calls or ()) == len(captured.tool_calls or ()), label


def test_hr_4_one_rule_kept_in_one_place() -> None:
    import inspect

    from poisson_trace.ingest import otel, prove

    for module in (otel, prove):
        source = inspect.getsource(module)
        assert '+ " to "' not in source and "startswith(HANDOFF" not in source, module.__name__
