"""A case id, an input's key and a span id that hold a lone surrogate are written as their digest.

A case id or a span id that is not printable is written as ``sha256:`` and 16 hex digits, and an
input's case key as ``input:`` and 12. Text holding half of a surrogate pair (a JSON source writes
it ``"\\ud800abc"``) is not printable and has no UTF-8 bytes, so its digest is taken over the
bytes the surrogate would be written as, which is how a conversation's id and a name are written.
Every text that can be encoded keeps the digest it had. Each reader whose case id or input key
held one ended in an unexpected failure, and so did ``where --timings`` on a span id."""

from __future__ import annotations

import gzip
import hashlib
import json
from pathlib import Path
from typing import Any

import pytest
from look_support import trace, trace_import
from poisson_prove import trace as prove_trace
from poisson_prove.store import EpisodeRecord, RunManifest, Store, config_hash

from poisson_trace import steps
from poisson_trace.ingest import rows, verdicts
from poisson_trace.ingest.prove import read_rows

TESTS = Path(__file__).resolve().parent
INGEST = TESTS / "fixtures" / "ingest"
T0 = 1_780_000_000_000_000_000
#: Texts with half a surrogate pair: at the start, at the end, alone, and a low half.
LONE = ["\ud800abc", "abc\udbff", "\ud800", "a\udc00b"]
#: Texts that are not written as they are and can be encoded: each keeps the digest it had.
ENCODABLE = ["line\nbreak", "bell\x07", "x" * 81, "tab\there", "naïve\n", "名前\u200b" * 20]


def _sha(text: str, hex_digits: int = 16, *, errors: str = "strict") -> str:
    return hashlib.sha256(text.encode("utf-8", errors)).hexdigest()[:hex_digits]


def _surrogatepass(text: str, hex_digits: int = 16) -> str:
    return _sha(text, hex_digits, errors="surrogatepass")


# --- the rule, one written form for each id ---------------------------------------------------


@pytest.mark.parametrize("text", LONE, ids=ascii)
def test_a_case_id_with_a_lone_surrogate_is_written_as_its_digest(text: str) -> None:
    assert rows.case_id(text) == rows.digest_id(text) == "sha256:" + _surrogatepass(text)
    # the digest of the bytes the surrogate would be written as, as a conversation's id is
    assert rows.case_id(text) == rows.source_id(text) == rows.written_name(text)


@pytest.mark.parametrize("text", LONE, ids=ascii)
def test_a_span_id_with_a_lone_surrogate_is_written_as_its_digest(text: str) -> None:
    assert steps.written_id(text) == "sha256:" + _surrogatepass(text)


@pytest.mark.parametrize("value", [*LONE, {"q": LONE[0]}, [LONE[1], 1]], ids=ascii)
def test_an_input_with_a_lone_surrogate_is_keyed_by_its_digest(value: Any) -> None:
    text = value if isinstance(value, str) else json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    assert verdicts.input_case(value) == "input:" + _surrogatepass(text, 12)


def test_two_such_texts_are_two_digests() -> None:
    assert len({rows.case_id(text) for text in LONE}) == len(LONE)
    assert len({steps.written_id(text) for text in LONE}) == len(LONE)
    assert len({verdicts.input_case(text) for text in LONE}) == len(LONE)


@pytest.mark.parametrize("text", ENCODABLE, ids=ascii)
def test_every_text_that_can_be_encoded_keeps_the_digest_it_had(text: str) -> None:
    assert rows.case_id(text) == rows.digest_id(text) == "sha256:" + _sha(text)
    assert steps.written_id(text) == "sha256:" + _sha(text)
    assert verdicts.input_case(text) == "input:" + _sha(text, 12)
    assert verdicts.input_case({"q": text}) == "input:" + _sha(json.dumps({"q": text}, separators=(",", ":"), ensure_ascii=False), 12)


@pytest.mark.parametrize("text", ["c1", "test-match.s1.0", "naïve", "名前", "x" * 80])
def test_a_printable_id_is_written_as_it_is(text: str) -> None:
    assert rows.case_id(text) == text
    assert steps.written_id(text) == text


# --- each reader, on a file whose case id or input holds one ------------------------------------


def _dump(path: Path, doc: Any) -> Path:
    path.write_text(json.dumps(doc), encoding="ascii")  # ensure_ascii writes the surrogate as \ud800
    return path


def _openai_evals(tmp: Path) -> Path:
    lines = [json.loads(line) for line in (INGEST / "openai-evals" / "old.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    spec = next(line for line in lines if "spec" in line)
    match = next(line for line in lines if line.get("type") == "match")
    match["sample_id"] = LONE[0]
    path = tmp / "record.jsonl"
    path.write_text(json.dumps(spec) + "\n" + json.dumps(match) + "\n", encoding="ascii")
    return path


def _promptfoo(tmp: Path) -> Path:
    first = json.loads((INGEST / "promptfoo" / "results.jsonl").read_text(encoding="utf-8").splitlines()[0])
    first["vars"]["case"] = LONE[0]
    first["testCase"]["vars"]["case"] = LONE[0]
    path = tmp / "results.jsonl"
    path.write_text(json.dumps(first) + "\n", encoding="ascii")
    return path


def _deepeval(tmp: Path) -> Path:
    doc = json.loads(gzip.decompress((INGEST / "deepeval" / "humaneval-a.json.gz").read_bytes()))
    doc["testCases"] = doc["testCases"][:1]
    doc["testCases"][0]["name"] = LONE[0]
    doc["testCases"][0]["input"] = LONE[0]
    return _dump(tmp / "test_run_deepeval.json", doc)


def _langsmith(tmp: Path) -> Path:
    doc = json.loads((INGEST / "langsmith" / "api" / "baseline.runs-v1.json").read_text(encoding="utf-8"))
    for run in doc["runs"]:
        if run.get("parent_run_id") is None:
            run["extra"].setdefault("metadata", {})["case_key"] = LONE[0]
            run["inputs"] = {"question": LONE[0]}
    return _dump(tmp / "runs.json", doc)


def _braintrust(tmp: Path) -> Path:
    doc = json.loads((INGEST / "braintrust" / "api" / "old.fetch.json").read_text(encoding="utf-8"))
    for event in doc["events"]:
        if event.get("is_root"):
            event["metadata"] = {**(event.get("metadata") or {}), "case_key": LONE[0]}
            event["input"] = {"question": LONE[0]}
    return _dump(tmp / "fetch.json", doc)


def _weave(tmp: Path) -> Path:
    calls = [json.loads(line) for line in (INGEST / "weave" / "api" / "trace-fixture-old.expanded.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    for call in calls:
        example = (call.get("inputs") or {}).get("example")
        if isinstance(example, dict):
            example["case_key"] = LONE[0]
    path = tmp / "calls.jsonl"
    path.write_text("".join(json.dumps(call) + "\n" for call in calls), encoding="ascii")
    return path


#: Each reader, how its file is made, the options that read the case id or the input, and the text
#: the case id is taken from.
READERS: dict[str, tuple[Any, list[str], Any]] = {
    "openai-evals": (_openai_evals, [], LONE[0]),
    "promptfoo": (_promptfoo, ["--case", "var:case"], LONE[0]),
    "deepeval --case name": (_deepeval, ["--metric", "Tests Passed", "--cut", "recorded", "--case", "name"], LONE[0]),
    "deepeval --case input": (_deepeval, ["--metric", "Tests Passed", "--cut", "recorded", "--case", "input"], LONE[0]),
    "langsmith metadata": (_langsmith, ["--case-from", "metadata:case_key", "--outcome-from", "status"], LONE[0]),
    "langsmith input": (_langsmith, ["--case-from", "input", "--outcome-from", "status"], {"question": LONE[0]}),
    "braintrust metadata": (_braintrust, ["--case-from", "metadata:case_key", "--outcome-from", "error"], LONE[0]),
    "braintrust input": (_braintrust, ["--case-from", "input", "--outcome-from", "error"], {"question": LONE[0]}),
    "weave example": (_weave, ["--case-from", "example:case_key", "--outcome-from", "status"], LONE[0]),
}


@pytest.mark.parametrize("reader", list(READERS))
def test_a_reader_stores_such_a_case_as_its_digest(tmp_path: Path, reader: str) -> None:
    make, options, source = READERS[reader]
    store = tmp_path / "store"
    ran = trace_import([reader.split()[0], make(tmp_path), *options, "--store", store, "--run", "r"])
    assert ran.code == 0, ran.text
    assert "UnicodeEncodeError" not in ran.text and "unexpected failure" not in ran.text
    keyed_by_input = reader in ("langsmith input", "braintrust input")
    want = verdicts.input_case(source) if keyed_by_input else "sha256:" + _surrogatepass(source)
    assert want in {row.case for row in read_rows(store, "r", failed=())}


def test_a_verdicts_line_whose_input_holds_one_joins_by_its_digest(tmp_path: Path) -> None:
    # the DeepEval test case's input is LONE[0]; the verdicts line names that input, not the case
    lines = tmp_path / "v.jsonl"
    lines.write_text('{"input":"\\ud800abc","outcome":"pass"}\n', encoding="ascii")
    ran = trace_import(["deepeval", _deepeval(tmp_path), "--metric", "Tests Passed", "--cut", "recorded", "--case", "name",
                        "--verdicts", lines, "--store", tmp_path / "store", "--run", "r"])
    assert ran.code == 0, ran.text
    assert "UnicodeEncodeError" not in ran.text and "unexpected failure" not in ran.text
    assert "by input 1" in ran.text, ran.text


# --- a span id, as where --timings writes it -----------------------------------------------------


def _prove_run(root: Path, span_id: str) -> None:
    store = Store(root)
    store.create_run(RunManifest(run_id="a", target_id="agent", t_unit="steps", run_salt="t",
                                 axis_types={"case": "categorical"}, backend="test", environment={},
                                 created_at="2026-09-05T18:54:07Z"))
    span = prove_trace.Span(span_id=span_id, parent_id=None, kind="tool", name="t", start_ns=T0, end_ns=T0 + 5)
    envelope = prove_trace.Trace(spans=(span,), source="record").to_dict()
    config = {"case": "c1"}
    store.append("a", [
        EpisodeRecord(run_id="a", config_hash=config_hash(config), config=config, seed=i, replicate_index=i,
                      outcome="solved" if i < 3 else "unsolved", t=1.0, horizon=1.0, confidence=None,
                      meta={"trace": envelope}, error=None, wall_time=1.0, backend_meta={})
        for i in range(6)
    ])
    store.mark_complete("a")


@pytest.mark.parametrize("span_id", ["s1", LONE[0], LONE[2]], ids=ascii)
def test_where_timings_writes_such_a_span_id_as_its_digest(tmp_path: Path, span_id: str) -> None:
    _prove_run(tmp_path / "s", span_id)
    ran = trace(["where", "a", "--timings", "--json", "--store", tmp_path / "s", "--event", "unsolved"])
    assert ran.code == 0, ran.text
    assert "UnicodeEncodeError" not in ran.text and "unexpected failure" not in ran.text
    want = span_id if span_id.isprintable() else "sha256:" + _surrogatepass(span_id)
    assert f'"span_id": "{want}"' in ran.out


# --- a table's case cell, read as every other reader reads it -----------------------------------


@pytest.mark.parametrize("text", LONE, ids=ascii)
def test_a_table_s_case_cell_holding_one_is_stored_as_its_digest(tmp_path: Path, text: str) -> None:
    table = _dump(tmp_path / "table.json", [{"case": text, "outcome": "fail"}, {"case": "b", "outcome": "pass"}])
    store = tmp_path / "store"
    ran = trace_import(["table", table, "--case-column", "case", "--outcome-column", "outcome", "--failed", "fail",
                        "--store", store, "--run", "r"])
    assert ran.code == 0, ran.text
    assert {row.case for row in read_rows(store, "r", failed=("missed",))} == {"sha256:" + _surrogatepass(text), "b"}
