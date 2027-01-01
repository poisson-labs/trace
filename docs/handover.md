# The handover: a result as files

A result from Trace can leave the terminal as a folder of files, a bundle, that another
program reads: a dashboard, a release gate, a record kept beside a release. This page is the
contract for that folder. It says how a bundle is written, what each file holds key by key,
which keys are promised, how to check a bundle before reading it, and what is never in one.
The recipe is [Into the product](recipes/into-the-product.md).

## Writing a bundle

`--out DIR` on `where`, `compare`, `fix-check` or `changes` prints the report as usual and
also writes the result into `DIR`, which it creates. A `DIR` that is there already is refused
unless you give `--force`. `--save` alone keeps the same result inside the store, under
`.poisson/artifacts/`, and writes no folder; `--out` does both.

The example is the store under `tests/fixtures/cs` in a clone of the repository:

<!-- command -->
```
mkdir -p my-agent && cp -R tests/fixtures/cs my-agent/prove-runs
cd my-agent && poisson-trace init --yes > /dev/null 2>&1
poisson-trace where latest --out bundle > /dev/null && ls bundle bundle/charts
```

<!-- output exit=0 -->
```
bundle:
artifact.json
charts
handover.json
report.md
result.json
table.parquet

bundle/charts:
curve.json
curve.svg
```

## The files

| file | what it holds |
|---|---|
| `result.json` | the result as data: what `--json` prints. What its keys promise is in the next section |
| `report.md` | the report as text, as the command printed it, the verdict line first |
| `table.parquet` | the report's numbers in long form, one row for each number, in the schema `poisson.table/1` |
| `charts/curve.svg`, `charts/curve.json` | from `where`: the curve as a picture, and the points behind it in the schema `poisson-trace.chart/1` |
| `charts/curves.svg`, `charts/curves.json`, `charts/hazard-ratio.svg`, `charts/hazard-ratio.json` | from `compare`: the two curves, and the ratio with its range. A `fix-check` or `changes` bundle has no chart |
| `artifact.json` | what made the result. `format` is `poisson.artifact/1`, `kind` is the verb, `id` the result's id, `tool` and `tool_version` what wrote it, `created_at` when. `inputs` holds `runs`, the ids of the runs read. `settings` holds every setting that changes the result, and where each came from. `summary` holds the `verdict`, its `sentence` and the `detail` lines under it. `files` lists the files above, each with its `path`, `role`, `media_type`, `schema` and `sha256`; a chart's entry has `data`, the path of its data file |
| `handover.json` | the list a reader checks first. `schema` is `poisson-trace.handover/1` and `verb` is the verb. `files` lists every other file of the bundle with its `name`, `sha256` and `bytes`. `versions` holds `trace` and `prove`, the two packages' versions. `written_at` is when, in UTC. `runs` lists each run read, with its `run_id`, its `run_name` and its `store` |
| `report.html` | the result as one page, once `poisson-trace report` has made it |

The first lines of a `handover.json`:

<!-- command -->
```
cd my-agent && head -7 bundle/handover.json
```

<!-- output exit=0 varies -->
```
{
  "schema": "poisson-trace.handover/1",
  "verb": "where",
  "files": [
    {
      "name": "artifact.json",
      "sha256": "…",
```

## What `result.json` promises

`result.json` holds every number of the report. It is one of the JSON documents Trace writes,
and each carries its schema id as its first key: `poisson-trace.where/1`,
`poisson-trace.compare/1`, `poisson-trace.runs/1`, `poisson-trace.fix-check/2`,
`poisson-trace.changes/2`, `poisson-trace.init/1`, `poisson-trace.doctor/1`,
`poisson-trace.import/1`, `poisson-trace.ui/1` and `poisson-trace.conversation/1`. For every one
of them, as `--json` prints it and as a bundle's `result.json` holds it:

- within one number, no public key is renamed or removed, and keys are only added;
- a rename or a removal moves the number;
- a public key is any key that does not start with an underscore;
- keys that start with an underscore are internal and may change in any release.

`poisson-trace.where/1`, `poisson-trace.compare/1`, `poisson-trace.fix-check/2`,
`poisson-trace.import/1` and `poisson-trace.conversation/1` are stable under this promise:
`where/1` and `compare/1` with `steps` and `timings`, and with `--timings-of`, which asks for
the timings of named tries alone, and with `--scenario`, which adds `scenario`. So is the
record an imported row holds, `poisson.trace-signals/1`.
[What an import writes and a conversation prints](#what-an-import-writes-and-a-conversation-prints)
names their keys. `poisson-trace.ui/1` is under the promise and not named stable.

The verdict words of each document: the closed set of words its `verdict` holds when the
command did what was asked.

| document | verdict words |
|---|---|
| `poisson-trace.where/1` | `ok` |
| `poisson-trace.compare/1` | `different`, `no significant difference`, `too small to tell` |
| `poisson-trace.runs/1` | `ok` |
| `poisson-trace.fix-check/2` | `different`, `no significant difference`, `too small to tell` |
| `poisson-trace.changes/2` | `ok` |
| `poisson-trace.init/1` | `ok` |
| `poisson-trace.doctor/1` | `ok`, `not ready` |
| `poisson-trace.import/1` | `ok` |
| `poisson-trace.ui/1` | `ok` |
| `poisson-trace.conversation/1` | none on a printed conversation, which has no verdict key; `stopped` on the document Ctrl-C prints |

`stopped` is also in every set: it is the verdict of the document printed when Ctrl-C stopped
the verb under `--json` (exit 130). That document holds `schema`, `verdict`, `sentence` and
`next`, and nothing else.

What the main keys of `result.json` mean:

| key | what it is |
|---|---|
| `schema` | the first key: `poisson-trace.where/1`, `poisson-trace.compare/1`, `poisson-trace.fix-check/2` or `poisson-trace.changes/2`. Within one number, keys are only added |
| `verdict` | the verdict word: `ok` on `where` and `changes`; *different*, *no significant difference* or *too small to tell* on `compare` and `fix-check`, written without the stars |
| `sentence` | the sentence of the verdict line, exactly as printed |
| `next` | the command of the `next:` line, or null |
| `note` | a list of sentences, empty when there is none |
| `run` or `runs` | the run or the two runs read, each with its `run_id` and its `run_name` |
| `steps` | on `where` and `compare`: for every step, how many tries reached it and how many ended there. Optional; see [Steps and timings](#steps-and-timings) |
| `timings` | on `where` and `compare` run with `--timings` or `--timings-of`: each try's step times. Optional; see [Steps and timings](#steps-and-timings) |
| `scenario` | on `where` and `compare` run with `--scenario`: the one scenario read, right after `run` or `runs`. On `where`, `name`, the scenario's `rows` and the run's `run_rows`, as `{"name": "on_time_complaint", "rows": 120, "run_rows": 480}`; on `compare`, `name`, and each run's `rows` and `run_rows` under `a` and `b`. Optional: absent, not null, when the whole runs were read, so a document written without the option is as it was |
| `cannot_say` | the sentences the report ends with: what this result cannot say |
| `trace` | on `where` and `compare`, right after `prove`: the Trace that answered, as `{"version": V}`, where V is the installed Trace's version, the second word `--version` prints. Optional; see below |
| `versions` | the versions of Trace and Prove that wrote it |

`trace` is in `where/1` and `compare/1` as `--json` prints them, and in every `result.json`
saved since the key was added; the CHANGELOG names that release. It is optional: a reader must
accept a `where/1` or `compare/1` document without it. A stop document has none, and neither
has a `result.json` saved by an earlier Trace, which a bundle written from it today hands over
as it was saved. In a `result.json`, `versions.trace` has named the Trace that saved it since
before this key.

### What decided, and the ratio's keys

`compare/1` and `fix-check/2` say which rule gave the verdict. These keys are optional: a
document written before they were added has none, and then nothing in it says which rule
decided. A reader treats that as unknown, never as one rule or another.

| document | key | what it is |
|---|---|---|
| `compare/1` | `comparison.decided_by` | `test` where the log-rank test said *different*; `range` where the ratio's range decided; `floor` where the range lay inside the size asked and the tries it rests on were too few; null where the test had no variance to go on |
| `compare/1` | `comparison.hazard_ratio_method` | how the ratio and its range were worked out: `pooled per-step rate ratio, stratified Miettinen-Nurminen score range`. A document without it holds the ratio of an earlier Trace, worked out another way |
| `compare/1` | `comparison.hazard_ratio_level` | the level of the range, 1 less `alpha`: `0.95` at the default |
| `fix-check/2` | `decided_by` | `test`; `range` where the range is reliable and decided; `limit` where it is rough, or there is no range, and the smallest drop the tries could have caught decided |
| `fix-check/2` | `difference.reliable` | whether the range can carry the verdict; null where there is no range |
| `fix-check/2` | `difference.rough` | why it cannot, as a list of the report's own words; empty where it is reliable, and where there is no range |

In `compare/1` a number can be null, each for its own reason:

- `hazard_ratio` and `hazard_ratio_hi` are null where no try failed before at the steps the
  test reads: there is no ratio, and the range has no upper end. `hazard_ratio_lo` is where
  the range starts. Where no try failed after, `hazard_ratio` and `hazard_ratio_lo` are 0.
- `hazard_ratio`, both ends and `mde_hazard_ratio` are null where the test has no variance,
  and `decided_by` is null with them.
- `mde_hazard_ratio`, the size these tries would catch about 4 times in 5 by estimate, is
  null where the estimate gives no size, though the ratio and its range are there.
- `guidance` is null unless the verdict is *too small to tell*. In it, `repeats` is null
  where `decided_by` is `floor`, and `accepts_at` is null where the range has an open end or
  the tries were too few.

In `table.parquet`, the rows `hr_lo` and `hr_hi` carry the range's own level in `level`, and
a row with no value says why in `note`. In `charts/hazard-ratio.json`, `level` is that level.

A number is a JSON number and never `NaN`; a value that is missing is null. The same inputs
give the same bytes on macOS and on Linux, on every Python Trace declares, and with any numpy
and scipy at or above the declared floors. The numbers that come from random draws (the
bands, and the figures computed from draws on many inputs) hold for as long as NumPy keeps the
random streams it has today, which it does not promise.

## Steps and timings

The JSON of `where` and `compare` carries two keys for a reader that draws the run step by
step: `steps`, which counts the tries at each step, and `timings`, which gives each try's
step times. Both are in `--json` and in `result.json`, just before `cannot_say`. Neither is
in the report, the table or the charts.

Both keys are optional. A reader must accept a `where/1` or `compare/1` document without
them: one written before they were added has neither, and `timings` is there only when it was
asked for. A verdict saved by an earlier Trace keeps the `result.json` it was saved with, so a
bundle written from it today has no `steps`.

### `steps`

A step is one leaf span of a try's trace, in the order the spans started: step 1 is its first
leaf, step 2 its second. `steps` lists every step, from the first to the last step any try
reached, with none left out. On a run with no traces it is an empty list.

<!-- command -->
```
cd my-agent && poisson-trace where latest --json
```

<!-- excerpt exit=0 -->
```
  "steps": [
    {
      "step": 1,
      "reached": 21,
      "ended_here": 0,
      "ends": {
        "died": 0,
        "ended": 0,
        "timed out": 0,
        "capped": 0
      },
      "died_by": [],
      "labels": [
        {
          "label": "llm",
          "count": 21
        }
      ]
    },
```

| key | what it is |
|---|---|
| `step` | the step's number, from 1 |
| `reached` | the tries that got to this step or past it. Only tries placed on a step are counted: at step 1 it equals `run.placement.placed` |
| `ended_here` | the tries whose last step this is, however they ended. At every step, `reached` less the next step's `reached` is `ended_here` |
| `ends` | `ended_here` split by how the try ended, always with the four words `died`, `ended`, `timed out` and `capped`, zeros kept. `capped` means the try's record stops here because its trace reached the run's span limit |
| `died_by` | the tries that failed here, by the step's label: a list of `{label, count}` in the order of `causes`, with no zero counts |
| `labels` | the tries that reached this step, by the label the step had for each of them: a list of `{label, count}` with no zero counts. Two tries' third steps can be of different kinds, so one step can have several labels |

A label is the kind of the step's span under `--by kind`, or `handoff` for a handoff between
agents; under `--by step` it is the nearest name above it. `--by` changes the labels; the step
numbers and the counts are the same under both. Each label's band is drawn with the labels as
the causes, so a band can differ in its last digits between `--by kind` and `--by step`.

A handoff is one agent passing the conversation to another, as the OpenAI Agents
instrumentation records it: a tool span that names no tool and is named `handoff` or
`handoff to <Agent>`. It is a step, and it has nothing to do with the `handover` command this
page is about. In `timings` its `kind` is still `tool`, the kind stored.

Under `--by step` a span's own name is the first of these it carries: a step name, a tool's
name (`tool.name`, else the name its tool span is stored under: the name given to
`record()`, or an imported span's `gen_ai.tool.name`, else its own; `import otel` writes a
span that carries both under its `gen_ai.tool.name`), `graph.node.id`,
`gen_ai.agent.name`, `agent.name`. A step with no name of its own takes its parent's, and so
on up; a step with none above it is `unnamed`. So a tool call is labelled by its tool, and a
model call or a handoff by its agent. A name is written as stored when it is printable, at
most 80 characters and has no space at either end, else as `sha256:` and 16 hex digits of its
digest. A sweep whose `max_observation_bytes` is under the length of its agent and tool names
loses those names: such a step takes the next name above it.

Steps do not include a simulated user's spans. A span named `simulated_user.turn` that carries
`poisson.simulated_user` (or the older `demo.simulated_user`) with the boolean value true, and
every span under it, is left out of `steps`, of `timings` and of the counts.

The curve and the header agree with `steps`. The curve's points are the steps where a try
failed, with `at_risk` equal to `reached` and `died` equal to `ends.died`; each row of
`causes` has the deaths its label has in `died_by` over all steps; and the sum of each `ends`
word over the steps is that word's count in `run.placement`.

On `compare`, `steps` is `{"a": [...], "b": [...]}`, one list for each run. Both lists run to
the later of the two runs' last steps, so entry `i` of each is the same step. A step one run
never reached is listed for it with every count zero and empty lists. Each list counts every
try its run placed, not only those on the inputs both runs share.

### `timings`

`timings` is written when the command carries `--timings`, for every try of the run, or
`--timings-of HASH:REPLICATE`, for the tries named. It holds times, kinds, ids and labels. It
holds no span name and nothing a span recorded: no prompt, no output, no tool argument.

<!-- command -->
```
cd my-agent && poisson-trace where latest --timings-of 1a2aa279c5e046bc:0 --json
```

<!-- excerpt exit=0 -->
```
  "timings": {
    "most_steps": null,
    "conversations": 21,
    "listed": 1,
    "no_end": 0,
    "parents_no_end": 0,
    "no_tree": 0,
    "asked": [
      {
        "config_hash": "1a2aa279c5e046bc",
        "replicate_index": 0
      }
    ],
    "not_listed": [],
```

After these comes `items`, one object for each try listed. Shape only, with made-up values:

```json
{
  "config_hash": "3f9c0a1b2d4e5f60",
  "seed": 1832749261,
  "replicate_index": 0,
  "end": "died",
  "cause": "tool",
  "steps": [
    {"step": 1, "offset_ns": 1250000, "duration_ns": 812340000, "kind": "llm", "label": "llm", "span_id": "0000000a5e1f9c2b", "parent_id": "00000009c4d2a7e0"},
    {"step": 2, "offset_ns": 815002000, "duration_ns": 40211000, "kind": "tool", "label": "tool", "span_id": "0000000b77d0e3a1", "parent_id": "00000009c4d2a7e0"}
  ],
  "parents": [
    {"span_id": "0000000812ab90f1", "parent_id": null, "kind": "agent", "offset_ns": 0, "duration_ns": 861500000},
    {"span_id": "00000009c4d2a7e0", "parent_id": "0000000812ab90f1", "kind": "agent", "offset_ns": 1100000, "duration_ns": 856000000}
  ]
}
```

| key | what it is |
|---|---|
| `most_steps` | with `--timings`, the most steps and parent spans listed for one run, 20,000; null with `--timings-of`, which has no limit |
| `conversations` | the tries the run placed on a step, `run.placement.placed` |
| `listed` | the tries in `items` |
| `no_end` | the listed steps whose `duration_ns` is null |
| `parents_no_end` | the listed parent spans whose `duration_ns` is null |
| `no_tree` | the listed tries whose `parents` is null |
| `asked` | null with `--timings`; with `--timings-of`, the tries named, each `{config_hash, replicate_index}`, once each and in that order |
| `not_listed` | the tries named and not listed, each `{config_hash, replicate_index, why}`; always empty with `--timings` |
| `items[].config_hash`, `seed`, `replicate_index` | which try it is, as Prove stored it. `config_hash` and `replicate_index` together name one try of a run |
| `items[].end` | how it ended: `died`, `ended`, `timed out` or `capped` |
| `items[].cause` | the label of its last step when it died, else null |
| `items[].steps` | its steps, from 1 to its own last step |
| `offset_ns` | when the span started, in whole nanoseconds after the earliest start of any span of the try that is not a simulated user's. It is never negative |
| `duration_ns` | the span's end less its start, in whole nanoseconds; null for a span with no recorded end, such as the one open when a try timed out |
| `kind` | the span's kind: `llm`, `tool`, `retrieval`, `db`, `http`, `agent` or `other`, or `unknown` |
| `label` | the step's label, the word `steps` and `causes` use |
| `span_id` | the span's id as stored when it is printable and at most 80 characters, else `sha256:` and 16 hex digits of its digest |
| `parent_id` | the `span_id` of the span's parent in the same try, written by the same rule so the two are equal as text; null for a span with no parent, and for one whose parent is not a span of the trace |
| `items[].parents` | the spans above the steps, such as an agent around its model and tool calls: each once, by start, with `span_id`, `parent_id`, `kind`, `offset_ns` and `duration_ns`. Empty when every span is a step |

To draw a try as a tree, join each `parent_id` to the `span_id` it names in `parents`. Every
`parent_id` that is not null names exactly one entry of the same item's `parents`, and a span
with a null `parent_id` is a root; a try can have several. `parents` is null, and every
`parent_id` with it, when the links of a trace cannot be followed, because two of its spans
share an id or its parent links go round in a circle. A store Prove wrote holds no such trace.

Only tries placed on a step are listed, the same tries `steps` counts, in the order of
`config_hash` and then `replicate_index`. On `compare`, `timings` is `{"a": {...}, "b": {...}}`,
each side as above for its run. A try and its pair in the other run have the same
`config_hash` and `replicate_index`.

**The limit, with `--timings`.** One run's list holds at most 20,000 spans, its steps and
parent spans counted together: it stops before the first try that would take it past that. A
try is listed whole or not at all, so `listed` is
then below `conversations`, and the report and `result.json`'s `note` say so in one line, such
as `timings lists 812 of 1,024 conversations: listing more would pass 20,000 steps and parent
spans`. `steps` is never cut.

**Named tries, with `--timings-of`.** `HASH` is the try's `config_hash` in full and
`REPLICATE` its `replicate_index`, as `timings` prints them. The option repeats, and on
`compare` one list of names applies to both runs, so one name fetches a pair. Each try named
is listed whole, with no limit. A name the run holds and did not place is in `not_listed`
with why: `no trace`, `unreadable trace`, `no leaf span` or `no outcome, not a timeout`. On
`compare`, a name only one run holds is in the other run's `not_listed` as `not in the run`.
A name that no run of the command holds is refused with exit code 1 and nothing written.

## What an import writes and a conversation prints

Three more things a product can read, each under the promise above.

**`poisson-trace.import/1`**, the document `poisson-trace import --json` prints. Every key it
holds is public: `schema`, `verdict`, `sentence`, `run`, `store`, `tool`, `files`, `declared`,
`started`, `rows`, `cases`, `repeats`, `outcomes`, `no_outcome`, `counts` and `next`, with
`pull` after a pull and `verdicts` after a `--verdicts` file was joined. The ones a product
reads by name:

| key | what it is |
|---|---|
| `rows` | how many rows the run holds |
| `outcomes.met`, `outcomes.missed` | how many rows passed, and how many failed |
| `no_outcome` | the rows with no outcome, counted by the reason |
| `tool` | the reader that read the files |
| `run` | the run's name |
| `files[].name`, `files[].sha256` | each file read: its name and the digest of its bytes |
| `declared` | what the command line declared, under the reader's own keys and in the reader's own words. `outcome_from` is `status`, `attr:KEY`, `evaluation:NAME` or `verdicts` for `otel`, and `status`, `feedback:KEY` or `metadata:KEY` for `langsmith` |
| `started.zone`, `started.note` | beside `started.at` and `started.from`, where the start was read from a file's name or the reader left a note |
| `pull` | what a pull did, after one |
| `verdicts` | the verdicts file joined, after one. A join does not change `declared` |

**`poisson-trace.conversation/1`**, the document `poisson-trace conversation` prints: `schema`,
`reader`, `versions`, `id`, `case`, `turns`, `tool_calls`, `ended`, `not_held`,
`capture_setting`, `note` and `readers`.
[The commands](commands.md#poisson-trace-conversation) says what each holds. It has no
`verdict` key.

**`poisson.trace-signals/1`**, the record every imported row holds in its `meta` under
`trace_signals`: `schema`, `case`, `repeat`, `outcome`, `failure_kind`, `error_type`,
`error_span_kind`, `wall_time_s`, `working_time_s`, `ttft_s`, `input_chars`, `output_chars`,
`input_tokens`, `output_tokens`, `cached_tokens`, `reasoning_tokens`, `total_tokens`,
`cost_usd`, `steps`, `horizon`, `llm_calls`, `tool_call_count`, `tool_error_count`,
`tool_calls`, `retries`, `score`, `scores`, `feedback`, `signals`, `source_id`, `started_at`,
`ended`, `service_name`, `service_namespace`, `service_version`, `deployment_environment`,
`memory_call_count` and `memory_calls`. This is the order Trace writes them in. A stored row may
hold them in another, so read them by name. Every key of it is public. The ones a product reads:

| key | what it is |
|---|---|
| `case` | the row's case |
| `failure_kind` | the kind of failure, decided at the import, or null |
| `steps` | how many steps the try took |
| `tool_call_count` | how many tool calls it made; `tool_calls` is the list of them |
| `source_id` | the conversation's id in the files, the word `poisson-trace conversation --conversation` takes; null for a reader that reads no conversations, and for the CSV an experiment's page downloads from LangSmith |
| `started_at` | when the conversation started, in UTC, or null; null wherever `source_id` is |
| `ended` | whether the conversation ended: true, false, or null; null wherever `source_id` is |
| `service_name` | the conversation's own service: `service.name` where the conversation started, or null |
| `service_namespace` | `service.namespace` there, or null |
| `service_version` | `service.version` there, or null: the version the import was checked on |
| `deployment_environment` | `deployment.environment.name` there, else the older `deployment.environment`, or null |
| `memory_call_count` | how many calls to a memory store the conversation made; null where the reader cannot tell |
| `memory_calls` | the list of them in the order they started, each `{operation, status, duration_s, error_type}`; null with the count |

Only `otel` fills the last six. Every other reader writes null in them, since its files name no
service and have no way to mark a memory call. For `otel`, null in one of the first four means
none was held where the conversation started, and an empty `memory_calls` means no span was marked
as a memory call. A `status` is `ok` or `error`, a `duration_s` is null for a call with no
recorded end, and an `error_type` is null for a call that did not fail.

An `otel` import also keeps, on each stored span that had them, `service.name`,
`service.namespace`, `service.version` and `deployment.environment.name`, each read on the span,
then its scope, then its resource. So a conversation that crossed services says which call ran in
which, and the row says where it started.

The words a memory call's `operation` takes are an open list. Today it is one of the seven
operations of OpenTelemetry's GenAI conventions (`search_memory`, `create_memory`,
`update_memory`, `upsert_memory`, `delete_memory`, `create_memory_store` and
`delete_memory_store`), or `memory` where the source says only that the span is a memory call, as
MLflow does. A reader that meets a word it does not know counts it as a memory call of an unnamed
operation.

The row's own `outcome` column is `met`, `missed` or null. A run imported by an earlier
version has none of `service_name`, `service_namespace`, `service_version`,
`deployment_environment`, `memory_call_count` and `memory_calls`, and one imported before 0.6.0
has no `source_id`, `started_at` or `ended` either; it reads as it did, and Trace does not
rewrite it. Import the files again to write them, or to name a conversation back from a row.

An id is written whole when it is printable, at most 80 characters long and not itself in the
written form, `sha256:` and 16 hex digits; any other is written in that form, from its digest. So
each id of a file is written its own way, and the word a row holds is always a word the command
takes. The four of a service are written the same way, on the row and on the span: one with a space
at either end is a digest too, and one that is only spaces is null.

## Checking a bundle

`poisson-trace handover --check DIR` reads a bundle and holds it to what this page says:

<!-- command -->
```
cd my-agent && poisson-trace handover --check bundle
```

<!-- output exit=0 -->
```
ok  bundle holds what it promises: a where verdict over one run, 6 files of the digests and sizes listed, result.json with every key of the table, and nothing Trace does not hand over

next: poisson-trace report bundle
```

It checks that every file `handover.json` and `artifact.json` list is there with the digest
and the size listed; that `result.json` has every key of the table above; that `steps` and
`timings`, when a `where` or `compare` bundle has them, have the keys and the types the last
section gives; that `scenario`, when a `where` or `compare` bundle has it, is an object with a
`name` that is not empty and `rows` and `run_rows` that are counts of rows, zero or more (on
`compare`, under each of `a` and `b`); that the first line of `report.md` is the verdict and the sentence of
`result.json`; and that nothing Trace never hands over is in it. It exits 0 when the bundle is whole. It exits 4 when it is not,
with one line that says what is wrong. It exits 1 when `DIR` is missing, is not a folder or
holds no `handover.json`. Run it in your own tests over what Trace wrote: it is the test both
sides share.

## What is never in a bundle

No file of a bundle holds a prompt, an answer or any other text of a try; no key and no
token; no hostname; and no absolute path of your machine. A store is named as you gave it
when that was a relative path, and by its last folder alone when it was not. No text in
`result.json` is longer than 400 characters, and the check refuses a bundle where one is.

## How the promise is kept

Renaming or removing a public key is a breaking change. The number at the end of the
`schema` moves, the check refuses a bundle of the old number and names the version that wrote
it, and the CHANGELOG says so. Adding a key moves nothing, so a reader passes over a key it
does not know. Trace's own tests hold every public key of each document as it is written
today, and fail when one is renamed or removed without the number moving.

## What the command line promises

- **`--version`** prints one line whose first two words are `poisson-trace <version>`. Nothing
  after them is promised, and a reader reads only those two. The Prove that answered is in
  `where/1` and `compare/1` under `prove.version`, and the Trace under `trace.version`.
- **`where RUN`** takes `--store ROOT`, `--event NAME` (repeatable), `--json`, and `--svg FILE`
  with `--force` to replace a file that exists.
- **`compare A B`** takes `--store ROOT`, `--event NAME` (repeatable), `--json` and
  `--max-mde-hr X`.
- **Exit 2, nothing on stdout,** with `--json` or without, when a counting verb (`where`,
  `compare`, `fix-check`, `changes`) is given no `--event` and no `trace.toml` gives the
  failures, and the command's other options are accepted. An option refused for itself, such as
  `--svg` naming a file that exists without `--force`, is refused first, exit 1.
- Each listed option keeps its name and meaning within this major version of Trace. An option
  is removed only through the deprecation window: the old name keeps working for two minor
  releases and at least 14 days, and prints one `note:` on stderr.

## The page, and the pages

`poisson-trace report DIR` writes `report.html` into a bundle and adds it to `handover.json`.
The page is the result for a person: the verdict line, the summary, every table, and the
curve drawn in the page. It has no script and loads nothing from the network, and the check
holds it to that. The recipe is [A page to send](recipes/a-page-to-send.md).

`poisson-trace ui` builds pages over a whole store: its runs and every verdict saved in it.
They are written under the store, in `.poisson/ui/trace/`, and open from disk. They are made
from the saved results and can be made again at any time.

## Beside an imported run

`poisson-trace import` writes a run into a store, and three records beside it:

- `.poisson/store.json` says who wrote the store, in the format `poisson.store/1`: `format`,
  `created_by` (a `tool` and its `version`), `created_at`, and `writers`, one entry for each
  tool that has written into the store, with its `tool`, its `version` and its `first_write`.
- `manifest.json` is the run's own record. Its `produced_by` says what made the run: `tool`
  and `version` (Trace's), `reader` (the tool whose files were read), `options` (what you
  declared for the import), and `from`, the files read, each with its `name` and its `sha256`.
- `events.jsonl` is the log of the import, one line for each event, in the schema
  `poisson.run-event/1`. Every line has `schema`, `at`, `kind` and `detail`. The kinds are
  `planned` (its detail: `run_id`, `reader`, `files` and `rows`), `started`, `progress` (its
  detail: `done`, `kept`, `errored` and `total`, in rows) and `finished` (its detail: `status`
  and `kept`). An import stopped with Ctrl-C before its run is complete ends with
  `interrupted` in place of `finished` (its detail: `kept` and the `status` `partial`), after a
  `progress` line that counts the rows the store holds; one stopped once the run is complete
  ends with `finished`.

An import stopped with Ctrl-C keeps the run it began, with its log. An import that is refused
once it has begun to write, such as on a full disk, takes back what it wrote: the run's folder,
the descriptor as it was before, and the store's `.poisson` folder, the store's folder and any
folder above it where the import made them. The same import can then be run again.

## Into MLflow or W&B

Trace builds no exporter. If you keep runs in MLflow or in W&B, each thing Trace writes maps
onto a run there, and every key the mapping needs is in the files above:

| what Trace writes | MLflow | W&B |
|---|---|---|
| an imported run's run record | a run: `run_name` the run's name, params the `options` of `produced_by`, tags `poisson.tool` and `poisson.run_id` | a run: `name` the run's name, `config` the same options |
| `events.jsonl` | an artifact file of that run | an artifact file of that run |
| a `where` verdict | a run tagged `poisson.kind=where`, the run's id as a param, the verdict as a tag, `table.parquet` as an artifact | a run of its own, `table.parquet` as a `wandb.Table`, the verdict in the summary |
| a `compare` verdict | a run tagged `poisson.kind=compare`, the two run ids as params, the verdict as a tag, `table.parquet` as an artifact | a run of its own, `table.parquet` as a `wandb.Table`, the verdict in the summary |
| a `fix-check` verdict | a run tagged `poisson.kind=fix-check`, the two run ids as params, the verdict as a tag, `table.parquet` as an artifact | a run of its own, `table.parquet` as a `wandb.Table`, the verdict in the summary |
| a `changes` verdict | a run tagged `poisson.kind=changes`, the two run ids as params, `table.parquet` as an artifact | a run of its own, `table.parquet` as a `wandb.Table` |
| a chart | an artifact file: the SVG, with its data file | a `wandb.Html` of the SVG, or an image |
