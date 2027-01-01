# OpenTelemetry

Your agent already writes OpenTelemetry traces, under OpenTelemetry's GenAI semantic
conventions or under OpenInference. You ran two versions of it on the same inputs. This page
shows how to read both sets of traces into Poisson Trace, ask whether the change made the agent
fail less, and see at which step the failing conversations stop.

Poisson Trace reads trace files you already have. It runs no agent and calls no model, and it
keeps no prompt, message, tool argument, tool result or error text.

## Install

<!-- skip reason="installs from the package index, which the docs check does not reach" -->
```
pip install poisson-trace
```

That reads OTLP JSON and JSON Lines, plain or under gzip. A Collector's protobuf files and its
Zstandard-compressed files need two more packages, which the `otel` extra brings: the next
section has its line.

Tested on traces written by arize-phoenix 22.1.0 with openinference-instrumentation-openai
0.1.77, opentelemetry-instrumentation-openai-v2 2.4b0 and
opentelemetry-instrumentation-genai-openai 1.3b0, logfire 6.1.0 with pydantic-ai-slim 2.77.0,
traceloop-sdk 0.63.1 and 0.47.5, openlit 1.45.0, mlflow-tracing 3.18.0, crewai 1.15.47 with
openinference-instrumentation-crewai 1.1.30, agent-framework-core 1.26.0 and strands-agents
1.68.0, through opentelemetry-sdk 1.45.2, opentelemetry-exporter-otlp-json-file 0.66b2 and the
OpenTelemetry Collector (otelcol-contrib) 0.166.0.

Both conventions are still at Development stability, which means their attribute names can
change: the GenAI semantic conventions (these traces name schema 1.37.0, and the conventions'
own first release is 0.1.0) and OpenInference's (its Python package is 0.1.47). A later version
is read by the attribute names this page gives.

## Get your traces into a file

Poisson Trace reads files. It does not listen on a port, and it does not ask any service for
your traces. There are two usual ways to get a file.

**From a Collector.** The OpenTelemetry Collector's `file` exporter writes every batch it
receives as one line of OTLP JSON:

```yaml
exporters:
  file:
    path: ./traces/old.jsonl
service:
  pipelines:
    traces:
      receivers: [otlp]
      exporters: [file]
```

- `format: proto` writes OTLP protobuf instead, and `compression: zstd` compresses what is
  written. Both are read, with the `otel` extra, which is installed with the line under this
  list.
- `rotation` starts a new file when one is full. Give the folder in place of the files: its
  files are read together as one run, so a trace split across two files is whole.
- An exporter that serves a logs pipeline too writes log records into the same file. They are
  skipped and counted.

<!-- skip reason="installs from the package index, which the docs check does not reach" -->
```
pip install 'poisson-trace[otel]'
```

**From the SDK.** The Python SDK writes the same JSON Lines with no Collector: install
`opentelemetry-exporter-otlp-json-file` and set `OTEL_TRACES_EXPORTER=otlp_json_file`, or add
its `FileSpanExporter` to your tracer provider.

**Content.** Whether your spans carry the prompts and answers is your instrumentation's
setting. OpenTelemetry's own GenAI instrumentations leave them out unless
`OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT=true` is set; OpenInference, OpenLLMetry
and OpenLIT record them unless told not to. Poisson Trace never keeps that text. It needs it
for two things only: the lengths of a conversation's input and output, in characters, and
`--case-from input`, which pairs two versions' conversations by a short key made from the
input. With no content in the files the lengths are not recorded, `--case-from input` is
refused, and everything else on this page reads the same.

## What you declare

A trace says what happened, in order. It does not say which input a conversation was run on,
or whether the agent did its task. So an import takes three answers from you, and has no
default for any of them.

- **What one conversation is**, `--episode-from`. `trace`: the spans of one trace. `attr:KEY`:
  the spans of every trace that carries the same value of an attribute, for a chat of several
  turns that is one trace a turn, such as `attr:gen_ai.conversation.id` or `attr:session.id`.
- **What identifies its case**, `--case-from`. A case is the input a conversation was run on;
  it is what pairs a conversation of the old version with the same input in the new one.
  `attr:KEY`: an attribute on the conversation's root span, such as a case id your test
  harness sets. `input`: a short key made from the input's text, never the text. `none`: every
  conversation is read as one input, which is right only if both versions saw the same mix of
  inputs.
- **What says it failed**, `--outcome-from`. `status`: its root span ended in error; in a
  conversation of several traces, the root span of the agent's last trace, which is the last
  trace that is not a simulated user's. `attr:KEY`:
  an attribute, with `--failed VALUE` for a value that means failed, or `--cut X --below` (or
  `--above`) for a score. `evaluation:NAME`: an evaluation result of that name, read the same
  two ways. `verdicts`: nothing in the trace; the outcomes come from the file you give with
  `--verdicts`, one outcome a case.

`attr:KEY` is looked for on a span, then on its instrumentation scope, then on its resource,
so `attr:service.version` reads what you set in `OTEL_RESOURCE_ATTRIBUTES`. A key that holds a
prompt or a message, such as `input.value`, cannot be named.

Two more things are yours to say when they apply.

- **A conversation that never ended**, `--never-ended`. A conversation's root is its one span
  with no parent. When the root is not in the files, or has no end, the process was stopped,
  or a Collector dropped the span, or the file was cut short: OpenTelemetry cannot say which.
  By default such a conversation has no outcome, is counted, and is left out of every
  comparison. `--never-ended failed` counts it as a failure, which is right when your own run
  was the only thing that could have stopped it. In a conversation of several traces the
  ending is read from the agent's last trace, as `status` is: a simulated user's trace that
  never ended does not leave the conversation unended, and one that ended does not end it.
- **Which version**, `--select attr:KEY=VALUE`. One import is one version of your agent. When
  the files hold two values of `service.version`, the import stops and prints the command for
  each: `--select attr:service.version=1.4.0` keeps the conversations whose root holds it. A
  value that is not printable, is longer than 80 characters or is itself in that form is
  printed as its digest, `sha256:` and 16 hex digits, and `--select` takes that digest in place
  of the value.

## Files with no conversation id

Many instrumentations write one trace a turn and no id that ties the turns of a chat
together. Trace joins nothing by guesswork: not by time, not by service, not by the order of
the spans.

- **`--episode-from trace` gives one row a trace.** A chat of several turns is then several
  rows, one a turn, and `--outcome-from status` passes or fails each turn on its own.
- **Set an id, and name it.** Put one value on every span of a conversation, under
  `gen_ai.conversation.id`, `session.id` or a key of your own, and import with
  `--episode-from attr:KEY`.
- **The import says when an id was there.** With `--episode-from trace`, when two or more
  traces carry the same value of `gen_ai.conversation.id`, `session.id`, `gen_ai.session.id`
  or `traceloop.association.properties.session_id`, on a span, its scope or its resource, the
  summary's "Before you act on this"
  names the key, how many traces carry it, how many values it has among them, and the flag
  that reads the traces that share a value as one conversation. The import still writes one
  row a trace. The id is compared while the files are read and is not kept.
- **An id must be unique across runs.** Every trace that carries one value is one
  conversation. If two runs of your test harness reuse an id, their conversations are joined,
  and Trace cannot tell that from one long conversation: import one run's files at a time, or
  make the id unique to the run.
- **`status` sees only what the instrumentation marked.** A span's status is an error when
  the code raised one. An agent that broke a policy, or gave a wrong answer, with no error
  has no errored span, so by `status` it passed: read the outcome from an attribute, an
  evaluation or a verdicts file.

## Import and compare

One import is one version. Each import writes one new run into a store, a folder in Prove's
format; `poisson-trace fix-check` then compares the two runs.

<!-- skip reason="the form of the command: the words in capitals are yours to fill in" -->
```
poisson-trace import otel ( FILE [FILE ...] | FOLDER ) --store ROOT --run NAME
        --episode-from ( trace | attr:KEY )
        --case-from    ( attr:KEY | input | none )
        --outcome-from ( status | attr:KEY | evaluation:NAME | verdicts )
        [--failed VALUE ...] [--cut X ( --below | --above )]
        [--never-ended ( no-outcome | failed )]
        [--select attr:KEY=VALUE ...]
        [--started ISO-8601] [--verdicts FILE] [--json]
```

- **Files.** `.json`, `.jsonl`, `.pb`, `.binpb` and `.proto`, each also as `.gz` or `.zst`.
  JSON Lines and protobuf streams are read a record at a time. One JSON document is read
  whole, and one of more than 256 MB is refused: write JSON Lines instead. A line of JSON
  Lines is held to the same 256 MB, in a file and in a Collector's compressed batch; the line
  ending is not counted. Phoenix's span export is read too. Batches of logs or metrics beside
  the traces are skipped and counted. A file that is not OpenTelemetry's refuses the import by
  its name, in a folder too, and so do files that hold no span between them.
- **Conversations.** One row a conversation. Repeats of a case are numbered in the order their
  root spans started. A trace with two spans that have no parent is left out and counted,
  since Trace cannot tell which one the conversation is. Spans whose parents form a loop, such
  as one that names itself as its parent, are left out too, and the summary says how many and in
  which traces. Where only what was left out carries the key you named, the import is refused and
  says so.
- **A simulated user's turns.** Where a simulated user plays the customer, its turns are not
  the agent's work. A span named `simulated_user.turn` that carries `poisson.simulated_user`
  with the boolean value true is such a turn; `demo.simulated_user` is the older name of the
  attribute and is still read. The turn and every span under it are left out of the
  conversation's steps, model calls, tool calls, tokens and cost, and their errors are not the
  conversation's. Any other value of the attribute (the text `"true"`, a number) is not the
  mark, and neither is the attribute on a span of another name. The case, an outcome read
  from an attribute, evaluation results and the wall time are still read from every span, so
  a conversation whose last word was the simulated user's is still scored. An outcome read
  from `status`, and whether the conversation ended, are read from the agent's last trace: a
  simulated user's turn that ended in error does not fail the conversation. A conversation
  whose every trace is a simulated user's is read from its last trace.
- **Kinds of step.** Each span is a model call, a tool call, a retrieval, an agent step, a
  database call, an HTTP call or other, by its `gen_ai.operation.name`, then its
  `openinference.span.kind`, then its `traceloop.span.kind`. A step is a span with no span
  under it; an agent span that wraps model and tool calls is not a step. An HTTP call is
  told by `http.request.method`, or by its older name `http.method`; the address it called
  is read from `url.full`, or the older `http.url`, and only its scheme, host and port are
  kept.
- **Tokens.** Summed over the model calls, from `gen_ai.usage.input_tokens` and
  `gen_ai.usage.output_tokens`, their older names, or OpenInference's `llm.token_count.*`.
  A model call is a model-call span with no model-call span under it: where a framework's
  model-call span wraps the client library's own, the pair is one call with one set of
  counts, the inner span's, else the outer's. Counts an agent span repeats for its whole run
  are not added again. With no call carrying counts, the root span's own are read. A call
  that records only a total, such as `llm.token_count.total` or
  `gen_ai.usage.total_tokens`, adds its total. Tokens in, and tokens out, are known only
  when every call that recorded counts recorded them, and the total only when every such
  call has one, its own or its two sides added: a call that recorded tokens in and no tokens
  out leaves the conversation's tokens out and its total not recorded. A call that recorded
  no count at all, such as one refused before the model answered, is left out of the sums.
  A run Prove swept from the same spans reads the same tokens and model calls. Reasoning
  tokens are read from a model call's
  `gen_ai.usage.reasoning.output_tokens`, its older names, OpenInference's
  `llm.token_count.completion_details.reasoning` or OpenLLMetry's
  `llm.usage.reasoning_tokens`. A total over an agent's whole run, such as the
  `gen_ai.aggregated_usage.details.reasoning_tokens` Logfire writes on the agent span, is not
  a count on a call and is not read.
- **Cost.** Read only where a span records one, in US dollars: `llm.cost.total`,
  `gen_ai.usage.cost`, `operation.cost`, `gen_ai.usage.cost.amount` or
  `gen_ai.cost.total_cost`. Trace never turns tokens into dollars, and the conventions
  themselves define no cost attribute, so most traces record none.
- **Tool calls.** The tool spans in the order they started, each with its name, whether it
  failed, how long it took and its error's type. A call that follows a failed call of the same
  tool by the same agent is counted as a retry. A handoff between agents is a step and not a
  tool call: a tool span, whose `openinference.span.kind` is `TOOL` or whose
  `gen_ai.operation.name` is `execute_tool` (either or both, in any case, with spaces at either
  end dropped), with no `tool.name`, named `handoff` or `handoff to <Agent>`; where it has a
  `gen_ai.tool.name`, that is its name. That is what
  `openinference-instrumentation-openai-agents` 2.5.0 writes, the version tested; a later
  version that names the span another way is read as a tool call again. A run Prove captured
  reads the same span by the same rule. It is stored under its own name, as Prove stores it,
  with the agent's name as every other name is stored: as written up to two words, else as its
  digest. `where` and `compare` label it `handoff`, and where it is the step
  that failed, the failure is one in an agent step. A handoff here is one agent passing the
  conversation to another; it has nothing to do with the `poisson-trace handover` command.
- **Step names.** `where --by step` labels a step by the nearest name at or above its span,
  the first of: a step name (`graph.node.name` or `poisson_prove.step_name`), a tool's name
  (its `gen_ai.tool.name`, else its `tool.name`, else its own: the order its tool call is
  named in), `graph.node.id`,
  `gen_ai.agent.name`, `agent.name`. A tool call takes its tool's name; a model call or a
  handoff takes its agent's. A name that is empty or only spaces names nothing, and the next
  is taken: a tool call none of whose names says anything is `tool`, and a step with no name at
  or above it is `unnamed`. A tool span whose `gen_ai.tool.name` is only spaces is stored under
  no name, so its own name is not taken. A run Prove swept is read by the same rule. On import
  a name of three or more words is stored as a digest and printed as that digest, where a run
  Prove swept prints the name as written.
- **Errors.** Set only on a conversation that failed, and read only from the spans that are not
  a simulated user's: the `error.type` of the last root span among them, else the type of its
  `exception` event, else the same of the last step that failed; where no step failed, of the
  span whose kind is read, below. An `error.type` that is empty
  or only spaces names none. Never a message or a stack trace. A conversation that failed with
  no error type takes one from its last model call's finish reason: `content_filter`, or
  `max_tokens` where the reason is `length`. The kind of the step that failed, which a
  `when_span_kind` rule reads, is that of the last step that failed; where no step failed, it
  is that of the last span that ended in error on the conversation's ending (its last step and
  the spans above it), else of the first that did, such as `agent` where only the root agent
  span ended in error. A run Prove swept is read by the same rule. The status message of a span
  that ended in error is read for one thing, whether it says the agent reached its own turn
  limit, and is never kept.
- **Times.** A conversation's wall time is its root span's end minus its start, in seconds.
  In a conversation of several traces it runs from its first root span's start to its last
  root span's end, a simulated user's among them. A conversation that never ended has no wall
  time. Where its last trace is a simulated user's turn that never ended, it runs to the
  latest end of its traces that did.
  Time to first token is read from `gen_ai.response.time_to_first_chunk` alone.
  `gen_ai.server.time_to_first_token` is not read, since tools write it in different units,
  so rows from Strands and from OpenLIT have no time to first token.
- **What is kept of a span.** A fixed list: what it is, its model, tool and agent names, its
  token and cost numbers, its finish reason, its error's type, the mark of a simulated user's
  turn, the service it ran in (`service.name`, `service.namespace`, `service.version` and
  `deployment.environment.name`), and the attributes you named with `attr:KEY`. Every other
  attribute is dropped, whatever tool wrote it, and the summary counts the keys left out. No
  other attribute of a resource or a scope is kept. A name of more than two words or 80
  characters is stored as a digest, since some frameworks put a person's words in a span's name.
- **The service each call ran in.** Each of the four is looked for on the span, then on its
  instrumentation scope, then on its resource, and the stored span holds the one found. The
  row holds the four of the conversation's own service, as `service_name`,
  `service_namespace`, `service_version` and `deployment_environment`: the values where the
  conversation started, on its first root span, else on the earliest top span that holds each.
  A tool that ran in another service has that service on its own span. One import is still one
  version: the versions of the conversations' roots are compared, not those of the spans under
  them. The environment is stored as `deployment.environment.name`; the older
  `deployment.environment` is read where no level holds the newer, and is stored under its own
  name as well only when you name it with `attr:KEY`. A value is written whole when it is
  printable, at most 80 characters and has no space at either end, else as `sha256:` and 16 hex
  digits. A value of only spaces is written as none. A version with a space at an end is
  such a digest on the row, where `--select attr:service.version=VALUE` takes it as it was
  written.
- **Memory calls.** The row lists the conversation's calls to a memory store as `memory_calls`,
  in the order they started, each with its operation, whether it failed, how long it took and
  its error's type. A span is one when its `gen_ai.operation.name` is `search_memory`,
  `create_memory`, `update_memory`, `upsert_memory`, `delete_memory`, `create_memory_store` or
  `delete_memory_store`, or when its MLflow span type is `MEMORY`, whose operation is written
  `memory`. A retrieval is not one, and neither is a tool whose name says memory. An empty list
  means no span was marked as a memory call, not that the agent has no memory: OpenInference and
  OpenLLMetry have no such mark. The kind of the step does not change, so `where` and `compare`
  print what they did. The store's id, the query and the records are not kept.
- **Input that cannot be taken as written.** The import reads it by a rule or refuses the
  file; it does not stop in a traceback. A text that is not valid Unicode (it holds half of
  a surrogate pair) is compared as it is and stored as a digest; a URL with such a host is
  not kept. A number written in more than 4,300 digits is no number: a time is no time, a
  status code is unset. A whole number too large to be a floating-point number, above about
  `1.8e308`, is no number either: a token count, a cost, a score or a time to first
  token of that size is not read. An attribute value nested more than 64 levels deep is not
  read, and JSON text inside an attribute is read to the same 64 levels: its arrays and objects
  are counted before it is decoded, so text nested deeper is read as text that is not JSON on
  every Python. A line or a document of the file is read to 512 levels of arrays and objects,
  counted the same way, and refused when it nests deeper, on every Python; a line of a
  `--verdicts` file is held to the same 512 levels.
- **The summary's counts.** Two of them count more than their names say. "spans Prove
  dropped" is the spans left out because the store holds one span an id in a conversation:
  it includes a span whose id another trace of the same conversation already holds. Of two
  such spans the one that started first is kept, then the one in the trace that started
  first, whatever order the files hold them in; the other is counted there, and no figure
  of the row counts it. "values not read" is the values the import could not take: a token
  count or a cost that is not a number from zero, or is too large to be a floating-point
  number, an attribute value nested more than 64 levels deep, and JSON text in an attribute
  nested more than 64 levels deep. Of the copies of one span counted under "duplicate spans"
  one is kept, the same one whatever order the files hold them in.
- **Runs imported before.** A run imported by an earlier release keeps what that import
  stored: no mark of a simulated user's turns, no service, no memory calls, and a handoff
  under its earlier name. Import the files again to read them as above.
- **Large files.** Measured, not promised: a JSON Lines file of 1.47 GB, holding 1,000,032
  spans in 181,824 conversations, was imported in 108 seconds with a peak of 6.2 GB of memory,
  on a laptop with an Apple M4 Max and 48 GB of memory, on macOS with Python 3.12.13. The
  memory follows the number of spans, not the text they carry, since the text is dropped as
  each span is read; a run is written whole, so every span of it is held until then.
- What the files do not record is written as not recorded, never as zero.

In a `trace.toml`, `[signals]` can stand in for the flags: `case_field` for `--case-from` (a
bare key is read as `attr:KEY`), `outcome_field` for `--outcome-from`, `score_field` for an
evaluation's name, `cut` for `--cut` where a score is read, and `cost_field` to name another
attribute a model call's cost is in. A flag you give wins, and nothing stands in for
`--episode-from`. No error type is the same across frameworks, so a rule of your own may be
needed to name one: this reads Strands' throttling exception as a rate limit.

```toml
[[taxonomy.rules]]
failure_kind = "rate_limit"
when_error_matches = "ModelThrottledException"
```

## The tools

Each section below reads a real file that tool's own instrumentation wrote, kept under
`tests/fixtures/ingest/otel/` in a clone of the repository. Every file is the same small
agent: a stock desk with two tools, run on eight cases, twice each, around a stand-in model
that costs nothing. The commands run from the clone's root, and all of them read the
conversation as one trace, the case from the `case.id` attribute the test harness set, and
the outcome from the root span's status.

### Arize Phoenix

An app traced for Phoenix writes OpenInference spans. Send them to a file as well as to
Phoenix, with a Collector or the SDK's file exporter; or export them from Phoenix itself, whose
`GET /v1/projects/NAME/spans/otlpv1` answer is read as it is saved.

<!-- command -->
```
poisson-trace import otel tests/fixtures/ingest/otel/phoenix/old.jsonl \
  --store ./tools --run phoenix --episode-from trace --case-from attr:case.id --outcome-from status
```

<!-- excerpt exit=0 -->
```
ok  wrote run phoenix to ./tools: 16 rows, 8 cases, 2 repeats each; 10 passed, 6 failed
```

These spans carry no cost and no conversation id. Phoenix's own export carries no resource, so
it has no `service.version` to select by: export one project a version.

### Datadog LLM Observability

Datadog reads OpenTelemetry spans in the GenAI conventions. This file is what an app sends
there, written by an instrumentation Datadog's documentation lists; it is not a file Datadog
wrote, and Datadog's own export is not read.

<!-- command -->
```
poisson-trace import otel tests/fixtures/ingest/otel/datadog/old.jsonl \
  --store ./tools --run datadog --episode-from trace --case-from attr:case.id --outcome-from status
```

<!-- excerpt exit=0 -->
```
ok  wrote run datadog to ./tools: 16 rows, 8 cases, 2 repeats each; 10 passed, 6 failed
```

These spans carry no cost and no count of cached tokens, and no content unless the
instrumentation is told to capture it.

### Logfire

Logfire's SDK writes GenAI spans, here around a Pydantic AI agent. With
`send_to_logfire=False` it sends nothing to Logfire's service, and a file exporter added to it
writes the file.

<!-- command -->
```
poisson-trace import otel tests/fixtures/ingest/otel/logfire/old.jsonl \
  --store ./tools --run logfire --episode-from trace --case-from attr:case.id --outcome-from status
```

<!-- excerpt exit=0 -->
```
ok  wrote run logfire to ./tools: 16 rows, 8 cases, 2 repeats each; 8 passed, 8 failed
```

Two more conversations failed here than in the other files, since Pydantic AI raises an error
of its own when the model's answer is filtered. These spans carry a cost (`operation.cost`)
and no `error.type`: the error's type is read from the `exception` event.

### OpenLLMetry

OpenLLMetry (Traceloop's SDK) writes GenAI attributes beside its own `traceloop.*` ones. Give
`Traceloop.init` a file exporter.

<!-- command -->
```
poisson-trace import otel tests/fixtures/ingest/otel/openllmetry/old.jsonl \
  --store ./tools --run openllmetry --episode-from trace --case-from attr:case.id --outcome-from status
```

<!-- excerpt exit=0 -->
```
ok  wrote run openllmetry to ./tools: 16 rows, 8 cases, 2 repeats each; 10 passed, 6 failed
```

These spans carry no cost. With `TRACELOOP_TRACE_CONTENT=false` they carry no content either.
Older versions name a tool only in `traceloop.entity.name`; the stored step takes that name
as its tool's, so `where --by step` labels it as the row's tool call is named.

### OpenLIT

OpenLIT writes GenAI spans with attributes of its own, and takes any OpenTelemetry exporter.

<!-- command -->
```
poisson-trace import otel tests/fixtures/ingest/otel/openlit/old.jsonl \
  --store ./tools --run openlit --episode-from trace --case-from attr:case.id --outcome-from status
```

<!-- excerpt exit=0 -->
```
ok  wrote run openlit to ./tools: 16 rows, 8 cases, 2 repeats each; 10 passed, 6 failed
```

These spans carry a cost (`gen_ai.usage.cost`), which OpenLIT works out from its own price
list. They record no input for a model call that failed. Their rows have no time to first
token: OpenLIT writes `gen_ai.server.time_to_first_token`, which is not read. Its HTTP
spans carry the older `http.method` and `http.url`, and are read as HTTP calls.

### MLflow

MLflow exports its traces over OTLP when `OTEL_EXPORTER_OTLP_TRACES_ENDPOINT` names a
Collector. With `MLFLOW_ENABLE_OTEL_GENAI_SEMCONV=true` it writes the GenAI conventions, as in
this file; without it, it writes attributes of its own (`mlflow.spanType` and the like), which
are read too.

<!-- command -->
```
poisson-trace import otel tests/fixtures/ingest/otel/mlflow/old.jsonl \
  --store ./tools --run mlflow --episode-from trace --case-from attr:case.id --outcome-from status
```

<!-- excerpt exit=0 -->
```
ok  wrote run mlflow to ./tools: 16 rows, 8 cases, 2 repeats each; 10 passed, 6 failed
```

In the GenAI form these spans carry no cost and no count of cached tokens. In MLflow's own
form a model call's token counts are read from `mlflow.chat.tokenUsage` and its model from
`mlflow.llm.model`, and the stored step carries both. Its inputs and outputs,
`mlflow.spanInputs` and `mlflow.spanOutputs`, are JSON text: their length, and the key
`--case-from input` makes, are those of the text the JSON holds, or of the JSON of any other
value it holds. A value that is not JSON, such as plain text, an empty text or text cut short,
is measured as it was written. JSON's `null`, which MLflow writes where a function was given or
returned nothing, is no text: its length is not recorded, and it is not an empty answer.

### CrewAI

A CrewAI crew is traced here by OpenInference's CrewAI instrumentation, with any
OpenTelemetry exporter. CrewAI's own tracing writes GenAI spans, which are read as well.

<!-- command -->
```
poisson-trace import otel tests/fixtures/ingest/otel/crewai/old.jsonl \
  --store ./tools --run crewai --episode-from trace --case-from attr:case.id --outcome-from status
```

<!-- excerpt exit=0 -->
```
ok  wrote run crewai to ./tools: 16 rows, 8 cases, 2 repeats each; 8 passed, 8 failed
```

CrewAI raises an error of its own when the model answers nothing, so two more conversations
failed here. These spans carry no cost. CrewAI writes an agent's role into a span's name, so
those names are stored as digests.

### Microsoft Agent Framework

Agent Framework writes GenAI spans once its instrumentation is enabled, and content only with
its sensitive-data setting on.

<!-- command -->
```
poisson-trace import otel tests/fixtures/ingest/otel/agent-framework/old.jsonl \
  --store ./tools --run agent-framework --episode-from trace --case-from attr:case.id --outcome-from status
```

<!-- excerpt exit=0 -->
```
ok  wrote run agent-framework to ./tools: 16 rows, 8 cases, 2 repeats each; 10 passed, 6 failed
```

These spans carry no cost. A rate limit reaches the root as the framework's own exception,
whose name does not say so: without a rule of your own it is read as a crash.

### Strands Agents

Strands writes GenAI spans through any tracer provider you give its telemetry.

<!-- command -->
```
poisson-trace import otel tests/fixtures/ingest/otel/strands/old.jsonl \
  --store ./tools --run strands --episode-from trace --case-from attr:case.id --outcome-from status
```

<!-- excerpt exit=0 -->
```
ok  wrote run strands to ./tools: 16 rows, 8 cases, 2 repeats each; 10 passed, 6 failed
```

These spans carry no cost and no conversation id of their own. A chat of several turns is
several traces: set a session id on every span and import with `--episode-from
attr:session.id`. Their rows have no time to first token: Strands writes
`gen_ai.server.time_to_first_token`, which is not read.

## The worked example

The files are in `tests/fixtures/ingest/otel/strands/`: the stock desk as a Strands agent, in
an old version (`old.jsonl`) and a new one (`new.jsonl`). The commands run from the root of a
clone and write the store to `./store`.

The old version:

<!-- command -->
```
poisson-trace import otel tests/fixtures/ingest/otel/strands/old.jsonl \
  --store ./store --run old --episode-from trace --case-from attr:case.id --outcome-from status
```

<!-- output exit=0 -->
```
ok  wrote run old to ./store: 16 rows, 8 cases, 2 repeats each; 10 passed, 6 failed

# Poisson Trace · import · old

## Summary

- Wrote: old into ./store, from old.jsonl (otel): 16 tries on 8 inputs.
- Failures: 6 failed and 10 passed. A try counts as failed when its root span ended in error.
- Compared: Nothing yet. One import is one version.
- Next: Import the other version's file the same way: `poisson-trace import otel OTHER.jsonl --store ./store --run OTHER --episode-from trace --case-from attr:case.id --outcome-from status`.

## Before you act on this

- Its start time is the earliest span's start in the file.
- When you compare, choose the smallest drop that matters to you (--max-mde) before you look at any results; Trace then says whether these tries could catch it.

## What was written

- run written: old · store: ./store
- tool: otel
- file: old.jsonl · sha256 387976d8f0f8d58df99be08664e73079a4e141f7e16fd15cbf3ab1b70414155b
- declared: episode_from trace · case_from attr:case.id · outcome_from status · never_ended no-outcome · conventions ["gen_ai"] · schema_urls [] · scopes ["stock-desk", "strands.telemetry.tracer"]
- started: 2026-11-30T15:21:10.215163Z · from: earliest span
- rows 16 · cases 8 · repeats of a case: smallest 2, largest 2
- outcomes: met 10 · missed 6
- rows with no outcome: 0
- spans: 148
- traces: 16
- conversations: 16
- selected: 16
- never ended: 0
- several roots: 0
- roots with a remote parent: 0
- roots whose parent is not in the files: 0
- no episode: 0
- two episodes in one trace: 0
- no case: 0
- orphan spans: 0
- duplicate spans: 0
- spans Prove dropped: 0
- spans with no end: 0
- spans with an end before their start: 0
- spans with no start: 0
- spans whose conventions disagree on the kind: 0
- pending spans: 0
- attribute keys left out: 12
- values not read: 0
- log and metric batches skipped: 0
- evaluation results read: 0

In the command below, put old and the other version's run, imported into the same store, in place of OLD and NEW, the older one first. X is the largest limit of detection you accept, as a share: 0.05 is five points.

next: poisson-trace fix-check OLD NEW --store ./store --event missed --inputs all --max-mde X
```

Six of sixteen conversations ended with their root span in error. The new version, the same
way:

<!-- command -->
```
poisson-trace import otel tests/fixtures/ingest/otel/strands/new.jsonl \
  --store ./store --run new --episode-from trace --case-from attr:case.id --outcome-from status
```

<!-- output exit=0 -->
```
ok  wrote run new to ./store: 16 rows, 8 cases, 2 repeats each; 14 passed, 2 failed

# Poisson Trace · import · new

## Summary

- Wrote: new into ./store, from new.jsonl (otel): 16 tries on 8 inputs.
- Failures: 2 failed and 14 passed. A try counts as failed when its root span ended in error.
- Compared: Nothing yet. One import is one version.
- Next: Compare the two versions: `poisson-trace fix-check old new --store ./store --event missed --inputs all --max-mde 0.2`.

## Before you act on this

- Its start time is the earliest span's start in the file.
- When you compare, choose the smallest drop that matters to you (--max-mde) before you look at any results; Trace then says whether these tries could catch it.

## What was written

- run written: new · store: ./store
- tool: otel
- file: new.jsonl · sha256 9598f81afc5540ad53084251fd306c95b7647b239808f81648731d4eab5f43f7
- declared: episode_from trace · case_from attr:case.id · outcome_from status · never_ended no-outcome · conventions ["gen_ai"] · schema_urls [] · scopes ["stock-desk", "strands.telemetry.tracer"]
- started: 2026-11-30T15:21:14.355046Z · from: earliest span
- rows 16 · cases 8 · repeats of a case: smallest 2, largest 2
- outcomes: met 14 · missed 2
- rows with no outcome: 0
- spans: 166
- traces: 16
- conversations: 16
- selected: 16
- never ended: 0
- several roots: 0
- roots with a remote parent: 0
- roots whose parent is not in the files: 0
- no episode: 0
- two episodes in one trace: 0
- no case: 0
- orphan spans: 0
- duplicate spans: 0
- spans Prove dropped: 0
- spans with no end: 0
- spans with an end before their start: 0
- spans with no start: 0
- spans whose conventions disagree on the kind: 0
- pending spans: 0
- attribute keys left out: 12
- values not read: 0
- log and metric batches skipped: 0
- evaluation results read: 0

The command below compares old with new, the version that ran later. If you know that order is wrong, swap the two names.

next: poisson-trace fix-check old new --store ./store --event missed --inputs all --max-mde 0.2
```

<!-- command -->
```
poisson-trace fix-check old new --store ./store --event missed \
  --inputs all --max-mde 0.2
```

<!-- excerpt exit=0 -->
```
too small to tell  too few tries to see a drop of any size
```

<!-- excerpt exit=0 -->
```
| version | runs | failed | failure share | did not fail |
|---|---|---|---|---|
| old | 16 | 6 | 37.5% | 62.5% |
| new | 16 | 2 | 12.5% | 87.5% |
```

Six failures down to two, on eight inputs run twice each, is too few to tell from chance. The
report's Guidance section says how many repeats of each input would be enough.

Where the old version's failing conversations stop:

<!-- command -->
```
poisson-trace where old --store ./store --event missed
```

<!-- excerpt exit=0 -->
```
ok  6 of 16 tries failed; each one's last step was a model call (not necessarily the cause)
```

A root span's status is not the whole answer. Two of the eight cases give a wrong answer,
or none, with no error, so by `status` they passed. The test harness recorded its own verdict on each
root span, and an import can read that instead:

<!-- command -->
```
poisson-trace import otel tests/fixtures/ingest/otel/strands/old.jsonl \
  --store ./store --run old-by-verdict --episode-from trace --case-from attr:case.id \
  --outcome-from attr:eval.outcome --failed fail
```

<!-- excerpt exit=0 -->
```
ok  wrote run old-by-verdict to ./store: 16 rows, 8 cases, 2 repeats each; 6 passed, 10 failed
```

## Read one conversation with `poisson-trace conversation`

`poisson-trace conversation otel` prints one conversation of the same files as one JSON
document: what the customer wrote, and the tool calls with their arguments and results. It is
the one command that prints text from your traces. It prints to standard output and keeps
nothing, so everything this page says of what is kept still holds.
[The commands](../commands.md#poisson-trace-conversation) shows its form, a document and its
refusals.

Give it the files and the options their import took, and the conversation's id: the trace's
id under `--episode-from trace`, or the value the traces share under `--episode-from attr:KEY`.
Every imported row holds it as `source_id`.

**A customer turn** is a message that says its role is `user`, spelt exactly so. The messages
are read from each trace's root span and from its model calls, at the first of these places
that holds a list of messages: `gen_ai.input.messages` on the span; the entries under
`gen_ai.prompt.N`; the span's `gen_ai.user.message` events; OpenInference's entries under
`llm.input_messages.N`; `gen_ai.input.messages` on an operation-details span event; the span's
log records, where you give the logs file; and `mlflow.spanInputs`, `traceloop.entity.input`
or `input.value`, only when it holds a list of messages with roles. An input with no roles is
never printed: `input.value` is often the system prompt, the earlier replies and the
customer's words in one text, and nothing in it says which part the customer wrote. `note`
then says so and `customer_text` is in `not_held`. A simulated user's turn, and every span
under it, is not read.

**How turns are joined.** A model call usually carries the whole history, so the same turn is
seen many times. Within one trace, a later list that begins with the turns so far replaces
them, and a list that does not continue them is left out and counted in `note`: it is another
context, such as a sub-agent or a guardrail whose prompt the system wrote in the user role. A
root that holds only the newest turn is joined to the model call that holds the history before
it. Across the traces of one conversation, each next trace adds what follows the longest run
of turns it shares with the end of the turns so far.

This rule gets three things wrong. A customer who sends the same message twice in a row, where
each trace carries only its new message, is read as one turn. A trace that holds many turns
but whose model calls each carry only the newest message keeps only the first. And where a
trace's root holds no messages and another context's model call runs first, that call's list
is taken, and the customer's calls are the ones left out and counted.

**Tool calls** are the ones the row counts: the tool spans in start order, less a handoff
between agents and a simulated user's. `arguments` is the first the span holds of
`gen_ai.tool.call.arguments`, `gen_ai.tool.args`, `tool_arguments`, `traceloop.entity.input`,
`mlflow.spanInputs` and `input.value`, else the `content` of the span's own first
`gen_ai.tool.message` event. `result` is the first of `gen_ai.tool.call.result`,
`tool_response`, `traceloop.entity.output`, `mlflow.spanOutputs` and `output.value`, else the
`message` of the span's own first `gen_ai.choice` event. JSON text of an object or a list is
printed as that value, and any other text as written. A value nested more than 64 levels deep
is not read and prints as null. A tool call named only inside a model's messages, with no
tool span, is not read, and a status message is never a result.

**Logs** are read only from a logs file you give beside the trace file. A span with no
messages of its own then takes them from its log records: its
`gen_ai.client.inference.operation.details` records, else its `gen_ai.user.message` records,
whose text is in the record's body. No file is looked for by its name.

**When text is missing**, `not_held` says what, and `capture_setting` names
`OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT=true`, the one setting printed for every
instrumentation. Yours may have its own. What the captures behind this page set:

| capture | what it set to record content |
|---|---|
| OpenTelemetry's OpenAI instrumentation (the Collector, crash and Datadog captures) | `OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT=span_only` |
| Microsoft Agent Framework | `enable_instrumentation(enable_sensitive_data=True)`, a call and not a variable |
| OpenLLMetry | `TRACELOOP_TRACE_CONTENT=true` |
| OpenLIT | `openlit.init(capture_message_content=True)` |
| Arize Phoenix, CrewAI, Logfire, MLflow, Strands Agents | nothing: each recorded content with no setting |

A setting says how to get the text next time. It cannot bring back text a trace never
recorded.

## What this does not do

- It does not run your agent, a Collector or any tool, and it does not listen on a port. It
  reads files.
- It does not make a comparison out of one run. A fix check is two versions on the same
  inputs, each imported as its own run.
- It is tested on the versions named above and reads later ones by the attribute names this
  page gives.
- It keeps no prompt, message, tool argument, tool result or error text.
- It does not read logs or metrics, but for evaluation results, and only when you name one
  with `--outcome-from evaluation:NAME`, and for a conversation's messages, which
  `poisson-trace conversation` reads from a logs file you give it.
- It does not guess a conversation, a case or an outcome from a span's name. A web framework
  that marks its request span as failed only for server errors makes a request the agent got
  wrong read as passed: read the outcome from an attribute or a verdicts file there.
