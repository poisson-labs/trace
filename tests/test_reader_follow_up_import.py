"""What ``import otel`` reads of a conversation of several traces and of files with no
conversation id, how it reads input it cannot take as written (a lone surrogate, a number of
thousands of digits, one span id in two traces, nesting too deep, a line at the 256 MB limit),
and what it reads of each instrumentation's own attributes. The files are
``tests/fixtures/reader-follow-up/otlp`` (``make.py`` says what each holds) and the captures under
``tests/fixtures/ingest/otel``; the files at the line limit are made here, the plain ones sparse.
No test here needs a key, the network or Break installed."""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from otel_support import (
    MOST,
    OTEL,
    batch,
    by_answer,
    counts,
    digest,
    imported,
    jsonl,
    met_missed,
    answers,
    nothing_written,
    otel_argv,
    otlp,
    outcomes,
    primary,
    refused,
    request,
    rows,
    sparse,
    span,
    stored_bytes,
    stored_spans,
    summary,
    tid,
    sid,
)
from reader_follow_up_support import OTLP, make_module
from signals_support import Result, records, run_import

RUN = "r"
make = make_module()
LONE = make.LONE
#: The keys of the import document ``poisson-trace.import/1``, in order (frozen in
#: ``test_run_record_unchanged.py``).
IMPORT_KEYS = ["schema", "verdict", "sentence", "run", "store", "tool", "files", "declared", "started",
               "rows", "cases", "repeats", "outcomes", "no_outcome", "counts", "next"]
SURROGATES = re.compile("[\ud800-\udfff]")
#: The text the message files hold, read when its index can be read.
ASKED = "is widget-7 in stock"


def _argv(root: Path, name: str | Path, *extra: Any, episode: str = "attr:poisson_prove.episode",
          outcome: str = "status") -> list[str]:
    """``import otel`` of one file into ``root``; a bare name is a file of ``otlp/``."""
    path = name if isinstance(name, Path) else OTLP / name
    return otel_argv(path, root, RUN, *extra, episode=episode, outcome=outcome)


def _rows(root: Path) -> list[dict[str, Any]]:
    return rows(root, RUN)


def _one(root: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    """The one row of the run, and its ``poisson.trace-signals/1`` record."""
    (row,) = _rows(root)
    return row, dict(row["meta"]["trace_signals"])


def _surrogate_digest(text: str) -> str:
    """The house's digest of a text that cannot be encoded: its UTF-8 bytes with each lone
    surrogate written as its own three bytes."""
    return "sha256:" + hashlib.sha256(text.encode("utf-8", "surrogatepass")).hexdigest()[:16]


def _strings(x: Any) -> Iterator[str]:
    if isinstance(x, str):
        yield x
    elif isinstance(x, dict):
        for k, v in x.items():
            yield from _strings(k)
            yield from _strings(v)
    elif isinstance(x, (list, tuple)):
        for v in x:
            yield from _strings(v)


def _strict(root: Path) -> None:
    """Every file under ``root`` is strict UTF-8 (a Parquet part, every text cell of it), and
    no text in it, once its JSON is read, holds a lone surrogate."""
    import pyarrow.parquet as pq

    files = sorted(p for p in root.rglob("*") if p.is_file())
    assert files, root
    for path in files:
        if path.suffix == ".parquet":
            held: Any = pq.read_table(path).to_pylist()
        else:
            text = path.read_bytes().decode("utf-8")
            try:
                held = [json.loads(line) for line in text.splitlines() if line.strip()] if path.suffix == ".jsonl" \
                    else json.loads(text)
            except ValueError:
                held = text
        for found in _strings(held):
            assert not SURROGATES.search(found), (path, found)
            if found.lstrip().startswith(("{", "[")):
                try:
                    inner = json.loads(found)
                except ValueError:
                    continue
                assert not any(SURROGATES.search(s) for s in _strings(inner)), (path, found)


def _printed(result: Result) -> None:
    (result.out + result.err).encode("utf-8")


def _id_lines(text: str) -> list[str]:
    """The lines of a summary that tell the user to read the traces by a conversation id (the
    command it suggests next is not one)."""
    return [line for line in text.splitlines() if "--episode-from attr:" in line and "poisson-trace " not in line]


def _words(line: str, *numbers: int) -> bool:
    return all(re.search(rf"(?<![\w.]){n}(?![\w.])", line) for n in numbers)


# ---------- RF.20: the outcome and the ending are read from the agent ----------


def test_rf_20_a_customer_s_errored_root_does_not_fail_the_conversation(tmp_path: Path) -> None:
    doc = imported(_argv(tmp_path / "s", "ending-customer-errored.jsonl"))
    row, _ = _one(tmp_path / "s")
    assert row["outcome"] == "met"
    assert counts(doc)["never ended"] == 0


def test_rf_20_the_agent_s_errored_root_fails_it_before_a_customer_trace_with_no_end(tmp_path: Path) -> None:
    doc = imported(_argv(tmp_path / "s", "ending-agent-errored.jsonl"))
    row, _ = _one(tmp_path / "s")
    assert row["outcome"] == "missed"
    assert counts(doc)["never ended"] == 0


@pytest.mark.parametrize("name", ["ending-agent-open.jsonl", "ending-agent-rootless.jsonl"])
def test_rf_20_an_agent_trace_with_no_end_or_no_root_before_a_customer_trace_that_ended_never_ended(
        tmp_path: Path, name: str) -> None:
    doc = imported(_argv(tmp_path / "s", name, "--never-ended", "failed"))
    assert counts(doc)["never ended"] == 1
    row, _ = _one(tmp_path / "s")
    assert row["outcome"] == "missed"


def test_rf_20_customer_traces_only_are_read_from_the_last_root(tmp_path: Path) -> None:
    doc = imported(_argv(tmp_path / "s", "ending-customer-only.jsonl"))
    row, _ = _one(tmp_path / "s")
    assert row["outcome"] == "missed"
    assert counts(doc)["never ended"] == 0


def test_rf_20_the_no_status_caveat_counts_the_agent_s_roots(tmp_path: Path) -> None:
    _, unset = summary(_argv(tmp_path / "a", "ending-agent-unset.jsonl"))
    _, set_ok = summary(_argv(tmp_path / "b", "ending-customer-errored.jsonl"))
    assert "No root span set a status" in unset
    assert "No root span set a status" not in set_ok


# ---------- RF.21: a file with no conversation id ----------


def test_rf_21_twelve_traces_that_share_a_session_id_say_so(tmp_path: Path) -> None:
    root = tmp_path / "s"
    _, text = summary(_argv(root, "ids-session.jsonl", episode="trace"))
    assert len(_rows(root)) == 12
    (line,) = _id_lines(text)
    assert "Before you act on this" in text and text.index("Before you act on this") < text.index(line), text
    assert "session.id" in line and "--episode-from attr:session.id" in line, line
    assert _words(line, 12, 1), line


def test_rf_21_the_import_document_keeps_its_keys(tmp_path: Path) -> None:
    doc = imported(_argv(tmp_path / "s", "ids-session.jsonl", episode="trace"))
    assert list(doc) == IMPORT_KEYS


def test_rf_21_the_id_is_not_kept_and_is_counted_left_out(tmp_path: Path) -> None:
    carried = imported(_argv(tmp_path / "a", "ids-session.jsonl", episode="trace"))
    none = imported(_argv(tmp_path / "b", "ids-none.jsonl", episode="trace"))
    assert counts(carried)["attribute keys left out"] == counts(none)["attribute keys left out"] + 1
    assert "session.id" not in json.dumps(carried["declared"])
    for row in _rows(tmp_path / "a"):
        for held in stored_spans(row):
            assert "session.id" not in (held.get("attrs") or {}), held
    value = b"desk-session-7e01"
    written = stored_bytes(tmp_path / "a")
    assert value not in written
    assert hashlib.sha256(value).hexdigest()[:16].encode("ascii") not in written


def test_rf_21_read_by_the_id_it_is_one_conversation_and_no_sentence(tmp_path: Path) -> None:
    root = tmp_path / "s"
    _, text = summary(_argv(root, "ids-session.jsonl", episode="attr:session.id"))
    assert len(_rows(root)) == 1
    assert _id_lines(text) == []


def test_rf_21_with_no_id_twelve_rows_and_no_sentence(tmp_path: Path) -> None:
    root = tmp_path / "s"
    _, text = summary(_argv(root, "ids-none.jsonl", episode="trace"))
    assert len(_rows(root)) == 12
    assert _id_lines(text) == []


def test_rf_21_ids_that_never_repeat_bring_no_sentence(tmp_path: Path) -> None:
    root = tmp_path / "s"
    _, text = summary(_argv(root, "ids-distinct.jsonl", episode="trace"))
    assert len(_rows(root)) == 12
    assert _id_lines(text) == []


def test_rf_21_the_first_key_in_order_whose_value_repeats_is_named(tmp_path: Path) -> None:
    _, text = summary(_argv(tmp_path / "s", "ids-two-keys.jsonl", episode="trace"))
    (line,) = _id_lines(text)
    assert "gen_ai.conversation.id" in line and "--episode-from attr:gen_ai.conversation.id" in line, line
    assert "session.id" not in line.replace("gen_ai.conversation.id", ""), line
    assert _words(line, 3, 2), line


# ---------- RF.22: a lone surrogate ----------


def _surrogate_argv(root: Path, place: str, *extra: Any) -> list[str]:
    name = f"surrogate-{place}.jsonl"
    if place == "failed-word":
        return _argv(root, name, "--failed", "unresolved" + LONE, *extra, outcome=f"attr:{make.OUTCOME_KEY}")
    if place == "outcome":
        return _argv(root, name, "--failed", "unresolved", *extra, outcome=f"attr:{make.OUTCOME_KEY}")
    if place in ("evaluation-name", "evaluation-label"):
        # the evaluation is read only when the outcome is read from it
        judged = "judge" + (LONE if place == "evaluation-name" else "")
        return _argv(root, name, "--failed", "bad", *extra, outcome=f"evaluation:{judged}")
    return _argv(root, name, *extra)


@pytest.mark.parametrize("place", make.SURROGATE_PLACES)
def test_rf_22_a_lone_surrogate_is_never_written_or_printed(tmp_path: Path, place: str) -> None:
    for n, flags in enumerate(((), ("--json",))):
        root = tmp_path / f"s{n}"
        result = run_import(_surrogate_argv(root, place, *flags))
        assert result.code == 0, result.err.encode("utf-8", "backslashreplace")
        _printed(result)
        _strict(root)
    assert records(tmp_path / "s0", RUN) == records(tmp_path / "s1", RUN)


def test_rf_22_a_case_that_cannot_be_encoded_is_written_as_its_digest(tmp_path: Path) -> None:
    imported(_surrogate_argv(tmp_path / "s", "case"))
    _, rec = _one(tmp_path / "s")
    assert rec["case"] == _surrogate_digest("U01" + LONE)


def test_rf_22_the_failed_word_compares_as_written(tmp_path: Path) -> None:
    imported(_surrogate_argv(tmp_path / "s", "failed-word"))
    row, _ = _one(tmp_path / "s")
    assert row["outcome"] == "missed"


def test_rf_22_a_url_whose_host_cannot_be_encoded_is_not_kept(tmp_path: Path) -> None:
    host = imported(_surrogate_argv(tmp_path / "a", "url-host"))
    other = imported(_surrogate_argv(tmp_path / "b", "span-name"))
    assert counts(host)["attribute keys left out"] == counts(other)["attribute keys left out"] + 1
    row, _ = _one(tmp_path / "a")
    assert all("url.full" not in (held.get("attrs") or {}) for held in stored_spans(row))


def test_rf_22_a_select_value_that_cannot_be_encoded_is_never_written(tmp_path: Path) -> None:
    root = tmp_path / "s"
    result = run_import(_surrogate_argv(root, "agent-name", "--select", f"attr:agent.name={make.DESK}{LONE}", "--json"))
    assert result.code == 0, result.err.encode("utf-8", "backslashreplace")
    _printed(result)
    assert counts(json.loads(result.out))["selected"] == 1
    _strict(root)


def test_rf_22_two_values_that_differ_in_one_surrogate_are_two_cases(tmp_path: Path) -> None:
    imported(_argv(tmp_path / "s", "surrogate-two-cases.jsonl", episode="trace"))
    cases = {rec["case"] for rec in records(tmp_path / "s", RUN)}
    assert len(cases) == 2
    assert cases == {_surrogate_digest("U02" + LONE), _surrogate_digest("U02\ud801")}
    _strict(tmp_path / "s")


def test_rf_22_a_printable_case_is_stored_as_written_and_failed_fail_marks_the_failures(tmp_path: Path) -> None:
    path = primary("openlit", "old")
    imported(by_answer(path, tmp_path / "s", RUN))
    assert outcomes(tmp_path / "s", RUN) == met_missed(answers(path))
    assert {rec["case"] for rec in records(tmp_path / "s", RUN)} == {case for case, _ in answers(path)}


# ---------- RF.23: a number of more than 4,300 digits ----------


def _digits_import(root: Path, name: str | Path, place: str) -> dict[str, Any]:
    if place == "evaluation-index":
        return imported(_argv(root, name, "--failed", "fail", outcome="evaluation:check"))
    return imported(_argv(root, name))


def _digits_read(root: Path, doc: dict[str, Any], place: str) -> Any:
    """What the number decides, in each file."""
    row, rec = _one(root)
    return {"start": counts(doc)["spans with no start"], "end": counts(doc)["spans with no end"],
            "status": row["outcome"], "message-index": rec["input_chars"], "part-index": rec["input_chars"],
            "evaluation-index": counts(doc)["evaluation results read"]}[place]


@pytest.mark.parametrize(("place", "long", "short"), [
    ("start", 1, 0), ("end", 1, 0), ("status", "met", "missed"),
    ("message-index", None, len(ASKED)), ("part-index", None, len(ASKED)), ("evaluation-index", 1, 2)])
def test_rf_23_a_number_of_5000_digits_is_never_converted(tmp_path: Path, place: str, long: Any, short: Any) -> None:
    name = f"digits-{place}.jsonl"
    doc = _digits_import(tmp_path / "s", name, place)
    got = _digits_read(tmp_path / "s", doc, place)
    if long is None:
        assert got != short, got
    else:
        assert got == long
    # the same file with the number written short: the number is read
    written = tmp_path / f"short-{place}.jsonl"
    written.write_text(make._digits(place, width=1)(0), encoding="ascii")
    assert _digits_read(tmp_path / "t", _digits_import(tmp_path / "t", written, place), place) == short


# ---------- RF.24: one span id in two traces of one conversation ----------


def _shared(root: Path, name: str | Path, *extra: Any) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    return imported(_argv(root, name, *extra)), _rows(root)


@pytest.mark.parametrize("name", ["shared-later-start.jsonl", "shared-equal-start.jsonl"])
def test_rf_24_one_copy_is_kept_and_counted_once(tmp_path: Path, name: str) -> None:
    doc, (row,) = _shared(tmp_path / "s", name)
    rec = row["meta"]["trace_signals"]
    assert (rec["steps"], rec["llm_calls"]) == (1, 1)
    # the kept copy is the second line's: it starts first (later-start), or its trace id is the
    # lower one (equal starts); the first line's copy holds 100 and 10
    assert (rec["input_tokens"], rec["output_tokens"]) == (200, 20)
    (held,) = stored_spans(row)
    assert held["tokens"] == {"in": 200, "out": 20}
    assert counts(doc)["spans Prove dropped"] == 1


@pytest.mark.parametrize("name", ["shared-later-start.jsonl", "shared-equal-start.jsonl"])
def test_rf_24_the_order_of_the_lines_decides_nothing(tmp_path: Path, name: str) -> None:
    lines = (OTLP / name).read_text(encoding="ascii").splitlines(keepends=True)
    turned = tmp_path / "turned.jsonl"
    turned.write_text("".join(reversed(lines)), encoding="ascii")
    doc_a, (a,) = _shared(tmp_path / "a", name)
    doc_b, (b,) = _shared(tmp_path / "b", turned)
    assert stored_spans(a) == stored_spans(b)
    assert records(tmp_path / "a", RUN) == records(tmp_path / "b", RUN)
    assert counts(doc_a) == counts(doc_b)


def test_rf_24_a_trace_whose_root_was_dropped_has_no_root(tmp_path: Path) -> None:
    doc, (row,) = _shared(tmp_path / "s", "shared-root.jsonl", "--never-ended", "failed")
    assert counts(doc)["spans Prove dropped"] == 1
    # the later trace's root is the dropped copy: that trace has no root, and it is the agent's last
    assert counts(doc)["never ended"] == 1
    rec = row["meta"]["trace_signals"]
    assert (rec["steps"], rec["llm_calls"], rec["input_tokens"]) == (1, 1, 100)
    shared = make._sid([name for name, _ in make.import_files()].index("shared-root.jsonl"), 0, 7)
    held = [s for s in stored_spans(row) if s["span_id"] == shared]
    assert len(held) == 1 and held[0]["kind"] == "llm" and held[0]["tokens"] == {"in": 100, "out": 10}
    (under,) = [s for s in stored_spans(row) if s["name"] == "check_stock"]
    assert under["parent_id"] == shared


def test_rf_24_the_same_id_in_two_conversations_drops_nothing(tmp_path: Path) -> None:
    doc, both = _shared(tmp_path / "s", "shared-two-conversations.jsonl")
    assert counts(doc)["spans Prove dropped"] == 0
    assert sorted(r["meta"]["trace_signals"]["input_tokens"] for r in both) == [100, 200]
    assert [len(stored_spans(r)) for r in both] == [1, 1]


# ---------- RF.25: nesting too deep ----------


@pytest.mark.parametrize("place", make.DEEP_PLACES)
def test_rf_25_a_value_64_deep_is_read_and_65_deep_is_counted_not_read(tmp_path: Path, place: str) -> None:
    extra, outcome = (("--failed", "fail"), "evaluation:judge") if place == "log" else ((), "status")
    read = imported(_argv(tmp_path / "a", f"deep-{place}-64.jsonl", *extra, outcome=outcome))
    unread = imported(_argv(tmp_path / "b", f"deep-{place}-65.jsonl", *extra, outcome=outcome))
    assert counts(read)["values not read"] == 0
    assert counts(unread)["values not read"] == 1
    if place == "log":
        assert counts(read)["evaluation results read"] == counts(unread)["evaluation results read"] == 1


def test_rf_25_deep_json_in_a_string_attribute_is_text_that_is_not_json(tmp_path: Path) -> None:
    doc = imported(_argv(tmp_path / "s", "deep-text.jsonl"))
    assert counts(doc)["values not read"] == 1
    assert len(_rows(tmp_path / "s")) == 1


@pytest.mark.parametrize(("name", "where"), [("deepest-line.jsonl", "line 2"), ("deepest-document.json", "it"),
                                             ("deepest-batches.jsonl.zst", "batch 2")])
def test_rf_25_input_nested_past_the_decoder_is_refused(tmp_path: Path, name: str, where: str) -> None:
    if name.endswith(".zst"):
        pytest.importorskip("zstandard")
    root = tmp_path / "s"
    line = refused(run_import(_argv(root, name)))
    assert str(OTLP / name) in line, line
    assert f"{where} is nested too deeply to read" in line, line
    assert nothing_written(root)


# ---------- RF.26: the line limit ----------

ENDINGS = {"lf": b"\n", "crlf": b"\r\n", "none": b""}


def _turn() -> bytes:
    """One request of one conversation, as a line."""
    return jsonl(request(batch([span(tid(1), sid(1, 0), "turn", make.LATER, attrs={"case.id": "L01"})])))


@pytest.mark.parametrize("ending", ENDINGS)
@pytest.mark.parametrize(("over", "said"), [(0, "line 2 is not JSON"), (1, "256 MB")])
def test_rf_26_a_line_is_measured_without_its_line_ending(tmp_path: Path, ending: str, over: int, said: str) -> None:
    head, end = _turn(), ENDINGS[ending]
    path = sparse(tmp_path / "traces" / "limit.jsonl", head, len(head) + MOST + over + len(end), end)
    root = tmp_path / "s"
    line = refused(run_import(_argv(root, path)))
    # a line within the limit is read, and its zeros are no JSON; one over is refused for its length
    assert said in line, line
    assert ("256 MB" in line) == bool(over), line
    assert nothing_written(root)


@pytest.mark.parametrize("ending", ENDINGS)
@pytest.mark.parametrize(("over", "said"), [(0, "it is not JSON"), (1, "256 MB")])
def test_rf_26_a_one_document_file_is_measured_the_same_way(tmp_path: Path, ending: str, over: int, said: str) -> None:
    end = ENDINGS[ending]
    path = sparse(tmp_path / "traces" / "all.json", b"", MOST + over + len(end), end)
    root = tmp_path / "s"
    line = refused(run_import(_argv(root, path)))
    assert said in line, line
    assert ("256 MB" in line) == bool(over), line
    assert nothing_written(root)


def _framed(path: Path, content: int, end: bytes) -> Path:
    """The Collector's framed batches holding one batch: one request padded with spaces to
    ``content`` bytes, then ``end``."""
    import zstandard

    turn = _turn().rstrip(b"\n")
    data = turn + b" " * (content - len(turn)) + end
    frame = zstandard.ZstdCompressor(level=1).compress(data)
    del data
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(len(frame).to_bytes(4, "big") + frame)
    return path


@pytest.mark.parametrize("ending", ["lf", "crlf"])
def test_rf_26_in_a_framed_batch_a_line_of_exactly_the_limit_is_read(tmp_path: Path, ending: str) -> None:
    pytest.importorskip("zstandard")
    path = _framed(tmp_path / "traces" / "limit.jsonl.zst", MOST, ENDINGS[ending])
    doc = imported(_argv(tmp_path / "s", path, episode="trace", outcome="status"))
    assert counts(doc)["spans"] == 1


def test_rf_26_in_a_framed_batch_a_line_one_byte_over_is_refused(tmp_path: Path) -> None:
    pytest.importorskip("zstandard")
    path = _framed(tmp_path / "traces" / "over.jsonl.zst", MOST + 1, b"\n")
    root = tmp_path / "s"
    line = refused(run_import(_argv(root, path, episode="trace", outcome="status")))
    assert "256 MB" in line, line
    assert nothing_written(root)


# ---------- RF.27: a trace with no model call ----------


def test_rf_27_a_trace_with_no_model_call(tmp_path: Path) -> None:
    imported(_argv(tmp_path / "s", "no-model-call.jsonl"))
    row, rec = _one(tmp_path / "s")
    assert rec["llm_calls"] == 0
    for name in ("input_tokens", "output_tokens", "total_tokens", "cached_tokens", "reasoning_tokens", "ttft_s"):
        assert rec[name] is None, name
    assert len(stored_spans(row)) == 2


# ---------- RF.28: the older HTTP names ----------


def _stored_http(root: Path) -> dict[str, Any]:
    row, _ = _one(root)
    (held,) = [s for s in stored_spans(row) if s["name"] == "GET"]
    return held


def test_rf_28_http_method_gives_an_http_step(tmp_path: Path) -> None:
    imported(_argv(tmp_path / "s", "http-method.jsonl"))
    held = _stored_http(tmp_path / "s")
    assert held["kind"] == "http"
    assert held["attrs"]["http.request.method"] == "GET"
    assert held["attrs"]["url.full"] == "https://stock.example.test"
    assert b"items?item=widget-7" not in stored_bytes(tmp_path / "s")


def test_rf_28_the_newer_names_win_when_both_are_there(tmp_path: Path) -> None:
    imported(_argv(tmp_path / "s", "http-both.jsonl"))
    held = _stored_http(tmp_path / "s")
    assert held["kind"] == "http"
    assert held["attrs"]["http.request.method"] == "POST"
    assert held["attrs"]["url.full"] == "https://orders.example.test"


def test_rf_28_openlit_s_older_c05_failures_end_on_an_http_step(tmp_path: Path) -> None:
    imported(by_answer(primary("openlit", "old"), tmp_path / "s", RUN))
    c05 = [rec for rec in records(tmp_path / "s", RUN) if rec["case"] == "c05"]
    assert len(c05) == 2
    assert [rec["error_span_kind"] for rec in c05] == ["http", "http"]


# ---------- RF.29: reasoning tokens ----------


def test_rf_29_llm_usage_reasoning_tokens_is_read(tmp_path: Path) -> None:
    imported(_argv(tmp_path / "s", "reasoning.jsonl"))
    _, rec = _one(tmp_path / "s")
    assert rec["reasoning_tokens"] == 7


def test_rf_29_logfire_s_total_on_the_agent_span_is_not_read(tmp_path: Path) -> None:
    path = primary("logfire", "old")
    assert any("gen_ai.aggregated_usage.details.reasoning_tokens" in s.attrs for s in otlp(path))
    imported(by_answer(path, tmp_path / "s", RUN))
    assert {rec["reasoning_tokens"] for rec in records(tmp_path / "s", RUN)} == {None}


# ---------- RF.30: OpenLLMetry 0.47's tool names ----------


def test_rf_30_every_tool_span_of_openllmetry_0_47_names_its_tool(tmp_path: Path) -> None:
    path = OTEL / "openllmetry" / "v0.47-old.jsonl"
    raw = {s.span_id: s for s in otlp(path)}
    imported(by_answer(path, tmp_path / "s", RUN))
    tools = 0
    for row in _rows(tmp_path / "s"):
        rec = row["meta"]["trace_signals"]
        stored = [s for s in stored_spans(row) if s["kind"] == "tool"]
        named = sorted(s["attrs"].get("tool.name") for s in stored)
        assert named == sorted(call["name"] for call in rec["tool_calls"] or ()), rec["case"]
        for held in stored:
            assert held["name"] == raw[held["span_id"]].name
            assert held["attrs"]["tool.name"] == raw[held["span_id"]].attrs["traceloop.entity.name"]
        tools += len(stored)
    assert tools == 28


def test_rf_30_a_tool_span_that_names_its_tool_is_not_touched(tmp_path: Path) -> None:
    imported(_argv(tmp_path / "s", "entity-beside.jsonl"))
    row, _ = _one(tmp_path / "s")
    tools = sorted((s for s in stored_spans(row) if s["kind"] == "tool"), key=lambda s: s["span_id"])
    assert [s["attrs"].get("tool.name") for s in tools] == ["lookup_stock", None]
    assert [s["name"] for s in tools] == ["check_stock.tool", "lookup_stock"]


def test_rf_30_the_entity_name_alone_names_the_tool(tmp_path: Path) -> None:
    imported(_argv(tmp_path / "s", "entity-alone.jsonl"))
    row, rec = _one(tmp_path / "s")
    (tool,) = [s for s in stored_spans(row) if s["kind"] == "tool"]
    assert tool["attrs"]["tool.name"] == "check_stock" and tool["name"] == "check_stock.tool"
    assert [call["name"] for call in rec["tool_calls"]] == ["check_stock"]


def test_rf_30_an_unprintable_entity_name_is_stored_as_its_digest(tmp_path: Path) -> None:
    imported(_argv(tmp_path / "s", "entity-unprintable.jsonl"))
    row, _ = _one(tmp_path / "s")
    (tool,) = [s for s in stored_spans(row) if s["kind"] == "tool"]
    assert tool["attrs"]["tool.name"] == digest("check\u0007stock")


def test_rf_30_openllmetry_0_63_tool_spans_carry_no_tool_name_of_their_own(tmp_path: Path) -> None:
    path = primary("openllmetry", "old")
    assert all("gen_ai.tool.name" in s.attrs for s in otlp(path) if s.attrs.get("traceloop.span.kind") == "tool")
    imported(by_answer(path, tmp_path / "s", RUN))
    stored = [s for row in _rows(tmp_path / "s") for s in stored_spans(row) if s["kind"] == "tool"]
    assert stored
    assert all("tool.name" not in s["attrs"] for s in stored)


# ---------- RF.31: MLflow's own counts and model ----------


def test_rf_31_mlflow_s_model_spans_carry_tokens_and_the_model(tmp_path: Path) -> None:
    path = OTEL / "mlflow" / "native-old.jsonl"
    raw = {s.span_id: s for s in otlp(path)}
    imported(by_answer(path, tmp_path / "s", RUN))
    models = [s for row in _rows(tmp_path / "s") for s in stored_spans(row) if s["kind"] == "llm"]
    assert len(models) == 44
    counted = [s for s in models if s["tokens"] is not None]
    assert len(counted) == 42
    for held in counted:
        usage = json.loads(raw[held["span_id"]].attrs["mlflow.chat.tokenUsage"])
        assert held["tokens"] == {"in": usage["input_tokens"], "out": usage["output_tokens"]}
        assert held["name"] == "gpt-4o-mini"
    assert sorted(s["name"] for s in models if s["tokens"] is None) == ["Completions", "Completions"]


def test_rf_31_the_quoted_model_name_is_stored_without_its_quotes(tmp_path: Path) -> None:
    imported(_argv(tmp_path / "s", "mlflow-tokens.jsonl"))
    row, rec = _one(tmp_path / "s")
    models = sorted((s for s in stored_spans(row) if s["kind"] == "llm"), key=lambda s: s["span_id"])
    assert [(s["name"], s["tokens"]) for s in models] == [(make.MODEL, {"in": 31, "out": 7}), ("Completions", None)]
    assert (rec["input_tokens"], rec["output_tokens"]) == (31, 7)
