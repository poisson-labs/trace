"""OR-37 to OR-39 and OR-55: what is never copied in, what is kept, and names.

- OR-37: no content. Every piece of text a capture planted (system prompt, user prompt, model
  output, tool arguments, tool result, retrieved document, exception message, status message,
  and CrewAI's role, goal, backstory and task description) appears in no file under the store,
  in neither form of the summary, in ``where --json --timings``, and in a bundle ``where``
  writes with ``--out``. Built here: planted text under every content key of each convention, an
  unknown key, a resource attribute, an event's and a link's attributes, a status message, and
  a URL's path and query, likewise. Sole catch for a reader that keeps a content key nobody
  listed.
- OR-38: every stored span's attributes are within the kept list (what a span is, its model and
  tool and agent names, its numbers, its finish reason and first chunk, its error type, its
  code location, Prove's own fields, what it talked to, ``source.type``), the keys the command
  line names, and the three Prove writes; every attribute Prove reads into a field survives.
- OR-39: ``url.full`` is stored as scheme, host and port only, and the span is still ``http``;
  ``db.system.name`` is stored as ``db.system`` and the span is ``db``.
- OR-55: a span, tool, agent or graph node name over 80 characters, not printable, or of more
  than two words is stored as ``sha256:`` and 16 hex of it, in the stored trace and in the
  row's tool calls; a shorter printable name of one or two words as written. CrewAI writes the
  agent's role into a span's name and its graph node: neither is stored whole.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest

from otel_support import (
    CASE_KEY, EPOCH, MS, OUTCOME_KEY, PLANTED, RUN, STARTED, TOOLS, VERSIONS, batch, beside, by_answer,
    conversation, digest, documents_of, event, imported, link, otel_argv, otlp, primary, records, request, rows, sid,
    span, stored_bytes, stored_name, stored_spans, tid, write_jsonl,
)
from signals_support import run_import

PAIRS = [(tool, version) for tool in TOOLS for version in VERSIONS]
#: Every other capture file that recorded content, with the flags that read it.
BESIDE: dict[str, tuple[list[Path], tuple[str, ...], dict[str, Any]]] = {
    "phoenix otlpv1": ([beside("phoenix", "otlpv1-old.json")], (), {}),
    "datadog successor": ([beside("datadog", "genai-openai-new.jsonl"), beside("datadog", "genai-openai-new-logs.jsonl")], (), {}),
    "openllmetry 0.47": ([beside("openllmetry", "v0.47-old.jsonl")], (), {}),
    "openlit with its logs": ([beside("openlit", "old.jsonl"), beside("openlit", "old-logs.jsonl")], (), {}),
    "mlflow native": ([beside("mlflow", "native-old.jsonl")], (), {}),
    "crewai native": ([beside("crewai", "native-new.jsonl"), beside("crewai", "native-new-logs.jsonl")], (), {}),
    "agent framework with its logs": ([beside("agent-framework", "new.jsonl"), beside("agent-framework", "new-logs.jsonl")], (), {}),
    "strands latest": ([beside("strands", "latest-old.jsonl")], (), {}),
    "strands session": ([beside("strands", "session.jsonl")], (), {"episode": "attr:session.id"}),
    "collector": ([beside("collector", "traces.jsonl")], ("--select", "attr:service.version=1.1.0"), {}),
    "crash": ([beside("crash", "crash.jsonl")], ("--never-ended", "failed"), {}),
    "phoenix by input": ([primary("phoenix", "old")], (), {"case": "input"}),
    "agent framework by evaluation": ([primary("agent-framework", "old"), beside("agent-framework", "old-logs.jsonl")],
                                      ("--failed", "fail"), {"outcome": "evaluation:exact"}),
}


def _everything(tmp: Path, argv: list[str]) -> dict[str, bytes]:
    """Every byte a run's import and its verbs leave: the store, both forms of the summary,
    ``where --json --timings`` and the bundle ``where --out`` writes."""
    root = Path(argv[argv.index("--store") + 1])
    plain = run_import(argv)
    assert plain.code == 0, plain.out + plain.err
    shutil_free = tmp / "again"
    as_json = run_import([*[a if a != str(root) else str(shutil_free) for a in argv], "--json"])
    assert as_json.code == 0, as_json.err
    got = {"store": stored_bytes(root), "summary": (plain.out + plain.err).encode(), "summary --json": (as_json.out + as_json.err).encode()}
    got.update(documents_of(root, RUN, tmp / "bundle"))
    return got


def _none_planted(got: dict[str, bytes]) -> None:
    for where, data in got.items():
        found = sorted(set(re.findall(rb"PLANTED[-A-Z0-9]*", data)))
        assert not found, f"{where} holds {found}"


# ---------- OR-37 ----------


@pytest.mark.parametrize(("tool", "version"), PAIRS)
def test_or_37_no_planted_text_leaves_a_capture(tmp_path: Path, tool: str, version: str) -> None:
    text = primary(tool, version).read_bytes()
    assert PLANTED.search(text)
    _none_planted(_everything(tmp_path, [*by_answer(primary(tool, version), tmp_path / "s", RUN), "--started", STARTED]))


@pytest.mark.parametrize("name", list(BESIDE))
def test_or_37_no_planted_text_leaves_any_other_capture(tmp_path: Path, name: str) -> None:
    files, extra, kw = BESIDE[name]
    assert any(PLANTED.search(p.read_bytes()) for p in files)
    _none_planted(_everything(tmp_path, [*otel_argv(files, tmp_path / "s", RUN, *extra, **kw), "--started", STARTED]))


#: Each convention's content keys, and a key under each content prefix.
CONTENT_KEYS: tuple[str, ...] = (
    "gen_ai.input.messages", "gen_ai.output.messages", "gen_ai.system_instructions", "gen_ai.tool.call.arguments",
    "gen_ai.tool.call.result", "gen_ai.tool.definitions", "gen_ai.retrieval.query.text", "gen_ai.retrieval.documents",
    "gen_ai.prompt.variables", "gen_ai.memory.query.text", "gen_ai.memory.records", "gen_ai.evaluation.explanation",
    "gen_ai.input.messages_ref", "gen_ai.output.messages_ref", "gen_ai.system_instructions_ref", "gen_ai.tool.definitions_ref",
    "gen_ai.prompt", "gen_ai.completion", "gen_ai.prompt.0.content", "gen_ai.completion.0.content",
    "input.value", "output.value", "input.images", "output.images", "input.documents", "output.documents",
    "llm.input_messages.0.message.content", "llm.output_messages.0.message.content", "llm.prompts.0.prompt.text",
    "llm.choices.0.completion.text", "llm.prompt_template.template", "llm.tools.0.tool.json_schema",
    "retrieval.documents.0.document.content", "reranker.query", "embedding.embeddings.0.embedding.text",
    "message.content", "message_content.text", "tool_call.function.arguments", "llm.invocation_parameters",
    "llm.function_call", "tool.parameters", "tool.description", "tool.json_schema", "embedding.invocation_parameters",
    "metadata", "metadata.note", "tag.tags", "prompt.id", "prompt.url", "prompt.vendor",
    "evaluations.0.evaluation.explanation", "evaluations.0.evaluation.metadata", "annotations.0.annotation.explanation",
    "traceloop.entity.input", "traceloop.entity.output", "llm.request.functions.0.description",
    "logfire.msg", "logfire.msg_template", "logfire.json_schema", "logfire.tags", "pydantic_ai.all_messages", "final_result",
    "model_request_parameters", "tool_arguments", "tool_response", "request_data", "response_data",
    "mlflow.spanInputs", "mlflow.spanOutputs", "mlflow.chat.tools", "mlflow.traceTag.note",
    "gen_ai.content.reasoning", "gen_ai.content.revised_prompt", "gen_ai.tool.args",
    "crewai.crew.tasks", "crewai.agent.role", "crewai.agent.goal", "crewai.agent.backstory", "crewai.task.description",
    "gen_ai.prompt.prompt_filter_results", "process.command_line", "process.command_args", "host.name", "os.description",
    "process.owner", "gen_ai.conversation.id", "session.id", "user.id", "gen_ai.session.id", "gen_ai.user.id",
    "traceloop.association.properties.session_id", "a.key.nobody.listed", "prompt", "model", "tools",
)


def test_or_37_planted_text_under_every_key_and_carrier_is_kept_nowhere(tmp_path: Path) -> None:
    built = conversation(1, "c01")
    leaf = built.by("llm2")
    leaf["attributes"] = [a for a in leaf["attributes"] if a["key"] not in CONTENT_KEYS] + [
        {"key": key, "value": {"stringValue": f"PLANTED-{n:03d} text"}} for n, key in enumerate(CONTENT_KEYS)]
    leaf["attributes"].append({"key": "url.full", "value": {"stringValue": "https://user:PLANTED-PASS@api.example.com:8443/v1/PLANTED-PATH?q=PLANTED-QUERY#PLANTED-FRAG"}})
    leaf["events"] = [event("gen_ai.choice", EPOCH, {"message": "PLANTED-EVENT", "finish_reason": "stop"}),
                      event("exception", EPOCH, {"exception.type": "ValueError", "exception.message": "PLANTED-EXC",
                                                 "exception.stacktrace": "PLANTED-STACK"}),
                      event("custom", EPOCH, {"note": "PLANTED-CUSTOM"})]
    leaf["links"] = [link(tid(9), sid(9, 1), {"note": "PLANTED-LINK"})]
    leaf["status"] = {"code": 2, "message": "PLANTED-STATUS"}
    leaf["traceState"] = "planted=PLANTED-STATE"
    resource = {"service.name": "app", "service.version": "1.0.0", "host.name": "PLANTED-HOST", "deployment.note": "PLANTED-RES"}
    b = batch(built.spans, resource)
    b["scopeSpans"][0]["scope"]["attributes"] = [{"key": "scope.note", "value": {"stringValue": "PLANTED-SCOPE"}}]
    path = write_jsonl(tmp_path / "in" / "a.jsonl", request(b))
    got = _everything(tmp_path, [*otel_argv(path, tmp_path / "s", RUN), "--started", STARTED])
    _none_planted(got)
    (row,) = rows(tmp_path / "s", RUN)
    held = {s["span_id"]: s for s in stored_spans(row)}[built.ids["llm2"]]
    assert held["attrs"].get("url.full") == "https://api.example.com:8443", held["attrs"]
    assert held["error"] == "STATUS_CODE_ERROR" and held["input"] is None and held["output"] is None


# ---------- OR-38 ----------

KEPT_EXACT = frozenset((
    "gen_ai.operation.name", "openinference.span.kind", "traceloop.span.kind", "llm.request.type",
    "gen_ai.request.model", "llm.request.model", "gen_ai.response.model", "gen_ai.provider.name", "gen_ai.system", "llm.model_name",
    "llm.request.model_name", "llm.response.model_name", "llm.provider", "llm.system",
    "gen_ai.tool.name", "gen_ai.tool.type", "tool.name", "gen_ai.agent.name", "agent.name", "graph.node.id", "graph.node.name",
    "graph.node.parent_id", "operation.cost",
    "gen_ai.response.finish_reasons", "llm.finish_reason", "gen_ai.response.time_to_first_chunk", "gen_ai.request.stream",
    "error.type", "exception.type", "code.file.path", "code.function.name", "code.line.number", "code.filepath", "code.function",
    "code.lineno", "poisson_prove.step_name", "poisson_prove.outcome", "poisson_prove.outcome_by", "poisson_prove.attempt",
    "poisson_prove.gate", "db.system", "http.request.method", "url.full", "source.type",
    "otel.trace_id", "otel.status_code", "poisson_prove.error_type",
    "poisson.simulated_user", "demo.simulated_user",
    "service.name", "service.namespace", "service.version", "deployment.environment.name",
))
KEPT_PREFIXES = ("gen_ai.usage.", "gen_ai.aggregated_usage.", "llm.usage.", "llm.token_count.", "decision.token_count.", "llm.cost.",
                 "gen_ai.cost.")


def _kept(key: str, declared: tuple[str, ...]) -> bool:
    return key in KEPT_EXACT or key.startswith(KEPT_PREFIXES) or key in declared


@pytest.mark.parametrize(("tool", "version"), PAIRS)
def test_or_38_every_stored_attribute_is_on_the_kept_list(tmp_path_factory: Any, tool: str, version: str) -> None:
    from otel_support import world

    root, data = world(tmp_path_factory, tool, version, "answer")
    declared = (CASE_KEY, OUTCOME_KEY)
    for row in rows(root, "r"):
        for s in stored_spans(row):
            extra = [k for k in s["attrs"] if not _kept(k, declared)]
            assert not extra, (tool, s["name"], extra)
            assert "gen_ai.server.time_to_first_token" not in s["attrs"]
            assert isinstance(s["attrs"].get(CASE_KEY), str), "a declared key is kept"
    assert data["counts"]["attribute keys left out"] > 0


def test_or_38_every_attribute_prove_reads_into_a_field_survives(tmp_path: Path) -> None:
    built = conversation(1, "c01")
    leaf = built.by("tool")
    leaf["attributes"] += [{"key": k, "value": v} for k, v in (
        ("code.file.path", {"stringValue": "agent/tools.py"}), ("code.function.name", {"stringValue": "check_stock"}),
        ("code.line.number", {"intValue": "42"}), ("poisson_prove.step_name", {"stringValue": "lookup"}),
        ("poisson_prove.outcome", {"stringValue": "ok"}), ("poisson_prove.outcome_by", {"stringValue": "code"}),
        ("poisson_prove.attempt", {"intValue": "2"}))]
    path = write_jsonl(tmp_path / "in" / "a.jsonl", request(batch(built.spans, {"service.name": "app", "service.version": "1.0.0"})))
    imported([*otel_argv(path, tmp_path / "s", RUN), "--started", STARTED])
    (row,) = rows(tmp_path / "s", RUN)
    held = {s["span_id"]: s for s in stored_spans(row)}
    tool = held[built.ids["tool"]]
    assert tool["code"] and tool["step_name"] == "lookup" and tool["outcome"] == "ok" and tool["outcome_by"] == "code" and tool["attempt"] == 2
    assert held[built.ids["llm1"]]["tokens"] == {"in": 10, "out": 5}
    assert held[built.ids["llm1"]]["name"] == "gpt-4o-mini" and held[built.ids["llm1"]]["attrs"]["gen_ai.response.model"] == "gpt-4o-mini"


# ---------- OR-39 ----------


@pytest.mark.parametrize(("url", "kept"), [
    ("https://api.example.com/v1/chat?api_key=PLANTED-KEY", "https://api.example.com"),
    ("http://user:pw@10.0.0.7:8080/a/b#frag", "http://10.0.0.7:8080"),
    ("https://[::1]:9443/x", "https://[::1]:9443"),
])
def test_or_39_url_full_keeps_scheme_host_and_port_and_db_system_name_is_db_system(tmp_path: Path, url: str, kept: str) -> None:
    built = conversation(1, "c01")
    http = span(built.trace, sid(1, 40), "POST", EPOCH + 1 * 10_000 * MS + 3 * MS, parent=built.ids["llm1"],
                attrs={CASE_KEY: "c01", "url.full": url})
    db = span(built.trace, sid(1, 41), "SELECT stock", EPOCH + 1 * 10_000 * MS + 31 * MS, parent=built.ids["tool"],
              attrs={CASE_KEY: "c01", "db.system.name": "postgresql", "db.query.text": "SELECT PLANTED-SQL"})
    path = write_jsonl(tmp_path / "in" / "a.jsonl", request(batch([*built.spans, http, db], {"service.name": "app", "service.version": "1.0.0"})))
    imported([*otel_argv(path, tmp_path / "s", RUN), "--started", STARTED])
    (row,) = rows(tmp_path / "s", RUN)
    held = {s["span_id"]: s for s in stored_spans(row)}
    assert held[sid(1, 40)]["kind"] == "http" and held[sid(1, 40)]["attrs"]["url.full"] == kept
    assert held[sid(1, 41)]["kind"] == "db" and held[sid(1, 41)]["attrs"]["db.system"] == "postgresql"
    assert "db.system.name" not in held[sid(1, 41)]["attrs"]
    assert not PLANTED.search(stored_bytes(tmp_path / "s"))


# ---------- OR-55 ----------


def _prove_name(attrs: dict[str, Any], name: str) -> str:
    for key in ("gen_ai.tool.name", "gen_ai.request.model", "llm.request.model"):
        if isinstance(attrs.get(key), str):
            return str(attrs[key])
    return name


def test_or_55_long_unprintable_and_many_worded_names_are_digests(tmp_path: Path) -> None:
    long_tool = "check_stock_" + "x" * 75
    built = conversation(1, "c01")
    built.by("tool")["attributes"] = [a for a in built.by("tool")["attributes"] if a["key"] != "gen_ai.tool.name"] + [
        {"key": "gen_ai.tool.name", "value": {"stringValue": long_tool}}]
    built.by("agent")["name"] = "PLANTED-ROLE stock desk agent._execute_core"
    built.by("agent")["attributes"] += [{"key": "gen_ai.agent.name", "value": {"stringValue": "PLANTED-ROLE stock desk agent"}},
                                        {"key": "graph.node.id", "value": {"stringValue": "PLANTED-ROLE stock desk"}}]
    built.by("root")["name"] = "run\tcase"
    two = conversation(2, "c02")
    path = write_jsonl(tmp_path / "in" / "a.jsonl", request(batch([*built.spans, *two.spans], {"service.name": "app", "service.version": "1.0.0"})))
    imported([*otel_argv(path, tmp_path / "s", RUN), "--started", STARTED])
    by_case = {r["config"]["case"]: r for r in rows(tmp_path / "s", RUN)}
    held = {s["span_id"]: s for s in stored_spans(by_case["c01"])}
    assert held[built.ids["tool"]]["name"] == digest(long_tool) and "gen_ai.tool.name" not in held[built.ids["tool"]]["attrs"]
    agent = held[built.ids["agent"]]
    assert agent["name"] == digest("PLANTED-ROLE stock desk agent._execute_core")
    assert agent["attrs"]["gen_ai.agent.name"] == digest("PLANTED-ROLE stock desk agent")
    assert agent["attrs"]["graph.node.id"] == digest("PLANTED-ROLE stock desk")
    assert held[built.ids["root"]]["name"] == digest("run\tcase")
    rec = by_case["c01"]["meta"]["trace_signals"]
    assert [c["name"] for c in rec["tool_calls"]] == [digest(long_tool)]
    short = {s["span_id"]: s for s in stored_spans(by_case["c02"])}
    assert short[two.ids["agent"]]["name"] == "invoke_agent stock-desk" and short[two.ids["root"]]["name"] == "run_case"
    assert short[two.ids["llm1"]]["name"] == "gpt-4o-mini" and short[two.ids["tool"]]["name"] == "check_stock"
    assert not PLANTED.search(stored_bytes(tmp_path / "s"))


@pytest.mark.parametrize("version", list(VERSIONS))
def test_or_55_crewai_s_role_in_a_name_is_not_stored_whole(tmp_path_factory: Any, version: str) -> None:
    from otel_support import world

    root, _ = world(tmp_path_factory, "crewai", version)
    source = {s.span_id: s for s in otlp(primary("crewai", version))}
    named = 0
    for row in rows(root, "r"):
        for s in stored_spans(row):
            original = source[s["span_id"]]
            assert s["name"] == stored_name(_prove_name(original.attrs, original.name)), (s["name"], original.name)
            if "PLANTED-ROLE" in original.name:
                assert s["name"] == digest(original.name)
                assert s["attrs"].get("graph.node.id") == digest(str(original.attrs["graph.node.id"]))
                named += 1
    assert named == 16
    for rec in records(root, "r"):
        assert all(c["name"] == stored_name(c["name"]) for c in rec["tool_calls"])
    assert not PLANTED.search(stored_bytes(root))

