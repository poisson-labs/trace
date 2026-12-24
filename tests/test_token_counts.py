"""Tokens and model calls: one rule in both readers, and nothing recorded counted as zero.

The same conversation gives the same numbers whether ``import otel`` reads its spans or Prove
captured them into a run it swept:

- a model call is an ``llm`` span with no ``llm`` span under it, so a framework's model span that
  wraps the client library's own is one call;
- tokens are summed over the model calls: each call's own counts, else those of its nearest
  ``llm`` span above it, each span's counted once; else the roots' own. Counts an agent span
  repeats for its whole run are not added again;
- a call that records only a total is a call with a total;
- tokens in, and tokens out, are known only when every call that recorded counts recorded them;
  the total only when every such call has one, its own or its two sides added.

Prove's stores here are written through Prove's ``Store``, with each trace's spans read by
``poisson_prove.trace.from_otel``, as Prove's capture of OpenTelemetry stores them.
"""

from __future__ import annotations

import json
from collections import defaultdict
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import pytest
from poisson_prove.store import EpisodeRecord, RunManifest, Store, config_hash
from poisson_prove.trace import from_otel

from conftest import run_cli

CAPTURES = Path(__file__).resolve().parent / "fixtures" / "ingest" / "otel"
FIELDS = ("input_tokens", "output_tokens", "total_tokens", "llm_calls")
T0 = 1_796_052_226_815_504_000
MS = 1_000_000


# ---------- the two ways in ----------


def _documents(path: Path) -> list[Mapping[str, Any]]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def _imported(tmp_path: Path, src: Path) -> dict[tuple[str, int], Any]:
    """``import otel``'s rows, by case and repeat: one conversation a trace."""
    from poisson_trace.ingest.prove import read_rows

    store = tmp_path / "imported"
    result = run_cli(
        [
            "import", "otel", str(src), "--store", str(store), "--run", "imported",
            "--episode-from", "trace", "--case-from", "attr:case.id", "--outcome-from", "status",
        ]
    )
    assert result.code == 0, result.err
    (run_dir,) = [p for p in store.iterdir() if (p / "manifest.json").is_file()]
    return {(r.case, r.repeat): r for r in read_rows(store, run_dir.name, ("missed",))}


def _swept(tmp_path: Path, src: Path) -> dict[tuple[str, int], Any]:
    """The rows of a run Prove swept whose every try is one trace of the file, captured as
    Prove's capture stores it, by case and repeat in the order the traces started."""
    from poisson_trace.ingest.prove import read_rows

    by_trace: dict[str, list[Mapping[str, Any]]] = defaultdict(list)
    for doc in _documents(src):
        for resource_spans in doc.get("resourceSpans", []):
            for scope_spans in resource_spans.get("scopeSpans", []):
                for raw in scope_spans.get("spans", []):
                    by_trace[raw["traceId"]].append(
                        {
                            "resource": resource_spans.get("resource", {}),
                            "scopeSpans": [
                                {"scope": scope_spans.get("scope", {}), "spans": [raw]}
                            ],
                        }
                    )
    tries = []
    for held in by_trace.values():
        trace = from_otel({"resourceSpans": held})
        root = next(s for s in trace.spans if s.parent_id is None)
        tries.append((root.start_ns, str((root.attrs or {}).get("case.id")), trace))
    tries.sort(key=lambda t: t[0])
    store = Store(tmp_path / "swept")
    store.create_run(
        RunManifest(
            run_id="swept", target_id="t", t_unit="steps", run_salt="s", axis_types={},
            backend="local", environment={},
        )
    )
    repeats: dict[str, int] = defaultdict(int)
    records, keys = [], {}
    for _, case, trace in tries:
        cfg = {"case": case}
        repeat = repeats[case]
        repeats[case] += 1
        keys[(config_hash(cfg), repeat)] = (case, repeat)
        records.append(
            EpisodeRecord(
                run_id="swept", config_hash=config_hash(cfg), config=cfg, seed=0,
                replicate_index=repeat, outcome="pass", t=1, horizon=10, confidence=None,
                meta={"trace": trace.to_dict()}, error=None, wall_time=1.0, backend_meta={},
            )
        )
    store.append("swept", records)
    store.mark_complete("swept")
    return {keys[(r.case, r.repeat)]: r for r in read_rows(tmp_path / "swept", "swept", ("fail",))}


def _numbers(rows: Mapping[tuple[str, int], Any]) -> dict[tuple[str, int], tuple[Any, ...]]:
    return {key: tuple(getattr(row, f) for f in FIELDS) for key, row in sorted(rows.items())}


# ---------- the captures: both readers agree ----------

#: Captures whose frameworks repeat counts on wrapping spans, MLflow's own form among them, and two
#: that do not.
AGREE = [
    "logfire/old.jsonl",
    "agent-framework/old.jsonl",
    "strands/old.jsonl",
    "crewai/native-old.jsonl",
    "openlit/old.jsonl",
    "openllmetry/old.jsonl",
    "mlflow/native-old.jsonl",
    "mlflow/native-new.jsonl",
]


@pytest.mark.parametrize("capture", AGREE)
def test_a_capture_reads_the_same_through_import_otel_and_a_run_prove_swept(
    tmp_path: Path, capture: str
) -> None:
    src = CAPTURES / capture
    imported = _numbers(_imported(tmp_path, src))
    swept = _numbers(_swept(tmp_path, src))
    assert set(imported) == set(swept)
    assert swept == imported


#: Every try's (in, out, total, model calls) summed over the file, as import otel reads them.
SUMS = {
    "logfire/old.jsonl": (6362, 666, 7028, 44),
    "agent-framework/old.jsonl": (6050, 666, 6716, 44),
    "strands/old.jsonl": (6480, 666, 7146, 44),
    "crewai/native-old.jsonl": (10622, 666, 11288, 50),
    "mlflow/native-old.jsonl": (6372, 666, 7038, 44),
    "mlflow/native-new.jsonl": (8440, 802, 9242, 50),
}


@pytest.mark.parametrize("capture", list(SUMS))
def test_a_run_prove_swept_counts_each_call_once(tmp_path: Path, capture: str) -> None:
    swept = _swept(tmp_path, CAPTURES / capture).values()
    got = tuple(sum(getattr(r, f) or 0 for r in swept) for f in FIELDS)
    assert got == SUMS[capture]


# ---------- spans written here ----------


def _value(value: Any) -> dict[str, Any]:
    if isinstance(value, str):
        return {"stringValue": value}
    return {"intValue": str(value)}


def _file(path: Path, spans: Sequence[tuple[str, str | None, Mapping[str, Any]]]) -> Path:
    """One trace, one span a (id, parent, attributes), each started a millisecond after the one
    before; the first is the root and carries the case."""
    raws = []
    for at, (sid, parent, attrs) in enumerate(spans):
        raw: dict[str, Any] = {
            "traceId": "6c310023b744fb518d15208c6b5ae34c",
            "spanId": sid,
            "name": "span",
            "startTimeUnixNano": str(T0 + at * MS),
            "endTimeUnixNano": str(T0 + 100 * MS - at * MS),
            "attributes": [{"key": k, "value": _value(v)} for k, v in attrs.items()],
            "status": {"code": 1},
        }
        if parent is not None:
            raw["parentSpanId"] = parent
        raws.append(raw)
    raws[0]["attributes"].append({"key": "case.id", "value": {"stringValue": "c01"}})
    doc = {
        "resourceSpans": [
            {"resource": {"attributes": []}, "scopeSpans": [{"scope": {"name": "a"}, "spans": raws}]}
        ]
    }
    path.write_text(json.dumps(doc) + "\n")
    return path


ROOT = "a000000000000001"
CHAT = {"gen_ai.operation.name": "chat"}
AGENT = {"gen_ai.operation.name": "invoke_agent"}


def _calls(*usages: Mapping[str, int], agent: Mapping[str, int] | None = None) -> list[Any]:
    """An agent root, with ``agent``'s counts on it, over one model call per usage."""
    out: list[Any] = [(ROOT, None, {**AGENT, **(agent or {})})]
    for n, usage in enumerate(usages, 2):
        out.append((f"a00000000000000{n}", ROOT, {**CHAT, **usage}))
    return out


def _both(tmp_path: Path, spans: Sequence[Any]) -> tuple[tuple[Any, ...], tuple[Any, ...]]:
    src = _file(tmp_path / "t.json", spans)
    (imported,) = _numbers(_imported(tmp_path, src)).values()
    (swept,) = _numbers(_swept(tmp_path, src)).values()
    return imported, swept


IN, OUT, TOTAL = "gen_ai.usage.input_tokens", "gen_ai.usage.output_tokens", "gen_ai.usage.total_tokens"


def test_counts_an_agent_span_repeats_for_its_run_are_not_added_again(tmp_path: Path) -> None:
    spans = _calls({IN: 100, OUT: 10}, {IN: 200, OUT: 20}, agent={IN: 300, OUT: 30})
    assert _both(tmp_path, spans) == ((300, 30, 330, 2), (300, 30, 330, 2))


def test_a_model_span_that_wraps_the_client_s_is_one_call(tmp_path: Path) -> None:
    spans = [
        (ROOT, None, AGENT),
        ("a000000000000002", ROOT, {**CHAT, IN: 100, OUT: 10}),
        ("a000000000000003", "a000000000000002", {**CHAT, IN: 100, OUT: 10}),
        ("a000000000000004", ROOT, {**CHAT, IN: 200, OUT: 20}),
    ]
    assert _both(tmp_path, spans) == ((300, 30, 330, 2), (300, 30, 330, 2))


def test_the_wrapping_span_s_counts_stand_for_a_call_that_recorded_none(tmp_path: Path) -> None:
    spans = [
        (ROOT, None, AGENT),
        ("a000000000000002", ROOT, {**CHAT, IN: 100, OUT: 10}),
        ("a000000000000003", "a000000000000002", CHAT),
    ]
    assert _both(tmp_path, spans) == ((100, 10, 110, 1), (100, 10, 110, 1))


def test_with_no_call_carrying_counts_the_root_s_own_are_read(tmp_path: Path) -> None:
    spans = _calls({}, {}, agent={IN: 120, OUT: 30})
    assert _both(tmp_path, spans) == ((120, 30, 150, 2), (120, 30, 150, 2))


def test_an_output_a_call_did_not_record_leaves_output_and_total_unrecorded(
    tmp_path: Path,
) -> None:
    spans = _calls({IN: 100, OUT: 50}, {IN: 200})
    assert _both(tmp_path, spans) == ((300, None, None, 2), (300, None, None, 2))


def test_an_input_a_call_did_not_record_leaves_input_and_total_unrecorded(
    tmp_path: Path,
) -> None:
    spans = _calls({IN: 100, OUT: 50}, {OUT: 20})
    assert _both(tmp_path, spans) == ((None, 70, None, 2), (None, 70, None, 2))


def test_a_side_a_call_recorded_with_its_total_still_leaves_that_side_unrecorded(
    tmp_path: Path,
) -> None:
    spans = _calls({IN: 100, OUT: 50}, {IN: 200, TOTAL: 230})
    assert _both(tmp_path, spans) == ((300, None, 380, 2), (300, None, 380, 2))


@pytest.mark.parametrize("key", ["llm.token_count.total", "gen_ai.usage.total_tokens"])
def test_a_call_that_records_only_a_total_is_counted(tmp_path: Path, key: str) -> None:
    assert _both(tmp_path, _calls({key: 300})) == ((None, None, 300, 1), (None, None, 300, 1))


def test_a_total_only_call_adds_its_total_to_the_others(tmp_path: Path) -> None:
    spans = _calls({IN: 10, OUT: 5, TOTAL: 15}, {TOTAL: 300})
    assert _both(tmp_path, spans) == ((None, None, 315, 2), (None, None, 315, 2))


def test_a_call_that_recorded_no_counts_is_not_a_call_with_missing_counts(
    tmp_path: Path,
) -> None:
    """A call that failed before its model answered records nothing, and leaves the sum of the
    calls that did."""
    spans = _calls({IN: 100, OUT: 50}, {})
    assert _both(tmp_path, spans) == ((100, 50, 150, 2), (100, 50, 150, 2))
