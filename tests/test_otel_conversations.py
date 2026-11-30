"""OR-10 to OR-20: conversations, roots, cases, repeats and the run.

- OR-10: ``--episode-from trace`` gives one row per trace with a root or that never ended;
  ``attr:KEY`` one row per value, holding every span of every trace that carries it, its case
  read on its first root and its ``status`` on its last; a trace with no value counts once under
  ``no episode``, one with two values under ``two episodes in one trace``.
- OR-11: the root: a parentless span; else a top span whose flags mark its parent remote
  (counted); else, with no flags, the trace's one ended top span (counted); else the
  conversation never ended (flags marking a top span's parent local, or several top spans with no
  flags). Two parentless spans: left out under ``several roots``. An orphan in a rooted trace
  stays, counted under ``orphan spans``.
- OR-12: a conversation that never ended: by default written with its case (read on its top
  spans), no outcome, the reason ``never ended``, no result and no failure kind;
  ``--never-ended failed`` writes it missed, ``error_span_kind`` ``lifecycle``, failure kind
  ``crash``; the summary's caveat names the count and the flag; under ``--outcome-from verdicts``
  it is left out and counted.
- OR-13: ``--select attr:KEY=VALUE`` keeps the conversations whose root holds every selection,
  read on the span, then its scope, then its resource; one that keeps nothing is refused.
- OR-14: two or more ``service.version`` values among the conversations kept, without
  ``--select``, are refused with one ``next:`` line a version; one value or none passes.
- OR-15: repeats are numbered in the order their roots started, then by trace id; shuffling the
  files, the lines and the spans gives byte-equal Prove frames.
- OR-16: the start is the earliest span's start of the conversations kept; ``--started`` wins.
- OR-17: ``--case-from attr:KEY`` gives the root's value as the case; a root without it gives
  ``no case``, counted and left out.
- OR-18: ``--case-from input`` gives the input key of the conversation's input text, never the
  text; the GenAI input is the user messages only, so two conversations that differ only in
  their system message share a case; a verdicts file naming the input joins by it.
- OR-19: ``--case-from input`` on files with no content captured is refused.
- OR-20: ``--case-from none`` writes ``unpaired`` and the sentence about one input as a count.
"""

from __future__ import annotations

import json
import random
import re
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest

from otel_support import (
    ANSWER_KEY, CASE_KEY, EPOCH, MS, NEVER_ENDED, NO_END, ONE_INPUT, OTEL, RUN, STARTED, TOOLS, VERSIONS, batch,
    canonical, conversation, imported, input_key, input_text, next_lines, nothing_written, otel_argv, otlp,
    primary, records, refused, request, root_of, rows, sid, span, stored_spans, summary, task_module, tid, traces_of,
    world, write, write_jsonl, wrong_line,
)
from signals_support import frame, run_import

PAIRS = [(tool, version) for tool in TOOLS for version in VERSIONS]
CRASH = OTEL / "crash" / "crash.jsonl"
BOTH = OTEL / "collector" / "traces.jsonl"


def _import(files: Any, root: Path, *extra: Any, **kw: Any) -> dict[str, Any]:
    return imported([*otel_argv(files, root, RUN, *extra, **kw), "--started", STARTED])


def _one(path: Path, *built: Any, resource: dict[str, Any] | None = None) -> Path:
    spans = [s for b in built for s in (b.spans if hasattr(b, "spans") else b)]
    return write_jsonl(path, request(batch(spans, resource or {"service.name": "app", "service.version": "1.0.0"})))


# ---------- OR-10 ----------


@pytest.mark.parametrize(("tool", "version"), PAIRS)
def test_or_10_one_trace_is_one_conversation(tmp_path_factory: Any, tool: str, version: str) -> None:
    root, data = world(tmp_path_factory, tool, version)
    traces = traces_of(otlp(primary(tool, version)))
    assert data["rows"] == len(traces) == 16 and data["counts"]["conversations"] == 16 and data["counts"]["traces"] == 16
    assert data["counts"]["no episode"] == 0 and data["counts"]["two episodes in one trace"] == 0
    held = sorted(len(stored_spans(row)) for row in rows(root, "r"))
    assert held == sorted(len(spans) for spans in traces.values())


def test_or_10_a_session_of_three_traces_is_one_conversation(tmp_path: Path) -> None:
    path = OTEL / "strands" / "session.jsonl"
    traces = traces_of(otlp(path))
    assert len(traces) == 3
    firsts = sorted((root_of(spans) for spans in traces.values()), key=lambda r: r.start or 0)  # type: ignore[arg-type, union-attr]
    data = _import(path, tmp_path / "s", episode="attr:session.id")
    assert data["rows"] == 1 and data["counts"]["traces"] == 3 and data["counts"]["conversations"] == 1
    (row,) = rows(tmp_path / "s", RUN)
    assert row["config"]["case"] == firsts[0].attrs[CASE_KEY]  # type: ignore[union-attr]
    assert len(stored_spans(row)) == sum(len(spans) for spans in traces.values())
    rec = row["meta"]["trace_signals"]
    assert rec["wall_time_s"] == pytest.approx((firsts[-1].end - firsts[0].start) / 1e9, abs=1e-6)  # type: ignore[operator, union-attr]


def test_or_10_under_attr_the_case_is_the_first_root_s_and_status_the_last_root_s(tmp_path: Path) -> None:
    first = conversation(1, "c01", every_span={"session.id": "s-1"})
    last = conversation(2, "c99", root_error="TimeoutError", every_span={"session.id": "s-1"})
    other = conversation(3, "c02", every_span={"session.id": "s-2"})
    data = _import(_one(tmp_path / "in" / "a.jsonl", last, first, other), tmp_path / "s", episode="attr:session.id")
    assert data["rows"] == 2 and data["counts"]["conversations"] == 2 and data["counts"]["traces"] == 3
    got = {r["config"]["case"]: r["outcome"] for r in rows(tmp_path / "s", RUN)}
    assert got == {"c01": "missed", "c02": "met"}


def test_or_10_a_trace_with_no_value_or_two_values_is_left_out_and_counted(tmp_path: Path) -> None:
    kept = conversation(1, "c01", every_span={"session.id": "s-1"})
    none = conversation(2, "c02")
    two = conversation(3, "c03", every_span={"session.id": "s-3"})
    two.spans[-1]["attributes"] = [a for a in two.spans[-1]["attributes"] if a["key"] != "session.id"] + [
        {"key": "session.id", "value": {"stringValue": "s-4"}}]
    data = _import(_one(tmp_path / "in" / "a.jsonl", kept, none, two), tmp_path / "s", episode="attr:session.id")
    assert data["rows"] == 1
    assert data["counts"]["no episode"] == 1 and data["counts"]["two episodes in one trace"] == 1
    assert [r["config"]["case"] for r in rows(tmp_path / "s", RUN)] == ["c01"]


def test_or_10_the_flag_is_required(tmp_path: Path) -> None:
    line = wrong_line(run_import(otel_argv(primary("datadog", "old"), tmp_path / "s", RUN, episode=None)))
    assert "--episode-from" in line
    assert nothing_written(tmp_path / "s")


# ---------- OR-11 ----------


def _top(n: int, *, flags: int | None, end: Any = None, error: bool = True, parent: str | None = "f" * 16) -> list[dict[str, Any]]:
    """A trace whose root was not exported: its agent span is a top span (its parent not in the
    file), carrying ``flags``, failing when ``error``; and a child under it."""
    t, at = tid(n), EPOCH + n * 10_000 * MS
    return [
        span(t, sid(n, 2), "invoke_agent a", at, end if end is not None else at + 50 * MS, parent=parent,
             attrs={CASE_KEY: f"c{n:02d}", "gen_ai.operation.name": "invoke_agent"}, status="error" if error else None, flags=flags),
        span(t, sid(n, 3), "chat m", at + MS, at + 9 * MS, parent=sid(n, 2), attrs={CASE_KEY: f"c{n:02d}", "gen_ai.operation.name": "chat"},
             flags=flags),
    ]


def test_or_11_each_rule_for_the_root(tmp_path: Path) -> None:
    parentless = conversation(1, "c01", root_error="TimeoutError")
    remote = _top(2, flags=0x300)
    no_flags = _top(3, flags=None)
    local = _top(4, flags=0x100)
    two_tops = _top(5, flags=None) + [span(tid(5), sid(5, 9), "other", EPOCH + 5 * 10_000 * MS, parent="e" * 16,
                                           attrs={CASE_KEY: "c05"})]
    two_roots = conversation(6, "c06").spans + [span(tid(6), sid(6, 9), "second", EPOCH + 6 * 10_000 * MS, attrs={CASE_KEY: "c06"})]
    orphan = conversation(7, "c07").spans + [span(tid(7), sid(7, 9), "orphan", EPOCH + 7 * 10_000 * MS + MS, parent="d" * 16,
                                                  attrs={CASE_KEY: "c07"})]
    path = _one(tmp_path / "in" / "a.jsonl", parentless, remote, no_flags, local, two_tops, two_roots, orphan)
    data = _import(path, tmp_path / "s")
    c = data["counts"]
    assert c["traces"] == 7 and c["conversations"] == 6
    assert c["several roots"] == 1 and c["roots with a remote parent"] == 1 and c["roots whose parent is not in the files"] == 1
    assert c["never ended"] == 2 and c["orphan spans"] == 1
    got = {r["config"]["case"]: (r["outcome"] if isinstance(r["outcome"], str) else None, r["error"] if isinstance(r["error"], str) else None)
           for r in rows(tmp_path / "s", RUN)}
    assert got["c01"][0] == "missed" and got["c02"][0] == "missed" and got["c03"][0] == "missed"
    assert got["c04"] == (None, NEVER_ENDED) and got["c05"] == (None, NEVER_ENDED)
    assert got["c07"][0] == "met" and "c06" not in got
    (seven,) = [r for r in rows(tmp_path / "s", RUN) if r["config"]["case"] == "c07"]
    assert sid(7, 9) in {s["span_id"] for s in stored_spans(seven)}


def test_or_11_with_no_flags_a_top_span_with_no_end_is_no_root(tmp_path: Path) -> None:
    path = _one(tmp_path / "in" / "a.jsonl", _top(1, flags=None, end=NO_END), conversation(2, "c02"))
    data = _import(path, tmp_path / "s")
    assert data["counts"]["never ended"] == 1 and data["counts"]["roots whose parent is not in the files"] == 0


def test_or_11_the_crash_s_c03_never_ended(tmp_path: Path) -> None:
    data = _import(CRASH, tmp_path / "s")
    assert data["counts"]["traces"] == 3 and data["counts"]["never ended"] == 1 and data["counts"]["several roots"] == 0


# ---------- OR-12 ----------


def test_or_12_by_default_the_crashed_conversation_has_no_outcome(tmp_path: Path) -> None:
    data = _import(CRASH, tmp_path / "s")
    assert data["rows"] == 3
    by_case = {r["config"]["case"]: r for r in rows(tmp_path / "s", RUN)}
    crashed = by_case["c03"]
    assert not isinstance(crashed["outcome"], str) and crashed["error"] == NEVER_ENDED
    rec = crashed["meta"]["trace_signals"]
    assert rec["outcome"] is None and rec["failure_kind"] is None
    assert by_case["c01"]["outcome"] == "met" and by_case["c02"]["outcome"] == "met"
    _, text = summary([*otel_argv(CRASH, tmp_path / "md", RUN), "--started", STARTED])
    assert re.search(r"\b1 conversations? never ended", text) and "--never-ended failed" in text, text


def test_or_12_failed_writes_it_missed_as_a_crash(tmp_path: Path) -> None:
    data = _import(CRASH, tmp_path / "s", "--never-ended", "failed")
    assert data["declared"]["never_ended"] == "failed"
    by_case = {r["config"]["case"]: r for r in rows(tmp_path / "s", RUN)}
    crashed = by_case["c03"]
    assert crashed["outcome"] == "missed"
    rec = crashed["meta"]["trace_signals"]
    assert rec["outcome"] == "fail" and rec["error_span_kind"] == "lifecycle" and rec["failure_kind"] == "crash"
    _, text = summary([*otel_argv(CRASH, tmp_path / "md", RUN, "--never-ended", "failed"), "--started", STARTED])
    assert "a conversation that never ended counts as failed" in text, text


def test_or_12_under_verdicts_it_is_left_out_and_counted(tmp_path: Path) -> None:
    verdicts = write(tmp_path / "v.csv", "case,outcome\nc01,pass\nc02,pass\nc03,fail\n")
    data = _import(CRASH, tmp_path / "s", "--verdicts", verdicts, outcome="verdicts")
    assert data["rows"] == 2 and data["counts"]["never ended"] == 1
    assert sorted(r["config"]["case"] for r in rows(tmp_path / "s", RUN)) == ["c01", "c02"]
    line = wrong_line(run_import(otel_argv(CRASH, tmp_path / "t", RUN, "--verdicts", verdicts, "--never-ended", "failed",
                                           outcome="verdicts")))
    assert "--never-ended failed" in line and "verdicts" in line
    assert nothing_written(tmp_path / "t")


def test_or_12_the_case_of_a_conversation_with_no_root_is_read_on_its_top_spans(tmp_path: Path) -> None:
    path = _one(tmp_path / "in" / "a.jsonl", _top(1, flags=0x100), conversation(2, "c02"))
    _import(path, tmp_path / "s")
    assert sorted(r["config"]["case"] for r in rows(tmp_path / "s", RUN)) == ["c01", "c02"]


# ---------- OR-13 ----------


@pytest.mark.parametrize("version", ["1.0.0", "1.1.0"])
def test_or_13_select_picks_one_version_out_of_a_file_of_two(tmp_path: Path, version: str) -> None:
    data = _import(BOTH, tmp_path / "s", "--select", f"attr:service.version={version}")
    assert data["counts"]["conversations"] == 32 and data["counts"]["selected"] == 16 and data["rows"] == 16
    key = ANSWER_KEY[version]
    assert sorted(r["meta"]["trace_signals"]["case"] for r in rows(tmp_path / "s", RUN)) == sorted([*key] * 2)
    assert data["declared"]["select"] == [f"attr:service.version={version}"]


def test_or_13_select_reads_the_span_then_its_scope_then_its_resource(tmp_path: Path) -> None:
    on_span = conversation(1, "c01", root_attrs={"team": "a"})
    in_scope = conversation(2, "c02")
    in_resource = conversation(3, "c03")
    other = conversation(4, "c04", root_attrs={"team": "b"})
    scoped = batch(in_scope.spans, {"service.name": "app"})
    scoped["scopeSpans"][0]["scope"]["attributes"] = [{"key": "team", "value": {"stringValue": "a"}}]
    path = write_jsonl(tmp_path / "in" / "a.jsonl", request(batch(on_span.spans + other.spans, {"service.name": "app"}), scoped,
                                                             batch(in_resource.spans, {"service.name": "app", "team": "a"})))
    data = _import(path, tmp_path / "s", "--select", "attr:team=a")
    assert data["counts"]["selected"] == 3
    assert sorted(r["config"]["case"] for r in rows(tmp_path / "s", RUN)) == ["c01", "c02", "c03"]
    both = _import(path, tmp_path / "t", "--select", "attr:team=a", "--select", "attr:case.id=c02")
    assert both["rows"] == 1


def test_or_13_a_selection_that_keeps_nothing_is_refused(tmp_path: Path) -> None:
    line = refused(run_import(otel_argv(BOTH, tmp_path / "s", RUN, "--select", "attr:service.version=9.9")))
    assert "attr:service.version=9.9" in line and "32" in line, line
    assert nothing_written(tmp_path / "s")


# ---------- OR-14 ----------


def test_or_14_two_versions_without_select_are_refused_with_a_line_for_each(tmp_path: Path) -> None:
    result = run_import(otel_argv(BOTH, tmp_path / "s", RUN))
    line = refused(result)
    assert "2" in line and "1.0.0" in line and "1.1.0" in line and "--select" in line, line
    nexts = next_lines(result)
    assert len(nexts) == 2, nexts
    for version, nxt in zip(("1.0.0", "1.1.0"), nexts, strict=True):
        assert nxt.startswith("poisson-trace import otel ") and f"--select attr:service.version={version}" in nxt, nxt
        assert "--episode-from trace" in nxt and "--case-from attr:case.id" in nxt and "--outcome-from status" in nxt, nxt
    assert nothing_written(tmp_path / "s")


def test_or_14_one_version_or_none_passes(tmp_path: Path) -> None:
    one = _one(tmp_path / "in" / "one.jsonl", conversation(1, "c01"), conversation(2, "c02"))
    none = _one(tmp_path / "in" / "none.jsonl", conversation(1, "c01"), resource={"service.name": "app"})
    assert _import(one, tmp_path / "a")["rows"] == 2
    assert _import(none, tmp_path / "b")["rows"] == 1


# ---------- OR-15 ----------


def _frame_bytes(root: Path) -> bytes:
    df = frame(root, RUN)
    out = sorted(canonical([r["config"], r["replicate_index"], r["seed"], r["outcome"], r["t"], r["meta"]]) for r in df.to_dict("records"))
    return b"\n".join(out)


def test_or_15_shuffled_files_lines_and_spans_give_the_same_frames(tmp_path: Path) -> None:
    source = primary("openlit", "old")
    _import(source, tmp_path / "plain")
    lines = source.read_text(encoding="utf-8").splitlines()
    rng = random.Random(7)
    docs = []
    for line in lines:
        doc = json.loads(line)
        for rs in doc["resourceSpans"]:
            for ss in rs["scopeSpans"]:
                rng.shuffle(ss["spans"])
        docs.append(doc)
    rng.shuffle(docs)
    folder = tmp_path / "shuffled"
    write_jsonl(folder / "b.jsonl", *docs[: len(docs) // 2])
    write_jsonl(folder / "a.jsonl", *docs[len(docs) // 2:])
    _import(folder, tmp_path / "moved")
    assert _frame_bytes(tmp_path / "moved") == _frame_bytes(tmp_path / "plain")


def test_or_15_repeats_follow_the_roots_start_then_the_trace_id(tmp_path: Path) -> None:
    late = conversation(1, "c01", start=EPOCH + 50 * MS * 1000, outcome="fail", root_error="ValueError")
    early = conversation(2, "c01", start=EPOCH)
    tie_a, tie_b = conversation(3, "c02", start=EPOCH + MS), conversation(4, "c02", start=EPOCH + MS, root_error="KeyError")
    _import(_one(tmp_path / "in" / "a.jsonl", late, tie_b, early, tie_a), tmp_path / "s")
    got = [(r["case"], r["repeat"], r["outcome"]) for r in records(tmp_path / "s", RUN)]
    assert got == [("c01", 0, "pass"), ("c01", 1, "fail"), ("c02", 0, "pass"), ("c02", 1, "fail")]
    assert tid(3) < tid(4)


# ---------- OR-16 ----------


def _at(data: dict[str, Any]) -> int:
    stamp = datetime.fromisoformat(data["started"]["at"].replace("Z", "+00:00"))
    return int(stamp.timestamp()) * 1_000_000 + stamp.microsecond


@pytest.mark.parametrize(("tool", "version"), PAIRS)
def test_or_16_the_start_is_the_earliest_span_s(tmp_path: Path, tool: str, version: str) -> None:
    path = primary(tool, version)
    data = imported(otel_argv(path, tmp_path / "s", RUN))
    earliest = min(s.start for s in otlp(path) if s.start is not None)
    assert data["started"]["from"] == "earliest span" and abs(_at(data) - earliest / 1000) < 1
    given = imported([*otel_argv(path, tmp_path / "t", RUN), "--started", STARTED])
    assert given["started"]["from"] == "given" and given["started"]["at"].startswith("2026-11-30T15:00:00")


def test_or_16_the_start_is_taken_from_the_conversations_kept(tmp_path: Path) -> None:
    first = conversation(1, "c01", start=EPOCH)
    kept = conversation(2, "c02", start=EPOCH + 5000 * MS)
    data = imported(otel_argv(_one(tmp_path / "in" / "a.jsonl", first, kept), tmp_path / "s", RUN, "--select", "attr:case.id=c02"))
    assert abs(_at(data) - (EPOCH + 5000 * MS) / 1000) < 1


# ---------- OR-17 ----------


@pytest.mark.parametrize(("tool", "version"), PAIRS)
def test_or_17_the_case_is_the_root_s_case_id(tmp_path_factory: Any, tool: str, version: str) -> None:
    root, data = world(tmp_path_factory, tool, version)
    want = sorted(str(r.attrs[CASE_KEY]) for r in (root_of(s) for s in traces_of(otlp(primary(tool, version))).values()) if r)
    assert sorted(r["case"] for r in records(root, "r")) == want
    assert data["counts"]["no case"] == 0 and data["cases"] == 8


def test_or_17_a_root_without_the_key_has_no_case_and_is_counted(tmp_path: Path) -> None:
    cased = conversation(1, "c01")
    bare = conversation(2, None)
    data = _import(_one(tmp_path / "in" / "a.jsonl", cased, bare), tmp_path / "s")
    assert data["rows"] == 1 and data["counts"]["no case"] == 1


# ---------- OR-18 ----------


@pytest.mark.parametrize("tool", ["phoenix", "agent-framework", "strands", "openllmetry", "datadog", "mlflow"])
def test_or_18_the_case_is_the_input_s_key_and_never_its_text(tmp_path: Path, tool: str) -> None:
    path = primary(tool, "new")
    data = _import(path, tmp_path / "s", case="input")
    want = sorted(input_key(input_text(spans)) for spans in traces_of(otlp(path)).values())  # type: ignore[arg-type]
    got = sorted(r["case"] for r in records(tmp_path / "s", RUN))
    assert got == want and all(case.startswith("input:") for case in got)
    assert data["cases"] == 8
    task = task_module()
    if tool != "openllmetry":
        assert set(got) == {input_key(task.prompt(c)) for c in task.CASES}
    stored = b"".join(p.read_bytes() for p in (tmp_path / "s").rglob("*") if p.is_file())
    assert b"PLANTED-PROMPT" not in stored


def test_or_18_a_changed_system_message_does_not_change_the_case(tmp_path: Path) -> None:
    a = conversation(1, "c01")
    b = conversation(2, "c01")
    for s in b.spans:
        for attr in s["attributes"]:
            if attr["key"] == "gen_ai.input.messages":
                attr["value"]["stringValue"] = attr["value"]["stringValue"].replace("PLANTED-SYSTEM be brief", "PLANTED-SYSTEM be terse")
    _import(_one(tmp_path / "in" / "a.jsonl", a, b), tmp_path / "s", case="input")
    cases = [r["case"] for r in records(tmp_path / "s", RUN)]
    assert len(cases) == 2 and cases[0] == cases[1] == input_key("PLANTED-PROMPT-c01 is it in stock?")


def test_or_18_a_verdicts_file_naming_the_input_joins_by_it(tmp_path: Path) -> None:
    task = task_module()
    path = primary("phoenix", "old")
    lines = ["input,outcome"] + [f'"{task.prompt(c)}",{task.ANSWER_KEY["1.0.0"][c]}' for c in task.CASES]
    verdicts = write(tmp_path / "v.csv", "\n".join(lines) + "\n")
    data = _import(path, tmp_path / "s", "--verdicts", verdicts, case="input", outcome="verdicts")
    got = sorted((r["case"], r["outcome"]) for r in records(tmp_path / "s", RUN))
    key = task.ANSWER_KEY["1.0.0"]
    assert got == sorted((input_key(task.prompt(c)), key[c]) for c in task.CASES for _ in range(2))
    assert data["outcomes"] == {"met": 6, "missed": 10}


# ---------- OR-19 ----------


@pytest.mark.parametrize("version", list(VERSIONS))
def test_or_19_input_with_no_content_captured_is_refused(tmp_path: Path, version: str) -> None:
    path = OTEL / "datadog" / f"content-off-{version}.jsonl"
    line = refused(run_import(otel_argv(path, tmp_path / "s", RUN, case="input")))
    assert "--case-from input" in line and "--case-from attr:KEY" in line, line
    assert nothing_written(tmp_path / "s")


# ---------- OR-20 ----------


def test_or_20_none_is_one_input_and_says_so(tmp_path: Path) -> None:
    data = _import(primary("datadog", "old"), tmp_path / "s", case="none")
    assert {r["case"] for r in records(tmp_path / "s", RUN)} == {"unpaired"}
    assert ONE_INPUT in data["counts"] and data["counts"][ONE_INPUT] == 16
    _, text = summary([*otel_argv(primary("datadog", "old"), tmp_path / "md", RUN, case="none"), "--started", STARTED])
    assert ONE_INPUT in text

