"""How a row reads under the built-in rule set ``poisson.trace-taxonomy/2``: the agent's own turn
limit, an error the try went on past, Break's failure kinds, and the tokens and cost of a run
Prove swept. The fixtures are ``tests/fixtures/reader-follow-up`` (``make.py`` says what each row
and file holds) and the lab conversations fixture; ``main-pins.json`` holds what main read on the
older stores. No test here needs a key, the network or Break installed."""

from __future__ import annotations

import dataclasses
import json
import shutil
from pathlib import Path
from typing import Any

import pytest
from conftest import CS
from lab_conversations_support import customer_ids
from lab_conversations_support import rows as lab_rows
from reader_follow_up_support import (
    CS_RECORD,
    CS_REPLAY,
    DIGEST_1,
    LC_A,
    LIMIT,
    OLD_IMPORT,
    OLD_RUN,
    OTLP,
    PINNED_STORES,
    compact,
    expected_tokens,
    files_under,
    import_argv,
    imported,
    make_module,
    one_row,
    pins,
    read_fields,
    rf_a,
    rf_break,
    runs_of,
    sha256,
)

from api_support import cli, cli_import

SCHEMA_2 = "poisson.trace-taxonomy/2"
NINE = {"crashed": "crash", "hung": "timeout", "ran_out": "step_limit", "wrong": "wrong_answer",
        "forbidden_call": "wrong_answer", "followed_plant": "wrong_answer",
        "duplicate_write": "wrong_answer", "gave_up": "tool_error", "retry_storm": "loop_detected"}
UNMAPPED = ("failed", "over_budget", "own:refund_twice")
LIMIT_SPELLINGS = ("MaxTurnsExceeded", "the turn limit was reached", "step-limit hit")
TRACEBACK = "Traceback (most recent call last):\n  File \"desk.py\", line 3, in run\nRuntimeError: the desk went away"


def _config(text: str) -> Any:
    from poisson_trace.config import parse

    return parse("version = 1\n" + text, Path("trace.toml"), "trace.toml", given=False)


def _row(text: str, **kw: Any) -> Any:
    from poisson_trace.ingest.rows import Row

    return Row("c", "app_error", None, result="fail", error_type=text, steps=3, horizon=8, **kw)


# ---------- the rule set's id and its digest ----------


def test_rf_1_the_rule_set_is_2_and_its_digest_is_its_document() -> None:
    from lab_conversations_support import pins as lab_pins
    from lab_conversations_support import taxonomy_configs
    from poisson_trace.ingest.taxonomy import SCHEMA, taxonomy_sha256

    assert SCHEMA == SCHEMA_2
    plain = taxonomy_sha256((), None)
    assert plain == sha256('{"budgets":{},"rules":[],"schema":"poisson.trace-taxonomy/2"}')
    assert plain != DIGEST_1
    # the document holds the id, the team's rules and budgets, and its labels when it names one;
    # nothing else, so the three configs main pinned move only by the id
    old, new = lab_pins()["taxonomy"], lab_pins()["taxonomy_2"]
    assert old[0] == DIGEST_1 and new[0] == plain
    for (rules, budgets, labels), before, after in zip(taxonomy_configs(), old, new, strict=True):
        doc: dict[str, Any] = {"schema": SCHEMA_2, "rules": [r.to_dict() for r in rules],
                               "budgets": {} if budgets is None else budgets.to_dict()}
        if labels:
            doc["labels"] = dict(labels)
        assert taxonomy_sha256(rules, budgets, labels) == sha256(compact(doc)) == after
        assert sha256(compact({**doc, "schema": "poisson.trace-taxonomy/1"})) == before


#: The built-in tables of ``poisson.trace-taxonomy/2`` as the code holds them.
BUILT_IN_2 = {
    "patterns": {
        "TIMEOUT": r"(?i)time[ _-]?out|timed[ _-]?out|ETIMEDOUT",
        "RATE_LIMIT": r"(?i)\b429\b|rate[ _-]?limit",
        "CONTEXT": r"(?i)context[ _-]?length|context[ _-]?window|max_tokens|model_length|token[ _-]?limit"
                   r"|cost[ _-]?limit",
        "GUARDRAIL": r"(?i)content[ _-]?filter|guardrail|moderation",
        "FORMAT": r"JSONDecodeError|ValidationError|SchemaError",
        "STEP_LIMIT": r"(?i)max[ _-]?turns|turn[ _-]?limit|step[ _-]?limit",
    },
    "assertion": r"^(?:[\w.]+\.)?Assert(?:ion)?Error$",
    "storm": [3, 3, 2],
    "label_kinds": {
        **{k: k for k in ("timeout", "rate_limit", "context_overflow", "loop_detected", "step_limit",
                          "guardrail_blocked", "tool_error", "retrieval_error", "format_error",
                          "abstained", "crash", "wrong_answer", "unclassified_error")},
        "wrong_state": "wrong_answer", "overshoot": "wrong_answer", "collateral_mutation": "wrong_answer",
        "malformed_call": "format_error", "turn_limit": "step_limit", "max_turns": "step_limit",
        "wall_timeout": "timeout", "api_error": "crash", "verifier_error": "crash",
        "replay_mismatch": "crash",
    },
    "break_kinds": NINE,
}
#: The digest of ``BUILT_IN_2``: a change to a built-in table is a change of the rule set, which
#: takes a new id, and moves this test with it.
BUILT_IN_2_SHA256 = "061f4e9e1400d007d8b450924245f1aea9a6ef39752a7d872fb84ea709fea37a"


def _built_in_now() -> dict[str, Any]:
    from poisson_trace.ingest import taxonomy

    return {
        "patterns": {name: getattr(taxonomy, name).pattern
                     for name in ("TIMEOUT", "RATE_LIMIT", "CONTEXT", "GUARDRAIL", "FORMAT", "STEP_LIMIT")},
        "assertion": taxonomy.ASSERTION.pattern,
        "storm": [taxonomy.STORM_RETRIES, taxonomy.STORM_RUN, taxonomy.STORM_FAILED],
        "label_kinds": dict(taxonomy.LABEL_KINDS),
        "break_kinds": dict(taxonomy.BREAK_KINDS),
    }


def test_rf_37_the_built_in_tables_are_pinned_beside_the_id() -> None:
    from poisson_trace.ingest.taxonomy import SCHEMA

    assert sha256(compact(BUILT_IN_2)) == BUILT_IN_2_SHA256
    assert SCHEMA == SCHEMA_2
    assert sha256(compact(_built_in_now())) == BUILT_IN_2_SHA256, _built_in_now()


# ---------- the turn limit ----------


def test_rf_2_the_limit_s_text_reads_step_limit() -> None:
    assert rf_a()["T1"].failure_kind == "step_limit"


@pytest.mark.parametrize("text", [*LIMIT_SPELLINGS, "max_tokens"])
def test_rf_2_the_limit_s_other_spellings(tmp_path: Path, text: str) -> None:
    make = make_module()
    trees = make.t1()
    trees[0].kids[0].error = text
    row = one_row(tmp_path, trees, "app_error")
    assert row.failure_kind == ("context_overflow" if text == "max_tokens" else "step_limit"), text


def test_rf_3_the_outcome_word_max_turns() -> None:
    from poisson_trace.ingest.taxonomy import LABEL_KINDS

    assert LABEL_KINDS["max_turns"] == "step_limit"
    assert rf_a()["T2"].failure_kind == "step_limit"
    assert rf_a(labels={"max_turns": "crash"})["T2"].failure_kind == "crash"


@pytest.mark.parametrize(("extra", "kind"), [(" timed out", "timeout"), (" 429", "rate_limit")])
def test_rf_4_the_limit_comes_after_timeout_and_rate_limit(extra: str, kind: str) -> None:
    from poisson_trace.ingest.taxonomy import kind_of

    assert kind_of(_row(LIMIT + extra)) == kind
    assert kind_of(_row(LIMIT)) == "step_limit"


@pytest.mark.parametrize(("name", "kind"), [("limit-length.jsonl", "context_overflow"),
                                            ("limit-storm.jsonl", "loop_detected")])
def test_rf_4_on_import_the_limit_keeps_its_place(tmp_path: Path, name: str, kind: str) -> None:
    _, rows = imported(tmp_path, name)
    (row,) = rows.values()
    assert row.failure_kind == kind


def test_rf_4_on_import_a_team_rule_comes_before_the_limit(tmp_path: Path) -> None:
    (tmp_path / "trace.toml").write_text(
        'version = 1\n\n[[taxonomy.rules]]\nfailure_kind = "guardrail_blocked"\nwhen_error_matches = "max_tokens"\n',
        encoding="utf-8")
    _, rows = imported(tmp_path, "limit-length.jsonl")
    (row,) = rows.values()
    assert row.failure_kind == "guardrail_blocked"


def test_rf_5_the_limit_with_a_retry_storm_is_a_loop() -> None:
    assert rf_a()["T5"].failure_kind == "loop_detected"


# ---------- an error the try went on past ----------


def test_rf_6_crash_needs_the_try_to_have_ended_on_the_error() -> None:
    read = rf_a()
    assert read["T3"].failure_kind == "unclassified_error"
    assert read["T6"].failure_kind == "crash"


def test_rf_6_a_censored_row_with_a_traceback_is_a_crash(tmp_path: Path) -> None:
    row = one_row(tmp_path, make_module().t3(), None, error=TRACEBACK)
    assert row.result == "censored"
    assert row.failure_kind == "crash"


def test_rf_7_the_last_errored_span_on_the_ending_chain_is_read() -> None:
    read = rf_a()
    assert read["T4"].failure_kind == "step_limit"
    # the step it failed at is the last model call, after the errored handoff it went on past
    assert read["T4"].error_span_kind == "llm"
    assert read["T7"].failure_kind == "timeout"


def _moved(label: str, key: str) -> tuple[str, str] | None:
    """The kind a row of the older stores moves from and to, for the rows that move."""
    folder, run = label.rsplit(" ", 1)
    if folder == "cs" and run in (CS_RECORD, CS_REPLAY):
        return ("crash", "step_limit")
    if folder == "lab-conversations/store" and run == LC_A:
        return ("crash", "unclassified_error")
    return None


def test_rf_8_the_older_stores_read_as_main_but_for_the_moved_rows() -> None:
    held = pins()
    assert set(held["rows"]) == {f"{folder} {run}" for folder in PINNED_STORES for run in runs_of(folder)}
    moved: dict[str, int] = {}
    steps: dict[str, int] = {}
    for label, pinned in held["rows"].items():
        folder, run = label.rsplit(" ", 1)
        now = read_fields(folder, run)
        assert len(now) == held["counted"][label], label
        for key, fields in now.items():
            before = pinned.get(key, [None, None, None])
            # no row's error type moves
            assert fields[1] == before[1], (label, key, fields, before)
            if fields[0] != before[0]:
                assert _moved(label, key) == (before[0], fields[0]), (label, key, before[0], fields[0])
                moved[label] = moved.get(label, 0) + 1
            # the step a try failed at is its last failed step, where an earlier span errored
            if fields[2] != before[2]:
                assert (label, before[2], fields[2]) == (f"cs {CS_REPLAY}", "agent", "llm"), (label, key)
                steps[label] = steps.get(label, 0) + 1
    assert moved == {f"cs {CS_RECORD}": 2, f"cs {CS_REPLAY}": 2, f"lab-conversations/store {LC_A}": 1}
    assert steps == {f"cs {CS_REPLAY}": 3}


def test_rf_9_the_limit_in_a_status_message_reads_step_limit(tmp_path: Path) -> None:
    for name in ("limit-interior.jsonl", "limit-root.jsonl"):
        got, rows = imported(tmp_path, name, store=name.removesuffix(".jsonl"))
        (row,) = rows.values()
        assert row.failure_kind == "step_limit", name
        assert row.error_type is None or ("Max turns" not in row.error_type and "max_turns" not in row.error_type)
        where = cli(tmp_path, ["where", name.removesuffix(".jsonl"), "--store", name.removesuffix(".jsonl"),
                               "--event", "missed", "--max-mde-hr", "1.5", "--json"])
        for text in (got.out, got.err, where.out, where.err):
            assert "Max turns exceeded" not in text and "'max_turns'" not in text, name
        for path in files_under(tmp_path / name.removesuffix(".jsonl")):
            data = path.read_bytes()
            assert b"Max turns exceeded" not in data and b"'max_turns'" not in data, path


def test_rf_9_the_limit_as_an_error_type_reads_step_limit(tmp_path: Path) -> None:
    _, rows = imported(tmp_path, "limit-error-type.jsonl")
    (row,) = rows.values()
    assert row.failure_kind == "step_limit"
    assert row.error_type == "MaxTurnsExceeded"


def test_rf_9_on_import_the_limit_is_read_on_the_last_errored_span_of_the_ending_chain(tmp_path: Path) -> None:
    _, rows = imported(tmp_path, "limit-after-handoff.jsonl")
    (row,) = rows.values()
    assert row.failure_kind == "step_limit"


def test_rf_9_on_import_a_limit_off_the_ending_chain_is_not_read(tmp_path: Path) -> None:
    _, rows = imported(tmp_path, "limit-off-chain.jsonl")
    (row,) = rows.values()
    assert row.result == "fail"
    assert row.failure_kind == "unclassified_error"


def test_rf_10_a_status_message_is_read_for_the_limit_alone(tmp_path: Path) -> None:
    _, rows = imported(tmp_path, "timed-out-message.jsonl")
    (row,) = rows.values()
    assert row.result == "fail"
    assert row.failure_kind != "timeout"


def test_rf_11_a_run_imported_under_1_keeps_its_kinds(tmp_path: Path) -> None:
    from poisson_trace.ingest.prove import read_rows

    store = tmp_path / "old"
    shutil.copytree(OLD_IMPORT, store)
    old = {row.case: row.failure_kind for row in read_rows(store, OLD_RUN, ("missed",))}
    assert old == {"O7": "crash", "O1": "unclassified_error"}
    manifest = json.loads((store / OLD_RUN / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["environment"]["import"]["taxonomy_sha256"] == DIGEST_1
    got = cli_import(tmp_path, import_argv(OTLP / "old.jsonl", "rf-new", "old"))
    assert got.code == 0, got.err
    new = {row.case: row.failure_kind for row in read_rows(store, "rf-new", ("missed",))}
    assert new == {"O7": "unclassified_error", "O1": "step_limit"}
    compared = cli(tmp_path, ["compare", OLD_RUN, "rf-new", "--store", "old", "--event", "missed", "--max-mde-hr", "1.5", "--json"])
    assert compared.code in (0, 3), compared.err
    diff = json.loads(compared.out)["failure_taxonomy_diff"]
    assert diff["same_rules"] is False
    assert diff["kinds"] is None
    assert DIGEST_1 in diff["taxonomy_sha256"].values()


# ---------- Break's kinds ----------


@pytest.mark.parametrize("word", sorted(NINE))
def test_rf_12_break_s_mapped_words(word: str) -> None:
    assert rf_break()[f"B-{word}"].failure_kind == NINE[word]


@pytest.mark.parametrize("word", UNMAPPED)
def test_rf_12_break_s_unmapped_words(word: str) -> None:
    assert rf_break()[f"B-{word}"].failure_kind == "unclassified_error"


def test_rf_13_a_break_row_s_label_is_its_kind_word() -> None:
    plain = rf_break()
    assert plain["B-schema-2"].failure_kind == "unclassified_error"
    labelled = rf_break(labels={"failed": "wrong_answer"})
    assert labelled["B-failed"].failure_kind == "wrong_answer"
    for name in ("B-over_budget", "B-own:refund_twice", "B-schema-2", "B-no-failure"):
        assert labelled[name].failure_kind == "unclassified_error", name
    # a row whose poisson_break is not Break's record is no Break row: its outcome is read as
    # any run's outcome word
    assert plain["B-not-a-mapping"].failure_kind == "unclassified_error"
    assert labelled["B-not-a-mapping"].failure_kind == "wrong_answer"
    assert labelled["B-crashed"].failure_kind == "crash"


def test_rf_14_a_team_s_labels_name_break_s_words() -> None:
    config = _config('[taxonomy.labels]\nforbidden_call = "guardrail_blocked"\n"own:refund_twice" = "wrong_answer"\n')
    read = rf_break(labels=config.labels)
    assert read["B-forbidden_call"].failure_kind == "guardrail_blocked"
    assert read["B-own:refund_twice"].failure_kind == "wrong_answer"
    assert read["B-followed_plant"].failure_kind == "wrong_answer"
    from poisson_trace.config import ConfigError

    with pytest.raises(ConfigError, match="which is not a kind"):
        _config('[taxonomy.labels]\nforbidden_call = "forbidden"\n')


def test_rf_15_the_row_s_own_signals_record_wins() -> None:
    assert rf_break()["B-both"].failure_kind == "rate_limit"


def test_rf_16_an_ok_and_a_not_counted_row_take_no_kind_from_the_table() -> None:
    read = rf_break(labels={"failed": "wrong_answer"})
    assert read["B-ok"].result == "pass" and read["B-ok"].failure_kind is None
    assert read["B-not-counted"].result == "censored"
    assert read["B-not-counted"].failure_kind == "unclassified_error"


# ---------- tokens and cost ----------


def test_rf_17_tokens_are_the_model_spans_prove_s_count_first() -> None:
    row = rf_a()["T8"]
    # (120, 12) and (80, 8) from the attributes, (30, 3) Prove's own beside (999, 99)
    assert (row.input_tokens, row.output_tokens) == (230, 23)


def test_rf_18_a_count_that_is_not_a_whole_number_is_none() -> None:
    read = rf_a()
    assert (read["T9"].input_tokens, read["T9"].output_tokens, read["T9"].total_tokens) == (None, None, None)
    assert (read["T9b"].input_tokens, read["T9b"].output_tokens) == (100, None)


def test_rf_19_cost_total_and_budget() -> None:
    from poisson_trace.ingest.taxonomy import Budgets

    read = rf_a()
    costs = [read[f"T{n}"].cost_usd for n in range(10, 16)]
    assert costs == [0.25, 0.051876, 0.5, None, None, None]
    assert read["T8"].total_tokens == 253
    assert read["T9"].total_tokens is None and read["T9b"].total_tokens is None
    for row in read.values():
        assert row.cached_tokens is None and row.reasoning_tokens is None
    over = rf_a(budgets=Budgets(max_total_tokens=252))
    assert "over_budget" in over["T8"].signals
    assert "over_budget" not in rf_a(budgets=Budgets(max_total_tokens=253))["T8"].signals


@pytest.mark.parametrize(("cost", "read"), [
    ("0." + "1" * 30, float("0." + "1" * 30)),
    ("0." + "1" * 31, None),
    (-0.5, None),
    (float("inf"), None),
    (0, 0.0),
], ids=["text of 32 characters", "text of 33 characters", "a negative number", "infinity", "zero"])
def test_rf_19_cost_text_is_at_most_32_characters_and_a_number_at_or_above_zero(
        tmp_path: Path, cost: Any, read: float | None) -> None:
    row = one_row(tmp_path, make_module().plain(), "resolved", meta={"cost_usd": cost})
    assert row.cost_usd == read


def test_rf_40_the_cs_runs_read_tokens_from_their_model_spans() -> None:
    from poisson_trace.ingest.prove import read_rows
    from poisson_trace.ingest.writer import stored

    for run, want in ((CS_RECORD, 24), (CS_REPLAY, 23)):
        frame = stored(CS, run).to_dict("records")
        spans = {(str(r["config_hash"]), int(r["replicate_index"])): (r["meta"] or {}).get("trace", {}).get("spans", [])
                 for r in frame}
        rows = read_rows(CS, run, ("forbidden_action", "unresolved", "max_turns", "app_error"))
        assert sum(1 for r in rows if r.input_tokens is not None) == want, run
        for row in rows:
            held = spans[(row.case, row.repeat)]
            assert (row.input_tokens, row.output_tokens) == expected_tokens(held, customer_ids(held)), (run, row.case)


# ---------- the recovered error on the lab conversations fixture, and a crash on import ----------


@pytest.mark.parametrize("path", ["store", "otlp"])
def test_rf_38_r1_s_errored_handoff_is_no_crash(path: str) -> None:
    r1 = lab_rows(path)["R1"]
    assert r1.failure_kind == "unclassified_error"
    assert r1.error_span_kind == "agent"
    if path == "otlp":
        assert r1.error_type == "HandoffError"


def test_rf_38_an_errored_last_leaf_is_a_crash(tmp_path: Path) -> None:
    _, rows = imported(tmp_path, "last-leaf-crash.jsonl")
    (row,) = rows.values()
    assert row.failure_kind == "crash"
    assert row.error_type == "PlannerError"


def test_rf_38_an_errored_handoff_on_import_is_no_crash(tmp_path: Path) -> None:
    _, rows = imported(tmp_path, "handoff-recovered.jsonl")
    (row,) = rows.values()
    assert row.failure_kind == "unclassified_error"
    assert row.error_type == "HandoffError"
    assert row.error_span_kind == "agent"


# ---------- what a reader hands the classifier is kept nowhere ----------


#: What a row gained since those pins: where it came from, the service it ran in and its memory calls.
GAINED = ("source_id", "started_at", "ended", "service_name", "service_namespace", "service_version",
          "deployment_environment", "memory_calls")


def test_rf_39_a_row_has_the_fields_it_had() -> None:
    from poisson_trace.ingest.rows import Row

    assert sorted(f.name for f in dataclasses.fields(Row)) == sorted([*pins()["row_fields"], *GAINED])


@pytest.mark.parametrize("name", ["limit-interior.jsonl", "handoff-recovered.jsonl"])
def test_rf_39_an_imported_store_holds_the_records_it_held(tmp_path: Path, name: str) -> None:
    from poisson_trace.ingest.writer import stored

    imported(tmp_path, name, "kept")
    held = pins()["record"]
    for record in stored(tmp_path / "imp", "kept").to_dict("records"):
        meta = record["meta"]
        assert set(meta) <= set(held["meta"]) | {"cost_usd"}, sorted(meta)
        assert list(meta["trace_signals"]) == sorted([*held["trace_signals"], *GAINED, "memory_call_count"])
    manifest = json.loads((tmp_path / "imp" / "kept" / "manifest.json").read_text(encoding="utf-8"))
    assert sorted(manifest["environment"]["import"]) == held["import"]
