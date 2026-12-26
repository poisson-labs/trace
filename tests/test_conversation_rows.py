"""The three keys every imported row's record gains (``source_id``, ``started_at``, ``ended``),
a store written before them, the promise that names the documents stable, the two readers'
pages, and the command lines' imports.

- CV.36: ``RECORD_KEYS`` is the 29 keys of 0.5.3, then the three, then the six of the service a
  conversation ran in and its memory calls; ``Row`` has the three as keyword fields that default
  to None; every reader's rows carry all 38, a reader that reads no conversations writes the
  three as null, and every reader but ``otel`` writes the six as null.
- CV.37: ``source_id`` is the trace id, the shared value in its written form, or the root run's
  id, as the tests' own extractor reads it, and null on the experiment page's CSV; ``started_at``
  is the conversation's first start; ``ended`` is false exactly when the agent's last root never
  ended.
- CV.38: a run, and a copy of its store with the three keys taken off every record, read the same
  through every verb.
- CV.39: a store written by 0.2.0 reads with ``runs``, ``where`` and as folders for ``fix-check``,
  and its rows have the three as None.
- CV.40: ``docs/handover.md`` names ``poisson-trace.conversation/1`` among its documents, names it
  and the imported row's record stable with ``poisson-trace.import/1``, and lists their keys;
  the import's document on every reader keeps its sixteen keys.
- CV.41: the ``otel`` and ``langsmith`` pages each have a section on ``conversation``; the
  sentence naming it the one command that prints text is in three pages and no other; every
  setting the ``otel`` page's table names is set by a committed capture.
- CV.53: the command lines import nothing new, and the API tests that hold their imports and the
  public names are as they were.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import re
import shutil
from pathlib import Path
from typing import Any

import pytest
from conversation_support import (
    CONVERSATION_FIXTURES,
    LS,
    OTEL,
    OTEL_DEFAULT,
    R_CSV,
    R_SESSION,
    S_020,
    SETTING_EXPORT,
    SETTING_OTEL,
    SETTING_PULL,
    Capture,
    conversation,
    conversations_of,
    document,
    import_in,
    p_otel,
)
from look_support import chdir, trace, trace_import

REPO = Path(__file__).resolve().parent.parent
DOCS = REPO / "docs"
HANDOVER = DOCS / "handover.md"
#: ``RECORD_KEYS`` as 0.5.3 writes it.
TODAY = ("schema", "case", "repeat", "outcome", "failure_kind", "error_type", "error_span_kind", "wall_time_s",
         "working_time_s", "ttft_s", "input_chars", "output_chars", "input_tokens", "output_tokens", "cached_tokens",
         "reasoning_tokens", "total_tokens", "cost_usd", "steps", "horizon", "llm_calls", "tool_call_count",
         "tool_error_count", "tool_calls", "retries", "score", "scores", "feedback", "signals")
THREE = ("source_id", "started_at", "ended")
SIX = ("service_name", "service_namespace", "service_version", "deployment_environment", "memory_call_count",
       "memory_calls")
STARTED = "2026-11-30T15:00:00Z"


def _records(store: Path, run: str) -> list[dict[str, Any]]:
    from poisson_prove.store import Store

    df = Store(store).read(run, meta=True, trace="envelope")
    return [dict(m["trace_signals"]) for m in df["meta"]]


# ---------- every reader's import ----------


def _reader_imports(work: Path) -> dict[str, tuple[list[str], Path]]:
    """Each reader's import of its own committed fixture, from inside ``work``: the words and the
    folder to run them from."""
    from api_support import IMPORT_ARGV, workspace
    from braintrust_support import bt_argv
    from braintrust_support import export as bt_export
    from weave_support import export as wv_export
    from weave_support import wv_argv

    ws = workspace(work)
    out: dict[str, tuple[list[str], Path]] = {}
    for reader in ("deepeval", "ragas", "table", "junit", "promptfoo", "inspect", "openai-evals"):
        argv = [w if w != "new-store" else f"store-{reader}" for w in IMPORT_ARGV[reader]]
        out[reader] = (argv, ws)
    out["langsmith"] = (["langsmith", str(LS / "cli" / "baseline-runs.jsonl"), "--store", str(work / "store-ls"),
                         "--run", "ls", "--started", STARTED, "--case-from", "metadata:ls_example_case",
                         "--outcome-from", "status"], work)
    out["braintrust"] = (bt_argv(bt_export("baseline", "fetch"), work / "store-bt", "bt"), work)
    out["weave"] = (wv_argv(wv_export("baseline", "expanded"), work / "store-wv", "wv"), work)
    out["otel"] = (["otel", str(OTEL / "crash" / "crash.jsonl"), "--store", str(work / "store-otel"), "--run",
                    "otel", "--started", STARTED, *OTEL_DEFAULT], work)
    return out


def _store_and_run(argv: list[str], cwd: Path) -> tuple[Path, str]:
    store = Path(argv[argv.index("--store") + 1])
    return (store if store.is_absolute() else cwd / store), argv[argv.index("--run") + 1]


READERS_ALL = ("deepeval", "ragas", "table", "junit", "promptfoo", "inspect", "openai-evals", "langsmith",
               "braintrust", "weave", "otel")


# ---------- CV.36 ----------


def test_cv_36_record_keys_are_the_32_and_then_the_six() -> None:
    from poisson_trace.ingest.writer import RECORD_KEYS

    assert tuple(RECORD_KEYS) == (*TODAY, *THREE, *SIX)


def test_cv_36_a_row_has_the_three_as_keyword_fields_defaulting_to_none() -> None:
    from poisson_trace.ingest.rows import Row

    fields = {f.name: f for f in dataclasses.fields(Row)}
    for name in THREE:
        assert name in fields, name
        assert fields[name].kw_only and fields[name].default is None, name


@pytest.mark.parametrize("reader", READERS_ALL)
def test_cv_36_every_reader_s_rows_carry_all_38(tmp_path: Path, reader: str) -> None:
    argv, cwd = _reader_imports(tmp_path)[reader]
    with chdir(cwd):
        ran = trace_import(argv)
    assert ran.code == 0, ran.err
    store, run = _store_and_run(argv, cwd)
    records = _records(store, run)
    assert records
    for record in records:
        assert set(record) == {*TODAY, *THREE, *SIX}, sorted(set(record) ^ {*TODAY, *THREE, *SIX})
        if reader not in ("langsmith", "otel"):
            assert [record[k] for k in THREE] == [None, None, None]
        if reader != "otel":
            assert [record[k] for k in SIX] == [None] * 6


# ---------- CV.37 ----------


def _imported(work: Path, capture: Capture) -> list[dict[str, Any]]:
    from conversation_support import imported_records

    return imported_records(work, capture.reader, capture.files, capture.declarations)


@pytest.mark.parametrize("capture", [*CONVERSATION_FIXTURES, *R_SESSION], ids=lambda c: c.name)
def test_cv_37_source_id_started_at_and_ended_are_the_conversation_s(tmp_path: Path, capture: Capture) -> None:
    records = _imported(tmp_path, capture)
    expected = {e.id: e for e in conversations_of(capture)}
    assert sorted(r["source_id"] for r in records) == sorted(expected)
    for r in records:
        e = expected[r["source_id"]]
        assert (r["started_at"], r["ended"]) == (e.started_at, e.ended), r["source_id"]
        if capture.reader == "otel" and capture.episode == "trace":
            assert r["source_id"] == e.traces[0]


@pytest.mark.parametrize("csv", R_CSV, ids=lambda p: p.name)
def test_cv_37_the_experiment_page_s_csv_has_no_source_id(tmp_path: Path, csv: Path) -> None:
    from conversation_support import imported_records

    records = imported_records(tmp_path, "langsmith", [csv], ["--case-from", "example", "--outcome-from", "status"])
    assert records
    for r in records:
        assert [r[k] for k in THREE] == [None, None, None]


def test_cv_37_the_agent_s_last_root_decides_ended(tmp_path: Path) -> None:
    p = p_otel(tmp_path / "files")
    from conversation_support import imported_records

    records = {r["source_id"]: r for r in imported_records(tmp_path, p.reader, p.files, p.declarations)}
    # conv-b's last agent trace never ended; conv-c's last trace is a simulated customer's that
    # never ended, after an agent's trace that did
    assert (records["conv-a"]["ended"], records["conv-b"]["ended"], records["conv-c"]["ended"]) == (True, False, True)
    for cid, r in records.items():
        doc = document(conversation(tmp_path, *p.argv(cid)))
        assert doc["ended"] == r["ended"]


# ---------- CV.38 ----------


def _strip_three(store: Path) -> int:
    """Take the three keys off every stored row's record, in place; how many records held one."""
    import pyarrow as pa
    import pyarrow.parquet as pq

    held = 0
    for part in sorted(store.glob("*/episodes/*.parquet")):
        table = pq.read_table(part)
        metas = []
        for text in table.column("meta").to_pylist():
            meta = json.loads(text)
            record = meta.get("trace_signals") or {}
            if any(k in record for k in THREE):
                held += 1
            for k in THREE:
                record.pop(k, None)
            metas.append(json.dumps(meta, separators=(",", ":"), sort_keys=True, ensure_ascii=False))
        at = table.schema.get_field_index("meta")
        table = table.set_column(at, table.schema.field(at), pa.array(metas, type=pa.string()))
        pq.write_table(table, part)
    return held


def _views(store: Path, out: Path) -> list[tuple[int, str, str]]:
    """What every verb prints of runs ``a`` and ``b`` of ``store``, from one folder."""
    ev = ["--event", "missed"]
    s = ["--store", str(store)]
    lines = [
        ["runs", *s, *ev, "--json"],
        ["where", "a", *s, *ev, "--json"],
        ["compare", "a", "b", *s, *ev, "--max-mde-hr", "2", "--json"],
        ["fix-check", "a", "b", *s, *ev, "--inputs", "all", "--max-mde", "0.5", "--json"],
        ["changes", "a", "b", *s, *ev, "--json"],
    ]
    shown = []
    for argv in lines:
        ran = trace(argv)
        shown.append((ran.code, ran.out, ran.err))
    if out.exists():
        shutil.rmtree(out)
    made = trace(["fix-check", "a", "b", *s, *ev, "--inputs", "all", "--max-mde", "0.5", "--out", str(out)])
    shown.append((made.code, made.out, made.err))
    for argv in (["report", str(out)], ["handover", "--check", str(out)]):
        ran = trace(argv)
        shown.append((ran.code, ran.out, ran.err))
    return shown


@pytest.mark.parametrize("capture", CONVERSATION_FIXTURES, ids=lambda c: c.name)
def test_cv_38_every_verb_reads_a_run_the_same_without_the_three(tmp_path: Path, capture: Capture) -> None:
    store = tmp_path / "store"
    for run in ("a", "b"):
        ran = import_in(tmp_path, capture.reader, *[str(f) for f in capture.files], "--store", str(store), "--run",
                        run, "--started", STARTED, *capture.declarations)
        assert ran.code == 0, ran.err
    with chdir(tmp_path):
        before = _views(store, tmp_path / "bundle")
    assert _strip_three(store) > 0, "no stored record holds the three keys"
    with chdir(tmp_path):
        after = _views(store, tmp_path / "bundle")
    assert after == before


# ---------- CV.39 ----------


def test_cv_39_a_store_written_by_0_2_0_reads(tmp_path: Path) -> None:
    store = tmp_path / "store-0.2.0"
    shutil.copytree(S_020, store)
    runs = trace(["runs", "--store", str(store), "--json"])
    where = trace(["where", "old", "--store", str(store), "--event", "missed"])
    fix = trace(["fix-check", str(store / "old"), str(store / "new"), "--event", "missed", "--inputs", "all",
                 "--max-mde", "0.5"])
    assert (runs.code, where.code, fix.code) == (0, 0, 0), runs.err + where.err + fix.err
    assert sorted(r["name"] for r in json.loads(runs.out)["runs"]) == ["new", "old"]


def test_cv_39_its_rows_read_back_with_the_three_as_none() -> None:
    from poisson_trace.ingest.prove import read_rows

    for run in ("old", "new"):
        rows = read_rows(S_020, run, ("missed",))
        assert len(rows) == 16
        for row in rows:
            assert (row.source_id, row.started_at, row.ended) == (None, None, None)


# ---------- CV.40 ----------

TEN = ("poisson-trace.where/1", "poisson-trace.compare/1", "poisson-trace.runs/1", "poisson-trace.fix-check/2",
       "poisson-trace.changes/2", "poisson-trace.init/1", "poisson-trace.doctor/1", "poisson-trace.import/1",
       "poisson-trace.ui/1", "poisson-trace.conversation/1")
IMPORT_KEYS = ("schema", "verdict", "sentence", "run", "store", "tool", "files", "declared", "started", "rows",
               "cases", "repeats", "outcomes", "no_outcome", "counts", "next")
NAMED_KEYS = {
    "poisson-trace.import/1": ("rows", "outcomes.met", "outcomes.missed", "no_outcome", "tool", "run", "files[].name",
                               "files[].sha256", "declared", "started.zone", "started.note", "pull", "verdicts"),
    "poisson-trace.conversation/1": ("schema", "reader", "versions", "id", "case", "turns", "tool_calls", "ended",
                                     "not_held", "capture_setting", "note", "readers"),
    "poisson.trace-signals/1": ("case", "failure_kind", "steps", "tool_call_count", "source_id", "started_at", "ended"),
}


def _paragraphs(text: str) -> list[str]:
    return [" ".join(p.split()) for p in re.split(r"\n\s*\n", text)]


def test_cv_40_the_list_of_documents_names_conversation() -> None:
    text = HANDOVER.read_text(encoding="utf-8")
    (listing,) = [p for p in _paragraphs(text) if p.startswith("`result.json` holds every number")]
    named = re.findall(r"`(poisson-trace\.[a-z-]+/\d+)`", listing)
    assert tuple(named) == TEN, named


def test_cv_40_the_stable_sentence_names_import_conversation_and_the_record() -> None:
    text = HANDOVER.read_text(encoding="utf-8")
    stable = [p for p in _paragraphs(text) if "stable under this promise" in p]
    assert len(stable) == 1, stable
    for name in ("poisson-trace.import/1", "poisson-trace.conversation/1", "poisson.trace-signals/1"):
        assert f"`{name}`" in stable[0], name


def test_cv_40_the_page_lists_the_keys_named_stable() -> None:
    text = HANDOVER.read_text(encoding="utf-8")
    for schema, keys in NAMED_KEYS.items():
        assert f"`{schema}`" in text
        for key in keys:
            assert f"`{key}`" in text, (schema, key)
    for word in ("status", "attr:KEY", "evaluation:NAME", "verdicts", "feedback:KEY", "metadata:KEY"):
        assert f"`{word}`" in text, word


@pytest.mark.parametrize("reader", READERS_ALL)
def test_cv_40_the_import_s_document_keeps_its_sixteen_keys(tmp_path: Path, reader: str) -> None:
    argv, cwd = _reader_imports(tmp_path)[reader]
    with chdir(cwd):
        ran = trace_import([*argv, "--json"])
    assert ran.code == 0, ran.err
    doc = json.loads(ran.out)
    assert tuple(k for k in doc if k not in ("pull", "verdicts")) == IMPORT_KEYS, list(doc)
    assert {"at", "from"} <= set(doc["started"]) <= {"at", "from", "zone", "note"}, doc["started"]


# ---------- CV.41 ----------

SENTENCE = "the one command that prints text from your traces"


#: A heading that names the command: its verb in code, or the whole command.
COMMAND_HEADING = re.compile(r"`(?:poisson-trace )?conversation`|poisson-trace conversation")


def _section(text: str) -> str:
    """The section whose heading names the ``conversation`` command: from its heading to the next
    heading of its level or above."""
    lines = text.splitlines()
    for at, line in enumerate(lines):
        heading = re.match(r"^(#+) (.*)$", line)
        if heading and COMMAND_HEADING.search(heading.group(2)):
            level = len(heading.group(1))
            end = next((j for j in range(at + 1, len(lines))
                        if (m := re.match(r"^(#+) ", lines[j])) and len(m.group(1)) <= level), len(lines))
            return "\n".join(lines[at:end])
    raise AssertionError("no section's heading names the conversation command")


@pytest.mark.parametrize("page,settings", [
    ("otel.md", ("OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT", "enable_sensitive_data=True",
                 "TRACELOOP_TRACE_CONTENT")),
    ("langsmith.md", (SETTING_EXPORT, SETTING_PULL)),
])
def test_cv_41_each_reader_s_page_has_a_section_on_conversation(page: str, settings: tuple[str, ...]) -> None:
    section = _section((DOCS / "integrations" / page).read_text(encoding="utf-8"))
    flat = " ".join(section.split())
    assert SENTENCE in flat.lower() or SENTENCE in flat
    for setting in settings:
        assert setting in flat, setting
    if page == "otel.md":
        assert SETTING_OTEL in flat


def test_cv_41_the_sentence_is_in_three_pages_and_no_other() -> None:
    holding = sorted(str(p.relative_to(DOCS)) for p in DOCS.rglob("*.md")
                     if SENTENCE in " ".join(p.read_text(encoding="utf-8").split()).lower())
    assert holding == ["commands.md", "integrations/langsmith.md", "integrations/otel.md"], holding


def test_cv_41_every_setting_the_otel_table_names_is_set_by_a_capture() -> None:
    section = _section((DOCS / "integrations" / "otel.md").read_text(encoding="utf-8"))
    rows = [line for line in section.splitlines() if line.startswith("|") and not set(line) <= set("|-: ")]
    named = [code for line in rows for code in re.findall(r"`([^`]+)`", line)]
    settings = [c for c in named if re.match(r"^[A-Z][A-Z0-9_]+=", c) or "(" in c]
    assert len(settings) >= 3, named
    captures = "\n".join(p.read_text(encoding="utf-8") for p in OTEL.glob("*/capture.py"))
    for setting in settings:
        if "(" in setting:
            inner = setting[setting.index("(") + 1:setting.rindex(")")]
            assert inner in captures and setting.split("(")[0].split(".")[-1] in captures, setting
        else:
            assert setting.split("=")[0] in captures, setting


# ---------- CV.53 ----------

#: What each command line imports at 0.5.3, every import statement of the file.
IMPORTS = {
    "cli.py": {"__future__", "__future__.annotations", "argparse", "collections.abc", "collections.abc.Callable",
               "collections.abc.Collection", "collections.abc.Mapping", "collections.abc.Sequence", "functools", "json",
               "poisson_trace", "poisson_trace.api", "poisson_trace.commands", "poisson_trace.ingest",
               "poisson_trace.ingest.cli", "poisson_trace.look", "sys", "typing", "typing.Any"},
    "ingest/cli.py": {"__future__", "__future__.annotations", "argparse", "collections.abc", "collections.abc.Callable",
                      "collections.abc.Mapping", "collections.abc.Sequence", "functools", "json", "poisson_trace",
                      "poisson_trace.api", "poisson_trace.look", "sys", "typing", "typing.Any"},
}
#: The two API tests as 0.5.3 holds them.
HELD = {"test_api_thin.py": "6bbcc060d6f0789d0f3b269c995306dfb2c971dc15e21db938a51e65ebdb5d1f",
        "test_api_surface.py": "3599dd2a6c581f45508e58316691e18f4cedd63a559c609fd32e18cde4933708"}


def test_cv_53_the_command_lines_import_nothing_new(tmp_path: Path) -> None:
    from api_support import PACKAGE, imports_of

    p = p_otel(tmp_path)
    document(conversation(tmp_path, *p.argv("conv-a")))
    for name, held in IMPORTS.items():
        assert {m for m, _line in imports_of(PACKAGE / name)} == held, name


def test_cv_53_the_api_tests_are_as_they_were() -> None:
    for name, digest in HELD.items():
        assert hashlib.sha256((REPO / "tests" / name).read_bytes()).hexdigest() == digest, name

