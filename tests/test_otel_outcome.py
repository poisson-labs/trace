"""OR-21 to OR-26: the outcome of a conversation.

- OR-21: ``--outcome-from status``: missed exactly when the root's status is error; a failed
  span under a root that did not fail leaves the conversation met (c06: a tool error the agent
  recovers from); a root with no status that ended is met; when no root of the run set any
  status, the caveat says so. Sole catch for a reader that reads any failed step as a failed
  conversation.
- OR-22: ``--outcome-from attr:KEY`` reads the last span in start order that carries KEY, with
  ``--failed`` or ``--cut``; no span carries it in a conversation: no outcome, ``no outcome
  recorded``; none anywhere: refused; a value that is not a number at a cut: refused.
- OR-23: ``--outcome-from evaluation:NAME`` reads the GenAI evaluation result (a log record, and a
  span event of that name) and OpenInference's evaluation and annotation entries, by name, score
  and label only, at a cut or by ``--failed LABEL``; none in a conversation: ``no score``; none
  anywhere: refused naming the evaluations the files hold.
- OR-24: ``--outcome-from verdicts`` takes no outcome from the trace and needs ``--verdicts``;
  every try of a case takes that case's verdict, joined by case or by input; a conversation
  that never ended is left out and counted.
- OR-25: a root that ended in error with a type the taxonomy reads as a timeout is missed with
  failure kind ``timeout``; ``where`` places it as died, never as timed out.
- OR-26: for a failed conversation with no error type, the last model call's ``content_filter``
  finish reason gives ``guardrail_blocked`` and ``length`` gives ``context_overflow``; on a
  passing conversation neither changes anything. On every tool folder but those whose framework
  raises its own exception when the model answers nothing (c08 there ends in that error).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from otel_support import (
    ANSWER_KEY, C08_RAISES, CASE_KEY, CASES, EPOCH, EVALUATION, MS, NO_OUTCOME, NO_SCORE, OTEL, OUTCOME_KEY,
    RUN, SCORE_KEY, STARTED, TOOLS, VERSIONS, batch, conversation, evaluation_record, event, imported, link,
    logs_request, met_missed, nothing_written, otel_argv, otlp, outcomes, primary, records, refused, request, root_of,
    rows, sid, span, summary, tid, traces_of, world, write, write_jsonl, wrong_line,
)
from signals_support import run_import

PAIRS = [(tool, version) for tool in TOOLS for version in VERSIONS]
CRASH = OTEL / "crash" / "crash.jsonl"
NO_STATUS = "No root span set a status"


def _import(files: Any, root: Path, *extra: Any, **kw: Any) -> dict[str, Any]:
    return imported([*otel_argv(files, root, RUN, *extra, **kw), "--started", STARTED])


def _one(path: Path, *built: Any) -> Path:
    spans = [s for b in built for s in (b.spans if hasattr(b, "spans") else b)]
    return write_jsonl(path, request(batch(spans, {"service.name": "app", "service.version": "1.0.0"})))


def _key(version: str) -> list[tuple[str, str]]:
    key = ANSWER_KEY[VERSIONS[version]]
    return met_missed((case, key[case]) for case in CASES for _ in range(2))


# ---------- OR-21 ----------


@pytest.mark.parametrize(("tool", "version"), PAIRS)
def test_or_21_missed_exactly_when_the_root_failed(tmp_path_factory: Any, tool: str, version: str) -> None:
    root, data = world(tmp_path_factory, tool, version)
    want = sorted((str(r.attrs[CASE_KEY]), "missed" if r.status == 2 else "met")
                  for r in (root_of(s) for s in traces_of(otlp(primary(tool, version))).values()) if r)
    assert outcomes(root, "r") == want
    c06 = [rec for rec in records(root, "r") if rec["case"] == "c06"]
    assert len(c06) == 2 and all(rec["outcome"] == "pass" for rec in c06), "a tool error the agent recovers from"
    assert all(any(c["status"] == "error" for c in rec["tool_calls"]) for rec in c06)
    c04 = [rec for rec in records(root, "r") if rec["case"] == "c04"]
    assert all(rec["outcome"] == "pass" for rec in c04), "a wrong answer with no error status reads as met by status"


def test_or_21_a_failed_child_under_a_root_that_ended_well_is_met(tmp_path: Path) -> None:
    tool_failed = conversation(1, "c01", tool_error=True)
    unset = conversation(2, "c02")
    ok = conversation(3, "c03")
    ok.spans[0]["status"] = {"code": 1}
    failed = conversation(4, "c04", root_error="ValueError")
    _import(_one(tmp_path / "in" / "a.jsonl", tool_failed, unset, ok, failed), tmp_path / "s")
    assert outcomes(tmp_path / "s", RUN) == [("c01", "met"), ("c02", "met"), ("c03", "met"), ("c04", "missed")]


def test_or_21_when_no_root_set_a_status_the_caveat_says_so(tmp_path: Path) -> None:
    path = _one(tmp_path / "in" / "a.jsonl", conversation(1, "c01", tool_error=True), conversation(2, "c02"))
    _, text = summary([*otel_argv(path, tmp_path / "s", RUN), "--started", STARTED])
    assert NO_STATUS in text
    _, text = summary([*otel_argv(primary("datadog", "old"), tmp_path / "t", RUN), "--started", STARTED])
    assert NO_STATUS not in text


# ---------- OR-22 ----------


@pytest.mark.parametrize(("tool", "version"), PAIRS)
def test_or_22_an_attribute_named_as_failed_reads_the_answer_key(tmp_path_factory: Any, tool: str, version: str) -> None:
    root, data = world(tmp_path_factory, tool, version, "answer")
    assert outcomes(root, "r") == _key(version)
    assert data["declared"]["outcome_from"] == f"attr:{OUTCOME_KEY}" and data["declared"]["failed"] == ["fail"]


@pytest.mark.parametrize("tool", ["datadog", "phoenix", "strands"])
def test_or_22_an_attribute_read_at_a_cut(tmp_path: Path, tool: str) -> None:
    data = _import(primary(tool, "old"), tmp_path / "s", "--cut", "0.5", "--below", outcome=f"attr:{SCORE_KEY}")
    assert outcomes(tmp_path / "s", RUN) == _key("old")
    assert {rec["score"] for rec in records(tmp_path / "s", RUN)} == {0, 1}
    assert data["declared"]["cut"] == 0.5


def test_or_22_the_last_span_in_start_order_that_carries_the_key(tmp_path: Path) -> None:
    built = conversation(1, "c01", outcome=None)
    built.by("llm1")["attributes"].append({"key": OUTCOME_KEY, "value": {"stringValue": "fail"}})
    built.by("llm2")["attributes"].append({"key": OUTCOME_KEY, "value": {"stringValue": "pass"}})
    second = conversation(2, "c02", outcome=None)
    second.by("llm1")["attributes"].append({"key": OUTCOME_KEY, "value": {"stringValue": "pass"}})
    second.by("llm2")["attributes"].append({"key": OUTCOME_KEY, "value": {"stringValue": "fail"}})
    _import(_one(tmp_path / "in" / "a.jsonl", built, second), tmp_path / "s", "--failed", "fail", outcome=f"attr:{OUTCOME_KEY}")
    assert outcomes(tmp_path / "s", RUN) == [("c01", "met"), ("c02", "missed")]


def test_or_22_a_conversation_where_no_span_carries_it_has_no_outcome(tmp_path: Path) -> None:
    path = _one(tmp_path / "in" / "a.jsonl", conversation(1, "c01"), conversation(2, "c02", outcome=None))
    _import(path, tmp_path / "s", "--failed", "fail", outcome=f"attr:{OUTCOME_KEY}")
    by_case = {r["config"]["case"]: r for r in rows(tmp_path / "s", RUN)}
    assert by_case["c01"]["outcome"] == "met"
    assert not isinstance(by_case["c02"]["outcome"], str) and by_case["c02"]["error"] == NO_OUTCOME


def test_or_22_no_span_anywhere_carries_it(tmp_path: Path) -> None:
    line = refused(run_import(otel_argv(primary("datadog", "old"), tmp_path / "s", RUN, "--failed", "fail", outcome="attr:eval.verdict")))
    assert "eval.verdict" in line and "--outcome-from attr:eval.verdict" in line, line
    assert nothing_written(tmp_path / "s")


def test_or_22_a_value_that_is_not_a_number_at_a_cut_is_refused(tmp_path: Path) -> None:
    line = refused(run_import(otel_argv(primary("datadog", "old"), tmp_path / "s", RUN, "--cut", "0.5", "--below",
                                        outcome=f"attr:{OUTCOME_KEY}")))
    assert "--cut" in line and f"attr:{OUTCOME_KEY}" in line and "is not a number" in line, line
    assert '"pass"' not in line and '"fail"' not in line, line
    assert nothing_written(tmp_path / "s")


# ---------- OR-23 ----------

#: The captures whose evaluation results are log records beside the traces, and those whose are
#: entries on the root span.
LOGGED = ("datadog", "logfire", "openllmetry", "openlit", "mlflow", "agent-framework", "strands")
IN_SPANS = ("phoenix", "crewai")


@pytest.mark.parametrize("tool", [*LOGGED, *IN_SPANS])
@pytest.mark.parametrize("how", ["label", "score"])
def test_or_23_the_evaluation_result_reads_the_answer_key(tmp_path: Path, tool: str, how: str) -> None:
    files: list[Path] = [primary(tool, "old")]
    if tool in LOGGED:
        logs = OTEL / tool / "old-logs.jsonl"
        assert logs.is_file()
        files.append(logs)
    extra = ["--failed", "fail"] if how == "label" else ["--cut", "0.5", "--below"]
    data = _import(files, tmp_path / "s", *extra, outcome=f"evaluation:{EVALUATION}")
    assert outcomes(tmp_path / "s", RUN) == _key("old")
    assert data["counts"]["evaluation results read"] == 16
    for rec in records(tmp_path / "s", RUN):
        assert rec["scores"] == {EVALUATION: 1.0 if rec["outcome"] == "pass" else 0.0}, rec


def test_or_23_none_in_a_conversation_is_no_score_and_none_anywhere_is_refused(tmp_path: Path) -> None:
    a, b = conversation(1, "c01"), conversation(2, "c02")
    traces = _one(tmp_path / "in" / "t.jsonl", a, b)
    logs = write_jsonl(tmp_path / "in" / "t-logs.jsonl", logs_request([
        evaluation_record(a.trace, a.ids["root"], EVALUATION, score=0.0, label="fail"),
        evaluation_record(a.trace, a.ids["root"], "helpful", score=1.0, label="yes"),
    ]))
    _import([traces, logs], tmp_path / "s", "--failed", "fail", outcome=f"evaluation:{EVALUATION}")
    by_case = {r["config"]["case"]: r for r in rows(tmp_path / "s", RUN)}
    assert by_case["c01"]["outcome"] == "missed"
    assert not isinstance(by_case["c02"]["outcome"], str) and by_case["c02"]["error"] == NO_SCORE
    line = refused(run_import(otel_argv([traces, logs], tmp_path / "t", RUN, "--failed", "fail", outcome="evaluation:correct")))
    assert "evaluation:correct" in line and EVALUATION in line and "helpful" in line, line
    assert nothing_written(tmp_path / "t")


def test_or_23_a_span_event_and_the_older_event_name_attribute_are_read(tmp_path: Path) -> None:
    a, b, c = conversation(1, "c01"), conversation(2, "c02"), conversation(3, "c03")
    a.by("root")["events"] = [event("gen_ai.evaluation.result", EPOCH, {"gen_ai.evaluation.name": EVALUATION,
                                                                        "gen_ai.evaluation.score.value": 0.0,
                                                                        "gen_ai.evaluation.score.label": "fail",
                                                                        "gen_ai.evaluation.explanation": "PLANTED-OUTPUT why"})]
    traces = _one(tmp_path / "in" / "t.jsonl", a, b, c)
    logs = write_jsonl(tmp_path / "in" / "t-logs.jsonl", logs_request([
        evaluation_record(b.trace, b.ids["root"], EVALUATION, score=1.0, label="pass", in_attribute=True),
        evaluation_record(c.trace, c.ids["llm2"], EVALUATION, score=0.2, label="fail", time=EPOCH + 1),
        evaluation_record(c.trace, c.ids["root"], EVALUATION, score=0.9, label="pass", time=EPOCH + 2),
    ]))
    data = _import([traces, logs], tmp_path / "s", "--cut", "0.5", "--below", outcome=f"evaluation:{EVALUATION}")
    assert outcomes(tmp_path / "s", RUN) == [("c01", "missed"), ("c02", "met"), ("c03", "met")], "several results: the last in time"
    assert data["counts"]["evaluation results read"] == 4
    assert b"PLANTED" not in b"".join(p.read_bytes() for p in (tmp_path / "s").rglob("*") if p.is_file())


def test_or_23_openinference_entries_and_an_evaluator_span_linked_to_its_target(tmp_path: Path) -> None:
    a = conversation(1, "c01", convention="openinference")
    a.by("root")["attributes"] += [{"key": "evaluations.0.evaluation.name", "value": {"stringValue": EVALUATION}},
                                   {"key": "evaluations.0.evaluation.label", "value": {"stringValue": "fail"}},
                                   {"key": "evaluations.0.evaluation.score", "value": {"doubleValue": 0.0}},
                                   {"key": "evaluations.0.evaluation.explanation", "value": {"stringValue": "PLANTED-OUTPUT"}}]
    b = conversation(2, "c02", convention="openinference")
    b.by("root")["attributes"] += [{"key": "annotations.0.annotation.name", "value": {"stringValue": EVALUATION}},
                                   {"key": "annotations.0.annotation.label", "value": {"stringValue": "pass"}},
                                   {"key": "annotations.0.annotation.score", "value": {"doubleValue": 1.0}}]
    c = conversation(3, "c03", convention="openinference")
    grader = span(tid(9), sid(9, 1), "grade", EPOCH + 999 * MS, attrs={"openinference.span.kind": "EVALUATOR",
                  "evaluations.0.evaluation.name": EVALUATION, "evaluations.0.evaluation.label": "fail",
                  "evaluations.0.evaluation.score": 0.0}, links=[link(c.trace, c.ids["root"])])
    _import(_one(tmp_path / "in" / "a.jsonl", a, b, c, [grader]), tmp_path / "s", "--failed", "fail", outcome=f"evaluation:{EVALUATION}")
    assert outcomes(tmp_path / "s", RUN) == [("c01", "missed"), ("c02", "met"), ("c03", "missed")]


# ---------- OR-24 ----------


def _verdicts(path: Path, version: str) -> Path:
    key = ANSWER_KEY[VERSIONS[version]]
    return write(path, "case,outcome\n" + "".join(f"{c},{key[c]}\n" for c in CASES))


@pytest.mark.parametrize(("tool", "version"), PAIRS)
def test_or_24_every_try_takes_its_case_s_verdict(tmp_path: Path, tool: str, version: str) -> None:
    data = _import(primary(tool, version), tmp_path / "s", "--verdicts", _verdicts(tmp_path / "v.csv", version), outcome="verdicts")
    assert outcomes(tmp_path / "s", RUN) == _key(version)
    assert data["declared"]["outcome_from"] == "verdicts"


def test_or_24_verdicts_needs_the_file(tmp_path: Path) -> None:
    line = wrong_line(run_import(otel_argv(primary("datadog", "old"), tmp_path / "s", RUN, outcome="verdicts")))
    assert "--verdicts" in line
    assert nothing_written(tmp_path / "s")


def test_or_24_the_crash_s_conversation_is_left_out_under_verdicts(tmp_path: Path) -> None:
    data = _import(CRASH, tmp_path / "s", "--verdicts", _verdicts(tmp_path / "v.csv", "old"), outcome="verdicts")
    assert data["rows"] == 2 and data["counts"]["never ended"] == 1
    assert outcomes(tmp_path / "s", RUN) == [("c01", "met"), ("c02", "met")]


def test_or_24_two_repeats_both_take_the_verdict(tmp_path: Path) -> None:
    path = _one(tmp_path / "in" / "a.jsonl", conversation(1, "c01"), conversation(2, "c01", root_error="KeyError"))
    _import(path, tmp_path / "s", "--verdicts", write(tmp_path / "v.csv", "case,outcome\nc01,fail\n"), outcome="verdicts")
    assert outcomes(tmp_path / "s", RUN) == [("c01", "missed"), ("c01", "missed")]
    assert all(not r["error"] for r in rows(tmp_path / "s", RUN)), "the verdict clears the no-outcome reason"


# ---------- OR-25 ----------


@pytest.mark.parametrize(("tool", "version"), PAIRS)
def test_or_25_the_timeout_is_a_failure_that_died(tmp_path_factory: Any, tool: str, version: str) -> None:
    from look_support import trace

    root, _ = world(tmp_path_factory, tool, version, "answer")
    c07 = [rec for rec in records(root, "r") if rec["case"] == "c07"]
    assert len(c07) == 2 and all(rec["outcome"] == "fail" and rec["failure_kind"] == "timeout" for rec in c07), c07
    assert all(rec["error_type"] == "TimeoutError" for rec in c07)
    ran = trace(["where", "r", "--store", str(root), "--event", "missed"])
    assert ran.code == 0, ran.err
    line = next(line for line in ran.out.splitlines() if line.startswith("- placement: "))
    missed = sum(1 for _, o in outcomes(root, "r") if o == "missed")
    assert f"died {missed} " in line and "timed out 0 " in line, line


# ---------- OR-26 ----------


@pytest.mark.parametrize(("tool", "version"), PAIRS)
def test_or_26_c08_s_finish_reason_names_the_failure(tmp_path_factory: Any, tool: str, version: str) -> None:
    root, _ = world(tmp_path_factory, tool, version, "answer")
    c08 = [rec for rec in records(root, "r") if rec["case"] == "c08"]
    assert len(c08) == 2 and all(rec["outcome"] == "fail" for rec in c08)
    for rec in c08:
        if tool in C08_RAISES:
            assert rec["error_type"] not in (None, "content_filter"), rec
        else:
            assert rec["error_type"] == "content_filter" and rec["failure_kind"] == "guardrail_blocked", rec
            assert rec["error_span_kind"] is None


def test_or_26_length_gives_context_overflow_and_a_pass_changes_nothing(tmp_path: Path) -> None:
    filtered = conversation(1, "c01", outcome="fail", finish="content_filter")
    long = conversation(2, "c02", outcome="fail", finish="length")
    passing = conversation(3, "c03", outcome="pass", finish="length")
    other = conversation(4, "c04", outcome="fail", finish="stop")
    _import(_one(tmp_path / "in" / "a.jsonl", filtered, long, passing, other), tmp_path / "s", "--failed", "fail",
            outcome=f"attr:{OUTCOME_KEY}")
    got = {rec["case"]: (rec["error_type"], rec["failure_kind"]) for rec in records(tmp_path / "s", RUN)}
    assert got["c01"] == ("content_filter", "guardrail_blocked")
    assert got["c02"] == ("max_tokens", "context_overflow")
    assert got["c03"] == (None, None)
    assert got["c04"][0] is None

