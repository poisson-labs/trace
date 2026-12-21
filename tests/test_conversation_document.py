"""The document ``poisson-trace conversation`` prints: its keys, its id, its turns, its tool
calls and what the files did not hold, on the committed captures and on planted files.

- CV.4: the same line twice, and the files in reverse order, print the same bytes; a span's two
  log records of one time come out in the order of their files' SHA-256.
- CV.6, CV.7: the keys and their types; ``id``, ``reader``, ``versions`` and ``readers``.
- CV.8: every imported row's ``source_id`` names a conversation whose ``id``, ``case``, ``ended``
  and count of tool calls are the row's.
- CV.9, CV.10: one import's source ids are distinct and in the one written form; long,
  unprintable and empty ids; an id that begins with ``-``.
- CV.11 to CV.15: customer turns from every place they are read, the joining rule, the model
  calls left out, a root's input with no roles, and the text of a turn.
- CV.16: on every capture, the turns and tool calls are what the tests' own extractor reads.
- CV.17: log records are read only from a logs file given.
- CV.18 to CV.20: tool calls' order, status, time, values and names; tool calls named only in
  messages.
- CV.21, CV.22: ``not_held`` and ``capture_setting``.
- CV.44 to CV.46: tool text on a tool span's own events; a root holding only the new turn; log
  records' text in their body.
- CV.49: a very long turn, an unpaired surrogate, a broken message list and values past the
  reader's depth limits.
- CV.51: a LangSmith trace split over two files; the experiment page's CSV beside a run export.

What each conversation is expected to print is read from the files by ``conversation_support``'s
extractor, which shares no code with the package.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest
from conversation_support import (
    AT,
    CALL_KEYS,
    CONVERSATION_FIXTURES,
    DIGEST_ID,
    KEYS,
    LS_FORMS,
    NO_TOOL_FORMS,
    NOT_HELD,
    NOTE_LEFT_OUT,
    NOTE_ROOT,
    NOTE_TOOLS,
    OTEL_DEFAULT,
    OTEL_ROWS,
    P_ODD_DEEP,
    R_COLLECTOR,
    R_CSV,
    R_OFF,
    R_OTEL,
    R_SESSION,
    R_STRANDS,
    READERS,
    SCHEMA,
    SETTING_EXPORT,
    SETTING_OTEL,
    SETTING_PULL,
    Capture,
    Single,
    agent_root,
    argv_of,
    as_printed,
    audited,
    chat,
    child,
    conversation,
    conversations_of,
    derived,
    document,
    expected_document,
    imported_records,
    installed_versions,
    ls_run,
    markers_in,
    mk,
    msg,
    no_tool_conversation,
    one_trace,
    opened,
    otel_conversations,
    p_join,
    p_ls,
    p_odd,
    p_otel,
    p_otel_ids,
    p_rows,
    p_stripped,
    p_tools,
    printed,
    printed_value,
    read_files,
    refusal,
    run_uuid,
    sid,
    tid,
    written_id,
    _jsonl,
    _batch,
)
from otel_support import CASE_KEY, EPOCH, MS


def _doc(work: Path, argv: list[str]) -> dict[str, Any]:
    return document(conversation(work, *argv))


def _capture_id(capture: Capture) -> str:
    return capture.name


MULTI_FILE = [c for c in R_OTEL if len(c.files) > 1]


# ---------- CV.4 ----------


@pytest.mark.parametrize("capture", MULTI_FILE, ids=_capture_id)
def test_cv_4_the_same_bytes_twice_and_with_the_files_reversed(tmp_path: Path, capture: Capture) -> None:
    convs = conversations_of(capture)
    for exp in (convs[0], convs[-1]):
        argv = argv_of(capture, exp.id)
        first = conversation(tmp_path, *argv)
        again = conversation(tmp_path, *argv)
        flipped = Capture(capture.name, capture.reader, tuple(reversed(capture.files)), capture.declarations)
        reverse = conversation(tmp_path, *argv_of(flipped, exp.id))
        assert first.code == 0, first.err
        assert again.out == first.out and reverse.out == first.out


@pytest.mark.parametrize("maker", [p_otel, p_ls], ids=["P-otel", "P-ls"])
def test_cv_4_the_same_bytes_twice_on_the_planted_files(tmp_path: Path, maker: Any) -> None:
    p = maker(tmp_path)
    for cid in p.conversations:
        a, b = conversation(tmp_path, *p.argv(cid)), conversation(tmp_path, *p.argv(cid))
        assert a.code == 0, a.err
        assert a.out == b.out


def test_cv_4_one_time_two_files_order_by_their_sha256(tmp_path: Path) -> None:
    s = p_join(tmp_path, "two-files")
    spans, logs = s.files[0], s.files[1:]
    for order in (logs, list(reversed(logs))):
        argv = Single(s.reader, [spans, *order], s.declarations, s.id).argv()
        assert _doc(tmp_path, argv)["turns"] == s.turns


# ---------- CV.6, CV.7 ----------


def _types_hold(doc: dict[str, Any]) -> None:
    assert tuple(doc) == KEYS, list(doc)
    assert doc["schema"] == SCHEMA and isinstance(doc["reader"], str)
    assert isinstance(doc["versions"], dict) and list(doc["versions"]) == ["trace", "prove"]
    assert all(isinstance(v, str) for v in doc["versions"].values())
    assert isinstance(doc["id"], str)
    assert doc["case"] is None or isinstance(doc["case"], str)
    assert isinstance(doc["turns"], list) and all(isinstance(t, str) and t for t in doc["turns"])
    assert isinstance(doc["tool_calls"], list)
    for call in doc["tool_calls"]:
        assert tuple(call) == CALL_KEYS, list(call)
        assert isinstance(call["name"], str) and call["name"]
        assert call["status"] in ("ok", "error")
        assert call["at"] is None or (isinstance(call["at"], str) and AT.match(call["at"]))
    assert isinstance(doc["ended"], bool)
    assert isinstance(doc["not_held"], list) and doc["not_held"] == [w for w in NOT_HELD if w in doc["not_held"]]
    assert doc["capture_setting"] is None or isinstance(doc["capture_setting"], str)
    assert isinstance(doc["note"], list) and all(isinstance(n, str) for n in doc["note"])
    assert isinstance(doc["readers"], list) and all(isinstance(r, str) for r in doc["readers"])


@pytest.mark.parametrize("capture", CONVERSATION_FIXTURES, ids=_capture_id)
def test_cv_6_the_keys_and_their_types_on_each_capture(tmp_path: Path, capture: Capture) -> None:
    exp = conversations_of(capture)[0]
    _types_hold(_doc(tmp_path, argv_of(capture, exp.id)))


@pytest.mark.parametrize("maker", [p_otel, p_ls], ids=["P-otel", "P-ls"])
def test_cv_6_the_keys_and_their_types_on_the_planted_files(tmp_path: Path, maker: Any) -> None:
    p = maker(tmp_path)
    for cid in p.conversations:
        _types_hold(_doc(tmp_path, p.argv(cid)))


@pytest.mark.parametrize("maker", [p_otel, p_ls], ids=["P-otel", "P-ls"])
def test_cv_7_id_reader_versions_and_readers(tmp_path: Path, maker: Any) -> None:
    from poisson_trace.ingest.importing import READERS as ALL

    p = maker(tmp_path)
    for cid in p.conversations:
        doc = _doc(tmp_path, p.argv(cid))
        assert doc["id"] == cid
        assert doc["reader"] == p.reader
        assert doc["versions"] == installed_versions()
        assert doc["readers"] == [r for r in ALL if r in READERS]


# ---------- CV.8, CV.9 ----------


@pytest.mark.parametrize("capture", CONVERSATION_FIXTURES, ids=_capture_id)
def test_cv_8_every_row_s_source_id_names_its_conversation(tmp_path: Path, capture: Capture) -> None:
    records = imported_records(tmp_path, capture.reader, capture.files, capture.declarations)
    held = [r for r in records if r["source_id"] is not None]
    assert held, "no row carries a source id"
    for r in held:
        doc = _doc(tmp_path, argv_of(capture, r["source_id"]))
        assert (doc["id"], doc["case"], doc["ended"]) == (r["source_id"], r["case"], r["ended"])
        assert len(doc["tool_calls"]) == r["tool_call_count"]


def test_cv_8_a_tool_span_two_traces_hold_is_one_call(tmp_path: Path) -> None:
    s = p_join(tmp_path, "shared-span")
    (r,) = imported_records(tmp_path, s.reader, s.files, s.declarations)
    doc = _doc(tmp_path, s.argv())
    assert r["tool_call_count"] == 1 and len(doc["tool_calls"]) == 1


def test_cv_8_no_handoff_is_a_tool_call_on_lab_conversations(tmp_path: Path) -> None:
    (capture,) = [c for c in R_OTEL if c.name.startswith("lab-conversations/")]
    files = read_files(list(capture.files))
    handoffs = [s for s in files.spans if s.name == "handoff" or s.name.startswith("handoff to ")]
    assert handoffs, "the capture holds handoffs"
    records = imported_records(tmp_path, capture.reader, capture.files, capture.declarations)
    for r in records:
        doc = _doc(tmp_path, argv_of(capture, r["source_id"]))
        assert len(doc["tool_calls"]) == r["tool_call_count"]
        assert not any(c["name"] == "handoff" or c["name"].startswith("handoff to ") for c in doc["tool_calls"])


def _ids_hold(ids: list[str]) -> None:
    assert len(ids) == len(set(ids)), ids
    for i in ids:
        assert DIGEST_ID.match(i) or (len(i) <= 80 and i.isprintable()), i


@pytest.mark.parametrize("capture", CONVERSATION_FIXTURES, ids=_capture_id)
def test_cv_9_one_import_s_source_ids_are_distinct_and_written_one_way(tmp_path: Path, capture: Capture) -> None:
    records = imported_records(tmp_path, capture.reader, capture.files, capture.declarations)
    _ids_hold([r["source_id"] for r in records])


@pytest.mark.parametrize("maker", [p_otel, p_ls], ids=["P-otel", "P-ls"])
def test_cv_9_the_planted_files_source_ids(tmp_path: Path, maker: Any) -> None:
    p = maker(tmp_path / "files")
    records = imported_records(tmp_path, p.reader, p.files, p.declarations)
    _ids_hold([r["source_id"] for r in records])
    assert sorted(r["source_id"] for r in records) == sorted(p.conversations)


# ---------- CV.10 ----------

LONG = "x" * 81
TAB = "conv\twith a tab"
LINE = "conv\nwith a line break"
WHOLE = "é " + "y" * 78
DASH = "-starts-with-a-dash"
VALUES = [LONG, TAB, LINE, WHOLE, DASH, ""]


def test_cv_10_ids_are_stored_and_printed_in_the_one_written_form(tmp_path: Path) -> None:
    path, decl = p_otel_ids(tmp_path / "files", VALUES)
    records = imported_records(tmp_path, "otel", [path], decl)
    assert len(WHOLE) == 80 and written_id(WHOLE) == WHOLE
    stored = sorted(r["source_id"] for r in records)
    assert stored == sorted(written_id(v) for v in VALUES if v)
    for value in (LONG, TAB, LINE):
        assert DIGEST_ID.match(written_id(value))
    base = ["otel", str(path), *decl, "--with-text", "--json"]
    for value in (LONG, TAB, LINE, WHOLE):
        doc = _doc(tmp_path, [*base, f"--conversation={written_id(value)}"])
        assert doc["id"] == written_id(value)
    for value in (LONG, TAB, LINE):
        raw = conversation(tmp_path, *base, f"--conversation={value}")
        assert (raw.code, raw.out, raw.err) == (1, "", refusal(14, n=5))


def test_cv_10_an_empty_id_is_in_no_conversation(tmp_path: Path) -> None:
    path, decl = p_otel_ids(tmp_path / "files", VALUES)
    records = imported_records(tmp_path, "otel", [path], decl)
    assert len(records) == 5
    ran = import_json(tmp_path, path, decl)
    assert ran["counts"].get("no episode") == 1, ran["counts"]
    base = ["otel", str(path), *decl, "--with-text", "--json"]
    empty = conversation(tmp_path, *base, f"--conversation={written_id('')}")
    assert (empty.code, empty.out, empty.err) == (1, "", refusal(14, n=5))


def import_json(work: Path, path: Path, decl: list[str]) -> dict[str, Any]:
    from conversation_support import import_in

    ran = import_in(work, "otel", str(path), "--store", str(work / "store-json"), "--run", "j", "--json",
                    "--started", "2026-11-30T15:00:00Z", *decl)
    assert ran.code == 0, ran.err
    out: dict[str, Any] = json.loads(ran.out)
    return out


def test_cv_10_an_id_that_begins_with_a_dash(tmp_path: Path) -> None:
    path, decl = p_otel_ids(tmp_path / "files", VALUES)
    base = ["otel", str(path), *decl, "--with-text", "--json"]
    assert _doc(tmp_path, [*base, f"--conversation={DASH}"])["id"] == DASH
    two = conversation(tmp_path, *base, "--conversation", DASH)
    assert (two.code, two.out, two.err) == (2, "", refusal(6))
    assert DASH not in two.err


# ---------- CV.11, CV.12, CV.13 ----------


@pytest.mark.parametrize("row", [*OTEL_ROWS, *LS_FORMS])
def test_cv_11_turns_from_each_place_they_are_read(tmp_path: Path, row: str) -> None:
    s = p_rows(tmp_path, row)
    doc = _doc(tmp_path, s.argv())
    assert doc["turns"] == s.turns
    for secret in s.secrets:
        assert secret not in json.dumps(doc, ensure_ascii=False)


def test_cv_12_whole_history_new_only_and_cut_front_give_the_same_turns(tmp_path: Path) -> None:
    got = {}
    for way in ("whole", "new-only", "cut-front"):
        s = p_join(tmp_path / way, way)
        doc = _doc(tmp_path, s.argv())
        got[way] = [t.split(" ", 1)[1] for t in doc["turns"]]
        assert doc["turns"] == s.turns
    assert got["whole"] == got["new-only"] == got["cut-front"]


@pytest.mark.parametrize("maker", [p_otel, p_ls], ids=["P-otel", "P-ls"])
def test_cv_13_model_calls_left_out_are_counted(tmp_path: Path, maker: Any) -> None:
    p = maker(tmp_path)
    for cid, planted in p.conversations.items():
        doc = _doc(tmp_path, p.argv(cid))
        lefts = [n for n in doc["note"] if n.startswith("Model calls left out")]
        if planted.left_out:
            assert lefts == [NOTE_LEFT_OUT.format(n=planted.left_out)], doc["note"]
        else:
            assert lefts == []
        assert doc["turns"] == planted.turns


# ---------- CV.14 ----------

ROLE_LESS_KEYS = ("input.value", "traceloop.entity.input", "mlflow.spanInputs")


def _root_only(tmp_path: Path, name: str, root_attrs: dict[str, Any], *, with_turn: bool = False) -> Single:
    n = 1500 + int(hashlib.sha256(name.encode("utf-8")).hexdigest(), 16) % 400
    children = []
    if with_turn:
        children.append(chat(tid(n), sid(n, 2), sid(n, 1), EPOCH + MS, [msg("user", mk("cv14", "turn"))]))
    else:
        children.append(chat(tid(n), sid(n, 2), sid(n, 1), EPOCH + MS, [msg("system", "you are a desk")]))
    return one_trace(tmp_path, name, children, number=n, root_attrs=root_attrs)


@pytest.mark.parametrize("key", ROLE_LESS_KEYS)
def test_cv_14_a_root_input_with_no_roles_is_never_printed(tmp_path: Path, key: str) -> None:
    marker = mk("cv14", key.replace(".", "-"))
    s = _root_only(tmp_path, f"roleless-{key}", {key: f"{marker} is widget-1 in stock?"})
    ran = conversation(tmp_path, *s.argv())
    doc = document(ran)
    assert doc["turns"] == [] and "customer_text" in doc["not_held"]
    assert NOTE_ROOT in doc["note"]
    assert marker not in ran.out


@pytest.mark.parametrize("value", [None, "{}", '{"messages": []}'], ids=["absent", "empty object", "empty list"])
def test_cv_14_an_absent_or_empty_input_gives_no_sentence(tmp_path: Path, value: str | None) -> None:
    s = _root_only(tmp_path, f"empty-{value}", {} if value is None else {"input.value": value})
    doc = _doc(tmp_path, s.argv())
    assert doc["turns"] == [] and NOTE_ROOT not in doc["note"]


def test_cv_14_one_root_of_two_traces_holding_it_gives_the_sentence(tmp_path: Path) -> None:
    marker = mk("cv14", "two")
    spans = []
    for k in (0, 1):
        n = 1950 + k
        attrs: dict[str, Any] = {"session.id": "two-traces", CASE_KEY: "c01"}
        if k == 1:
            attrs["input.value"] = f"{marker} hello"
        spans += [agent_root(tid(n), sid(n, 1), EPOCH + k * 1000 * MS, **attrs),
                  chat(tid(n), sid(n, 2), sid(n, 1), EPOCH + k * 1000 * MS + MS, [msg("system", "desk")])]
    path = _jsonl(tmp_path / "two.jsonl", {"resourceSpans": [_batch(spans, {"service.name": "app"}, {})]})
    decl = ["--episode-from", "attr:session.id", "--case-from", f"attr:{CASE_KEY}", "--outcome-from", "status"]
    ran = conversation(tmp_path, "otel", path, *decl, "--conversation=two-traces", "--with-text", "--json")
    doc = document(ran)
    assert doc["turns"] == [] and NOTE_ROOT in doc["note"] and marker not in ran.out


def test_cv_14_a_model_call_that_gives_a_turn_drops_the_sentence(tmp_path: Path) -> None:
    s = _root_only(tmp_path, "roleless-with-turn", {"input.value": "is it in stock?"}, with_turn=True)
    doc = _doc(tmp_path, s.argv())
    assert doc["turns"] == [mk("cv14", "turn")] and NOTE_ROOT not in doc["note"]


@pytest.mark.parametrize("inputs", [{"question": mk("cv14", "ls")}, None, {}, {"messages": []}],
                         ids=["no roles", "absent", "empty object", "empty list"])
def test_cv_14_a_langsmith_root_s_inputs_with_no_roles(tmp_path: Path, inputs: Any) -> None:
    root = run_uuid(1990)
    path = _jsonl(tmp_path / "ls-roleless.jsonl", ls_run(root, root, None, "agent", "chain", 0, 5, inputs=inputs,
                                                        outputs={"a": 1}, metadata={"ls_example_case": "c01"}))
    ran = conversation(tmp_path, "langsmith", path, "--case-from", "metadata:ls_example_case", "--outcome-from",
                       "status", f"--conversation={root}", "--with-text", "--json")
    doc = document(ran)
    assert doc["turns"] == [] and "customer_text" in doc["not_held"]
    assert (NOTE_ROOT in doc["note"]) == (inputs == {"question": mk("cv14", "ls")})
    assert mk("cv14", "ls") not in ran.out


def test_cv_14_a_langsmith_model_run_that_gives_a_turn_drops_the_sentence(tmp_path: Path) -> None:
    root = run_uuid(1991)
    rows = [ls_run(root, root, None, "agent", "chain", 0, 5, inputs={"question": "in stock?"}, outputs={"a": 1},
                   metadata={"ls_example_case": "c01"}),
            ls_run(run_uuid(1992), root, root, "ChatOpenAI", "llm", 1, 2,
                   inputs={"messages": [{"role": "user", "content": mk("cv14", "ls", "turn")}]}, outputs={})]
    path = _jsonl(tmp_path / "ls-turn.jsonl", *rows)
    doc = _doc(tmp_path, ["langsmith", str(path), "--case-from", "metadata:ls_example_case", "--outcome-from",
                          "status", f"--conversation={root}", "--with-text", "--json"])
    assert doc["turns"] == [mk("cv14", "ls", "turn")] and NOTE_ROOT not in doc["note"]


# ---------- CV.15 ----------


@pytest.mark.parametrize("case,turns", [
    ("two-parts", ["line one\nline two"]),
    ("empty-part", ["hi"]),
    ("no-text-part", [mk("odd", "ok")]),
    ("spaces-turn", [mk("odd", "ok")]),
    ("upper-role", [mk("odd", "ok")]),
    ("ls-batch", []),
])
def test_cv_15_the_text_of_a_turn(tmp_path: Path, case: str, turns: list[str]) -> None:
    s = p_odd(tmp_path, case)
    ran = conversation(tmp_path, *s.argv())
    doc = document(ran)
    assert doc["turns"] == turns
    assert "" not in doc["turns"]
    if case == "upper-role":
        assert mk("odd", "upper") not in ran.out
    if case == "ls-batch":
        assert not markers_in(ran.out) & {mk("odd", "batch", "1"), mk("odd", "batch", "2")}


# ---------- CV.16 ----------


@pytest.mark.parametrize("capture", CONVERSATION_FIXTURES, ids=_capture_id)
def test_cv_16_turns_and_tool_calls_are_what_the_extractor_reads(tmp_path: Path, capture: Capture) -> None:
    for exp in conversations_of(capture):
        doc = _doc(tmp_path, argv_of(capture, exp.id))
        assert doc["turns"] == as_printed(exp.turns), exp.id
        assert doc["tool_calls"] == as_printed(exp.tool_calls), exp.id


def test_cv_16_lab_conversations_handoffs_and_simulated_customers_are_no_tool_calls(tmp_path: Path) -> None:
    (capture,) = [c for c in R_OTEL if c.name.startswith("lab-conversations/")]
    files = read_files(list(capture.files))
    from conversation_support import is_handoff, simulated

    named = [s for s in files.spans if s.name == "handoff" or s.name.startswith("handoff to ")]
    handoffs = [s for s in files.spans if is_handoff(s)]
    # 15 spans are named as handoffs; one of them names its tool (``tool.name``), so by the one
    # handoff rule it is a tool call, and the other 14, each carrying its input and output, are not
    assert len(named) == 15 and len(handoffs) == 14
    assert all("input.value" in s.attrs and "output.value" in s.attrs for s in handoffs)
    theirs = simulated(files.spans)
    assert theirs, "the capture holds simulated customers' turns"
    for exp in conversations_of(capture):
        doc = _doc(tmp_path, argv_of(capture, exp.id))
        assert doc["tool_calls"] == exp.tool_calls
        for call in doc["tool_calls"]:
            assert not (call["name"] == "handoff" or call["name"].startswith("handoff to "))


#: R-collector's forms that give the same rows as its JSON Lines file on today's import (read
#: before these tests were written: the Zstandard and protobuf forms, under each version's
#: --select). The folder of rotated files holds another capture, and is held to the extractor alone.
SAME_ROWS = ("zst", "binpb")


@pytest.mark.parametrize("version", ["1.0.0", "1.1.0"])
def test_cv_16_the_collector_s_forms_print_the_same_bytes(tmp_path: Path, version: str) -> None:
    decl = (*OTEL_DEFAULT, "--select", f"attr:service.version={version}")
    base = Capture("jsonl", "otel", (R_COLLECTOR["jsonl"],), decl)
    exp = conversations_of(base)[0]
    first = conversation(tmp_path, *argv_of(base, exp.id))
    assert first.code == 0, first.err
    for form in SAME_ROWS:
        other = Capture(form, "otel", (R_COLLECTOR[form],), decl)
        assert conversation(tmp_path, *argv_of(other, exp.id)).out == first.out, form


@pytest.mark.parametrize("form", ["zst", "binpb", "rotated"])
def test_cv_16_each_collector_form_is_what_the_extractor_reads(tmp_path: Path, form: str) -> None:
    decl = OTEL_DEFAULT if form == "rotated" else (*OTEL_DEFAULT, "--select", "attr:service.version=1.1.0")
    capture = Capture(form, "otel", (R_COLLECTOR[form],), decl)
    convs = conversations_of(capture)
    assert convs
    for exp in convs[:3] + convs[-3:]:
        doc = _doc(tmp_path, argv_of(capture, exp.id))
        assert (doc["turns"], doc["tool_calls"]) == (exp.turns, exp.tool_calls), exp.id


# ---------- CV.17 ----------


def test_cv_17_logs_are_read_only_from_the_logs_file_given(tmp_path: Path) -> None:
    spans, logs = derived(tmp_path / "d-af", "agent-framework")
    both = otel_conversations([spans, logs], OTEL_DEFAULT)
    assert len(both) == 16
    for exp in both:
        doc = _doc(tmp_path, ["otel", str(spans), str(logs), *OTEL_DEFAULT, f"--conversation={exp.id}",
                              "--with-text", "--json"])
        assert doc["turns"] == exp.turns and len(doc["turns"]) == 1
        assert doc["turns"][0].startswith("PLANTED-PROMPT-c")
    alone = ["otel", str(spans), *OTEL_DEFAULT, f"--conversation={both[0].id}", "--with-text", "--json"]
    doc = _doc(tmp_path, alone)
    assert doc["turns"] == [] and "customer_text" in doc["not_held"]
    run = audited(alone, cwd=tmp_path)
    assert run.code == 0, run.err
    assert not opened(run, logs)


# ---------- CV.18, CV.19 ----------


def test_cv_18_otel_tool_calls_in_start_order_ties_by_id(tmp_path: Path) -> None:
    otel, _ls, expect = p_tools(tmp_path)
    doc = _doc(tmp_path, otel.argv())
    assert [c["name"] for c in doc["tool_calls"]] == expect["otel_names"]
    assert all(AT.match(c["at"]) for c in doc["tool_calls"])
    assert [c["at"] for c in doc["tool_calls"]] == sorted(c["at"] for c in doc["tool_calls"])


def test_cv_18_langsmith_tool_runs_with_no_start_first_and_their_status(tmp_path: Path) -> None:
    _otel, ls, expect = p_tools(tmp_path)
    doc = _doc(tmp_path, ls.argv())
    got = [(c["name"], c["arguments"], c["result"], c["status"], c["at"]) for c in doc["tool_calls"]]
    assert got == expect["ls_calls"]


def test_cv_18_a_failed_call_is_error_and_a_retry_is_two_entries(tmp_path: Path) -> None:
    p = p_otel(tmp_path)
    a = _doc(tmp_path, p.argv("conv-a"))
    assert [(c["name"], c["status"]) for c in a["tool_calls"]] == [("lookup", "ok"), ("charge", "error"),
                                                                     ("charge", "ok")]
    b = _doc(tmp_path, p.argv("conv-b"))
    assert [c["name"] for c in b["tool_calls"]] == ["alpha", "beta"]
    assert b["tool_calls"][0]["at"] == b["tool_calls"][1]["at"]
    q = p_ls(tmp_path / "ls")
    ids = list(q.conversations)
    la = _doc(tmp_path, q.argv(ids[0]))
    assert [(c["name"], c["status"]) for c in la["tool_calls"]] == [("lookup", "ok"), ("charge", "error"),
                                                                      ("charge", "ok")]
    lc = _doc(tmp_path, q.argv(ids[2]))
    assert lc["tool_calls"][0]["at"] is None and [c["status"] for c in lc["tool_calls"]] == ["ok", "ok"]


def test_cv_19_otel_arguments_and_results_as_written_or_as_json(tmp_path: Path) -> None:
    otel, _ls, expect = p_tools(tmp_path)
    doc = _doc(tmp_path, otel.argv())
    by_name = {c["name"]: c for c in doc["tool_calls"]}
    for name, (args, result) in expect["otel_values"].items():
        assert (by_name[name]["arguments"], by_name[name]["result"]) == (args, result), name
    assert by_name[expect["long_name"]]["name"] == expect["long_name"]


def test_cv_19_a_failed_span_with_a_status_message_has_no_result(tmp_path: Path) -> None:
    p = p_otel(tmp_path)
    ran = conversation(tmp_path, *p.argv("conv-a"))
    failed = document(ran)["tool_calls"][1]
    assert failed["status"] == "error" and failed["result"] is None
    assert mk("a", "status") not in ran.out


def test_cv_19_nan_text_and_a_langsmith_string_print_as_written(tmp_path: Path) -> None:
    nan = p_odd(tmp_path, "nan-args")
    assert _doc(tmp_path, nan.argv())["tool_calls"][0]["arguments"] == '{"x": NaN}'
    text = p_odd(tmp_path, "ls-text-inputs")
    assert _doc(tmp_path, text.argv())["tool_calls"][0]["arguments"] == '{"a": 1}'
    _otel, ls, _expect = p_tools(tmp_path / "tools")
    calls = {c["name"]: c for c in _doc(tmp_path, ls.argv())["tool_calls"]}
    assert (calls["text-input"]["arguments"], calls["text-input"]["result"]) == ('{"a": 1}', "42")


def test_cv_19_a_name_of_only_spaces_prints_tool_on_each_reader(tmp_path: Path) -> None:
    otel, ls, _expect = p_tools(tmp_path)
    names = [c["name"] for c in _doc(tmp_path, otel.argv())["tool_calls"]]
    assert names.count("tool") == 2 and "   " not in names and "own-span-name" not in names
    assert "tool" in [c["name"] for c in _doc(tmp_path, ls.argv())["tool_calls"]]


def test_cv_19_the_name_order_on_otel(tmp_path: Path) -> None:
    otel, _ls, _expect = p_tools(tmp_path)
    names = [c["name"] for c in _doc(tmp_path, otel.argv())["tool_calls"]]
    assert names[10:15] == ["by-tool-name", "by-tool-name-2", "tool", "entity-tool", "first-name"]


@pytest.mark.parametrize("deep", P_ODD_DEEP)
def test_cv_19_values_past_the_reader_s_limits(tmp_path: Path, deep: str) -> None:
    s = p_odd(tmp_path, f"args:{deep}")
    doc = _doc(tmp_path, s.argv())
    (call,) = doc["tool_calls"]
    if deep == "structured-65":
        assert call["arguments"] is None and "tool_arguments" in doc["not_held"]
    else:
        from conversation_support import nested_text

        assert call["arguments"] == nested_text(65 if deep == "text-65" else 1100)
    expected = expected_document("otel", otel_conversations(s.files, s.declarations)[0], "c01", installed_versions())
    assert doc == expected


# ---------- CV.20 ----------


@pytest.mark.parametrize("reader", READERS)
@pytest.mark.parametrize("form", NO_TOOL_FORMS)
def test_cv_20_tool_calls_named_only_in_messages(tmp_path: Path, reader: str, form: str) -> None:
    s = no_tool_conversation(tmp_path, reader, form)
    doc = _doc(tmp_path, s.argv())
    assert doc["tool_calls"] == [] and doc["turns"] == s.turns
    assert (NOTE_TOOLS in doc["note"]) == (form != "reply-only")


# ---------- CV.21, CV.22 ----------


def _not_held_holds(doc: dict[str, Any], setting: str) -> None:
    calls = doc["tool_calls"]
    want = [w for w, missing in (("customer_text", not doc["turns"]),
                                 ("tool_arguments", any(c["arguments"] is None for c in calls)),
                                 ("tool_results", any(c["result"] is None for c in calls))) if missing]
    assert doc["not_held"] == want
    assert doc["capture_setting"] == (setting if want else None)


@pytest.mark.parametrize("maker", [p_otel, p_ls], ids=["P-otel", "P-ls"])
def test_cv_21_not_held_and_the_setting(tmp_path: Path, maker: Any) -> None:
    p = maker(tmp_path)
    for cid in p.conversations:
        _not_held_holds(_doc(tmp_path, p.argv(cid)), SETTING_OTEL if p.reader == "otel" else SETTING_EXPORT)


def test_cv_21_a_conversation_with_no_tool_call_lists_neither_tool_word(tmp_path: Path) -> None:
    s = no_tool_conversation(tmp_path, "otel", "reply-only")
    doc = _doc(tmp_path, s.argv())
    assert doc["not_held"] == [] and doc["capture_setting"] is None


def test_cv_21_stripped_files(tmp_path: Path) -> None:
    raw, bare = p_stripped(tmp_path)
    _not_held_holds(_doc(tmp_path, raw.argv()), SETTING_PULL)
    _not_held_holds(_doc(tmp_path, bare.argv()), SETTING_EXPORT)


@pytest.mark.parametrize("capture", R_OFF, ids=_capture_id)
def test_cv_22_content_off_holds_no_text(tmp_path: Path, capture: Capture) -> None:
    for exp in conversations_of(capture):
        doc = _doc(tmp_path, argv_of(capture, exp.id))
        assert doc["turns"] == []
        if doc["tool_calls"]:
            assert doc["not_held"] == list(NOT_HELD)
        assert doc["capture_setting"] == SETTING_OTEL


@pytest.mark.parametrize("capture", R_STRANDS, ids=_capture_id)
def test_cv_22_strands_holds_its_tool_text(tmp_path: Path, capture: Capture) -> None:
    for exp in conversations_of(capture):
        doc = _doc(tmp_path, argv_of(capture, exp.id))
        assert "tool_arguments" not in doc["not_held"] and "tool_results" not in doc["not_held"]


def test_cv_22_the_stripped_files_name_their_setting(tmp_path: Path) -> None:
    raw, bare = p_stripped(tmp_path)
    assert _doc(tmp_path, raw.argv())["capture_setting"] == SETTING_PULL
    assert _doc(tmp_path, bare.argv())["capture_setting"] == SETTING_EXPORT


# ---------- CV.44, CV.45, CV.46 ----------


@pytest.mark.parametrize("capture", R_STRANDS, ids=_capture_id)
def test_cv_44_strands_tool_text_is_on_the_tool_span_s_own_events(tmp_path: Path, capture: Capture) -> None:
    from conversation_support import is_handoff, kind, simulated

    files = read_files(list(capture.files))
    for exp in conversations_of(capture):
        spans = [s for s in files.spans if s.trace in exp.traces]
        theirs = simulated(spans)
        tools = sorted((s for s in spans if kind(s) == "tool" and not is_handoff(s) and s.id not in theirs),
                       key=lambda s: (s.start or 0, s.id))
        own = []
        for s in tools:
            content = next((a.get("content") for n, a in s.events if n == "gen_ai.tool.message"), None)
            message = next((a.get("message") for n, a in s.events if n == "gen_ai.choice"), None)
            own.append((printed_value(content), printed_value(message)))
        doc = _doc(tmp_path, argv_of(capture, exp.id))
        assert [(c["arguments"], c["result"]) for c in doc["tool_calls"]] == own


def test_cv_44_other_spans_events_appear_nowhere(tmp_path: Path) -> None:
    otel, _ls, _expect = p_tools(tmp_path)
    ran = conversation(tmp_path, *otel.argv())
    assert ran.code == 0, ran.err
    for secret in otel.secrets:
        assert secret not in ran.out


def test_cv_45_a_session_s_turns_under_its_key(tmp_path: Path) -> None:
    capture = R_SESSION[0]
    (exp,) = conversations_of(capture)
    doc = _doc(tmp_path, argv_of(capture, exp.id))
    assert [t.split(" ", 1)[0] for t in doc["turns"]] == ["PLANTED-PROMPT-c01", "PLANTED-PROMPT-c02",
                                                           "PLANTED-PROMPT-c06"]
    assert not any(n.startswith("Model calls left out") for n in doc["note"])


def test_cv_45_a_session_s_traces_one_by_one(tmp_path: Path) -> None:
    capture = R_SESSION[1]
    convs = conversations_of(capture)
    assert len(convs) == 3
    heads = []
    for exp in convs:
        doc = _doc(tmp_path, argv_of(capture, exp.id))
        heads.append([t.split(" ", 1)[0] for t in doc["turns"]])
    assert heads[1] == ["PLANTED-PROMPT-c01", "PLANTED-PROMPT-c02"]
    assert heads[2] == ["PLANTED-PROMPT-c01", "PLANTED-PROMPT-c02", "PLANTED-PROMPT-c06"]


def test_cv_45_a_root_with_only_the_new_turn(tmp_path: Path) -> None:
    s = p_join(tmp_path, "root-new")
    whole = p_join(tmp_path / "whole", "whole")
    doc = _doc(tmp_path, s.argv())
    assert doc["turns"] == s.turns
    assert [t.split(" ", 1)[1] for t in doc["turns"]] == [t.split(" ", 1)[1] for t in whole.turns]


def test_cv_46_agent_framework_s_turns_from_the_record_s_body(tmp_path: Path) -> None:
    spans, logs = derived(tmp_path, "agent-framework")
    for exp in otel_conversations([spans, logs], OTEL_DEFAULT):
        doc = _doc(tmp_path, ["otel", str(spans), str(logs), *OTEL_DEFAULT, f"--conversation={exp.id}",
                              "--with-text", "--json"])
        assert len(doc["turns"]) == 1 and doc["turns"][0].startswith("PLANTED-PROMPT-c")
        assert not any("PLANTED-SYSTEM" in t for t in doc["turns"])


def test_cv_46_openlit_s_turns_from_its_operation_details_records(tmp_path: Path) -> None:
    spans, logs = derived(tmp_path, "openlit")
    convs = otel_conversations([spans, logs], OTEL_DEFAULT)
    assert any(e.turns for e in convs)
    for exp in convs:
        doc = _doc(tmp_path, ["otel", str(spans), str(logs), *OTEL_DEFAULT, f"--conversation={exp.id}",
                              "--with-text", "--json"])
        assert doc["turns"] == exp.turns
        assert not any("PLANTED-SYSTEM" in t for t in doc["turns"])


# ---------- CV.49 ----------


def test_cv_49_a_turn_of_a_mebibyte_is_printed_whole(tmp_path: Path) -> None:
    s = p_odd(tmp_path, "long-turn")
    (turn,) = _doc(tmp_path, s.argv())["turns"]
    assert len(turn) == 1_048_576 and turn == s.turns[0]


def test_cv_49_an_unpaired_surrogate_prints_as_the_replacement_character(tmp_path: Path) -> None:
    s = p_odd(tmp_path, "surrogate")
    code, out, err = child(s.argv(), cwd=tmp_path)
    assert (code, err) == (0, b""), err
    doc = json.loads(out.decode("utf-8", "strict"))
    assert doc["turns"] == s.turns


def test_cv_49_a_broken_message_list_falls_to_the_next_place(tmp_path: Path) -> None:
    s = p_odd(tmp_path, "bad-messages")
    assert _doc(tmp_path, s.argv())["turns"] == [mk("odd", "ok")]


@pytest.mark.parametrize("deep", P_ODD_DEEP)
def test_cv_49_a_message_list_past_the_limits_gives_no_turn(tmp_path: Path, deep: str) -> None:
    s = p_odd(tmp_path, f"messages:{deep}")
    ran = conversation(tmp_path, *s.argv())
    doc = document(ran)
    assert doc["turns"] == [mk("odd", "ok")]
    assert mk("odd", "deep", deep.replace("-", "")) not in ran.out
    expected = expected_document("otel", otel_conversations(s.files, s.declarations)[0], "c01", installed_versions())
    assert ran.out == printed(expected)


# ---------- CV.51 ----------


def _split(tmp_path: Path) -> tuple[Path, Path, Path, str]:
    p = p_ls(tmp_path / "one", "p-ls.jsonl")
    lines = p.files[0].read_text(encoding="utf-8").splitlines()
    roots = [line for line in lines if json.loads(line)["parent_run_id"] is None]
    rest = [line for line in lines if json.loads(line)["parent_run_id"] is not None]
    a, b = tmp_path / "roots.jsonl", tmp_path / "runs.jsonl"
    a.write_text("\n".join(roots) + "\n", encoding="utf-8")
    b.write_text("\n".join(rest) + "\n", encoding="utf-8")
    return p.files[0], a, b, next(iter(p.conversations))


def test_cv_51_a_trace_split_over_two_files_reads_as_one(tmp_path: Path) -> None:
    one, a, b, cid = _split(tmp_path)
    tail = ["--case-from", "metadata:ls_example_case", "--outcome-from", "status", f"--conversation={cid}",
            "--with-text", "--json"]
    whole = conversation(tmp_path, "langsmith", one, *tail)
    assert whole.code == 0, whole.err
    assert conversation(tmp_path, "langsmith", a, b, *tail).out == whole.out
    assert conversation(tmp_path, "langsmith", b, a, *tail).out == whole.out
    alone = _doc(tmp_path, ["langsmith", str(a), *tail])
    assert alone["id"] == cid and alone["tool_calls"] == []


@pytest.mark.parametrize("csv", R_CSV, ids=lambda p: p.name)
def test_cv_51_the_experiment_page_s_csv_beside_a_run_export(tmp_path: Path, csv: Path) -> None:
    one, _a, _b, cid = _split(tmp_path)
    ran = conversation(tmp_path, "langsmith", one, csv, "--case-from", "metadata:ls_example_case", "--outcome-from",
                       "status", f"--conversation={cid}", "--with-text", "--json")
    assert (ran.code, ran.out, ran.err) == (1, "", refusal(12))

