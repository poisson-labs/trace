"""The one agent task every OpenTelemetry capture runs, the same for every tool.

A stock desk answers whether a widget is in stock and when it ships. Two tools,
``check_stock`` and ``search_docs``; eight cases, ``c01`` to ``c08``; two versions of the
agent, ``1.0.0`` (old) and ``1.1.0`` (new), told apart by the resource attribute
``service.version``; each case run twice in each version. ``ANSWER_KEY`` is what each case
must end as, whatever tool traced it:

    case  old                                        new
    c01   pass                                       pass
    c02   pass                                       pass
    c03   check_stock raises; the root fails         check_stock fixed; pass
    c04   a wrong answer, no error; fail             the right answer; pass
    c05   the model answers 429; the root fails      pass
    c06   check_stock fails once, then succeeds; pass  the same
    c07   search_docs raises TimeoutError; the root fails  the same
    c08   the model finishes content_filter and answers nothing; fail, no error  the same

Every piece of text a person or a model would write carries a planted marker, so a reader of
the files can be checked for keeping none of it: ``PLANTED-SYSTEM`` in the system prompt,
``PLANTED-PROMPT-cNN`` in each user prompt, ``PLANTED-ARG`` in tool arguments,
``PLANTED-RESULT`` in tool results, ``PLANTED-DOC`` in the retrieved text, ``PLANTED-OUTPUT``
in the model's answers and ``PLANTED-ERROR`` in every exception message. The CrewAI captures
add ``PLANTED-ROLE``, ``PLANTED-GOAL``, ``PLANTED-BACKSTORY`` and ``PLANTED-TASK``.

The harness part below runs the cases under one root span each, the way an evaluation harness
does: the root carries ``case.id``, and at its end ``eval.outcome`` (``pass`` or ``fail``) and
``eval.score`` (1 or 0). Frameworks hand a tool's exception back to the model as the tool's
result, so a tool error alone does not fail the root: when the agent finishes without
recovering from a tool's exception (c03 old, c07), the harness raises that same exception at
the root, so the root ends in error with the tool's exception type. A model error the
framework lets through (c05's rate limit) fails the root as it is. ``case.id`` is also put in
the OpenTelemetry baggage, so a capture that adds the baggage span processor stamps it on
every span of the case.

This module needs nothing installed for the task itself; the harness functions import
OpenTelemetry when they are called.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any

SERVICE = "stock-desk"
MODEL = "gpt-4o-mini"
API_KEY = "stand-in-placeholder"  # the stand-in reads no key; this is what clients are given
VERSIONS = {"old": "1.0.0", "new": "1.1.0"}
CASES = tuple(f"c{n:02d}" for n in range(1, 9))
REPEATS = 2
CASE_KEY = "case.id"
EVALUATION = "exact"

ANSWER_KEY = {
    "1.0.0": {"c01": "pass", "c02": "pass", "c03": "fail", "c04": "fail",
              "c05": "fail", "c06": "pass", "c07": "fail", "c08": "fail"},
    "1.1.0": {"c01": "pass", "c02": "pass", "c03": "pass", "c04": "pass",
              "c05": "pass", "c06": "pass", "c07": "fail", "c08": "fail"},
}
# the exception type the root ends with where the client's own exception reaches it; a framework
# may raise its own type in its place (c05's rate limit), or raise where the model answered nothing
# (c08), and the files say so
ROOT_ERRORS = {
    "1.0.0": {"c03": "ConnectionError", "c05": "RateLimitError", "c07": "TimeoutError"},
    "1.1.0": {"c07": "TimeoutError"},
}

SENTINELS = ("PLANTED-SYSTEM", *(f"PLANTED-PROMPT-{c}" for c in CASES), "PLANTED-ARG", "PLANTED-RESULT",
             "PLANTED-DOC", "PLANTED-OUTPUT", "PLANTED-ERROR")
CREWAI_SENTINELS = ("PLANTED-ROLE", "PLANTED-GOAL", "PLANTED-BACKSTORY", "PLANTED-TASK")

STOCK = {"c01": 7, "c02": 12, "c03": 3, "c04": 9, "c05": 4, "c06": 15, "c07": 6, "c08": 2}
TOOLS = ("check_stock", "search_docs")


def system(version: str) -> str:
    """The system prompt; the new version's says more, as a fix often does."""
    if version == VERSIONS["old"]:
        return "PLANTED-SYSTEM You are the stock desk. Answer in one line."
    return ("PLANTED-SYSTEM You are the stock desk. Check the stock, then the shipping docs, "
            "and answer in one line with the count.")


def prompt(case: str) -> str:
    return f"PLANTED-PROMPT-{case} Is widget-{case} in stock, and when does it ship?"


def script(case: str, version: str) -> list[str]:
    """What the model does in a case, turn by turn: a tool to call, then how it answers."""
    old = version == VERSIONS["old"]
    if case == "c05" and old:
        return ["rate_limit"]
    if case == "c03" and old:
        return ["check_stock", "gave_up"]
    if case == "c06":
        return ["check_stock", "check_stock", "search_docs", "answer"]
    if case == "c07":
        return ["check_stock", "search_docs", "gave_up"]
    if case == "c08":
        return ["check_stock", "search_docs", "content_filter"]
    return ["check_stock", "search_docs", "answer"]


def plan(case: str, version: str, results: int) -> str:
    """The model's next step once the conversation holds ``results`` tool results."""
    steps = script(case, version)
    return steps[min(results, len(steps) - 1)]


def arguments(tool: str, case: str) -> dict[str, str]:
    if tool == "check_stock":
        return {"item": f"widget-{case}", "note": "PLANTED-ARG"}
    return {"query": f"PLANTED-ARG widget-{case} shipping"}


def reply(case: str, version: str, step: str) -> str:
    if step == "gave_up":
        return f"PLANTED-OUTPUT I could not finish widget-{case}: a tool failed."
    if case == "c04" and version == VERSIONS["old"]:
        return "PLANTED-OUTPUT widget-c04: out of stock."
    return f"PLANTED-OUTPUT widget-{case}: {STOCK[case]} in stock, ships in 2 days."


def grade(case: str, answer: str | None) -> bool:
    """The answer key's check: the answer names the right count."""
    return f"{STOCK[case]} in stock" in (answer or "")


# ---------- the tools ----------

@dataclass
class Conversation:
    case: str = ""
    version: str = ""
    calls: list[tuple[str, BaseException | None]] = field(default_factory=list)

    def start(self, case: str, version: str) -> None:
        self.case, self.version, self.calls = case, version, []

    def unrecovered(self) -> BaseException | None:
        """The exception of the tool whose last call failed, if any: what the root raises."""
        last: dict[str, BaseException | None] = {}
        for tool, error in self.calls:
            last.pop(tool, None)
            last[tool] = error
        failed = [error for error in last.values() if error is not None]
        return failed[-1] if failed else None


STATE = Conversation()


def check_stock(item: str, note: str) -> str:
    """Look up how many of an item are in stock."""
    tried = sum(1 for tool, _ in STATE.calls if tool == "check_stock")
    if (STATE.case == "c03" and STATE.version == VERSIONS["old"]) or (STATE.case == "c06" and tried == 0):
        error = ConnectionError("PLANTED-ERROR the stock service refused the connection")
        STATE.calls.append(("check_stock", error))
        raise error
    STATE.calls.append(("check_stock", None))
    return f"PLANTED-RESULT widget-{STATE.case}: {STOCK[STATE.case]} in stock"


def search_docs(query: str) -> str:
    """Search the shipping docs."""
    if STATE.case == "c07":
        error = TimeoutError("PLANTED-ERROR the docs search timed out after 5 s")
        STATE.calls.append(("search_docs", error))
        raise error
    STATE.calls.append(("search_docs", None))
    return f"PLANTED-DOC widget-{STATE.case} ships in 2 days from the north warehouse. PLANTED-RESULT"


FUNCTIONS: dict[str, Callable[..., str]] = {"check_stock": check_stock, "search_docs": search_docs}

TOOL_SCHEMAS = [
    {"type": "function", "function": {
        "name": "check_stock", "description": "Look up how many of an item are in stock.",
        "parameters": {"type": "object", "properties": {"item": {"type": "string"}, "note": {"type": "string"}},
                       "required": ["item", "note"]}}},
    {"type": "function", "function": {
        "name": "search_docs", "description": "Search the shipping docs.",
        "parameters": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]}}},
]


# ---------- the harness ----------

@dataclass
class Result:
    version: str
    case: str
    repeat: int
    outcome: str
    error: str | None


RESULTS: list[Result] = []


def run(version: str, agent: Callable[[str], str | None], root: Callable[[str, Callable[[], Any]], Any],
        mark: Callable[[dict[str, Any]], None], evaluate: Callable[[str, float], None] | None = None,
        repeats: int = REPEATS, cases: tuple[str, ...] = CASES) -> list[Result]:
    """Run every case ``repeats`` times. ``agent(case)`` returns the answer; ``root(case, body)``
    calls ``body()`` inside the tool's own root span; ``mark(attributes)`` sets attributes on
    that root; ``evaluate(label, score)`` writes the evaluation result in the tool's convention."""
    for repeat in range(repeats):
        for case in cases:
            with baggage_case(case):
                before = len(RESULTS)
                try:
                    root(case, lambda case=case, repeat=repeat: _one(version, case, repeat, agent, mark, evaluate))
                except Exception:
                    if len(RESULTS) == before:  # the root itself failed, not the case
                        raise
            last = RESULTS[-1]
            print(f"  {version} {case} r{repeat}: {last.outcome}{'  ' + last.error if last.error else ''}", flush=True)
    return RESULTS


def _one(version: str, case: str, repeat: int, agent: Callable[[str], str | None],
         mark: Callable[[dict[str, Any]], None], evaluate: Callable[[str, float], None] | None) -> str | None:
    STATE.start(case, version)
    mark({CASE_KEY: case})
    error: BaseException | None = None
    answer: str | None = None
    try:
        answer = agent(case)
    except Exception as exc:
        error = exc
    if error is None:
        error = STATE.unrecovered()
    passed = error is None and grade(case, answer)
    label = "pass" if passed else "fail"
    mark({"eval.outcome": label, "eval.score": 1 if passed else 0})
    if evaluate is not None:
        evaluate(label, 1.0 if passed else 0.0)
    RESULTS.append(Result(version, case, repeat, label, type(error).__name__ if error else None))
    if error is not None:
        raise error
    return answer


def capture(script: str, runs: dict[str, dict[str, str]], child: Callable[[str, str], None],
            versions: dict[str, tuple[str, ...]] | None = None) -> None:
    """A capture script's entry point. Run plain, it starts itself once a run and a version, in
    a child process with that run's environment, one after another; a child (``--child RUN
    old|new``) calls ``child(run, version_key)``. One process each, so every file is written
    by a fresh tracer provider whose resource names one ``service.version``. ``versions`` names the
    versions of a run that is not run for both."""
    import os
    import subprocess
    import sys

    if len(sys.argv) == 4 and sys.argv[1] == "--child":
        child(sys.argv[2], sys.argv[3])
        return
    wanted = sys.argv[1:] or list(runs)
    for name in wanted:
        for key in (versions or {}).get(name, ("old", "new")):
            print(f"{name} {key}", flush=True)
            env = {**os.environ, **runs[name], "OTEL_SERVICE_NAME": SERVICE,
                   "OTEL_RESOURCE_ATTRIBUTES": f"service.version={VERSIONS[key]}"}
            subprocess.run([sys.executable, script, "--child", name, key], env=env, check=True)


def free_port() -> int:
    import socket

    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


@contextmanager
def collector(config: Any, env: dict[str, str], ports: list[int], gates: str | None = None) -> Iterator[None]:
    """``otelcol-contrib`` (the binary named by ``OTELCOL``, else found on PATH) run on ``config``
    until the block ends, then stopped with SIGTERM, which flushes its exporters."""
    import os
    import socket
    import subprocess
    import time

    command = [os.environ.get("OTELCOL", "otelcol-contrib"), "--config", str(config)]
    if gates:
        command.append(f"--feature-gates={gates}")
    process = subprocess.Popen(command, env={**os.environ, **env})
    try:
        for port in ports:
            for _ in range(300):
                with socket.socket() as sock:
                    if sock.connect_ex(("127.0.0.1", port)) == 0:
                        break
                if process.poll() is not None:
                    raise RuntimeError(f"the Collector stopped with exit {process.returncode}")
                time.sleep(0.1)
            else:
                raise RuntimeError(f"the Collector did not listen on {port}")
        yield
    finally:
        process.terminate()
        process.wait(timeout=120)


def fresh(*paths: Any) -> None:
    """Remove a file a child is about to write: the file exporters append."""
    for path in paths:
        if path.exists():
            path.unlink()


@contextmanager
def baggage_case(case: str) -> Iterator[None]:
    from opentelemetry import baggage, context

    token = context.attach(baggage.set_baggage(CASE_KEY, case))
    try:
        yield
    finally:
        context.detach(token)


def resource(version: str) -> Any:
    from opentelemetry.sdk.resources import Resource

    return Resource.create({"service.name": SERVICE, "service.version": version})


def providers(version: str, spans: Any = None, logs: Any = None, simple: bool = False,
              span_exporter: Any = None, log_exporter: Any = None) -> tuple[Any, Any]:
    """A tracer provider writing OTLP JSON Lines to ``spans`` (or to ``span_exporter``), with
    the baggage span processor first, and, when ``logs`` or ``log_exporter`` is given, a logger
    provider beside it; both set as the global ones."""
    from opentelemetry import _logs, trace
    from opentelemetry.processor.baggage import ALLOW_ALL_BAGGAGE_KEYS, BaggageSpanProcessor
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor, SimpleSpanProcessor

    tracer_provider = TracerProvider(resource=resource(version))
    tracer_provider.add_span_processor(BaggageSpanProcessor(ALLOW_ALL_BAGGAGE_KEYS))
    exporter = span_exporter
    if exporter is None:
        from opentelemetry.exporter.otlp.json.file import FileSpanExporter

        exporter = FileSpanExporter(spans)
    tracer_provider.add_span_processor(SimpleSpanProcessor(exporter) if simple else BatchSpanProcessor(exporter))
    trace.set_tracer_provider(tracer_provider)
    logger_provider = None
    if logs is not None or log_exporter is not None:
        logger_provider = logger_provider_for(version, logs, log_exporter)
        _logs.set_logger_provider(logger_provider)
    return tracer_provider, logger_provider


def logger_provider_for(version: str, logs: Any = None, log_exporter: Any = None) -> Any:
    from opentelemetry.sdk._logs import LoggerProvider
    from opentelemetry.sdk._logs.export import BatchLogRecordProcessor

    if log_exporter is None:
        from opentelemetry.exporter.otlp.json.file._log_exporter import FileLogExporter

        log_exporter = FileLogExporter(logs)
    provider = LoggerProvider(resource=resource(version))
    provider.add_log_record_processor(BatchLogRecordProcessor(log_exporter))
    return provider


def genai_evaluation(label: str, score: float, logger_provider: Any = None) -> None:
    """The case's evaluation result as the GenAI conventions carry it: a
    ``gen_ai.evaluation.result`` log record in the context of the span it judges (the root)."""
    from opentelemetry import _logs

    logger = (logger_provider or _logs.get_logger_provider()).get_logger("stock-desk.evaluation")
    logger.emit(event_name="gen_ai.evaluation.result",
                attributes={"gen_ai.evaluation.name": EVALUATION, "gen_ai.evaluation.score.value": score,
                            "gen_ai.evaluation.score.label": label})


def openinference_evaluation(mark: Callable[[dict[str, Any]], None]) -> Callable[[str, float], None]:
    """The case's evaluation result as OpenInference carries it: an ``evaluations`` entry on the
    span it judges (the root), written through ``mark``."""
    def evaluate(label: str, score: float) -> None:
        mark({"evaluations.0.evaluation.name": EVALUATION, "evaluations.0.evaluation.score": score,
              "evaluations.0.evaluation.label": label, "evaluations.0.evaluation.annotator_kind": "CODE"})
    return evaluate


def plain_root(case: str, body: Callable[[], Any]) -> Any:
    """The root a harness opens with the OpenTelemetry API alone."""
    from opentelemetry import trace

    with trace.get_tracer("stock-desk").start_as_current_span("run_case"):
        return body()


def plain_mark(attributes: dict[str, Any]) -> None:
    from opentelemetry import trace

    trace.get_current_span().set_attributes(attributes)


def genai_tool(name: str, args: dict[str, Any], call_id: str, content: bool) -> str:
    """A tool call as the GenAI conventions tell an application to trace one: an
    ``execute_tool {name}`` span, ``error.type`` and an error status when it raises."""
    from opentelemetry import trace
    from opentelemetry.trace import Status, StatusCode

    attributes: dict[str, Any] = {"gen_ai.operation.name": "execute_tool", "gen_ai.tool.name": name,
                                  "gen_ai.tool.type": "function", "gen_ai.tool.call.id": call_id}
    if content:
        attributes["gen_ai.tool.call.arguments"] = json.dumps(args)
    with trace.get_tracer("stock-desk").start_as_current_span(
            f"execute_tool {name}", attributes=attributes, record_exception=False, set_status_on_exception=False) as span:
        try:
            result = FUNCTIONS[name](**args)
        except Exception as exc:
            span.record_exception(exc)
            span.set_status(Status(StatusCode.ERROR, str(exc)))
            span.set_attribute("error.type", type(exc).__qualname__)
            raise
        if content:
            span.set_attribute("gen_ai.tool.call.result", result)
        return result


def openai_agent(client: Any, case: str, version: str, call_tool: Callable[[str, dict[str, Any], str], str],
                 stream: bool = False) -> str | None:
    """An agent loop on the OpenAI client: the model, then each tool it asks for, until it
    answers. A tool's exception goes back to the model as the tool's result, as frameworks do."""
    messages: list[dict[str, Any]] = [{"role": "system", "content": system(version)},
                                      {"role": "user", "content": prompt(case)}]
    for _ in range(8):
        if stream:
            content, calls = _streamed(client, messages)
        else:
            response = client.chat.completions.create(model=MODEL, messages=messages, tools=TOOL_SCHEMAS)
            message = response.choices[0].message
            content = message.content
            calls = [{"id": c.id, "type": "function", "function": {"name": c.function.name, "arguments": c.function.arguments}}
                     for c in message.tool_calls or []]
        if not calls:
            return content
        messages.append({"role": "assistant", "content": content, "tool_calls": calls})
        for call in calls:
            args = json.loads(call["function"]["arguments"])
            try:
                result = call_tool(call["function"]["name"], args, call["id"])
            except Exception as exc:
                result = f"error: {type(exc).__name__}: {exc}"
            messages.append({"role": "tool", "tool_call_id": call["id"], "content": result})
    raise RuntimeError("PLANTED-ERROR the agent did not answer in 8 turns")


def _streamed(client: Any, messages: list[dict[str, Any]]) -> tuple[str | None, list[dict[str, Any]]]:
    parts: list[str] = []
    calls: dict[int, dict[str, Any]] = {}
    for chunk in client.chat.completions.create(model=MODEL, messages=messages, tools=TOOL_SCHEMAS, stream=True,
                                                stream_options={"include_usage": True}):
        for choice in chunk.choices:
            if choice.delta.content:
                parts.append(choice.delta.content)
            for call in choice.delta.tool_calls or []:
                entry = calls.setdefault(call.index, {"id": "", "type": "function", "function": {"name": "", "arguments": ""}})
                if call.id:
                    entry["id"] = call.id
                if call.function and call.function.name:
                    entry["function"]["name"] = call.function.name
                if call.function and call.function.arguments:
                    entry["function"]["arguments"] += call.function.arguments
    return ("".join(parts) or None), [calls[i] for i in sorted(calls)]
