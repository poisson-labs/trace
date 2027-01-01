"""OpenTelemetry traces: OTLP JSON, JSON Lines or protobuf, in GenAI or OpenInference conventions.

What is read (``ingest/otel_files.py`` reads the files): OTLP JSON as one document or a document
a line, OTLP protobuf as one body or the Collector's stream, each also under gzip or Zstandard,
a folder of them, and Phoenix's span export. Protobuf and Zstandard need the ``otel`` extra. The
files given are read together as one set of spans, joined by trace id, so a trace split across
a Collector's rotated files is whole. Lines of logs and metrics are skipped and counted; a log
record is read only when it is an evaluation result and the outcome is read from one.

A conversation is one row: the spans of one trace (``--episode-from trace``), or of every trace
whose spans carry one value of a key (``attr:KEY``). Its root is its one span with no parent;
else the top span whose flags say its parent is in another process; else, where no flags say
anything, its one top span that ended. A trace with none of these never ended, and one with two
spans without a parent is left out. The root says the case (``--case-from``) and, by its status,
an attribute or an evaluation result, the outcome (``--outcome-from``), written ``met`` or
``missed``; ``verdicts`` leaves the outcome to the ``--verdicts`` file. ``attr:KEY`` is read on
a span, then its scope, then its resource.

Span kinds are Prove's: each span is handed to Prove with the attributes that say what it is,
and the kinds are read back from what Prove made of them, so a row's counts and the stored trace
cannot disagree. Tokens and cost are summed over the model calls, the innermost ``llm`` spans,
each with its own figures or its nearest ``llm`` ancestor's, else the root's own. Tool calls are
the ``tool`` spans in start order; a call after a failed call of the same name made from the
same agent is the next try.

A simulated user's turn (a span named ``simulated_user.turn`` marked ``poisson.simulated_user``,
or the older ``demo.simulated_user``, with the boolean true) and every span below it are not the
conversation's: they are no step, model call or tool call, and their tokens, cost and errors are
not its own. The case, an outcome read from an attribute, the evaluation results, the wall time
and the measured text are still read from every span. The outcome read from a status, and
whether the conversation ended, are read from the root of the agent's last trace: the last
trace that holds a span that is not a simulated user's, or the last trace where every one is a
simulated user's. A handoff between agents (a tool span that names no tool and is named
``handoff`` or ``handoff to ...``, by the one rule ``rows.is_handoff`` keeps for both readers)
is stored under ``handoff to`` and that agent's name; it is a step and not a tool call, and
where it is the step that failed, the kind of that step is ``agent``. An error's type and the
kind of the step that failed are set only on a failed conversation, from the spans that are not
a simulated user's. The step that failed is the last step (leaf span) that ended in error, else
the span read for the turn limit below.

A conversation's ending is its last leaf span that is not a simulated user's, in start order
then span id, and that span's ancestors. Of the spans that ended in error, the last on the
ending is the one read for the agent's turn limit, else the first: its status message is
matched against the turn-limit text alone, and only whether it matched is held, beside the row,
for the classifier. A conversation whose error type was read from a span off the ending went on
past that error, and the error does not make it a crash.

What is kept of a span is a fixed list: what it is, its model, tool and agent names, its
numbers, its finish reason, its error's type, what it talked to (a URL cut to scheme, host and
port), the service it ran in and the keys the command line names. Every other attribute, every
event, link and status message, and every other resource and scope attribute is dropped as the
span is read: a status message is read only for whether it says the turn limit, and never kept.
Input and output text is measured, keyed and dropped in the function that reads the span. A name
of more than two words or 80 characters is stored as a digest. No prompt, message, tool argument,
tool result, document or error text is kept.

The service a span ran in is its name, its namespace, its version and its deployment
environment, each looked for on the span, then its scope, then its resource, and kept on the
stored span in the one form ``rows.written_name`` gives. A row holds the four of the span its
conversation started on. A memory call is a span whose operation is one of
``rows.MEMORY_OPERATIONS``, or whose MLflow type is ``MEMORY``: a row lists the agent's, whatever
kind Prove gives each span, and nothing they asked for, stored or returned is kept.

Input that cannot be taken as written is read by a rule, never by a traceback. A text that
cannot be encoded as UTF-8 (it holds a lone surrogate) is compared as it is and written as its
digest. A number of more digits than Python converts is no number: a time is no time, a status
code is unset, an index in a key makes the key one the reader does not know. An attribute value
nested more than 64 levels, and JSON text in an attribute nested too deeply to decode, is not
read and is counted. Where two traces of one conversation hold a span of the same id, the one
Prove would keep is kept and each other is left out and counted before anything is summed.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import math
import re
from collections import Counter, defaultdict
from collections.abc import Collection, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from poisson_trace.ingest import conversation as conversations
from poisson_trace.ingest import otel_files
from poisson_trace.ingest.cut import MET, MISSED, Cut
from poisson_trace.ingest.rows import (
    CUSTOMER_MARKERS,
    HANDOFF,
    HANDOFF_TO,
    MEMORY,
    MEMORY_OPERATIONS,
    MemoryCallRecord,
    Refusal,
    Row,
    Run,
    ToolCallRecord,
    agent_spans,
    finite,
    handoff_agent,
    handoff_named,
    in_digest_form,
    is_handoff,
    source_id,
    source_name,
)
from poisson_trace.ingest.taxonomy import STEP_LIMIT
from poisson_trace.look import option, why, word

DESCRIPTION = """\
Read OpenTelemetry traces of an agent and write them as one new run: OTLP JSON or JSON Lines
(what a Collector's file exporter and the SDK's JSON file exporter write), OTLP protobuf and
Zstandard files with the otel extra, a folder of rotated files, or Phoenix's span export, in
OpenTelemetry's GenAI semantic conventions or OpenInference. Each conversation is one row:
--episode-from says what a conversation is, --case-from what identifies its case and
--outcome-from what says it failed. Tokens, cost, tool calls, error types and step times are
read; no prompt, message, tool argument, tool result or error text is kept.
"""
EXAMPLE = (
    "poisson-trace import otel traces/old.jsonl --store trace-store --run old "
    "--episode-from trace --case-from attr:case.id --outcome-from status"
)

TOOL = "otel"
#: The files of one import are read together, joined by trace id: a folder's files are one set
#: of spans, never checked one file at a time.
JOINS_FILES = True

#: Why a row has no outcome.
NEVER_ENDED = "never ended"
NO_OUTCOME = "no outcome recorded"
NO_SCORE = "no score"
#: The case every row shares under ``--case-from none``.
UNPAIRED = "unpaired"

#: What the detector says of each form.
JSON_LINES_SAID = "OpenTelemetry traces (OTLP JSON Lines)"
JSON_SAID = "OpenTelemetry traces (OTLP JSON)"
PROTOBUF_SAID = "OpenTelemetry traces (OTLP protobuf)"
PHOENIX_SAID = "OpenTelemetry traces (Phoenix's span export)"
#: What it says of a file of logs alone, which is no run of its own.
LOGS_SAID = "OpenTelemetry logs, read beside the traces"

#: The attributes the conventions and the tools carry a conversation's id in.
CONVERSATION_IDS: tuple[str, ...] = (
    "gen_ai.conversation.id",
    "session.id",
    "gen_ai.session.id",
    "traceloop.association.properties.session_id",
)
#: The resource attribute that says which build of the service ran.
VERSION = "service.version"
#: The environment a service was deployed to: the key in use now, and the older one, which is
#: read only where no level holds the newer.
ENVIRONMENT = "deployment.environment.name"
OLDER_ENVIRONMENT = "deployment.environment"
#: What is kept of the service a span ran in, in the order a row holds it: the name each value is
#: stored under, and the keys it is read from, the first that any level holds.
SERVICE: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("service.name", ("service.name",)),
    ("service.namespace", ("service.namespace",)),
    (VERSION, (VERSION,)),
    (ENVIRONMENT, (ENVIRONMENT, OLDER_ENVIRONMENT)),
)
_SERVICE_NAMES = frozenset(name for name, _ in SERVICE)
_SERVICE_KEYS = tuple(key for _, keys in SERVICE for key in keys)

#: The reader's counts, every one printed, in this order.
COUNTS: tuple[str, ...] = (
    "spans",
    "traces",
    "conversations",
    "selected",
    "never ended",
    "several roots",
    "roots with a remote parent",
    "roots whose parent is not in the files",
    "no episode",
    "two episodes in one trace",
    "no case",
    "orphan spans",
    "duplicate spans",
    "spans Prove dropped",
    "spans with no end",
    "spans with an end before their start",
    "spans with no start",
    "spans whose conventions disagree on the kind",
    "pending spans",
    "attribute keys left out",
    "values not read",
    "log and metric batches skipped",
    "evaluation results read",
)
_ONE_INPUT = (
    "conversations read as one input, which is right only if both versions saw the same mix of "
    "inputs"
)

# ---------- what is kept of a span ----------

#: The keys that say what a span is, in the order Prove reads them, each kept with any spaces at
#: either end dropped, as Prove reads them.
_KIND_KEYS: tuple[str, ...] = (
    "gen_ai.operation.name",
    "openinference.span.kind",
    "traceloop.span.kind",
)
#: Kept as a word: what the span is, the model, the provider and the names an instrumentation
#: gives a tool, an agent or a graph node, each under the name rule.
_WORDS = frozenset(
    (
        "gen_ai.operation.name",
        "openinference.span.kind",
        "traceloop.span.kind",
        "llm.request.type",
        "gen_ai.request.model",
        "llm.request.model",
        "gen_ai.response.model",
        "gen_ai.provider.name",
        "gen_ai.system",
        "llm.model_name",
        "llm.request.model_name",
        "llm.response.model_name",
        "llm.provider",
        "llm.system",
        "gen_ai.tool.name",
        "gen_ai.tool.type",
        "tool.name",
        "gen_ai.agent.name",
        "agent.name",
        "graph.node.id",
        "graph.node.name",
        "graph.node.parent_id",
        "llm.finish_reason",
        "db.system",
        "http.request.method",
        "poisson_prove.step_name",
        "poisson_prove.outcome",
        "poisson_prove.outcome_by",
        "poisson_prove.gate",
    )
)
#: Those of them that name a tool, an agent, a graph's node or a step: a blank one names
#: nothing, and is kept blank.
_NAME_KEYS = frozenset(
    (
        "gen_ai.tool.name",
        "tool.name",
        "gen_ai.agent.name",
        "agent.name",
        "graph.node.id",
        "graph.node.name",
        "poisson_prove.step_name",
    )
)
#: Kept when the value is a number: every key under these, and the keys named.
_NUMBER_PREFIXES = (
    "gen_ai.usage.",
    "gen_ai.aggregated_usage.",
    "llm.usage.",
    "llm.token_count.",
    "decision.token_count.",
    "llm.cost.",
    "gen_ai.cost.",
)
_NUMBERS = frozenset(
    (
        "operation.cost",
        "gen_ai.response.time_to_first_chunk",
        "code.line.number",
        "code.lineno",
        "poisson_prove.attempt",
    )
)
#: Kept as written: an error's type and where the code is, never a message.
_TYPES = frozenset(
    (
        "error.type",
        "exception.type",
        "code.file.path",
        "code.function.name",
        "code.filepath",
        "code.function",
    )
)
#: The most of an error's type or a code location that is its own text.
_TYPE_MAX = 240

# the keys that hold content, which never name a conversation, a case, an outcome or a selection
_CONTENT = frozenset(
    (
        "gen_ai.input.messages",
        "gen_ai.output.messages",
        "gen_ai.system_instructions",
        "gen_ai.tool.call.arguments",
        "gen_ai.tool.call.result",
        "gen_ai.tool.definitions",
        "gen_ai.retrieval.query.text",
        "gen_ai.retrieval.documents",
        "gen_ai.prompt.variables",
        "gen_ai.memory.query.text",
        "gen_ai.memory.records",
        "gen_ai.evaluation.explanation",
        "gen_ai.input.messages_ref",
        "gen_ai.output.messages_ref",
        "gen_ai.system_instructions_ref",
        "gen_ai.tool.definitions_ref",
        "gen_ai.prompt",
        "gen_ai.completion",
        "input.value",
        "output.value",
        "input.images",
        "output.images",
        "input.documents",
        "output.documents",
        "llm.invocation_parameters",
        "llm.function_call",
        "tool.parameters",
        "tool.description",
        "tool.json_schema",
        "embedding.invocation_parameters",
        "prompt.id",
        "prompt.url",
        "prompt.vendor",
        "traceloop.entity.input",
        "traceloop.entity.output",
        "logfire.msg",
        "logfire.msg_template",
        "logfire.json_schema",
        "logfire.tags",
        "pydantic_ai.all_messages",
        "final_result",
        "model_request_parameters",
        "tool_arguments",
        "tool_response",
        "request_data",
        "response_data",
        "mlflow.spanInputs",
        "mlflow.spanOutputs",
        "mlflow.chat.tools",
        "gen_ai.content.reasoning",
        "gen_ai.content.revised_prompt",
        "gen_ai.tool.args",
    )
)
_CONTENT_PREFIXES = (
    "gen_ai.prompt.",
    "gen_ai.completion.",
    "llm.input_messages.",
    "llm.output_messages.",
    "llm.prompts.",
    "llm.choices.",
    "llm.prompt_template.",
    "llm.tools.",
    "retrieval.documents.",
    "reranker.",
    "embedding.embeddings.",
    "message.",
    "message_content.",
    "tool_call.",
    "llm.request.functions.",
    "mlflow.traceTag.",
    "crewai.crew.",
    "crewai.agent.",
    "crewai.task.",
    "annotations.",
    "evaluations.",
)

# which keys fill which number, the first a span holds: OpenTelemetry's own spelling, its older
# one, OpenInference's, OpenLLMetry's, then the tools' own
_INPUT_TOKENS = (
    "gen_ai.usage.input_tokens",
    "gen_ai.usage.prompt_tokens",
    "llm.token_count.prompt",
    "llm.usage.prompt_tokens",
    "gen_ai.aggregated_usage.input_tokens",
)
_OUTPUT_TOKENS = (
    "gen_ai.usage.output_tokens",
    "gen_ai.usage.completion_tokens",
    "llm.token_count.completion",
    "llm.usage.completion_tokens",
    "gen_ai.aggregated_usage.output_tokens",
)
_CACHED_TOKENS = (
    "gen_ai.usage.cache_read.input_tokens",
    "llm.token_count.prompt_details.cache_read",
    "gen_ai.usage.cache_read_input_tokens",
)
_REASONING_TOKENS = (
    "gen_ai.usage.reasoning.output_tokens",
    "llm.token_count.completion_details.reasoning",
    "gen_ai.usage.reasoning_tokens",
    "gen_ai.usage.details.reasoning_tokens",
    "gen_ai.usage.reasoning_output_tokens",
    "llm.usage.reasoning_tokens",
)
_TOTAL_TOKENS = ("llm.token_count.total", "llm.usage.total_tokens", "gen_ai.usage.total_tokens")
# MLflow's own token usage, a JSON text: its key for each number above, in the same order
_MLFLOW_TOKENS = (
    "input_tokens",
    "output_tokens",
    "cache_read_input_tokens",
    None,
    "total_tokens",
)
_COSTS = ("llm.cost.total", "gen_ai.usage.cost", "operation.cost")
_COSTS_AFTER = ("gen_ai.cost.total_cost",)

# MLflow's span types as the operation Prove reads; a type not here is no operation Prove knows
_MLFLOW_OPERATION = {
    "CHAT_MODEL": "chat",
    "LLM": "chat",
    "EMBEDDING": "embeddings",
    "RETRIEVER": "retrieval",
    "RERANKER": "retrieval",
    "TOOL": "execute_tool",
    "AGENT": "invoke_agent",
    "WORKFLOW": "invoke_workflow",
    "TASK": "execute_task",
}
# MLflow's span type for a call to a memory store
_MLFLOW_MEMORY = "MEMORY"
# OpenLLMetry's older request types, as the words in use now
_REQUEST_TYPE = {"completion": "text_completion", "embedding": "embeddings"}
# the kind of the step that failed, where it is a word Prove's kinds do not have
_STEP_KIND = {"GUARDRAIL": "gate", "EVALUATOR": "grader", "PARSER": "parser"}
# a model call's finish reason as the error type it gives a failed conversation with none
_FINISH_WORD = {"content_filter": "content_filter", "length": "max_tokens"}

_GEN_AI, _OPENINFERENCE, _TRACELOOP = 1, 2, 4
_CONVENTIONS = ((_GEN_AI, "gen_ai"), (_OPENINFERENCE, "openinference"), (_TRACELOOP, "traceloop"))

_EVALUATION = "gen_ai.evaluation.result"
_ENTRY = re.compile(
    r"^(?:trace\.)?(evaluations|annotations)\.(\d+)\.(?:evaluation|annotation)\.(name|score|label)$"
)
_HEX = re.compile(r"[0-9a-fA-F]+")
_SCOPES_SHOWN = 10
#: The most traces a line names.
_TRACES_SHOWN = 3


# ---------- the command line ----------


def add_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--episode-from",
        required=True,
        metavar="WHERE",
        help="what one conversation is: trace (the spans of one trace), or attr:KEY (the traces "
        "whose spans share a value of KEY, such as gen_ai.conversation.id or session.id) "
        "(no default)",
    )
    parser.add_argument(
        "--case-from",
        required=True,
        metavar="WHERE",
        help="what identifies a case across the two versions: attr:KEY (an attribute on the "
        "conversation's root span), input (a key of its input, never its text) or none "
        "(no default)",
    )
    parser.add_argument(
        "--outcome-from",
        required=True,
        metavar="WHERE",
        help="what says a conversation failed: status (its root span ended in error), attr:KEY "
        "(an attribute, with --failed, or --cut), evaluation:NAME (an evaluation result of that "
        "name, with --cut, or --failed) or verdicts (the --verdicts file alone) (no default)",
    )
    parser.add_argument(
        "--failed",
        action="append",
        metavar="VALUE",
        help="a value of the attribute, or an evaluation's label, that means failed, repeatable "
        "(no default)",
    )
    parser.add_argument(
        "--cut",
        metavar="X",
        help="the cut a score is read at, with --below or --above (no default)",
    )
    parser.add_argument("--below", action="store_true", help="a score below the cut missed it")
    parser.add_argument("--above", action="store_true", help="a score above the cut missed it")
    parser.add_argument(
        "--never-ended",
        choices=("no-outcome", "failed"),
        default="no-outcome",
        help="what a conversation whose root span never ended counts as: no-outcome (it is "
        "counted and left out of every comparison) or failed (default: no-outcome)",
    )
    parser.add_argument(
        "--select",
        action="append",
        metavar="attr:KEY=VALUE",
        help="keep only the conversations whose root span holds this, repeatable (default: "
        "every conversation)",
    )


def _keyed(value: Any, prefix: str) -> bool:
    """Whether ``value`` is ``PREFIX:KEY`` with a key."""
    return (
        isinstance(value, str) and value.startswith(prefix + ":") and len(value) > len(prefix) + 1
    )


def _key(value: str) -> str:
    return value.split(":", 1)[1]


def _finite(text: Any) -> float | None:
    """The word as a finite number, or None."""
    try:
        value = float(text)
    except (TypeError, ValueError):
        return None
    return value if math.isfinite(value) else None


def reads_a_score(outcome_from: Any, failed: bool) -> bool:
    """Whether the outcome is read at a cut: an attribute or an evaluation with no failing
    value named."""
    return (_keyed(outcome_from, "attr") or _keyed(outcome_from, "evaluation")) and not failed


def stand_ins(signals: Mapping[str, Any], said: Mapping[str, Any]) -> dict[str, Any]:
    """The flags ``[signals]`` stands in for, by dest: ``case_field`` for ``--case-from`` (a
    bare key is ``attr:KEY``), ``outcome_field`` for ``--outcome-from`` (a bare key is
    ``attr:KEY``), ``score_field`` an evaluation's name (a bare name is ``evaluation:NAME``),
    which an ``outcome_field`` beside it wins over, and ``cut`` for ``--cut`` only where a score
    is read. Nothing stands in for ``--episode-from``. ``said`` holds what the call itself gave,
    by dest."""
    found: dict[str, Any] = {}
    case = signals.get("case_field")
    if case is not None:
        plain = case in ("input", "none") or _keyed(case, "attr")
        found["case_from"] = case if plain else f"attr:{case}"
    outcome, score = signals.get("outcome_field"), signals.get("score_field")
    if outcome is not None:
        plain = outcome in ("status", "verdicts") or any(
            _keyed(outcome, prefix) for prefix in ("attr", "evaluation")
        )
        found["outcome_from"] = outcome if plain else f"attr:{outcome}"
    elif score is not None:
        found["outcome_from"] = score if _keyed(score, "evaluation") else f"evaluation:{score}"
    read = said.get("outcome_from") or found.get("outcome_from")
    if signals.get("cut") is not None and reads_a_score(read, bool(said.get("failed"))):
        found["cut"] = signals["cut"]
    return found


def usage(ns: argparse.Namespace) -> str | None:
    """Why a command line the parser takes is still wrong, or None; nothing here opens a
    file."""
    episode = ns.episode_from
    if episode != "trace" and not _keyed(episode, "attr"):
        return "--episode-from takes trace or attr:KEY"
    case = ns.case_from
    if case not in ("input", "none") and not _keyed(case, "attr"):
        return "--case-from takes attr:KEY, input or none"
    out, cut, failed = ns.outcome_from, ns.cut, list(ns.failed or ())
    sides = [side for side in ("below", "above") if getattr(ns, side, False)]
    if out in ("status", "verdicts"):
        if cut is not None or sides or failed:
            return f"--outcome-from {out} reads no score and no value: leave out --cut and --failed"
        if out == "verdicts" and getattr(ns, "verdicts", None) is None:
            return (
                "--outcome-from verdicts needs --verdicts FILE, which says each conversation's "
                "outcome"
            )
    elif _keyed(out, "attr"):
        if (cut is None) == (not failed):
            return "--outcome-from attr:KEY needs --failed VALUE, or --cut X with its side"
    elif _keyed(out, "evaluation"):
        if (cut is None) == (not failed):
            return (
                "--outcome-from evaluation:NAME reads a score or a label: give --cut X with "
                "--below or --above, or --failed LABEL"
            )
    else:
        return "--outcome-from takes status, attr:KEY, evaluation:NAME or verdicts"
    if cut is None and sides:
        return "--below and --above go with --cut"
    if cut is not None:
        if len(sides) != 1:
            return "--cut needs one of --below and --above"
        if _finite(cut) is None:
            return f"--cut takes a number, not {cut}"
    for chosen in ns.select or ():
        left, equals, _ = str(chosen).partition("=")
        if not equals or not _keyed(left, "attr"):
            return "--select takes attr:KEY=VALUE"
    if getattr(ns, "never_ended", "no-outcome") == "failed" and out == "verdicts":
        return (
            "--never-ended failed records an outcome the verdicts file would then have to agree "
            "with; with --outcome-from verdicts, conversations that never ended are left out"
        )
    return None


@dataclass(frozen=True)
class _How:
    """How the files are read: what the flags said."""

    episode_from: str
    case_from: str
    outcome_from: str
    cut: Cut | None
    failed: tuple[str, ...]
    never_ended: str
    selects: tuple[tuple[str, str], ...]
    cost_field: str | None

    @property
    def episode_key(self) -> str | None:
        return _key(self.episode_from) if self.episode_from != "trace" else None

    @property
    def case_key(self) -> str | None:
        return _key(self.case_from) if _keyed(self.case_from, "attr") else None

    @property
    def outcome_key(self) -> str | None:
        return _key(self.outcome_from) if _keyed(self.outcome_from, "attr") else None

    @property
    def evaluation(self) -> str | None:
        return _key(self.outcome_from) if _keyed(self.outcome_from, "evaluation") else None

    @property
    def declared(self) -> tuple[str, ...]:
        """The keys the command line names, which are kept on a stored span that holds them."""
        named = [self.episode_key, self.case_key, self.outcome_key, *(k for k, _ in self.selects)]
        return tuple(dict.fromkeys(key for key in named if key is not None))


def _how(ns: argparse.Namespace) -> _How:
    cut = None
    if ns.cut is not None:
        cut = Cut(float(ns.cut), "below" if ns.below else "above")
    selects = []
    for chosen in ns.select or ():
        left, _, value = str(chosen).partition("=")
        selects.append((_key(left), value))
    signals = getattr(ns, "signals", None) or {}
    cost_field = signals.get("cost_field")
    return _How(
        episode_from=str(ns.episode_from),
        case_from=str(ns.case_from),
        outcome_from=str(ns.outcome_from),
        cut=cut,
        failed=tuple(str(v) for v in ns.failed or ()),
        never_ended=str(getattr(ns, "never_ended", None) or "no-outcome"),
        selects=tuple(selects),
        cost_field=str(cost_field) if cost_field else None,
    )


def _flags(ns: argparse.Namespace) -> list[str]:
    """The flags that read the files as this call reads them, for a command to run next."""
    words = [
        option("--episode-from", _said(str(ns.episode_from))),
        option("--case-from", _said(str(ns.case_from))),
        option("--outcome-from", _said(str(ns.outcome_from))),
    ]
    if ns.cut is not None:
        words += [option("--cut", str(ns.cut)), "--below" if ns.below else "--above"]
    words += [option("--failed", _written(str(value))) for value in ns.failed or ()]
    if getattr(ns, "never_ended", "no-outcome") != "no-outcome":
        words.append(option("--never-ended", str(ns.never_ended)))
    words += [option("--select", _said(str(chosen))) for chosen in ns.select or ()]
    if getattr(ns, "verdicts", None) is not None:
        words.append(option("--verdicts", str(ns.verdicts)))
    return words


def holds_content(key: str) -> bool:
    """Whether an attribute key is one a convention or a tool carries content in."""
    return key in _CONTENT or key.startswith(_CONTENT_PREFIXES)


# ---------- text and numbers that cannot be taken as written ----------

#: The deepest an attribute value is read: an array or a list of keys inside a value is one
#: level more than the value. A value nested deeper is not read, and is counted. JSON text in an
#: attribute is read to as many levels of arrays and objects, counted before it is decoded, so
#: no Python's own decoder decides how deep it goes.
_DEPTH = 64
#: The most digits of a number written as text that are read as a number: Python converts no
#: more by default, and the reader converts no more whatever the interpreter is set to.
_DIGITS = 4300
#: 10000-01-01T00:00:00Z in nanoseconds since the epoch: the first instant past the last date
#: Python holds. A time is at least 0 and below it.
_YEAR_10000 = 253_402_300_800_000_000_000


class _TooDeep(Exception):
    """An attribute value nested past ``_DEPTH``."""


#: The texts of the span being read that hold JSON nested too deeply to decode, by identity, so
#: that a text decoded for two readings is counted once. Emptied before and after each span.
_deep_texts: set[int] = set()


def _encodes(text: str) -> bool:
    """Whether a text can be written as UTF-8: one that holds a lone surrogate cannot."""
    if text.isascii():
        return True
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


def _digest(text: str) -> str:
    """``sha256:`` and 16 hex of a text's UTF-8 bytes, a lone surrogate written as the three
    bytes it would be: the digest every reader gives a text that can be encoded, and one for a
    text that cannot."""
    return "sha256:" + hashlib.sha256(text.encode("utf-8", "surrogatepass")).hexdigest()[:16]


def _written(text: str) -> str:
    """A text as the import writes or prints it: as it is, or its digest when it cannot be
    encoded as UTF-8."""
    return text if _encodes(text) else _digest(text)


def _said(value: str) -> str:
    """A flag's value as it is recorded and printed: ``attr:KEY``, ``evaluation:NAME`` and
    ``attr:KEY=VALUE`` keep their form, with each part that cannot be encoded as its digest."""
    if _encodes(value):
        return value
    where, colon, rest = value.partition(":")
    if not colon or not _encodes(where):
        return _written(value)
    key, equals, wanted = rest.partition("=")
    return where + colon + _written(key) + equals + (_written(wanted) if equals else "")


def _whole(digits: str) -> int | None:
    """A number written as digits; None for more digits than are read as a number, and for
    digits that are no number."""
    if len(digits) > _DIGITS:
        return None
    try:
        return int(digits)
    except ValueError:
        return None


# ---------- OTLP's values ----------


def _get(raw: Mapping[str, Any], *names: str) -> Any:
    """The first of the names the mapping holds a value under: OTLP's JSON keys are read in
    lowerCamelCase and in snake_case."""
    for name in names:
        value = raw.get(name)
        if value is not None:
            return value
    return None


def _any_value(held: Any, depth: int = 1) -> Any:
    """An OTLP ``AnyValue`` as a plain value; a member written as null is not the value. A
    value at more than ``_DEPTH`` levels raises ``_TooDeep``."""
    if depth > _DEPTH:
        raise _TooDeep
    if not isinstance(held, Mapping):
        return None
    value = _get(held, "stringValue", "string_value")
    if value is not None:
        return value if isinstance(value, str) else str(value)
    value = _get(held, "intValue", "int_value")
    if value is not None:
        if isinstance(value, str):
            # digits past ``_DIGITS`` are no number, whatever the interpreter would convert
            return _whole(value)
        try:
            return int(value)
        except (TypeError, ValueError):
            return None
    value = _get(held, "doubleValue", "double_value")
    if value is not None:
        try:
            return float(value)
        except (TypeError, ValueError):
            return None
    value = _get(held, "boolValue", "bool_value")
    if value is not None:
        return bool(value)
    value = _get(held, "arrayValue", "array_value")
    if isinstance(value, Mapping):
        return [_any_value(item, depth + 1) for item in value.get("values") or ()]
    value = _get(held, "kvlistValue", "kvlist_value")
    if isinstance(value, Mapping):
        return _keyed_values(value.get("values"), depth + 1)
    return None


def _keyed_values(items: Any, depth: int) -> dict[str, Any]:
    """The keys and values of a list of them, each value at ``depth``."""
    out: dict[str, Any] = {}
    if not isinstance(items, (list, tuple)):
        return out
    for item in items:
        if isinstance(item, Mapping) and isinstance(item.get("key"), str):
            out[item["key"]] = _any_value(item.get("value"), depth)
    return out


def _attributes(items: Any, missed: list[int]) -> dict[str, Any]:
    """The attributes of a span, a resource, a scope, an event or a log record as plain values.
    A value nested too deeply is not read: its key is left out and it is counted in ``missed``."""
    out: dict[str, Any] = {}
    if not isinstance(items, (list, tuple)):
        return out
    for item in items:
        if isinstance(item, Mapping) and isinstance(item.get("key"), str):
            try:
                out[item["key"]] = _any_value(item.get("value"))
            except _TooDeep:
                missed[0] += 1
    return out


def _hex_id(value: Any, width: int) -> str | None:
    """An id as its own lower-case hex: hex in either case as written, or base64 (what
    protobuf's JSON writes). None for no id, and for all zeros, which is OTLP's "unset"."""
    if not isinstance(value, str):
        return None
    text = value.strip()
    if not text:
        return None
    if len(text) == width and _HEX.fullmatch(text):
        out = text.lower()
    else:
        padded = text.replace("-", "+").replace("_", "/")
        padded += "=" * (-len(padded) % 4)
        try:
            out = base64.b64decode(padded, validate=True).hex()
        except ValueError:
            return None
    return out if out.strip("0") else None


def _nanos(value: Any) -> int | None:
    """A time in nanoseconds since the epoch, written as a number or as its digits. The number
    read is a time only from the epoch to the end of the year 9999, the last a date holds; any
    other number, however it is written, is no time."""
    if isinstance(value, bool):
        return None
    found: int | None = None
    if isinstance(value, int):
        found = value
    elif isinstance(value, float):
        found = int(value) if value.is_integer() else None
    elif isinstance(value, str) and value.strip().isdigit():
        found = _whole(value.strip())
    if found is None or not 0 <= found < _YEAR_10000:
        return None
    return found


def _status(raw: Mapping[str, Any]) -> int:
    """The span's status code: 0 unset, 1 ok, 2 error, written as a number or as its name."""
    held = raw.get("status")
    code = held.get("code") if isinstance(held, Mapping) else None
    if isinstance(code, str):
        if code.strip().isdigit():
            code = _whole(code.strip())
        else:
            return 2 if "ERROR" in code.upper() else 1 if "OK" in code.upper() else 0
    if isinstance(code, bool) or not isinstance(code, int):
        return 0
    return code if code in (1, 2) else 0


def _says_the_limit(raw: Mapping[str, Any]) -> bool:
    """Whether a span that ended in error says, in its status message, that the agent reached
    its turn limit. The message goes no further than this function."""
    if _status(raw) != 2:
        return False
    held = raw.get("status")
    message = held.get("message") if isinstance(held, Mapping) else None
    return isinstance(message, str) and STEP_LIMIT.search(message) is not None


def _spelt(value: Any) -> str:
    """A value as ``--select``, ``--failed`` and a case write it."""
    return value if isinstance(value, str) else json.dumps(value)


def _selects(value: str, wanted: str) -> bool:
    """Whether ``--select`` picks a value: the one it names, or the one whose digest it names,
    which is how a value that is too long or not printable is printed."""
    return wanted in (value, _own(value))


def _is_number(value: Any) -> bool:
    """A finite number that is not true or false: an integer too large to be a float is none."""
    return finite(value) is not None


def _float(value: Any) -> float | None:
    """A finite number as a float, or None."""
    return float(value) if _is_number(value) else None


def _decoded(value: Any) -> Any:
    """A value that may be JSON text, as the value it encodes; None when it is text that is
    not JSON. JSON nested more than ``_DEPTH`` levels deep, counted before it is decoded, is text
    that is not JSON, and is noted for the count of values not read."""
    if isinstance(value, str):
        try:
            return otel_files.loads(value, _DEPTH)
        except ValueError:
            return None
        except RecursionError:
            _deep_texts.add(id(value))
            return None
    return value


# ---------- names ----------


def stored_name(text: str) -> str:
    """A span, tool, agent or model name as it is stored: as written when it is printable, at
    most 80 characters and at most two words; else ``sha256:`` and 16 hex of it, since an
    instrumentation can put a person's words in a name."""
    if text.isprintable() and len(text) <= 80 and text.count(" ") <= 1 and text == text.strip():
        return text
    return _digest(text)


def _handoff_name(name: str) -> str:
    """The name of a handoff between agents as it is stored: ``handoff to`` and the agent handed
    to, the agent's name as ``stored_name`` stores an agent's; ``handoff`` where it names none."""
    agent = handoff_agent(name)
    return HANDOFF_TO + stored_name(agent) if agent else HANDOFF


def _blank(value: Any) -> bool:
    """Whether a name attribute names nothing: it is no text, is empty or is only spaces."""
    return not isinstance(value, str) or not value.strip()


def _kept_name(text: str) -> str:
    """A name attribute as it is kept: ``stored_name``, but for a blank one. Prove passes over a
    name that is empty and not one of only spaces, so an empty one stays empty and one of only
    spaces is one space: what it stores the span under stays blank."""
    return stored_name(text) if text.strip() else text and " "


def _typed(text: str) -> str:
    """An error's type or a code location: as written, or its digest when it is longer than a
    type is or not printable."""
    return _typed_to(text, _TYPE_MAX)


def _typed_to(text: str, most: int) -> str:
    return text if text.isprintable() and len(text) <= most else _digest(text)


def _own(text: str) -> str:
    """A value of a key the command line names, in its one written form (``rows.source_id``)."""
    return _digest(text) if in_digest_form(text) else _typed_to(text, 80)


def _origin(url: str) -> str | None:
    """A URL cut to its scheme, host and port: no user, password, path, query or fragment."""
    try:
        parts = urlsplit(url)
        host, port = parts.hostname, parts.port
    except ValueError:
        return None
    if not parts.scheme or not host:
        return None
    if ":" in host:
        host = f"[{host}]"
    origin = f"{parts.scheme}://{host}" + ("" if port is None else f":{port}")
    # an origin that cannot be encoded is not kept, like a URL with no host
    return origin if _encodes(origin) else None


# ---------- what is measured of a text, and then left out ----------


def _measured(text: str) -> tuple[int, str]:
    """A text's characters and its input key (``input:`` and 12 hex): all that is kept of it."""
    from poisson_trace.ingest.verdicts import INPUT_PREFIX, input_case

    if _encodes(text):
        return len(text), input_case(text)
    # the same key, 12 hex, over the bytes a lone surrogate would be written as
    held = hashlib.sha256(text.encode("utf-8", "surrogatepass")).hexdigest()
    return len(text), INPUT_PREFIX + held[:12]


def _parts(value: Any, roles: tuple[str, ...] | None) -> list[str] | None:
    """The text parts of the messages a GenAI message key holds (JSON text, or a structured
    value) whose role is one of ``roles`` (any when None); None when it holds no messages."""
    messages = _decoded(value)
    if isinstance(messages, Mapping):
        messages = [messages]
    if not isinstance(messages, list):
        return None
    out: list[str] = []
    for message in messages:
        if not isinstance(message, Mapping):
            continue
        if roles is not None and message.get("role") not in roles:
            continue
        parts = message.get("parts")
        if isinstance(parts, list):
            out += [
                str(part["content"])
                for part in parts
                if isinstance(part, Mapping)
                and part.get("type", "text") == "text"
                and isinstance(part.get("content"), str)
            ]
        elif isinstance(message.get("content"), str):
            out.append(message["content"])
    return out


def _indexed(
    attrs: Mapping[str, Any], prefix: str, role_key: str, content_key: str, role: str | None
) -> list[str] | None:
    """The contents of the messages flattened under ``prefix`` (``PREFIX.N.KEY``), in order,
    whose role is ``role`` (any when None); None when no key is under the prefix."""
    found: dict[int, dict[str, Any]] = {}
    for key, value in attrs.items():
        if not key.startswith(prefix):
            continue
        number, dot, rest = key[len(prefix) :].partition(".")
        index = _whole(number) if dot and rest and number.isdigit() else None
        if index is not None:
            found.setdefault(index, {})[rest] = value
    if not found:
        return None
    out: list[str] = []
    for _, entry in sorted(found.items()):
        if role is not None and entry.get(role_key) != role:
            continue
        if isinstance(entry.get(content_key), str):
            out.append(str(entry[content_key]))
        elif content_key == "message.content":
            # OpenInference writes a message of several parts under message.contents.N
            parts = [
                (nth, value)
                for key, value in entry.items()
                if key.startswith("message.contents.")
                and key.endswith(".message_content.text")
                and (at := key[len("message.contents.") : -len(".message_content.text")]).isdigit()
                and (nth := _whole(at)) is not None
            ]
            out += [str(value) for _, value in sorted(parts) if isinstance(value, str)]
    return out


def _event_texts(
    events: Sequence[tuple[str, Mapping[str, Any]]], name: str, key: str
) -> list[str] | None:
    """The texts the span events named ``name`` hold under ``key``: the value as written, or
    the text parts of the JSON list it is. None when no such event holds the key."""
    found = [
        attrs.get(key) for said, attrs in events if said == name and attrs.get(key) is not None
    ]
    if not found:
        return None
    out: list[str] = []
    for value in found:
        parsed = _decoded(value)
        if isinstance(parsed, list):
            out += [
                str(part["text"])
                for part in parsed
                if isinstance(part, Mapping) and isinstance(part.get("text"), str)
            ]
        elif isinstance(value, str):
            out.append(value)
    return out


def _detail_texts(
    events: Sequence[tuple[str, Mapping[str, Any]]], key: str, roles: tuple[str, ...] | None
) -> list[str] | None:
    """The message texts of an operation-details span event, which carries the GenAI message
    keys where an instrumentation writes them on an event and not on the span."""
    for said, attrs in events:
        if said == "gen_ai.client.inference.operation.details" and key in attrs:
            found = _parts(attrs[key], roles)
            if found is not None:
                return found
    return None


def _joined(found: list[str] | None) -> tuple[int, str] | None:
    return None if found is None else _measured("\n".join(found))


def _text_of(value: Any) -> tuple[int, str] | None:
    return _measured(value) if isinstance(value, str) else None


def _mlflow_text(attrs: Mapping[str, Any], key: str) -> tuple[int, str] | None:
    """MLflow's own input or output, which it writes as JSON text: the text it encodes, or
    the JSON of any other value. Text that is not JSON (plain text, an empty text, text cut
    short) is measured as it was written, and so is JSON nested more than ``_DEPTH`` levels
    deep, counted before it is decoded, which is also noted for the count of values not read.
    JSON's ``null``, which MLflow writes for a function that returned None, and an attribute with
    no value are no text: not recorded, which is not an empty answer."""
    value = attrs.get(key)
    if isinstance(value, str):
        try:
            value = otel_files.loads(value, _DEPTH)
        except ValueError:
            return _measured(value)
        except RecursionError:
            _deep_texts.add(id(value))
            return _measured(value)
    if value is None:
        return None
    if isinstance(value, str):
        return _measured(value)
    return _measured(json.dumps(value))


_Measure = tuple[int, str] | None


def _measure_input(
    attrs: Mapping[str, Any], events: Sequence[tuple[str, Mapping[str, Any]]]
) -> tuple[_Measure, _Measure, _Measure]:
    """A span's input text, measured three ways and dropped: its ``input.value``; what it
    holds as a conversation's root; and what it holds as a model call (the user's messages
    alone, so that a changed system prompt does not change the case)."""
    user = ("user",)
    messages = (
        _parts(attrs["gen_ai.input.messages"], user) if "gen_ai.input.messages" in attrs else None
    )
    as_root = _joined(messages)
    if as_root is None:
        as_root = _text_of(attrs.get("traceloop.entity.input"))
    if as_root is None:
        as_root = _mlflow_text(attrs, "mlflow.spanInputs")
    if as_root is None:
        older = _indexed(attrs, "gen_ai.prompt.", "role", "content", "user") or _event_texts(
            events, "gen_ai.user.message", "content"
        )
        as_root = _joined(older)
    if as_root is None:
        as_root = _joined(_detail_texts(events, "gen_ai.input.messages", user))
    found = messages
    if found is None:
        found = _indexed(attrs, "gen_ai.prompt.", "role", "content", "user")
    if found is None:
        found = _event_texts(events, "gen_ai.user.message", "content")
    if found is None:
        found = _indexed(attrs, "llm.input_messages.", "message.role", "message.content", "user")
    if found is None:
        found = _detail_texts(events, "gen_ai.input.messages", user)
    return _text_of(attrs.get("input.value")), as_root, _joined(found)


def _measure_output(
    attrs: Mapping[str, Any], events: Sequence[tuple[str, Mapping[str, Any]]]
) -> tuple[_Measure, _Measure, _Measure]:
    """A span's output text, measured as ``_measure_input`` measures its input."""
    messages = (
        _parts(attrs["gen_ai.output.messages"], None) if "gen_ai.output.messages" in attrs else None
    )
    as_root = _joined(messages)
    if as_root is None:
        as_root = _text_of(attrs.get("traceloop.entity.output"))
    if as_root is None:
        as_root = _mlflow_text(attrs, "mlflow.spanOutputs")
    if as_root is None:
        older = _indexed(attrs, "gen_ai.completion.", "role", "content", None) or _event_texts(
            events, "gen_ai.choice", "message"
        )
        as_root = _joined(older)
    if as_root is None:
        as_root = _joined(_detail_texts(events, "gen_ai.output.messages", None))
    found = messages
    if found is None:
        found = _indexed(attrs, "gen_ai.completion.", "role", "content", None)
    if found is None:
        found = _event_texts(events, "gen_ai.choice", "message")
    if found is None:
        found = _indexed(attrs, "llm.output_messages.", "message.role", "message.content", None)
    if found is None:
        found = _detail_texts(events, "gen_ai.output.messages", None)
    return _text_of(attrs.get("output.value")), as_root, _joined(found)


# ---------- the service a span ran in ----------

#: A service's four values, in the order of ``SERVICE``, each as it is written: None where no
#: level holds one, the empty text where the one found is blank, which is stored nowhere.
_Service = tuple[str | None, ...]


@dataclass(frozen=True, slots=True)
class _Level:
    """A resource or a scope: its attributes, and what they say of the service. The second is
    worked out once, for every span under it."""

    attrs: Mapping[str, Any]
    service: Mapping[str, str]


def _level(attrs: Mapping[str, Any]) -> _Level:
    return _Level(attrs, _service_said(attrs))


def _service_said(attrs: Mapping[str, Any]) -> dict[str, str]:
    """What a span, a scope or a resource says of the service: each key of the service that
    ``attr:KEY`` would find a value under there, with the value as it is written."""
    said = {}
    for key in _SERVICE_KEYS:
        value = _lookup(key, attrs)
        if value is not None:
            said[key] = source_name(_spelt(value)) or ""
    return said


def _service(*levels: Mapping[str, str]) -> _Service:
    """The service of a span, from what the span, its scope and its resource say of it, in that
    order: each value from the first level that holds its key."""
    return tuple(
        next((level[key] for key in keys for level in levels if key in level), None)
        for _, keys in SERVICE
    )


# ---------- one span ----------


@dataclass(slots=True)
class _Span:
    """One span as it is held: its identity and times, the attributes kept, and what was read
    of it before the rest was dropped. No content."""

    trace: str
    id: str
    parent: str | None
    name: str
    start: int
    end: int | None
    status: int
    flags: int | None
    kept: dict[str, Any]
    #: the service the span ran in, one object for every span of the run that ran in it
    service: _Service
    #: the keys the command line names and the service's version, read on the span, then its
    #: scope, then its resource
    named: dict[str, Any]
    #: (input, output, cached, reasoning, total) tokens, each None where not recorded
    tokens: tuple[int | None, ...] | None
    cost: float | None
    first_chunk: float | None
    error_type: str | None
    finish: str | None
    tool: str
    attempt: int | None
    #: the kind of step this is where Prove's kinds do not say: gate, grader or parser
    step_kind: str | None
    #: the operation of a call to a memory store; None for a span that is not one
    memory: str | None
    #: (the span's input.value, its input as a root, its input as a model call), then the same
    #: three for its output: each a text's characters and its key, or None
    measured: tuple[_Measure, ...]
    #: each evaluation result on the span: its name, score, label, time and the trace it judges
    evaluations: tuple[tuple[str, float | None, str | None, int, str], ...]
    conventions: int
    #: the kind words of the conventions the span carries, for the count of those that disagree
    kind_words: tuple[tuple[str, str], ...]
    no_end: bool
    backwards: bool
    not_read: int
    #: whether the span ended in error with a status message that says the turn limit
    limit: bool = False
    #: the name the span is stored under where it is a handoff between agents; None where it is
    #: not named as one
    handoff_name: str | None = None

    @property
    def key(self) -> tuple[str, str]:
        return self.trace, self.id

    @property
    def remote_parent(self) -> bool | None:
        """Whether the span's flags say its parent is in another process; None when they say
        nothing either way."""
        if self.flags is None or not self.flags & 0x100:
            return None
        return bool(self.flags & 0x200)

    def shed(self) -> None:
        """Let go of what was read of the span for its row, once the row is made: what is
        stored of it stays. A run's spans are all held until the run is written."""
        self.named = {}
        self.measured = ()
        self.evaluations = ()
        self.kind_words = ()
        self.tokens = None

    def attributes(self) -> list[dict[str, Any]]:
        """What is kept of the span's attributes and of the service it ran in, as OTLP's."""
        return _otlp_attributes(self.kept) + _otlp_attributes(
            {name: held for (name, _), held in zip(SERVICE, self.service, strict=True) if held}
        )

    def head(self) -> dict[str, Any]:
        """The span's ids, name, times and status, as OTLP's: what is stored of it but for its
        attributes."""
        out: dict[str, Any] = {
            "traceId": self.trace,
            "spanId": self.id,
            "parentSpanId": self.parent,
            "name": self.name,
            "startTimeUnixNano": self.start,
        }
        if self.end is not None:
            out["endTimeUnixNano"] = self.end
        out["status"] = {"code": self.status}
        return out

    def stored(self) -> dict[str, Any]:
        """The span as the writer hands it to Prove: an OTLP-shaped mapping of what is kept."""
        return {**self.head(), "attributes": self.attributes()}


class _Stored(Mapping[str, Any]):
    """A span's stored form, made when the writer reads it and not before: a run's rows are
    all held until they are written, and holding every span's OTLP-shaped mapping beside the
    span itself would double what a large import holds. Its attributes are most of it, so they
    are made only when they are the key read."""

    __slots__ = ("_span",)

    def __init__(self, span: _Span) -> None:
        self._span = span

    def __getitem__(self, key: str) -> Any:
        return self._span.attributes() if key == "attributes" else self._span.head()[key]

    def __iter__(self) -> Iterator[str]:
        yield from self._span.head()
        yield "attributes"

    def __len__(self) -> int:
        return 7 if self._span.end is None else 8


def _otlp_attributes(held: Mapping[str, Any]) -> list[dict[str, Any]]:
    return [{"key": key, "value": _otlp(value)} for key, value in held.items()]


def _otlp(value: Any) -> dict[str, Any]:
    if isinstance(value, bool):
        return {"boolValue": value}
    if isinstance(value, int):
        return {"intValue": value}
    if isinstance(value, float):
        return {"doubleValue": value}
    if isinstance(value, list):
        return {"arrayValue": {"values": [_otlp(item) for item in value]}}
    return {"stringValue": str(value)}


@dataclass
class _Reading:
    """What is gathered as the files are read, beside the spans: the counts, the keys left
    out, the evaluation results of log records and what the files said of themselves."""

    how: _How
    spans: dict[tuple[str, str], _Span]
    seen: set[tuple[str, str]]
    counts: Counter[str]
    left_out: set[str]
    no_start: set[tuple[str, str]]
    pending: set[tuple[str, str]]
    #: evaluation results of log records: (name, score, label, time, trace)
    results: list[tuple[str, float | None, str | None, int, str]]
    #: a model's response id and the trace it is in, for an evaluation result that names one
    responses: dict[str, str]
    #: an evaluation result that names a response and no trace: the result, and the response
    by_response: list[tuple[tuple[str, float | None, str | None, int], str]]
    schema_urls: set[str]
    scopes: set[str]
    #: the keys some span of the files carries, of those the command line names
    carried: set[str]
    #: of each conversation id key some span carries: each trace that carries it, with the
    #: digests of its values there. Compared when the files are read, never written
    ids: dict[str, dict[str, set[bytes]]]
    #: the services the spans ran in, each held once however many spans, scopes and documents
    #: name it: a file of one span a line names its service on every line
    services: dict[_Service, _Service]
    #: the values nested too deeply to read that no held span counts: a resource's, a scope's,
    #: a log record's, and those of a span that is not held
    not_read: int = 0
    #: of each held span with values nested too deeply to read, how many
    too_deep: dict[tuple[str, str], int] = field(default_factory=dict)
    #: the spans that are in no conversation, by why, and how many of each trace are in a loop
    left: defaultdict[str, list[_Span]] = field(default_factory=lambda: defaultdict(list))
    looped: dict[str, int] = field(default_factory=dict)


def _count_of(attrs: Mapping[str, Any], keys: Sequence[str], missed: list[int]) -> int | None:
    """The first of the keys the span holds a count under; a value that is not a whole number
    from zero, or is one too large to be a float, is not read, and is counted."""
    found = None
    for key in keys:
        if key not in attrs or attrs[key] is None:
            continue
        value = attrs[key]
        if isinstance(value, bool) or not isinstance(value, int) or not _is_number(value):
            missed[0] += 1
        elif value < 0:
            missed[0] += 1
        elif found is None:
            found = value
    return found


def _amount_of(attrs: Mapping[str, Any], key: str, missed: list[int]) -> float | None:
    if key not in attrs or attrs[key] is None:
        return None
    value = attrs[key]
    if not _is_number(value) or value < 0:
        missed[0] += 1
        return None
    return float(value)


def _tokens(attrs: Mapping[str, Any], missed: list[int]) -> tuple[int | None, ...] | None:
    usage = (
        _decoded(attrs.get("mlflow.chat.tokenUsage")) if "mlflow.chat.tokenUsage" in attrs else {}
    )
    if not isinstance(usage, Mapping):
        usage = {}
    out: list[int | None] = []
    for keys, own in zip(
        (_INPUT_TOKENS, _OUTPUT_TOKENS, _CACHED_TOKENS, _REASONING_TOKENS, _TOTAL_TOKENS),
        _MLFLOW_TOKENS,
        strict=True,
    ):
        found = _count_of(attrs, keys, missed)
        if found is None and own is not None:
            found = _count_of(usage, (own,), missed)
        out.append(found)
    return tuple(out) if any(n is not None for n in out) else None


def _cost(attrs: Mapping[str, Any], cost_field: str | None, missed: list[int]) -> float | None:
    """The span's cost in US dollars, from the first cost key it holds. Nothing is priced."""
    keys = ((cost_field,) if cost_field else ()) + _COSTS
    for key in keys:
        found = _amount_of(attrs, key, missed)
        if found is not None:
            return found
    currency = attrs.get("gen_ai.usage.cost.currency")
    if isinstance(currency, str) and currency.upper() == "USD":
        found = _amount_of(attrs, "gen_ai.usage.cost.amount", missed)
        if found is not None:
            return found
    for key in _COSTS_AFTER:
        found = _amount_of(attrs, key, missed)
        if found is not None:
            return found
    if "mlflow.llm.cost" in attrs:
        held = _decoded(attrs["mlflow.llm.cost"])
        if isinstance(held, Mapping):
            return _amount_of(held, "total_cost", missed)
    return None


def _finish(
    attrs: Mapping[str, Any], events: Sequence[tuple[str, Mapping[str, Any]]]
) -> str | None:
    """Why a model call stopped, as the first reason it gives: the GenAI key (a list, or the
    JSON text of one), OpenInference's, else the reason on a ``gen_ai.choice`` span event."""
    held = attrs.get("gen_ai.response.finish_reasons")
    reasons = _decoded(held) if isinstance(held, str) else held
    if isinstance(held, str) and reasons is None:
        reasons = held
    if isinstance(reasons, list) and reasons and isinstance(reasons[0], str):
        return reasons[0]
    if isinstance(reasons, str) and reasons:
        return reasons
    other = attrs.get("llm.finish_reason")
    if isinstance(other, str) and other:
        return other
    for name, event in events:
        reason = event.get("finish_reason")
        if name == "gen_ai.choice" and isinstance(reason, str):
            return "content_filter" if reason == "content_filtered" else reason
    return None


def _error_type(
    attrs: Mapping[str, Any], events: Sequence[tuple[str, Mapping[str, Any]]]
) -> str | None:
    """The error's type: ``error.type``, else the last ``exception`` event's type. One that is
    empty or only spaces names none. Never a message, never a stack trace."""
    found = [event.get("exception.type") for name, event in events if name == "exception"]
    for held in (attrs.get("error.type"), found[-1] if found else None):
        if held is not None and not isinstance(held, (list, Mapping)) and _spelt(held).strip():
            return _typed(_spelt(held))
    held = attrs.get("exception.type")
    return _typed(held) if isinstance(held, str) and held.strip() else None


def _words(value: Any) -> list[str] | None:
    """Finish reasons as the words kept: a list of them, or the JSON text of one."""
    held = _decoded(value) if isinstance(value, str) else value
    if isinstance(value, str) and held is None:
        held = [value]
    if isinstance(held, str):
        held = [held]
    if not isinstance(held, list):
        return None
    return [stored_name(item) for item in held if isinstance(item, str)]


def _kept(attrs: Mapping[str, Any], declared: Sequence[str], left_out: set[str]) -> dict[str, Any]:
    """The attributes kept of a span, each cut to what it may hold; the keys of the rest are
    counted and nothing of their values is. The keys of the service are neither: the span's
    service is looked for on its scope and its resource too, and kept beside these."""
    kept: dict[str, Any] = {}
    for key, value in attrs.items():
        if key in _SERVICE_NAMES or (key == OLDER_ENVIRONMENT and key not in declared):
            # the older environment is kept under the name in use now; a command line that names
            # it has it under its own name as well, as any key it names
            continue
        found: Any = None
        if key in CUSTOMER_MARKERS:
            # the mark of a simulated user's turn: kept only as the boolean true
            found = True if value is True else None
        elif key in _WORDS:
            if isinstance(value, str) and key in _KIND_KEYS:
                found = stored_name(value.strip())
            elif isinstance(value, str) and key in _NAME_KEYS:
                found = _kept_name(value)
            elif isinstance(value, str):
                found = stored_name(value)
            elif _is_number(value):
                found = value
        elif key in _NUMBERS or key.startswith(_NUMBER_PREFIXES):
            found = value if _is_number(value) else None
        elif key in _TYPES:
            found = _typed(value) if isinstance(value, str) else None
        elif key == "gen_ai.request.stream":
            found = value if isinstance(value, bool) else None
        elif key == "gen_ai.response.finish_reasons":
            found = _words(value)
        elif key == "url.full":
            found = _origin(value) if isinstance(value, str) else None
        elif key == "http.method" and "http.request.method" not in attrs:
            # the older name of the method, kept under the name in use now
            if isinstance(value, str):
                kept["http.request.method"] = stored_name(value)
                continue
        elif key == "http.url" and "url.full" not in attrs:
            # the older name of the URL, cut to its origin and kept under the name in use now
            origin = _origin(value) if isinstance(value, str) else None
            if origin is not None:
                kept["url.full"] = origin
                continue
        elif key == "db.system.name":
            if "db.system" not in attrs and isinstance(value, str):
                kept["db.system"] = stored_name(value)
            continue
        elif key in declared:
            if isinstance(value, str):
                found = _own(value)
            elif isinstance(value, bool) or _is_number(value):
                found = value
        if found is None:
            left_out.add(key)
        else:
            kept[_written(key)] = found
    entity = _entity_tool(attrs)
    if (
        entity is not None
        and _blank(attrs.get("gen_ai.tool.name"))
        and _blank(attrs.get("tool.name"))
    ):
        # OpenLLMetry's older tool spans name their tool here alone: the stored span carries the
        # name the row's tool call has
        kept["tool.name"] = stored_name(entity)
    if "tool.name" in kept and not _blank(attrs.get("gen_ai.tool.name")):
        # a span that names its tool twice is named by the first, as the row's tool call is
        kept["tool.name"] = kept["gen_ai.tool.name"]
    return kept


def _entity_tool(attrs: Mapping[str, Any]) -> str | None:
    """The tool's name as OpenLLMetry's older tool spans give it, or None."""
    entity = attrs.get("traceloop.entity.name")
    if _blank(entity) or str(attrs.get("traceloop.span.kind", "")).lower() != "tool":
        return None
    return str(entity)


def _tool_said(attrs: Mapping[str, Any], name: str) -> str | None:
    """The name a tool span gives its tool, as written: the first that is not blank of its
    ``gen_ai.tool.name``, its ``tool.name``, the name OpenLLMetry's older tool spans give, and
    the name the span is stored under (its ``gen_ai.tool.name`` where that is not empty, one of
    only spaces being not empty, else its own name ``name``). None when every one is blank."""
    own_tool = attrs.get("gen_ai.tool.name")
    under = own_tool if isinstance(own_tool, str) and own_tool else name
    for said in (own_tool, attrs.get("tool.name"), _entity_tool(attrs), under):
        if not _blank(said):
            return str(said)
    return None


def _rewritten(kept: dict[str, Any], attrs: Mapping[str, Any]) -> tuple[dict[str, Any], str | None]:
    """The kept attributes with what Prove needs to read the span as its conventions mean it,
    and MLflow's own type where the span carries one."""
    own_type = None
    if "gen_ai.operation.name" not in kept:
        request = kept.get("llm.request.type")
        if isinstance(request, str) and request.lower() in _REQUEST_TYPE:
            kept["gen_ai.operation.name"] = _REQUEST_TYPE[request.lower()]
    if "mlflow.spanType" in attrs:
        decoded = _decoded(attrs["mlflow.spanType"])
        own = decoded if isinstance(decoded, str) else attrs["mlflow.spanType"]
        if isinstance(own, str) and own:
            own_type = own.upper()
            kept["source.type"] = stored_name(own)
            if "gen_ai.operation.name" not in kept and own_type in _MLFLOW_OPERATION:
                kept["gen_ai.operation.name"] = _MLFLOW_OPERATION[own_type]
            if own_type == "CHAIN" and not any(k in kept for k in _KIND_KEYS):
                # no operation of the GenAI conventions is a chain; OpenInference's span kind is,
                # and Prove reads it as it reads MLflow's type in a capture
                kept["openinference.span.kind"] = "CHAIN"
    # OpenInference's counts, under the key Prove reads into the stored span's tokens, on a
    # span that carries neither of OpenTelemetry's own spellings
    for theirs, ours, older in (
        ("llm.token_count.prompt", "gen_ai.usage.input_tokens", "gen_ai.usage.prompt_tokens"),
        (
            "llm.token_count.completion",
            "gen_ai.usage.output_tokens",
            "gen_ai.usage.completion_tokens",
        ),
    ):
        value = kept.get(theirs)
        if ours in kept or older in kept:
            continue
        if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
            kept[ours] = value
    if own_type is not None and _MLFLOW_OPERATION.get(own_type) == "chat":
        _mlflow_model_call(kept, attrs)
    return kept, own_type


def _mlflow_model_call(kept: dict[str, Any], attrs: Mapping[str, Any]) -> None:
    """MLflow's own counts and model on a model span, under the keys Prove reads: each count
    where the span carries it under no spelling the row reads first, so that the stored span and
    the row agree, and the model where the span names none."""
    usage = _decoded(attrs.get("mlflow.chat.tokenUsage"))
    if isinstance(usage, Mapping):
        for spellings, theirs, ours in (
            (_INPUT_TOKENS, "input_tokens", "gen_ai.usage.input_tokens"),
            (_OUTPUT_TOKENS, "output_tokens", "gen_ai.usage.output_tokens"),
        ):
            if _count_of(attrs, spellings, [0]) is not None:
                continue
            count = _count_of(usage, (theirs,), [0])
            if count is not None:
                kept[ours] = count
    # the model is written as JSON text, with its quote marks
    model = _decoded(attrs.get("mlflow.llm.model"))
    if isinstance(model, str) and model and "gen_ai.request.model" not in kept:
        kept["gen_ai.request.model"] = stored_name(model)


def _events(raw: Mapping[str, Any], missed: list[int]) -> list[tuple[str, dict[str, Any]]]:
    out = []
    for event in raw.get("events") or ():
        if isinstance(event, Mapping):
            out.append((str(event.get("name") or ""), _attributes(event.get("attributes"), missed)))
    return out


def _result(
    attrs: Mapping[str, Any], name_key: str, score_key: str, label_key: str
) -> tuple[str, float | None, str | None] | None:
    """An evaluation result's name, score and label, and nothing else of it."""
    name = attrs.get(name_key)
    if not isinstance(name, str) or not name:
        return None
    score = attrs.get(score_key)
    label = attrs.get(label_key)
    return (
        name,
        _float(score),
        label if isinstance(label, str) else None if label is None else _spelt(label),
    )


def _evaluations(
    trace: str,
    attrs: Mapping[str, Any],
    raw: Mapping[str, Any],
    at: int,
) -> tuple[tuple[str, float | None, str | None, int, str], ...]:
    """The evaluation results a span carries: OpenInference's entries among its attributes
    (on an ``EVALUATOR`` span, of the trace its link names), and a GenAI evaluation result
    written as a span event."""
    out: list[tuple[str, float | None, str | None, int, str]] = []
    entries: dict[tuple[str, int], dict[str, Any]] = {}
    for key, value in attrs.items():
        found = (
            _ENTRY.match(key)
            if key.startswith(("evaluations.", "annotations.", "trace."))
            else None
        )
        index = None if found is None else _whole(found.group(2))
        if found is not None and index is not None:
            entries.setdefault((found.group(1), index), {})[found.group(3)] = value
    if entries:
        judged = trace
        kind = attrs.get("openinference.span.kind")
        if isinstance(kind, str) and kind.upper() == "EVALUATOR":
            for link in raw.get("links") or ():
                target = (
                    _hex_id(_get(link, "traceId", "trace_id"), 32)
                    if isinstance(link, Mapping)
                    else None
                )
                if target is not None:
                    judged = target
                    break
        for _, entry in sorted(entries.items()):
            result = _result(entry, "name", "score", "label")
            if result is not None:
                out.append((*result, at, judged))
    for event in raw.get("events") or ():
        if not isinstance(event, Mapping) or event.get("name") != _EVALUATION:
            continue
        result = _result(
            # the span's events were read, and their values not read counted, with the span
            _attributes(event.get("attributes"), [0]),
            "gen_ai.evaluation.name",
            "gen_ai.evaluation.score.value",
            "gen_ai.evaluation.score.label",
        )
        if result is not None:
            when = _nanos(_get(event, "timeUnixNano", "time_unix_nano"))
            out.append((*result, at if when is None else when, trace))
    return tuple(out)


def _lookup(key: str, *held: Mapping[str, Any]) -> Any:
    """``attr:KEY``'s value: the span's own, then its scope's, then its resource's."""
    for attrs in held:
        value = attrs.get(key)
        if value is not None and value != "":
            return value
    return None


def _read_span(
    raw: Mapping[str, Any],
    resource: _Level,
    scope: _Level,
    reading: _Reading,
) -> None:
    """Read one span into what is held of it. Everything the span carries that is not kept or
    measured here goes no further than this function."""
    how = reading.how
    trace = _hex_id(_get(raw, "traceId", "trace_id"), 32) or ""
    span_id = _hex_id(_get(raw, "spanId", "span_id"), 16)
    if span_id is None:
        return
    key = (trace, span_id)
    reading.seen.add(key)
    # the values nested too deeply to read, counted apart from the counts that are no number
    deep = [0]
    attrs = _attributes(raw.get("attributes"), deep)
    if attrs.get("logfire.span_type") == "pending_span":
        # a placeholder Logfire writes when a span starts: never a span of the run
        reading.pending.add(key)
        reading.not_read += deep[0]
        return
    start = _nanos(_get(raw, "startTimeUnixNano", "start_time_unix_nano"))
    if start is None:
        reading.no_start.add(key)
        reading.not_read += deep[0]
        return
    # a key counts as carried only on a span of the run: not on a placeholder, nor on a span
    # with no start, both left out above
    for named in how.declared:
        if _lookup(named, attrs, scope.attrs, resource.attrs) is not None:
            reading.carried.add(named)
    if how.episode_key is None:
        for id_key in CONVERSATION_IDS:
            value = _lookup(id_key, attrs, scope.attrs, resource.attrs)
            if value is not None:
                # noted as a digest and compared when the files are read; never written
                said = _spelt(value).encode("utf-8", "surrogatepass")
                reading.ids.setdefault(id_key, {}).setdefault(trace, set()).add(
                    hashlib.sha256(said).digest()
                )
    end = _nanos(_get(raw, "endTimeUnixNano", "end_time_unix_nano"))
    no_end = end is None or end == 0
    backwards = end is not None and end != 0 and end < start
    _deep_texts.clear()
    events = _events(raw, deep)
    missed = [0]
    kept, own_type = _rewritten(_kept(attrs, how.declared, reading.left_out), attrs)
    named_values = {
        name: value
        for name in (*how.declared, VERSION)
        if (value := _lookup(name, attrs, scope.attrs, resource.attrs)) is not None
    }
    service = _service(_service_said(attrs), scope.service, resource.service)
    operation = kept.get("gen_ai.operation.name")
    memory = MEMORY if own_type == _MLFLOW_MEMORY else None
    if operation in MEMORY_OPERATIONS:
        memory = operation
    conventions = 0
    for held in attrs:
        if held.startswith("gen_ai."):
            conventions |= _GEN_AI
        elif held.startswith("openinference."):
            conventions |= _OPENINFERENCE
        elif held.startswith("traceloop.") or held == "llm.request.type":
            conventions |= _TRACELOOP
    kind_words = tuple(
        (name, str(kept[name]))
        for name in _KIND_KEYS
        if isinstance(kept.get(name), str)
    )
    name = str(raw.get("name") or "")
    flags = raw.get("flags")
    step = attrs.get("openinference.span.kind")
    # the name Prove would store the span under: its gen_ai.tool.name where that is not empty
    # (one of only spaces is not), else its own. Whether a span with a handoff's name is a
    # handoff is decided once Prove has read it.
    own_tool = attrs.get("gen_ai.tool.name")
    under = own_tool if isinstance(own_tool, str) and own_tool else name
    handoff_name = _handoff_name(under) if handoff_named(under) else None
    said_tool = _tool_said(attrs, name)
    tool = "tool" if said_tool is None else stored_name(said_tool)
    step_kind = _STEP_KIND.get(step.strip().upper()) if isinstance(step, str) else None
    if step_kind is None and own_type is not None:
        step_kind = _STEP_KIND.get(own_type)
    attempt = attrs.get("poisson_prove.attempt")
    first_chunk = _float(attrs.get("gen_ai.response.time_to_first_chunk"))
    response = attrs.get("gen_ai.response.id")
    if isinstance(response, str) and response and how.evaluation is not None:
        reading.responses.setdefault(response, trace)
    # a name of only spaces carries no name, as a blank one does: stored blank
    shown = stored_name(name) if name.strip() else ""
    span = _Span(
        trace=trace,
        id=span_id,
        parent=_hex_id(_get(raw, "parentSpanId", "parent_span_id", "parent_id"), 16),
        name=shown,
        start=start,
        end=None if no_end or backwards else end,
        status=_status(raw),
        flags=flags if isinstance(flags, int) and not isinstance(flags, bool) else None,
        kept=kept,
        service=reading.services.setdefault(service, service),
        named=named_values,
        tokens=_tokens(attrs, missed),
        cost=_cost(attrs, how.cost_field, missed),
        first_chunk=first_chunk if first_chunk is not None and first_chunk >= 0 else None,
        error_type=_error_type(attrs, events),
        finish=_finish(attrs, events),
        tool=tool,
        attempt=attempt
        if isinstance(attempt, int) and not isinstance(attempt, bool) and attempt >= 1
        else None,
        step_kind=step_kind,
        memory=memory,
        measured=(*_measure_input(attrs, events), *_measure_output(attrs, events)),
        evaluations=_evaluations(trace, attrs, raw, start if no_end or backwards else end or start)
        if how.evaluation is not None
        else (),
        conventions=conventions,
        kind_words=kind_words if len(kind_words) > 1 else (),
        no_end=no_end,
        backwards=backwards,
        not_read=0,
        limit=_says_the_limit(raw),
        handoff_name=handoff_name,
    )
    deep[0] += len(_deep_texts)
    _deep_texts.clear()
    span.not_read = missed[0] + deep[0]
    before = reading.spans.get(key)
    if before is None:
        reading.spans[key] = span
        if deep[0]:
            reading.too_deep[key] = deep[0]
        return
    # a span read twice is one span: the copy with an end, else the one whose kept form sorts
    # first, whatever order the files, lines and spans were read in. What was nested too deeply
    # in the copy let go is counted on its own
    reading.counts["duplicate spans"] += 1
    if _order(span) < _order(before):
        reading.spans[key] = span
        reading.not_read += reading.too_deep.pop(key, 0)
        if deep[0]:
            reading.too_deep[key] = deep[0]
    else:
        reading.not_read += deep[0]


#: What was read of a span beside what is stored of it: every field its stored form lacks.
_READ_BESIDE = (
    "named", "tokens", "cost", "first_chunk", "error_type", "finish", "tool", "attempt",
    "step_kind", "memory", "measured", "evaluations", "conventions", "kind_words", "flags",
    "no_end", "backwards", "not_read", "limit", "handoff_name",
)


def _order(span: _Span) -> tuple[bool, str, str, str]:
    """What the copies of one span are told apart by: what is stored of it, then everything else
    read of it, so that two copies that differ in anything a row is made from have one order. The
    service is last: it decides only between copies that hold the same of everything else."""
    held = {**span.head(), "attributes": _otlp_attributes(span.kept)}
    form = json.dumps(held, sort_keys=True, separators=(",", ":"))
    beside = json.dumps([getattr(span, name) for name in _READ_BESIDE], sort_keys=True)
    return span.end is None, form, beside, json.dumps(span.service)


# ---------- the files ----------

#: The scope and the resource of a span that has neither.
_NOWHERE = _Level({}, {})


def _scope_spans(resource_spans: Mapping[str, Any]) -> Iterable[Mapping[str, Any]]:
    held = _get(resource_spans, "scopeSpans", "scope_spans", "instrumentationLibrarySpans")
    return [item for item in held or () if isinstance(item, Mapping)]


def _read_document(doc: Mapping[str, Any], reading: _Reading) -> int:
    """Read one OTLP document, and say how many spans it held."""
    held = 0
    if otel_files.phoenix(doc) and not any(key in doc for key in otel_files.SPANS):
        for raw in doc.get("data") or ():
            if isinstance(raw, Mapping):
                held += 1
                _read_span(raw, _NOWHERE, _NOWHERE, reading)
    for resource_spans in _get(doc, *otel_files.SPANS) or ():
        if not isinstance(resource_spans, Mapping):
            continue
        held_resource = resource_spans.get("resource")
        deep = [0]
        resource = _level(
            _attributes(held_resource.get("attributes"), deep)
            if isinstance(held_resource, Mapping)
            else {}
        )
        url = _get(resource_spans, "schemaUrl", "schema_url")
        if isinstance(url, str) and url:
            reading.schema_urls.add(_written(url))
        for scope_spans in _scope_spans(resource_spans):
            scope = _get(scope_spans, "scope", "instrumentationLibrary")
            scope = scope if isinstance(scope, Mapping) else {}
            url = _get(scope_spans, "schemaUrl", "schema_url")
            if isinstance(url, str) and url:
                reading.schema_urls.add(_written(url))
            spans = [raw for raw in scope_spans.get("spans") or () if isinstance(raw, Mapping)]
            if spans and not _blank(scope.get("name")):
                reading.scopes.add(_typed(f"{scope['name']} {scope.get('version') or ''}".strip()))
            scope_level = _level(_attributes(scope.get("attributes"), deep))
            for raw in spans:
                held += 1
                _read_span(raw, resource, scope_level, reading)
        reading.not_read += deep[0]
    if reading.how.evaluation is not None:
        _read_log_results(doc, reading)
    return held


def _read_log_results(doc: Mapping[str, Any], reading: _Reading) -> None:
    """The evaluation results among a document's log records: of each, its name, its score,
    its label, its time and the trace it judges. Nothing else of any log record is read."""
    for resource_logs in _get(doc, *otel_files.LOGS) or ():
        if not isinstance(resource_logs, Mapping):
            continue
        for scope_logs in _get(resource_logs, "scopeLogs", "scope_logs") or ():
            if not isinstance(scope_logs, Mapping):
                continue
            for record in _get(scope_logs, "logRecords", "log_records") or ():
                if not isinstance(record, Mapping):
                    continue
                name = _get(record, "eventName", "event_name")
                deep = [0]
                attrs: dict[str, Any] | None = None
                if name is None:
                    attrs = _attributes(record.get("attributes"), deep)
                    name = attrs.get("event.name")
                if name != _EVALUATION:
                    continue
                if attrs is None:
                    attrs = _attributes(record.get("attributes"), deep)
                # an evaluation result is read without a value of it nested too deeply
                reading.not_read += deep[0]
                result = _result(
                    attrs,
                    "gen_ai.evaluation.name",
                    "gen_ai.evaluation.score.value",
                    "gen_ai.evaluation.score.label",
                )
                if result is None:
                    continue
                when = _nanos(_get(record, "timeUnixNano", "time_unix_nano"))
                if not when:
                    when = _nanos(_get(record, "observedTimeUnixNano", "observed_time_unix_nano"))
                trace = _hex_id(_get(record, "traceId", "trace_id"), 32)
                response = attrs.get("gen_ai.response.id")
                if trace is not None:
                    reading.results.append((*result, when or 0, trace))
                elif isinstance(response, str) and response:
                    reading.by_response.append(((*result, when or 0), response))


def _new_reading(how: _How) -> _Reading:
    return _Reading(
        how=how,
        spans={},
        seen=set(),
        counts=Counter(),
        left_out=set(),
        no_start=set(),
        pending=set(),
        results=[],
        responses={},
        by_response=[],
        schema_urls=set(),
        scopes=set(),
        carried=set(),
        ids={},
        services={},
    )


#: The signals a file may hold beside traces, or in their place.
_OTHER_SIGNALS = (("logs", otel_files.LOGS), ("metrics", otel_files.METRICS))


def _read_files(paths: Sequence[Path], how: _How) -> tuple[_Reading, tuple[dict[str, str], ...]]:
    reading = _new_reading(how)
    other: set[str] = set()
    for path in paths:
        if otel_files.form(path) is None:
            raise otel_files.not_read(path)
    for path in paths:
        for doc in otel_files.documents(path):
            if not _read_document(doc, reading):
                reading.counts["log and metric batches skipped"] += 1
                other |= {word for word, keys in _OTHER_SIGNALS if any(k in doc for k in keys)}
    if not reading.seen:
        what = f"OpenTelemetry {' and '.join(sorted(other))} and no span" if other else "no span"
        where = str(paths[0]) if len(paths) == 1 else "the files"
        verb = "holds" if len(paths) == 1 else "hold"
        raise Refusal(f"{where} {verb} {what}; this reader reads traces")
    recorded = tuple({"name": path.name, "sha256": otel_files.sha256(path)} for path in paths)
    for result, response in reading.by_response:
        if response in reading.responses:
            reading.results.append((*result, reading.responses[response]))
    return reading, recorded


# ---------- traces and conversations ----------


@dataclass
class _Trace:
    """One trace's spans in start order, its root if it has one, and its top spans: those
    whose parent is not in the files."""

    id: str
    spans: list[_Span]
    root: _Span | None
    tops: list[_Span]

    @property
    def start(self) -> int:
        return self.root.start if self.root is not None else self.spans[0].start


@dataclass
class _Conversation:
    traces: list[_Trace]
    #: the spans left out because another span of the conversation holds their id
    dropped: int = 0
    #: the value of the key its traces share, as spelt, where a conversation is the traces that
    #: share one; None where it is one trace
    episode: str | None = None

    @property
    def first(self) -> _Trace:
        return self.traces[0]

    @property
    def last(self) -> _Trace:
        return self.traces[-1]

    def agent_last(self, agent: Iterable[_Span]) -> _Trace:
        """The agent's last trace: the last that holds one of ``agent``, the conversation's
        spans that are not a simulated user's. Where every trace is a simulated user's, the
        last trace."""
        own = {span.id for span in agent}
        for trace in reversed(self.traces):
            if any(span.id in own for span in trace.spans):
                return trace
        return self.last

    @property
    def spans(self) -> list[_Span]:
        if len(self.traces) == 1:
            return self.traces[0].spans
        return sorted((s for t in self.traces for s in t.spans), key=lambda s: (s.start, s.id))

    @property
    def own_id(self) -> str:
        """The conversation's id in the files: its trace's id, or the value its traces share."""
        return self.first.id if self.episode is None else self.episode

    @property
    def started_on(self) -> list[_Span]:
        """The spans the conversation started on: its first root, else its first trace's top
        spans, the earliest first."""
        first = self.first
        return [first.root] if first.root is not None else first.tops

    def at_root(self, key: str) -> Any:
        """The value of ``key`` where the conversation started."""
        for span in self.started_on:
            value = span.named.get(key)
            if value is not None:
                return value
        return None

    @property
    def service(self) -> _Service:
        """The conversation's own service: each of its values where the conversation started, as
        ``at_root`` finds it, None for one that is blank there."""
        return tuple(
            next((s.service[at] for s in self.started_on if s.service[at] is not None), None)
            or None
            for at in range(len(SERVICE))
        )


def _looped(spans: Sequence[_Span]) -> set[str]:
    """The ids of the spans of one trace that are their own ancestor: a span that names itself as
    its parent, and those whose parents lead back to them."""
    parents = {span.id: span.parent for span in spans}
    seen: set[str] = set()
    found: set[str] = set()
    for span in spans:
        path: dict[str, None] = {}
        at: str | None = span.id
        while at is not None and at in parents and at not in seen:
            seen.add(at)
            path[at] = None
            at = parents[at]
        if at in path:
            walked = list(path)
            found.update(walked[walked.index(at) :])
    return found


def _loop_said(looped: Mapping[str, int]) -> str:
    """The traces whose spans' parents form a loop, as a line names them."""
    named = list(looped)[:_TRACES_SHOWN]
    more = len(looped) - len(named)
    listed = [*named, f"{more} more"] if more else named
    last = f" and {listed[-1]}" if len(listed) > 1 else ""
    return ("trace " if len(looped) == 1 else "traces ") + ", ".join(
        listed[:-1] if last else listed
    ) + last


def _left_out(reading: _Reading, traces: Sequence[_Trace], key: str) -> str | None:
    """What a refusal says where every span that carries ``key`` was left out: why."""
    if any(key in span.named for trace in traces for span in trace.spans):
        return None
    why_left = [why for why, spans in reading.left.items() if any(key in s.named for s in spans)]
    if not why_left:
        return None
    if why_left == ["several roots"]:
        return f"the traces that carry {key} have several roots and were left out"
    if why_left == ["a loop"]:
        return f"the spans that carry {key} have parents that form a loop and were left out"
    return (
        f"the spans that carry {key} were left out, for a trace with several roots or for "
        "parents that form a loop"
    )


def _traces(reading: _Reading) -> list[_Trace]:
    """The traces that are a conversation, or part of one: each with its root by the rules
    above. A trace with two spans without a parent is left out and counted."""
    counts = reading.counts
    grouped: dict[str, list[_Span]] = {}
    for span in reading.spans.values():
        grouped.setdefault(span.trace, []).append(span)
    out: list[_Trace] = []
    for trace_id in sorted(grouped):
        spans = sorted(grouped[trace_id], key=lambda s: (s.start, s.id))
        looped = _looped(spans)
        if looped:
            reading.looped[trace_id] = len(looped)
            reading.left["a loop"] += [span for span in spans if span.id in looped]
            # Prove keeps no span of a loop, and is never handed these
            counts["spans Prove dropped"] += len(looped)
            spans = [span for span in spans if span.id not in looped]
            if not spans:
                continue
        ids = {span.id for span in spans}
        parentless = [span for span in spans if span.parent is None]
        tops = [span for span in spans if span.parent is not None and span.parent not in ids]
        if len(parentless) > 1:
            counts["several roots"] += 1
            reading.left["several roots"] += spans
            continue
        root: _Span | None = None
        if parentless:
            root = parentless[0]
            counts["orphan spans"] += len(tops)
        else:
            remote = [span for span in tops if span.remote_parent]
            if len(remote) == 1:
                root = remote[0]
                counts["roots with a remote parent"] += 1
            elif (
                not remote
                and len(tops) == 1
                and tops[0].remote_parent is None
                and tops[0].end is not None
            ):
                root = tops[0]
                counts["roots whose parent is not in the files"] += 1
            if root is not None:
                counts["orphan spans"] += len(tops) - 1
        out.append(_Trace(trace_id, spans, root, [*parentless, *tops]))
    return out


def _conversations(traces: Sequence[_Trace], reading: _Reading) -> list[_Conversation]:
    """The conversations, in the order they started and then by trace id, so that the order of
    the files, the lines and the spans never changes which repeat is which."""
    key = reading.how.episode_key
    if key is None:
        found = [_Conversation([trace]) for trace in traces]
    else:
        if key not in reading.carried:
            raise Refusal(
                f"no span of the files carries {key}, so --episode-from attr:{key} finds no "
                "conversation"
            )
        left = _left_out(reading, traces, key)
        if left is not None:
            raise Refusal(f"{left}, so --episode-from attr:{key} finds no conversation")
        by_value: dict[str, list[_Trace]] = {}
        for trace in traces:
            values = {_spelt(s.named[key]) for s in trace.spans if key in s.named}
            if not values:
                reading.counts["no episode"] += 1
            elif len(values) > 1:
                reading.counts["two episodes in one trace"] += 1
            else:
                by_value.setdefault(values.pop(), []).append(trace)
        found = []
        for value, held in by_value.items():
            made = _one_span_an_id(sorted(held, key=lambda t: (t.start, t.id)))
            made.episode = value
            found.append(made)
    return sorted(found, key=lambda c: (c.first.start, c.first.id))


def _one_span_an_id(traces: list[_Trace]) -> _Conversation:
    """The conversation of ``traces``, given in the order they started, with one span an id,
    as the store holds a conversation. Of the spans that share an id the one kept is the one
    Prove would keep of them: the earliest to start, then the one in the earlier trace. Each
    other is left out here and counted, so that every figure of the row and the stored spans
    agree. A trace that loses its root has no root, and one that loses every span is no longer
    a trace of the conversation."""
    if len(traces) < 2:
        return _Conversation(traces)
    holders: dict[str, tuple[int, int]] = {}
    shared = False
    for at, trace in enumerate(traces):
        for span in trace.spans:
            before = holders.get(span.id)
            shared = shared or before is not None
            if before is None or (span.start, at) < before:
                holders[span.id] = (span.start, at)
    if not shared:
        return _Conversation(traces)
    dropped = 0
    left: list[_Trace] = []
    for at, trace in enumerate(traces):
        spans = [span for span in trace.spans if holders[span.id] == (span.start, at)]
        if len(spans) == len(trace.spans):
            left.append(trace)
            continue
        dropped += len(trace.spans) - len(spans)
        if not spans:
            continue
        ids = {span.id for span in spans}
        root = trace.root if trace.root is not None and trace.root.id in ids else None
        tops = [span for span in spans if span.parent is None or span.parent not in ids]
        left.append(_Trace(trace.id, spans, root, tops))
    return _Conversation(sorted(left, key=lambda t: (t.start, t.id)), dropped)


def _version_refusal(ns: argparse.Namespace, versions: Sequence[str]) -> Refusal:
    """The files hold several versions, with the command that imports each. ``ns.reach`` holds
    the words that reach the store to import into, where the read is no import."""
    files = [word(str(f)) for f in ns.files]
    reach = getattr(ns, "reach", None)
    if reach is None:
        reach = [option("--store", str(ns.store))]
    nexts = [
        " ".join(
            [
                "poisson-trace",
                "import",
                TOOL,
                *files,
                *reach,
                "--run NAME",
                *_flags(ns),
                option("--select", f"attr:{VERSION}={version}"),
            ]
        )
        for version in versions
    ]
    listed = ", ".join(versions[:-1]) + " and " + versions[-1]
    return Refusal(
        f"the files hold conversations of {len(versions)} versions of the service "
        f"({VERSION} {listed}); one import is one version, so pick one with --select",
        *nexts,
    )


# ---------- one conversation, one row ----------


def _score_of(how: _How, value: Any, what: str) -> float:
    score = float(value) if _is_number(value) else None
    if score is None and isinstance(value, str):
        score = _finite(value)
    if score is None:
        raise Refusal(
            f"--cut reads {what} as a score, and a value a span holds there is not a number"
        )
    return score


@dataclass
class _Read:
    """What a conversation's spans say once Prove has read them: each span Prove keeps with its
    kind, those of them that are not a simulated user's, the handoffs between agents, the
    leaves, and the model calls."""

    spans: list[_Span]
    kind: dict[str, str]
    index: dict[str, _Span]
    #: the spans that are not a simulated user's, and their leaves: the conversation's steps
    agent: list[_Span]
    leaves: list[_Span]
    handoffs: frozenset[str]
    dropped: int

    def ancestors(self, span: _Span) -> list[_Span]:
        """The span's ancestors in the conversation, the nearest first."""
        out: list[_Span] = []
        at = span.parent
        while at is not None and at in self.index and len(out) < len(self.index):
            out.append(self.index[at])
            at = self.index[at].parent
        return out

    def of_kind(self, kind: str) -> list[_Span]:
        return [span for span in self.spans if self.kind.get(span.id) == kind]

    def agent_of_kind(self, kind: str) -> list[_Span]:
        return [span for span in self.agent if self.kind.get(span.id) == kind]

    def calls(self) -> list[_Span]:
        """The model calls: the ``llm`` spans that are not a simulated user's with no ``llm``
        span under them, in start order."""
        llms = self.agent_of_kind("llm")
        over = {a.id for s in llms for a in self.ancestors(s) if self.kind.get(a.id) == "llm"}
        return [span for span in llms if span.id not in over]

    def holders(self, call: _Span) -> list[_Span]:
        """A model call, then its ``llm`` ancestors, the nearest first: where its figures are."""
        return [call, *[a for a in self.ancestors(call) if self.kind.get(a.id) == "llm"]]


def _read_back(spans: Sequence[_Span]) -> _Read:
    from poisson_trace.kinds import stored_spans

    kept, dropped = stored_spans([span.stored() for span in spans])
    kind = {str(made["span_id"]): str(made["kind"]) for made in kept}
    ours = agent_spans(kept)
    own = {str(made["span_id"]) for made in ours}
    parents = {made.get("parent_id") for made in ours}
    held = [span for span in spans if span.id in kind]
    index = {span.id: span for span in held}
    agent = [span for span in held if span.id in own]
    every = {
        str(made["span_id"])
        for made in kept
        if is_handoff(made, named=index[str(made["span_id"])].handoff_name is not None)
    }
    for span_id in every:
        span = index[span_id]
        span.name = span.handoff_name or HANDOFF
        if span.kept.get("gen_ai.tool.name"):
            # Prove stores the span under this one where it has it
            span.kept["gen_ai.tool.name"] = span.name
    handoffs = frozenset(every & own)
    return _Read(
        held,
        kind,
        index,
        agent,
        [span for span in agent if span.id not in parents],
        handoffs,
        dropped,
    )


def _counts_tokens(span: _Span) -> bool:
    """Whether a span records a count of tokens in, out or in all."""
    tokens = span.tokens
    return tokens is not None and any(tokens[at] is not None for at in (0, 1, 4))


def _usage(read: _Read, roots: Sequence[_Span]) -> tuple[dict[str, Any], dict[str, str]]:
    """Tokens and cost, summed over the model calls, each call's own figures or its nearest
    ``llm`` ancestor's with each ancestor counted once; else the roots' own. A simulated user's
    spans are read for neither: ``roots`` are the roots that are not one. What nothing recorded
    stays None. Tokens in, and tokens out, are known only when every span read for tokens
    recorded them, and the total only when every such span has one, its own or its two sides
    added: a count a span did not record is never read as zero."""
    names = ("input_tokens", "output_tokens", "cached_tokens", "reasoning_tokens", "total_tokens")
    signals: dict[str, Any] = dict.fromkeys(names)
    sources: dict[str, str] = {}
    calls = read.calls()
    taken: set[str] = set()
    held: list[tuple[int | None, ...]] = []
    for call in calls:
        holder = next((s for s in read.holders(call) if _counts_tokens(s)), None)
        if holder is not None and holder.id not in taken and holder.tokens is not None:
            taken.add(holder.id)
            held.append(holder.tokens)
    if held:
        sources["tokens_from"] = "model calls"
    else:
        held = [root.tokens for root in roots if root.tokens is not None and _counts_tokens(root)]
        if held:
            sources["tokens_from"] = "root span"
    if held:
        for at, name in enumerate(names[:2]):
            sides = [tokens[at] for tokens in held]
            if None not in sides:
                signals[name] = sum(n for n in sides if n is not None)
        for at, name in enumerate(names[2:4], 2):
            # cached and reasoning tokens are parts of a side some calls do not break out
            counted = [tokens[at] for tokens in held if tokens[at] is not None]
            if counted:
                signals[name] = sum(n for n in counted if n is not None)
        totals = []
        for tokens in held:
            total = tokens[4]
            if total is None and tokens[0] is not None and tokens[1] is not None:
                total = tokens[0] + tokens[1]
            totals.append(total)
        if all(total is not None for total in totals):
            signals["total_tokens"] = sum(total for total in totals if total is not None)
    costs: list[float] = []
    taken = set()
    for call in calls:
        for holder in read.holders(call):
            if holder.cost is not None:
                if holder.id not in taken:
                    taken.add(holder.id)
                    costs.append(holder.cost)
                break
    signals["cost_usd"] = None
    if costs:
        signals["cost_usd"] = math.fsum(costs)
        sources["cost_from"] = "model calls"
    else:
        own = [root.cost for root in roots if root.cost is not None]
        if own:
            signals["cost_usd"] = math.fsum(own)
            sources["cost_from"] = "root span"
    return signals, sources


def _tool_calls(read: _Read) -> tuple[tuple[ToolCallRecord, ...], int]:
    """The tool calls in start order, and the retries: the ``tool`` spans that are neither a
    simulated user's nor a handoff between agents. A call that follows a failed call of the same
    name made from the same place (its nearest ``agent`` span, else the top of its trace) is the
    next try and one retry; a try number stamped on the span is the one written."""
    calls: list[ToolCallRecord] = []
    last: dict[tuple[str, str | None], tuple[bool, int]] = {}
    retries = 0
    for tool in read.agent_of_kind("tool"):
        if tool.id in read.handoffs:
            continue
        above = read.ancestors(tool)
        place = next((a.id for a in above if read.kind.get(a.id) == "agent"), None)
        if place is None and above:
            place = above[-1].id
        at = (tool.tool, place)
        attempt = 1
        if at in last and last[at][0]:
            attempt = last[at][1] + 1
            retries += 1
        if tool.attempt is not None:
            attempt = tool.attempt
        failed = tool.status == 2
        last[at] = (failed, attempt)
        calls.append(
            ToolCallRecord(
                name=tool.tool,
                status="error" if failed else "ok",
                duration_s=None if tool.end is None else (tool.end - tool.start) / 1e9,
                error_type=tool.error_type if failed else None,
                attempt=attempt,
            )
        )
    return tuple(calls), retries


def _memory_calls(read: _Read) -> tuple[MemoryCallRecord, ...]:
    """The agent's calls to a memory store, in start order, whatever kind Prove gives each: one
    that is a tool call too is in both lists."""
    return tuple(
        MemoryCallRecord(
            operation=span.memory,
            status="error" if span.status == 2 else "ok",
            duration_s=None if span.end is None else (span.end - span.start) / 1e9,
            error_type=span.error_type if span.status == 2 else None,
        )
        for span in read.agent
        if span.memory is not None
    )


def _text(conversation: _Conversation, read: _Read, output: bool) -> _Measure:
    """The conversation's input text as measured (or its output's): its root's, where the root
    is no model call, by ``input.value`` and then by the conventions' message keys; else its
    first model call's (its last, for the output)."""
    at = 3 if output else 0
    trace = conversation.last if output else conversation.first
    root = trace.root
    if root is not None:
        if read.kind.get(root.id) != "llm" and root.measured[at] is not None:
            return root.measured[at]
        if root.measured[at + 1] is not None:
            return root.measured[at + 1]
    llms = read.of_kind("llm")
    if llms:
        return (llms[-1] if output else llms[0]).measured[at + 2]
    return None


def _evaluated(
    conversation: _Conversation, reading: _Reading
) -> list[tuple[str, float | None, str | None, int, str]]:
    """Every evaluation result of the conversation, in time order."""
    traces = {trace.id for trace in conversation.traces}
    found = [result for result in reading.results if result[4] in traces]
    return sorted(found, key=lambda r: (r[3], r[0], r[1] is None, r[1] or 0.0, r[2] or ""))


def _case(conversation: _Conversation, how: _How, measured_in: _Measure) -> str | None:
    """The conversation's case as ``--case-from`` says it, or None when it has none: the one
    case every row shares, the key of its measured input, or the value where it started."""
    if how.case_from == "none":
        return UNPAIRED
    if how.case_from == "input":
        return None if measured_in is None else measured_in[1]
    value = conversation.at_root(how.case_key or "")
    return None if value is None else _own(_spelt(value)) or None


def _row(
    conversation: _Conversation,
    reading: _Reading,
    counts: Counter[str],
    inputs: dict[str, str],
) -> tuple[Row, tuple[bool, bool], _Span | None] | None:
    """The conversation's row; what was found beside it for the classifier: whether the
    agent's turn limit was found, and whether the conversation went on past the error its type
    was read from; and the root it ended on, where it ended. None for a conversation that gives
    no row."""
    how = reading.how
    read = _read_back(conversation.spans)
    # the outcome and the ending are the agent's: a simulated user's trace that errored, or
    # that never ended, says nothing of the conversation
    closing = conversation.agent_last(read.agent).root
    ended = closing is not None and closing.end is not None
    if not ended:
        counts["never ended"] += 1
        if how.outcome_from == "verdicts":
            # a verdict on a case cannot speak for a try that never finished
            return None
    measured_in = _text(conversation, read, output=False)
    # a conversation that never ended gave no answer to measure: its output is not recorded,
    # which is not an empty answer
    measured_out = _text(conversation, read, output=True) if ended else None
    case = _case(conversation, how, measured_in)
    if case is None:
        counts["no case"] += 1
        return None
    if measured_in is not None:
        inputs.setdefault(case, measured_in[1])

    first, last = conversation.first.root, conversation.last.root
    outcome: str | None = None
    reason: str | None = None
    score: float | None = None
    scores: dict[str, float] = {}
    feedback: dict[str, Any] = {}
    lifecycle = False
    if how.evaluation is not None:
        results = _evaluated(conversation, reading)
        for said, number, label, _, _ in results:
            # compared as it is, written as its digest where it cannot be encoded
            name = _written(said)
            if number is not None:
                scores[name] = number
                feedback.pop(name, None)
            elif label is not None and name not in scores:
                feedback[name] = _written(label)
    if not ended and how.outcome_from != "verdicts":
        if how.never_ended == "failed":
            outcome, lifecycle = MISSED, True
        else:
            reason = NEVER_ENDED
    elif how.outcome_from == "status":
        outcome = MISSED if closing is not None and closing.status == 2 else MET
    elif how.outcome_from == "verdicts":
        reason = NO_OUTCOME
    elif how.evaluation is not None:
        named = [r for r in results if r[0] == how.evaluation]
        counts["evaluation results read"] += len(named)
        if not named:
            reason = NO_SCORE
        elif how.cut is not None:
            number = named[-1][1]
            if number is None:
                reason = NO_SCORE
            else:
                outcome, score = how.cut.outcome(number), number
        else:
            label = named[-1][2]
            if label is None:
                reason = NO_SCORE
            else:
                outcome = MISSED if label in how.failed else MET
    else:
        key = how.outcome_key or ""
        carrying = [span for span in read.spans if key in span.named]
        if not carrying:
            reason = NO_OUTCOME
        else:
            value = carrying[-1].named[key]
            if how.cut is None:
                outcome = MISSED if _spelt(value) in how.failed else MET
            else:
                score = _score_of(how, value, how.outcome_from)
                outcome = how.cut.outcome(score)
    result = "pass" if outcome == MET else "fail" if outcome == MISSED else None

    # the roots that are not a simulated user's turn: a conversation the simulated user ended
    # has that turn as its last root, and its tokens, cost and error are not the conversation's
    own = {span.id for span in read.agent}
    roots = [
        trace.root
        for trace in conversation.traces
        if trace.root is not None and trace.root.id in own
    ]
    signals, sources = _usage(read, roots)
    calls, retries = _tool_calls(read)
    model_calls = read.calls()
    # the error's type and the kind of the step that failed: set on a failed conversation only
    error_type = span_kind = None
    # the ending, and the span that ended in error read for the turn limit: the last on the
    # ending, else the first
    ending: set[str] = set()
    if read.leaves:
        ending = {read.leaves[-1].id, *(a.id for a in read.ancestors(read.leaves[-1]))}
    errored = [span for span in read.agent if span.status == 2]
    on_ending = [span for span in errored if span.id in ending]
    chosen = on_ending[-1] if on_ending else errored[0] if errored else None
    limit_found = chosen is not None and chosen.limit
    typed_by: _Span | None = None
    if result == "fail":
        failed_leaves = [leaf for leaf in read.leaves if leaf.status == 2]
        leaf = failed_leaves[-1] if failed_leaves else None
        error_type = roots[-1].error_type if roots else None
        if error_type is not None:
            typed_by = roots[-1]
        if error_type is None and leaf is not None:
            error_type = leaf.error_type
            typed_by = None if error_type is None else leaf
        if error_type is None and leaf is None and chosen is not None:
            # no step failed: the span whose kind is read below, as a run Prove swept is read
            error_type = chosen.error_type
            typed_by = None if error_type is None else chosen
        if error_type is None and model_calls:
            error_type = _FINISH_WORD.get(model_calls[-1].finish or "")
        # the step it failed at: the last step that ended in error, else the span read for the
        # turn limit, whose error is the one read where no step failed
        step = leaf if leaf is not None else chosen
        if lifecycle:
            span_kind = "lifecycle"
        elif step is not None and step.id in read.handoffs:
            span_kind = "agent"
        elif step is not None:
            span_kind = step.step_kind or read.kind.get(step.id)
    # the wall time runs from the first root's start to the last root's end, a simulated
    # user's among them; a conversation that never ended has none, and where its last trace is
    # a simulated user's that never ended, it runs to the latest end of its traces that did
    wall = None
    ends = [
        t.root.end for t in conversation.traces if t.root is not None and t.root.end is not None
    ]
    if ended and first is not None and ends:
        end = last.end if last is not None and last.end is not None else max(ends)
        if end >= first.start:
            wall = (end - first.start) / 1e9
    ttft = None
    if model_calls:
        chunk = next(
            (s.first_chunk for s in read.holders(model_calls[0]) if s.first_chunk is not None), None
        )
        began = min(span.start for span in read.agent)
        if chunk is not None:
            ttft = (model_calls[0].start - began) / 1e9 + chunk
    # a span left out for its id is one the store would have dropped, counted here since Prove
    # was never handed it
    counts["spans Prove dropped"] += read.dropped + conversation.dropped
    recovered = typed_by is not None and typed_by.id not in ending
    service_name, namespace, version, environment = conversation.service
    row = Row(
        case,
        outcome,
        reason,
        score,
        tuple(_Stored(span) for span in conversation.spans),
        dict(sources),
        result=result,
        error_type=error_type,
        error_span_kind=span_kind,
        wall_time_s=wall,
        ttft_s=ttft,
        input_chars=None if measured_in is None else measured_in[0],
        output_chars=None if measured_out is None else measured_out[0],
        steps=len(read.leaves),
        llm_calls=len(model_calls),
        tool_calls=calls,
        retries=retries,
        scores=scores,
        feedback=feedback,
        source_id=source_id(conversation.own_id),
        started_at=_instant(conversation.first.start),
        ended=ended,
        service_name=service_name,
        service_namespace=namespace,
        service_version=version,
        deployment_environment=environment,
        memory_calls=_memory_calls(read),
        **signals,
    )
    return row, (limit_found, recovered), closing if ended else None


# ---------- the read ----------


def _instant(ns_since_epoch: int) -> str:
    seconds, rest = divmod(ns_since_epoch, 1_000_000_000)
    at = datetime.fromtimestamp(seconds, UTC).strftime("%Y-%m-%dT%H:%M:%S")
    return f"{at}.{rest // 1000:06d}Z"


def _file_time(path: Path) -> str:
    try:
        modified = path.stat().st_mtime
    except OSError as e:
        raise Refusal(f"{path} could not be read: {why(e)}") from e
    return datetime.fromtimestamp(modified, UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _disagreeing(spans: Iterable[_Span]) -> int:
    """How many spans carry two conventions whose words give different kinds: each word is
    read by Prove alone, as the one attribute of a span, and the kinds compared."""
    from poisson_trace.kinds import read_back

    known: dict[tuple[str, str], str] = {}
    found = 0
    for span in spans:
        if not span.kind_words:
            continue
        kinds = set()
        for said in span.kind_words:
            if said not in known:
                alone = {
                    "spanId": "0000000000000001",
                    "startTimeUnixNano": 1,
                    "attributes": [{"key": said[0], "value": {"stringValue": said[1]}}],
                }
                known[said] = read_back([alone])[0][0][2]
            if known[said] != "other":
                kinds.add(known[said])
        found += len(kinds) > 1
    return found


def _unused_id(reading: _Reading) -> tuple[str, int, int] | None:
    """Where each trace was read as a conversation and two traces carry the same value of a
    conversation id: the first such key in the order of ``CONVERSATION_IDS``, the traces that
    carry it, and the values it has among them."""
    if reading.how.episode_key is not None:
        return None
    for key in CONVERSATION_IDS:
        traces = reading.ids.get(key, {})
        carrying = Counter(value for values in traces.values() for value in values)
        if any(n > 1 for n in carrying.values()):
            return key, len(traces), len(carrying)
    return None


def _declared(ns: argparse.Namespace) -> _How:
    """How the files are read, once the command line is one the reader takes and no key it
    names holds content."""
    said = usage(ns)
    if said is not None:
        raise Refusal(said)
    how = _how(ns)
    for key in how.declared:
        if holds_content(key):
            raise Refusal(
                f"{key} holds content, which Trace never keeps, so it cannot name a case, a "
                "conversation, an outcome or a selection; --case-from input keys the case on the "
                "input without keeping it"
            )
    return how


def _selected(conversations: Sequence[_Conversation], how: _How) -> list[_Conversation]:
    """The conversations ``--select`` keeps: every one with none given. Refused when it is
    given and keeps none."""
    kept = [
        c
        for c in conversations
        if all(
            (value := c.at_root(name)) is not None and _selects(_spelt(value), wanted)
            for name, wanted in how.selects
        )
    ]
    if how.selects and not kept:
        chosen = " and ".join(f"attr:{name}={wanted}" for name, wanted in how.selects)
        raise Refusal(
            f"no conversation's root holds {chosen}, so --select keeps none of the "
            f"{len(conversations)} read"
        )
    return kept


def read(ns: argparse.Namespace) -> Run:
    how = _declared(ns)
    paths = [Path(str(f)) for f in ns.files]
    reading, recorded = _read_files(paths, how)
    counts = reading.counts
    counts["spans"] = len(reading.seen)
    counts["traces"] = len({trace for trace, _ in reading.seen})
    counts["pending spans"] = len(reading.pending - set(reading.spans))
    counts["spans with no start"] = len(reading.no_start - set(reading.spans) - reading.pending)
    counts["spans with no end"] = sum(1 for s in reading.spans.values() if s.no_end)
    counts["spans with an end before their start"] = sum(
        1 for s in reading.spans.values() if s.backwards
    )
    counts["attribute keys left out"] = len(reading.left_out)
    counts["values not read"] = sum(s.not_read for s in reading.spans.values()) + reading.not_read
    traces = _traces(reading)
    if not traces and reading.looped:
        others = "; the other traces have several roots" if counts["several roots"] else ""
        raise Refusal(
            f"the spans' parents form a loop in {_loop_said(reading.looped)}{others}, so no "
            "conversation can be read and there is no run to write"
        )
    conversations = _conversations(traces, reading)
    counts["conversations"] = len(conversations)
    outcome_key = how.outcome_key
    if outcome_key is not None and outcome_key not in reading.carried:
        raise Refusal(
            f"no span of the files carries {outcome_key}, so --outcome-from attr:{outcome_key} "
            "reads no outcome"
        )
    if outcome_key is not None:
        left = _left_out(reading, traces, outcome_key)
        if left is not None:
            raise Refusal(f"{left}, so --outcome-from attr:{outcome_key} reads no outcome")
    if how.evaluation is not None:
        for span in reading.spans.values():
            reading.results.extend(span.evaluations)
        names = sorted({name for name, *_ in reading.results})
        if how.evaluation not in names:
            listed = [name for name in names if stored_name(name) == name][:_SCOPES_SHOWN]
            they = "the evaluations they hold: " + ", ".join(listed) if listed else "they hold none"
            raise Refusal(
                f"no evaluation in the files is named {how.evaluation}, so --outcome-from "
                f"evaluation:{how.evaluation} reads no outcome; {they}"
            )
    kept = _selected(conversations, how)
    counts["selected"] = len(kept)
    versions = sorted({_own(_spelt(v)) for c in kept if (v := c.at_root(VERSION)) is not None})
    if len(versions) > 1:
        raise _version_refusal(ns, versions)
    inputs: dict[str, str] = {}
    made: list[tuple[_Conversation, Row]] = []
    found: list[tuple[bool, bool]] = []
    ended_roots: list[_Span] = []
    for conversation in kept:
        got = _row(conversation, reading, counts, inputs)
        if got is not None:
            made.append((conversation, got[0]))
            found.append(got[1])
            if got[2] is not None:
                ended_roots.append(got[2])
    if how.case_from == "input" and not made and counts["no case"]:
        raise Refusal(
            "--case-from input needs each conversation's input, and none holds one "
            "(input.value, gen_ai.input.messages, traceloop.entity.input or llm.input_messages, "
            "on its root or its first model call): the instrumentation recorded no content, so "
            "name the case with --case-from attr:KEY"
        )
    rows = tuple(row for _, row in made)
    written = [span for conversation, _ in made for span in conversation.spans]
    counts["spans whose conventions disagree on the kind"] = _disagreeing(written)
    if written:
        started, started_from = _instant(min(span.start for span in written)), "earliest span"
    else:
        started, started_from = _file_time(paths[0]), "file time"
    # what the command line said, with a text that cannot be encoded as its digest
    declared: dict[str, Any] = {
        "episode_from": _said(how.episode_from),
        "case_from": _said(how.case_from),
        "outcome_from": _said(how.outcome_from),
    }
    if how.cut is not None:
        declared["cut"] = how.cut.cut
        declared["side"] = how.cut.side
    if how.failed:
        declared["failed"] = [_written(value) for value in how.failed]
    declared["never_ended"] = how.never_ended
    if ns.select:
        declared["select"] = [_said(str(chosen)) for chosen in ns.select]
    carried = 0
    for span in written:
        carried |= span.conventions
    declared["conventions"] = [name for bit, name in _CONVENTIONS if carried & bit]
    declared["schema_urls"] = sorted(reading.schema_urls)
    scopes = sorted(reading.scopes)
    if len(scopes) > _SCOPES_SHOWN:
        scopes = [*scopes[:_SCOPES_SHOWN], f"and {len(scopes) - _SCOPES_SHOWN} more"]
    declared["scopes"] = scopes
    for span in written:
        span.shed()
    shown = {label: counts[label] for label in COUNTS}
    if how.case_from == "none":
        shown[_ONE_INPUT] = len(rows)
    noted: dict[str, Any] = {
        "no root status": bool(ended_roots) and all(root.status == 0 for root in ended_roots),
        "no text": bool(rows)
        and all(row.input_chars is None and row.output_chars is None for row in rows),
    }
    unused = _unused_id(reading)
    if unused is not None:
        noted["conversation id"] = unused
    if reading.looped:
        noted["loops"] = sum(reading.looped.values()), _loop_said(reading.looped)
    return Run(
        name=ns.run,
        tool=TOOL,
        rows=rows,
        started=started,
        started_from=started_from,
        declared=declared,
        files=recorded,
        counts=shown,
        inputs=inputs,
        noted=noted,
        found=tuple(found),
    )


# ---------- one conversation, with its text ----------

#: Where a tool call's arguments, and its result, are read among its span's attributes: the
#: first that holds a value. Then the span's own first event of the name, under the key.
_ARGUMENTS: tuple[str, ...] = (
    "gen_ai.tool.call.arguments",
    "gen_ai.tool.args",
    "tool_arguments",
    "traceloop.entity.input",
    "mlflow.spanInputs",
    "input.value",
)
_RESULTS: tuple[str, ...] = (
    "gen_ai.tool.call.result",
    "tool_response",
    "traceloop.entity.output",
    "mlflow.spanOutputs",
    "output.value",
)
_ARGUMENTS_EVENT = ("gen_ai.tool.message", "content")
_RESULT_EVENT = ("gen_ai.choice", "message")
#: The whole-request keys: read for turns only when they hold a list of messages with roles, and
#: never printed otherwise, since no part of them says which words the customer wrote.
_REQUESTS: tuple[str, ...] = ("mlflow.spanInputs", "traceloop.entity.input", "input.value")
_DETAILS = "gen_ai.client.inference.operation.details"
_USER_MESSAGE = "gen_ai.user.message"
_PROMPT_ROLE = re.compile(r"gen_ai\.prompt\.(\d+)\.role")
_INPUT_ROLE = re.compile(r"llm\.input_messages\.(\d+)\.message\.role")

#: In place of a value that is there and is not read: one nested past ``_DEPTH``, or text that
#: is not JSON.
_NOT_READ: Any = object()


def _held(items: Any) -> dict[str, Any]:
    """Attributes as plain values, a value nested too deeply to read held as ``_NOT_READ``: it
    is there, so nothing after it is read in its place, and it is not read."""
    out: dict[str, Any] = {}
    if not isinstance(items, (list, tuple)):
        return out
    for item in items:
        if isinstance(item, Mapping) and isinstance(item.get("key"), str):
            try:
                out[item["key"]] = _any_value(item.get("value"))
            except _TooDeep:
                out[item["key"]] = _NOT_READ
    return out


def _json(text: str, *, strict: bool) -> Any:
    """The value JSON text encodes, read to the reader's own depth, counted before it is decoded;
    ``_NOT_READ`` for text that is not JSON or nests deeper. ``strict`` takes no ``NaN`` and no
    ``Infinity``."""
    try:
        return otel_files.loads(text, _DEPTH, constants=not strict)
    except (ValueError, RecursionError):
        return _NOT_READ


def _message_list(value: Any) -> list[Mapping[str, Any]] | None:
    """A value as a list of messages with roles (JSON text, or a structured value), or None when
    it is not one: the next place is then read."""
    if isinstance(value, str):
        value = _json(value, strict=True)
    if value is None or value is _NOT_READ:
        return None
    return conversations.role_messages(value)


def _message_text(value: Any) -> str | None:
    """The text of one ``gen_ai.user.message``: its content as written, or the text of the parts
    of the list (or the JSON text of a list) it is."""
    if isinstance(value, list):
        return conversations.turn(conversations.part_texts(value))
    if not isinstance(value, str):
        return None
    if value.lstrip().startswith("["):
        parts = _json(value, strict=False)
        if isinstance(parts, list):
            return conversations.turn(conversations.part_texts(parts))
    return value if value.strip() else None


def _numbered(attrs: Mapping[str, Any], pattern: re.Pattern[str]) -> list[tuple[int, str]]:
    """The keys the pattern matches whole, each with its number, in the numbers' order."""
    found = []
    for key in attrs:
        matched = pattern.fullmatch(key)
        number = None if matched is None else _whole(matched.group(1))
        if number is not None:
            found.append((number, key))
    return sorted(found)


def _own_lists(
    attrs: Mapping[str, Any], events: Sequence[tuple[str, Mapping[str, Any]]]
) -> list[conversations.Messages] | None:
    """The list of messages a span itself holds, from the first place that holds one, or None:
    ``gen_ai.input.messages``; the entries under ``gen_ai.prompt.N``; its ``gen_ai.user.message``
    events, one message an event; OpenInference's entries under ``llm.input_messages.N``; an
    operation-details event's ``gen_ai.input.messages``."""
    if "gen_ai.input.messages" in attrs:
        held = _message_list(attrs["gen_ai.input.messages"])
        if held is not None:
            return [conversations.user_turns(held)]
    prompts = _numbered(attrs, _PROMPT_ROLE)
    if prompts:
        return [
            conversations.user_turns(
                [
                    {"role": attrs[key], "content": attrs.get(key[: -len("role")] + "content")}
                    for _, key in prompts
                ]
            )
        ]
    said = [event for name, event in events if name == _USER_MESSAGE]
    if said:
        texts = [_message_text(event.get("content")) for event in said]
        return [conversations.Messages(tuple(t for t in texts if t is not None))]
    inputs = _numbered(attrs, _INPUT_ROLE)
    if inputs:
        messages = []
        for _, key in inputs:
            under = key[: -len("role")]
            content = attrs.get(under + "content")
            if not isinstance(content, str):
                parts = _numbered(
                    attrs, re.compile(re.escape(under) + r"contents\.(\d+)\.message_content\.text")
                )
                content = [{"type": "text", "text": attrs[part]} for _, part in parts] or None
            message: dict[str, Any] = {"role": attrs[key], "content": content}
            if any(other.startswith(under + "tool_calls.") for other in attrs):
                message["tool_calls"] = [True]
            messages.append(message)
        return [conversations.user_turns(messages)]
    for name, event in events:
        if name == _DETAILS and "gen_ai.input.messages" in event:
            held = _message_list(event["gen_ai.input.messages"])
            if held is not None:
                return [conversations.user_turns(held)]
    return None


def _request_list(attrs: Mapping[str, Any]) -> conversations.Messages | None:
    """A whole-request key's list of messages with roles, where it holds one."""
    for key in _REQUESTS:
        if key in attrs:
            held = _message_list(attrs[key])
            if held is not None:
                return conversations.user_turns(held)
    return None


def _role_less(attrs: Mapping[str, Any]) -> bool:
    """Whether a root holds a whole-request input that is not empty and was not read as
    messages: one with no roles, which is never printed."""
    for key in _REQUESTS:
        value = attrs.get(key)
        if value is None or value == "" or _message_list(value) is not None:
            continue
        decoded = _json(value, strict=False) if isinstance(value, str) else value
        if decoded == {} or decoded == [] or decoded == {"messages": []}:
            continue
        return True
    return False


def _printed(value: Any) -> Any:
    """A tool call's arguments or result as printed: JSON text of an object or a list as that
    value, any other text as written, a structured value as it is, and None where the span
    holds none or holds one nested too deeply to read."""
    if value is None or value is _NOT_READ:
        return None
    if isinstance(value, str):
        decoded = _json(value, strict=True)
        return decoded if isinstance(decoded, (dict, list)) else value
    return value


def _first(
    attrs: Mapping[str, Any],
    keys: Sequence[str],
    events: Sequence[tuple[str, Mapping[str, Any]]],
    event: tuple[str, str],
) -> Any:
    """The first of the keys the span holds a value under; else what its own first event of the
    name holds under the event's key."""
    for key in keys:
        if attrs.get(key) is not None:
            return attrs[key]
    name, key = event
    for said, held in events:
        if said == name:
            return held.get(key)
    return None


@dataclass
class _SpanText:
    """What is taken of one span of the conversation asked for, and of no other span: the lists
    of messages it holds itself and as a whole request, whether it holds an input with no roles,
    and, of a tool span, its tool's name as written, its arguments and its result."""

    own: list[conversations.Messages] | None = None
    request: conversations.Messages | None = None
    role_less: bool = False
    tool: str | None = None
    arguments: Any = None
    result: Any = None


def _span_text(raw: Mapping[str, Any], turns: bool, tool: bool) -> _SpanText:
    """Read one span of the conversation asked for: its messages where it is read for turns,
    its tool's text where it is a tool call. Everything else it carries goes no further."""
    attrs = _held(raw.get("attributes"))
    events = _events(raw, [0])
    text = _SpanText()
    if turns:
        text.own = _own_lists(attrs, events)
        text.request = _request_list(attrs)
        text.role_less = _role_less(attrs)
    if tool:
        text.tool = _tool_said(attrs, str(raw.get("name") or ""))
        text.arguments = _printed(_first(attrs, _ARGUMENTS, events, _ARGUMENTS_EVENT))
        text.result = _printed(_first(attrs, _RESULTS, events, _RESULT_EVENT))
    return text


#: A log record read for turns: where it sorts (its time, its file's digest, its place in the
#: file), and the list of messages an operation-details record holds, or the text of the one
#: message a ``gen_ai.user.message`` record holds.
_Record = tuple[tuple[int, str, int], conversations.Messages | None, str | None]


def _record_text(
    record: Mapping[str, Any],
) -> tuple[conversations.Messages | None, str | None] | None:
    """What a log record gives for turns, or None when it is neither kind of record read."""
    attrs = _held(record.get("attributes"))
    name = _get(record, "eventName", "event_name")
    if not isinstance(name, str) or not name:
        name = attrs.get("event.name")
    if name == _DETAILS:
        held = _message_list(attrs.get("gen_ai.input.messages"))
        return None if held is None else (conversations.user_turns(held), None)
    if name != _USER_MESSAGE:
        return None
    try:
        body = _any_value(record.get("body"))
    except _TooDeep:
        body = None
    said = None
    if isinstance(body, Mapping) and "content" in body:
        said = _message_text(body.get("content"))
    elif isinstance(body, (str, list)):
        said = _message_text(body)
    if said is None and "content" in attrs:
        said = _message_text(attrs.get("content"))
    return None, said


def _read_text(
    paths: Sequence[Path],
    how: _How,
    turns: Collection[tuple[str, str]],
    tools: Collection[tuple[str, str]],
) -> tuple[dict[tuple[str, str], _SpanText], dict[tuple[str, str], list[_Record]]]:
    """Read the files again and take text from the spans named, and from the log records of the
    spans read for turns, alone. A span of any other conversation is passed over on its ids:
    nothing else of it is looked at. The files are read in the order of their digests, so the
    order they were given in changes nothing. Of the copies of one span, the one whose text is
    taken is the one the reader keeps."""
    wanted = {*turns, *tools}
    texts: dict[tuple[str, str], _SpanText] = {}
    records: dict[tuple[str, str], list[_Record]] = {}
    again = _new_reading(how)

    def take(raw: Mapping[str, Any], resource: Any, scope: Any) -> None:
        trace = _hex_id(_get(raw, "traceId", "trace_id"), 32) or ""
        span_id = _hex_id(_get(raw, "spanId", "span_id"), 16)
        if span_id is None or (trace, span_id) not in wanted:
            return
        key = (trace, span_id)
        before = again.spans.get(key)
        where = _level(_resource_attributes(resource)), _level(_scope_attributes(scope))
        _read_span(raw, *where, again)
        kept = again.spans.get(key)
        if kept is not None and kept is not before:
            texts[key] = _span_text(raw, key in turns, key in tools)

    digests = {path: otel_files.sha256(path) for path in paths}
    for path in sorted(paths, key=lambda p: (digests[p], str(p))):
        place = 0
        for doc in otel_files.documents(path):
            if otel_files.phoenix(doc) and not any(key in doc for key in otel_files.SPANS):
                for raw in doc.get("data") or ():
                    if isinstance(raw, Mapping):
                        take(raw, None, None)
            for resource_spans in _get(doc, *otel_files.SPANS) or ():
                if not isinstance(resource_spans, Mapping):
                    continue
                for scope_spans in _scope_spans(resource_spans):
                    scope = _get(scope_spans, "scope", "instrumentationLibrary")
                    for raw in scope_spans.get("spans") or ():
                        if isinstance(raw, Mapping):
                            take(raw, resource_spans.get("resource"), scope)
            for resource_logs in _get(doc, *otel_files.LOGS) or ():
                if not isinstance(resource_logs, Mapping):
                    continue
                for scope_logs in _get(resource_logs, "scopeLogs", "scope_logs") or ():
                    if not isinstance(scope_logs, Mapping):
                        continue
                    for record in _get(scope_logs, "logRecords", "log_records") or ():
                        at, place = place, place + 1
                        if not isinstance(record, Mapping):
                            continue
                        trace = _hex_id(_get(record, "traceId", "trace_id"), 32)
                        span_id = _hex_id(_get(record, "spanId", "span_id"), 16)
                        if trace is None or span_id is None or (trace, span_id) not in turns:
                            continue
                        found = _record_text(record)
                        if found is None:
                            continue
                        when = _nanos(_get(record, "timeUnixNano", "time_unix_nano"))
                        if not when:
                            when = _nanos(
                                _get(record, "observedTimeUnixNano", "observed_time_unix_nano")
                            )
                        records.setdefault((trace, span_id), []).append(
                            ((when or 0, digests[path], at), *found)
                        )
    return texts, records


def _resource_attributes(resource: Any) -> dict[str, Any]:
    return _attributes(resource.get("attributes"), [0]) if isinstance(resource, Mapping) else {}


def _scope_attributes(scope: Any) -> dict[str, Any]:
    return _attributes(scope.get("attributes"), [0]) if isinstance(scope, Mapping) else {}


def _lists(
    span: _Span,
    texts: Mapping[tuple[str, str], _SpanText],
    records: Mapping[tuple[str, str], list[_Record]],
) -> list[conversations.Messages]:
    """The lists of messages of one span read for turns, from the first place that holds one:
    the span itself; its operation-details log records, each a list of its own, in the records'
    order; its ``gen_ai.user.message`` log records, one message a record; a whole-request key
    that holds messages with roles."""
    text = texts.get(span.key)
    if text is None:
        return []
    if text.own is not None:
        return text.own
    mine = sorted(records.get(span.key, ()), key=lambda record: record[0])
    details = [held for _, held, _ in mine if held is not None]
    if details:
        return details
    said = [words for _, held, words in mine if held is None]
    if said:
        return [conversations.Messages(tuple(words for words in said if words is not None))]
    return [] if text.request is None else [text.request]


def conversation(ns: argparse.Namespace, asked: str) -> conversations.Read:
    """The conversation whose id in the files, as it is written, is ``asked``: its case, its
    customer's turns, its tool calls and whether it ended. ``conversation.NoSuch`` with the
    count of conversations read when the files hold none of that id, ``conversation.Several``
    when it could mean two.

    The files are read as the import reads them, up to the list of conversations ``--select``
    keeps, with no text kept; what the import refuses after that (an outcome, a score, two
    versions of the service, a case) is not asked. They are then read again for the text of
    that conversation's spans alone.

    Turns are read from each trace's root and its model calls that are not a simulated user's,
    in the roles' own word: only a message whose role is ``user`` is a turn. Tool calls are the
    row's: the ``tool`` spans that are neither a simulated user's nor a handoff between agents,
    in start order."""
    how = _declared(ns)
    paths = [Path(str(f)) for f in ns.files]
    reading, _ = _read_files(paths, how)
    kept = _selected(_conversations(_traces(reading), reading), how)
    held = kept[conversations.the_one([c.own_id for c in kept], asked)]
    read = _read_back(held.spans)
    closing = held.agent_last(read.agent).root
    ended = closing is not None and closing.end is not None
    case = None
    if ended or how.outcome_from != "verdicts":
        # the import leaves out a conversation that never ended where a verdicts file says
        # the outcomes: it writes no case for it
        case = _case(held, how, _text(held, read, output=False))
    own = {span.id for span in read.agent}
    calls = [span for span in read.agent_of_kind("tool") if span.id not in read.handoffs]
    roots = [t.root for t in held.traces if t.root is not None and t.root.id in own]
    models = {span.id for span in read.agent_of_kind("llm")}
    asked_for_turns = {span.key for span in held.spans if span.id in models}
    asked_for_turns |= {root.key for root in roots}
    texts, records = _read_text(paths, how, asked_for_turns, {span.key for span in calls})

    turns: list[str] = []
    left_out = 0
    names_tools = False
    for trace in held.traces:
        lists: list[conversations.Messages] = []
        root = trace.root if trace.root is not None and trace.root.id in own else None
        root_first = False
        if root is not None:
            lists += _lists(root, texts, records)
            root_first = bool(lists)
        for span in trace.spans:
            if span.id in models and span is not root:
                lists += _lists(span, texts, records)
        names_tools = names_tools or any(found.names_tools for found in lists)
        joined, left = conversations.within([found.turns for found in lists], root_first)
        left_out += left
        turns = conversations.across(turns, joined) if turns else joined
    printed = []
    for span in calls:
        text = texts.get(span.key) or _SpanText()
        printed.append(
            conversations.Call(
                name=text.tool or "tool",
                arguments=text.arguments,
                result=text.result,
                status="error" if span.status == 2 else "ok",
                at=_instant(span.start),
            )
        )
    return conversations.Read(
        id=asked,
        case=case,
        turns=tuple(turns),
        calls=tuple(printed),
        ended=ended,
        setting=conversations.SETTING_OTEL,
        left_out=left_out,
        names_tools=names_tools,
        role_less=any(root.key in texts and texts[root.key].role_less for root in roots),
    )


# ---------- the detector ----------

_SPANS_KEY = re.compile(rb'(?<!\\)"(?:resourceSpans|resource_spans)"\s*:')
_LOGS_KEY = re.compile(rb'(?<!\\)"(?:resourceLogs|resource_logs)"\s*:')
_PHOENIX_HEAD = re.compile(rb'^\s*\{\s*"data"\s*:\s*\[\s*\{')


def looks_like(path: Path | str) -> str | None:
    """One line describing ``path`` when it is a file this reader reads, else None; it never
    raises. A text file is told by its first 64 KB, after gzip: a key of OTLP's traces or logs,
    or the head of Phoenix's span export. A protobuf or Zstandard file is told by its name, so
    that a folder holding one is not passed over in an install without the extra."""
    try:
        found = Path(path)
        if not found.is_file():
            return None
        told = otel_files.form(found)
        if told is None:
            return None
        if told.kind == "binary":
            # told by its name, but for a file that is plainly text: a .proto schema is not a
            # file of traces
            return None if _plain_text(found, told) else PROTOBUF_SAID
        if told.packing == "zst":
            return JSON_LINES_SAID if told.extension == ".jsonl" else JSON_SAID
        head = otel_files.head(found)
        if not head:
            return None
        spans = _SPANS_KEY.search(head)
        if spans is not None:
            first = head.lstrip().split(b"\n", 1)[0]
            return (
                JSON_LINES_SAID
                if _SPANS_KEY.search(first) or _LOGS_KEY.search(first)
                else JSON_SAID
            )
        if _LOGS_KEY.search(head):
            return LOGS_SAID
        if _PHOENIX_HEAD.match(head) and b'"trace_id"' in head and b'"span_id"' in head:
            return PHOENIX_SAID
        return None
    except Exception:
        return None


def _plain_text(path: Path, told: otel_files.Form) -> bool:
    """Whether a file named as protobuf opens as plain text, which no OTLP protobuf does."""
    if told.packing is not None:
        return False
    with open(path, "rb") as f:
        opening = f.read(512)
    text = bytes(range(32, 127)) + b"\t\n\r"
    return bool(opening) and not opening.translate(None, text)


def carries_conversation_ids(path: Path | str) -> bool:
    """Whether a span of the file carries one of the attributes a conversation's id travels in,
    itself or on its scope or resource, so that one trace may not be one conversation. An id
    that is empty or has no value is none. A file that cannot be read carries none. It never
    raises."""

    def holds(carrier: Any) -> bool:
        items = carrier.get("attributes") if isinstance(carrier, Mapping) else None
        ids = [
            item
            for item in (items if isinstance(items, list) else ())
            if isinstance(item, Mapping) and item.get("key") in CONVERSATION_IDS
        ]
        held = _attributes(ids, [0])
        return any(_lookup(key, held) is not None for key in held)

    try:
        for doc in otel_files.documents(Path(path)):
            # each group of spans, and what stands above it
            groups: list[tuple[Any, ...]] = []
            if otel_files.phoenix(doc):
                groups.append((doc.get("data") or (),))
            for resource_spans in _get(doc, *otel_files.SPANS) or ():
                if isinstance(resource_spans, Mapping):
                    groups += [
                        (
                            scope_spans.get("spans") or (),
                            _get(scope_spans, "scope", "instrumentationLibrary"),
                            resource_spans.get("resource"),
                        )
                        for scope_spans in _scope_spans(resource_spans)
                    ]
            for spans, *above in groups:
                if any(isinstance(raw, Mapping) for raw in spans) and any(map(holds, above)):
                    return True
                if any(map(holds, spans)):
                    return True
        return False
    except Exception:
        return False
