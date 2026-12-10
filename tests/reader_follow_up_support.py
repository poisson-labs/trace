"""Helpers for ``tests/test_reader_follow_up_rules.py``: the fixtures of
``tests/fixtures/reader-follow-up`` (read through ``make.py``'s own row names), stores of one row
built from ``make.py``'s shapes, imports of the OTLP files into a folder of the test's own, and
the pins main read on the older stores (``main-pins.json``, taken by ``make_main_pins.py``)."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
import math
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from api_support import Ran, cli, cli_import
from conftest import FIXTURES

FIXTURE = FIXTURES / "reader-follow-up"
STORE = FIXTURE / "store"
BREAK_STORE = FIXTURE / "break-store"
OLD_IMPORT = FIXTURE / "old-import"
OTLP = FIXTURE / "otlp"
PINS = FIXTURE / "main-pins.json"
RUNS = {"rf-a": "20261209T100000Z-7fa0", "rf-declared": "20261209T110000Z-7fb0",
        "rf-carried": "20261209T120000Z-7fc0", "rf-break": "20261209T130000Z-7fd0"}
RF_A_FAILED = ("app_error", "max_turns", "unresolved")
BREAK_FAILED = ("failed",)
OLD_RUN = "rf-old"
IMPORT_FAILED = ("app_error", "unresolved")
LIMIT = "Max turns exceeded: {'max_turns': 3}"
#: The digest of the built-in rules' document, ``poisson.trace-taxonomy/1``, no team rules.
DIGEST_1 = "0c4fdf47aa7f7f88f5f1c3712bd2f662d8aafac08e6dfa50a84107c2c75706ba"
#: The outcome words that are a pass in the older stores; every other word a run carries is
#: read as a failure, so that every row the classification reaches is classified.
PASS_WORDS = ("resolved", "solved", "passed", "completed")
#: The stores whose rows main's pins hold, each by its folder under tests/fixtures.
PINNED_STORES = ("cs", "humaneval", "tau2", "scenario-filter/store", "prove-stores/prove-0.0.1",
                 "prove-stores/prove-0.1.3", "prove-stores/prove-0.4.0", "lab-conversations/store")
#: The rows of those stores that read a new kind: (store, run, ``HASH:REPLICATE``) to (main's
#: kind, the new kind), filled from the pins by ``moved_rows``.
CS_RECORD, CS_REPLAY = "20260925T234602Z-3ea0", "20260925T235434Z-af48"
LC_A = "20261208T100000Z-1ca0"


def make_module() -> Any:
    """``tests/fixtures/reader-follow-up/make.py``, imported."""
    spec = importlib.util.spec_from_file_location("reader_follow_up_make", FIXTURE / "make.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def pins() -> dict[str, Any]:
    return json.loads(PINS.read_text(encoding="utf-8"))


# ---------- reading a store by its rows' names ----------


def _configs(root: Path, run_id: str) -> dict[str, dict[str, Any]]:
    """Each stored row's config, by its hash."""
    from poisson_trace.ingest.writer import stored

    frame = stored(root, run_id)
    out = {}
    for record in frame.to_dict("records"):
        config = record["config"]
        out[str(record["config_hash"])] = json.loads(config) if isinstance(config, str) else dict(config)
    return out


def named(root: Path, run_id: str, failed: Sequence[str], **kw: Any) -> dict[str, Any]:
    """The rows of a run as ``read_rows`` gives them, by their config's ``row``."""
    from poisson_trace.ingest.prove import read_rows

    configs = _configs(root, run_id)
    return {configs[row.case]["row"]: row for row in read_rows(root, run_id, failed, **kw)}


def rf_a(**kw: Any) -> dict[str, Any]:
    return named(STORE, RUNS["rf-a"], RF_A_FAILED, **kw)


def rf_break(**kw: Any) -> dict[str, Any]:
    return named(BREAK_STORE, RUNS["rf-break"], BREAK_FAILED, **kw)


def stored_records(root: Path, run_id: str) -> dict[str, dict[str, Any]]:
    """Each stored record, by its config's ``row``, its ``meta`` decoded."""
    from poisson_trace.ingest.writer import stored

    out = {}
    for record in stored(root, run_id).to_dict("records"):
        meta = record["meta"]
        record["meta"] = json.loads(meta) if isinstance(meta, str) else meta
        config = record["config"]
        config = json.loads(config) if isinstance(config, str) else config
        out[config["row"]] = record
    return out


# ---------- a store of one row, from make.py's shapes ----------


def one_row(tmp: Path, trees: list[Any], outcome: str | None, *, error: str | None = None,
            failed: Sequence[str] = RF_A_FAILED, meta: dict[str, Any] | None = None, **kw: Any) -> Any:
    """A Prove store of one row holding ``trees`` as its trace, read back as ``read_rows``
    gives it: 3 steps of a horizon of 8, as ``rf-a``'s rows. ``meta`` is added to the row's meta."""
    from poisson_prove.executor import derive_seed
    from poisson_prove.store import EpisodeRecord, RunManifest, Store, config_hash
    from poisson_prove.trace import Span, Trace
    from poisson_trace.ingest.prove import read_rows

    make = make_module()
    root, run_id, salt = tmp / "one-row", "20261209T150000Z-7ff0", "7f000000000000ff"
    store = Store(root)
    store.create_run(RunManifest(run_id=run_id, target_id="one-row", t_unit="turns", run_salt=salt,
                                 axis_types={"row": "categorical"}, backend="local",
                                 environment={}, created_at="2026-12-09T15:00:00Z", name="one-row"))
    spans = tuple(
        Span(span_id=p.span_id, parent_id=p.parent_id, kind=p.node.kind, name=p.node.name,
             start_ns=p.start, end_ns=p.end, input=None, output=None, tokens=p.node.tokens,
             error=p.node.error, attrs=dict(p.node.attrs), operation=p.node.operation)
        for p in make.place(trees, 0, 0))
    config = {"row": "X"}
    h = config_hash(config)
    meta = {**(meta or {}), "trace": Trace(spans=spans, source="record").to_dict()}
    if error is not None:
        record = EpisodeRecord.errored(run_id=run_id, config=config, seed=derive_seed(salt, h, 0),
                                       replicate_index=0, error=error, wall_time=1.0, meta=meta)
    else:
        record = EpisodeRecord(run_id=run_id, config_hash=h, config=config, seed=derive_seed(salt, h, 0),
                               replicate_index=0, outcome=outcome, t=3.0, horizon=8.0, confidence=None,
                               meta=meta, error=None, wall_time=1.0, backend_meta={})
    store.append(run_id, [record])
    store.mark_complete(run_id)
    (row,) = read_rows(root, run_id, failed, **kw)
    return row


# ---------- imports ----------


def import_argv(path: Path, run: str, store: str = "imp") -> list[str]:
    return ["otel", str(path), "--store", store, "--run", run,
            "--episode-from", "attr:poisson_prove.episode", "--case-from", "attr:case.id",
            "--outcome-from", "attr:eval.outcome", *[a for w in IMPORT_FAILED for a in ("--failed", w)]]


def imported(work: Path, name: str, run: str | None = None, *, store: str = "imp") -> tuple[Ran, dict[str, Any]]:
    """Import ``otlp/<name>`` into ``work/<store>`` as one run; the import's output and its rows
    as ``read_rows`` gives them, by case."""
    from poisson_trace.ingest.prove import read_rows

    run = run or name.removesuffix(".jsonl")
    got = cli_import(work, import_argv(OTLP / name, run, store))
    assert got.code == 0, (name, got.err)
    rows = read_rows(work / store, run, IMPORT_FAILED)
    return got, {row.case: row for row in rows}


def files_under(root: Path) -> list[Path]:
    return sorted(p for p in root.rglob("*") if p.is_file())


def compare_json(work: Path, store: str, a: str, b: str, *events: str) -> tuple[int, dict[str, Any] | None]:
    argv = ["compare", a, b, "--store", store, "--json", *[x for e in events for x in ("--event", e)]]
    got = cli(work, argv)
    return got.code, json.loads(got.out) if got.code == 0 and got.out.strip() else None


# ---------- the digests ----------


def compact(doc: Mapping[str, Any]) -> str:
    """A document as the rule set's digest reads it: compact, key-sorted JSON."""
    return json.dumps(doc, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


# ---------- the older stores ----------


def runs_of(folder: str) -> list[str]:
    root = FIXTURES / folder
    return sorted(p.name for p in root.iterdir() if p.is_dir() and (p / "manifest.json").exists())


def failed_words(folder: str, run_id: str) -> tuple[str, ...]:
    """Every outcome word the run carries but the pass words, sorted."""
    from poisson_trace.ingest.writer import stored

    frame = stored(FIXTURES / folder, run_id)
    words = {str(w) for w in frame["outcome"].dropna().unique()}
    return tuple(sorted(words - set(PASS_WORDS)))


def read_fields(folder: str, run_id: str) -> dict[str, list[Any]]:
    """Each row's failure kind, error type and error span kind, by ``HASH:REPLICATE``."""
    from poisson_trace.ingest.prove import read_rows

    rows = read_rows(FIXTURES / folder, run_id, failed_words(folder, run_id))
    return {f"{r.case}:{r.repeat}": [r.failure_kind, r.error_type, r.error_span_kind] for r in rows}


# ---------- tokens, as the store holds them ----------


def whole(value: Any) -> int | None:
    """A count: a whole number at or above zero that is not a boolean."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if value >= 0 else None
    if isinstance(value, float) and math.isfinite(value) and value.is_integer() and value >= 0:
        return int(value)
    return None


def expected_tokens(spans: Sequence[Mapping[str, Any]], customer: set[str]) -> tuple[int | None, int | None]:
    """Tokens in and out of a conversation: over the spans that are not the simulated customer's,
    Prove's own count per side, else, on a model span, OpenInference's count in its attributes."""
    sides: dict[str, list[int]] = {"in": [], "out": []}
    names = {"in": "llm.token_count.prompt", "out": "llm.token_count.completion"}
    for span in spans:
        if span.get("span_id") in customer:
            continue
        tokens = span.get("tokens") if isinstance(span.get("tokens"), Mapping) else {}
        attrs = span.get("attrs") if isinstance(span.get("attrs"), Mapping) else {}
        for side in sides:
            held = whole(tokens.get(side)) if tokens else None
            if held is None and span.get("kind") == "llm":
                held = whole(attrs.get(names[side]))
            if held is not None:
                sides[side].append(held)
    return (sum(sides["in"]) if sides["in"] else None, sum(sides["out"]) if sides["out"] else None)
