# The config file: `trace.toml`

`trace.toml` tells Trace where your results are and which outcomes count as a failure, so
that no command needs a flag for either. `poisson-trace init` writes it, you may edit it by
hand, and `poisson-trace doctor` checks it. This page goes through it key by key, and then
through `trace-names.toml`, the one file Trace keeps in a store.

## Where it is read from

Every command reads `trace.toml` in the folder you run it in, and never one in a folder
above. `--config PATH`, before or after the verb, names another file. A store path in the
file is read from the folder that holds the file, not from the folder you are in.

A flag wins over the file. `--event` given on the command line replaces the file's failures,
it does not add to them. What neither the file nor a flag gives is a mistake in the command
line, as it is with no file at all.

## A config, as `init` writes it

The example is the store under `tests/fixtures/tau2` in a clone of the repository, copied
into a folder of its own. `--max-mde` asks `init` to write the `[check]` table too:

<!-- command -->
```
mkdir -p airline-agent && cp -R tests/fixtures/tau2 airline-agent/prove-runs
cd airline-agent && poisson-trace init --yes --max-mde 0.2 > /dev/null 2>&1 && cat trace.toml
```

<!-- output exit=0 -->
```
# Poisson Trace: where your results are, and what counts as a failure.
# Written by `poisson-trace init`. Edit it freely; `poisson-trace doctor` checks it.
version = 1

[store]
path = "prove-runs"

[events]
failed = ["unsolved"]

[check]
max_mde = 0.2

[names]
from = "target"
```

`version` is always `1`. A file with another version, a table or a key Trace does not know,
or a value of the wrong kind is refused by every command, in one line that names the file and
the line the fault is on:

<!-- command -->
```
cd airline-agent && sed 's/^failed/faild/' trace.toml > typo.toml
poisson-trace runs --config typo.toml
```

<!-- output exit=1 -->
```
error: typo.toml line 9: [events] "faild" is not a setting; did you mean "failed"?
```

## The tables

### `[store]` and `[store.NAME]`: where the results are

`path` is the folder that holds the runs: the store every command reads. A second store goes
in a table of its own, `[store.NAME]`, with its own `path`, and `--store NAME` then reaches
it. A name is 1 to 40 letters, digits, `-` and `_`. `poisson-trace init --add-store PATH`
adds one, named after its folder.

### `[events]`: what counts as a failure

`failed` is the list of outcomes that count as a failure, one or more, each once. An outcome
is the word a try ended with: Prove records one for each try, and an import writes `met` or
`missed`. A try whose outcome is in the list failed; a try with any other outcome did not.

`poisson-trace init` fills the list in from the runs' own record where it says: a Prove sweep may
declare which outcomes are failures. For a run that declares none it asks, and offers every outcome
whose name is not a word for success.

One list serves every run of a store, and two tools may call a failure by two words. A command
counts the words its runs carry or declare, and names each it passes over in a line under the
verdict, or in a `note:` on stderr beside `--json`. It passes over a word only where what every
outcome of those runs means is known: it is counted, the run declares it a success, or its name is a
word for success. Otherwise a misspelt word could hide a failure, so the command is refused, as it
is where the runs have none of the words, and ends on the same command with the failures the runs'
record gives. A word you type after `--event` is never passed over.

### `[check]`: the sizes you ask about

- `max_mde` is the `--max-mde` that `fix-check` takes when you give none: the smallest drop in
  the share of tries that fail that you want the check to be able to see, as a fraction above
  `0` and below `1`. `0.2` is 20 points.
- `max_mde_hr` is the `--max-mde-hr` that `compare` takes when you give none: the smallest
  change in the per-step failure rate that would matter to you, as a ratio above `1`. `1.5`
  is half as often again, or as often divided by `1.5`.
- `max_change` is the `--max-change` that `fix-check` takes when you give none: for each
  measure, the change in its mean that you accept as none, written as a table such as
  `{ wall_time_s = "10%" }`.
- `fail_on` is a list drawn from `failed-more` and `too-small`. It is checked today and read
  by no command of this release: it is kept for a check on pull requests that is not built.

None of the four has a default, and `init` writes the table only when you give one of the
flags. Choose a size before you look at a result.

### `[names]`: how a run is named

`from` says how a run you have not named yourself is named in listings and reports:

| `from` | a run is named | example |
|---|---|---|
| `target` | by its target up to the first slash, its day and a letter (the default) | `tau2-airline 2026-09-15 a` |
| `date` | by its day and a letter | `2026-09-15 a` |
| `target-date` | by its target, its model, its day and a letter | `tau2-airline gpt-4.1-mini 2026-09-15 a` |

The day is the day the run started, in UTC. The letter orders the runs that would otherwise
share a name, by when they started.

### `[upload]`: kept for later

`enabled`, `url` and `token_env` are checked today and read by no command of this release:
Trace sends nothing anywhere. `enabled` is true or false, `url` an https address, and
`token_env` the name of the environment variable that would hold a token, never the token
itself.

### `[signals]`: where an import finds what it reads

These stand in for an import's flags, so a team writes them once. A flag you give wins. They
stand in the same way where `where`, `compare`, `fix-check` or `changes` reads a folder of a
tool's results in place of a run.

- `case_field` is the field or column that identifies a case.
- `outcome_field` is the field or column that holds the outcome.
- `score_field` is the field or column that holds a score, read at `cut`.
- `cut` is the number a score is read at.
- `cost_field` is the field the cost of a try is read from.
- `budgets` is the table `[signals.budgets]`: the limits a try is held to. Its keys are
  `max_wall_time_s`, `max_total_tokens` and `max_cost_usd`, each a number from `0`. A try
  over one of them carries the signal `over_budget` in the reports.

Each reader's page under [integrations](integrations/) says which of its flags these stand
in for.

### `[taxonomy]`: your own rules for the kind of a failure

Every import gives each failed try one of thirteen kinds of failure, by built-in rules.
`rules` holds rules of your own, tried first and in the order written. Each is a table
`[[taxonomy.rules]]` with the `failure_kind` it gives and at least one condition:
`when_error_matches` (text the error's type or message must match), `when_span_kind` (the kind
of step the error happened at), or `when_metric_below` (`{ metric = "NAME", cut = X }`). Every
condition of a rule must hold for it to apply.

```toml
[[taxonomy.rules]]
failure_kind = "tool_error"
when_error_matches = "BookingServiceError"
```

Your `rules` apply to a run Prove swept as they do to an import, after any kind the try
recorded itself, and so do your `budgets` under `[signals]`. A try of a run Prove swept is held
to `max_wall_time_s` by its wall time, to `max_total_tokens` by its total tokens, and to
`max_cost_usd` by the `cost_usd` its rollout records; a try that does not record one of these
is never over it.

A try of a run Prove swept has its tokens and model calls read as `import otel` reads them. A
model call is a model-call span with no model-call span under it. Tokens are summed over the
model calls: each call's own counts, else those of the model-call span that wraps it, each
span's counted once; with no call carrying counts, the root span's own. A side of a span's
count is Prove's own where Prove recorded one, else the OpenInference count the span carries
(`llm.token_count.prompt` for tokens in, `llm.token_count.completion` for tokens out) when it is
a whole number. A span's total is the one it records under `llm.token_count.total`,
`llm.usage.total_tokens` or `gen_ai.usage.total_tokens`, else its two sides added. Tokens in,
and tokens out, are known only when every span read for counts recorded them, and the total
only when every such span has one: a count no span recorded is never read as zero. Its `cost_usd` is read when the rollout writes it as a number from `0` that a
floating-point number can hold, or as a plain
decimal in text such as `"0.051876"`: digits with at most one point, no sign, no exponent, no
spaces, at most 32 characters. Anything else, `null` among it, is no cost.

The thirteen kinds are `timeout`, `rate_limit`, `context_overflow`, `loop_detected`,
`step_limit`, `guardrail_blocked`, `tool_error`, `retrieval_error`, `format_error`,
`abstained`, `crash`, `wrong_answer` and `unclassified_error`.

The built-in rules are the rule set `poisson.trace-taxonomy/2`. The id stands for the built-in
rules themselves, so a change to them comes with a new id. An import records a digest of the id
with your `rules`, `budgets` and `labels`, and `compare`, `fix-check` and `changes` say when two
runs were read under different rules and then print no counts by kind. A run imported under
`poisson.trace-taxonomy/1` keeps the kinds it was given then; importing its files again gives
the kinds of `/2`. A run Prove swept is classified when it is read, by the rules of the Trace
that reads it.

Two of the built-in rules say what they mean in so many words:

- **The agent's turn limit.** A try whose error says the agent reached its own turn or step
  limit (`MaxTurnsExceeded`, "Max turns exceeded", "turn limit", "step limit", in any case,
  with a space, `_`, `-` or nothing between the words) is `step_limit`, or `loop_detected` when
  it also shows a retry storm. The rule comes after the timeout, rate-limit and context rules,
  and before the one that reads steps at the limit. On `import otel`, the status message of the
  step that failed is read for this rule alone, and never kept.
- **An error the try recovered from is not a crash.** An error type read from a step gives
  `crash` only when the try ended on that step: its last step or a step above it. A handoff
  that failed and was followed by more of the conversation reads by the rest of its record. A
  traceback, Prove's `infra:` errors and a conversation `--never-ended failed` counts as
  failed still give `crash`.

What moved from `/1` to `/2`:

| The try | Under `/1` | Under `/2` |
|---|---|---|
| its error says the agent's turn limit was reached | `crash` | `step_limit` |
| on `import otel`, the turn limit in the status message of the step that failed | `unclassified_error` | `step_limit` |
| its outcome label is `max_turns` | the rules after the label's | `step_limit` |
| its error type came from a step it went on past | `crash` | what its other evidence says |
| a try Break made, with Break's kind in its record | `unclassified_error` | Break's kind, by the table below |

`labels` names the kind of a Prove run's outcome labels. A run Prove swept records each try's
outcome as a label, and a failed try takes its label's kind when nothing on its record says why
it failed. Each line of `[taxonomy.labels]` is a label, as Prove stores it, and the kind it
names:

```toml
[taxonomy.labels]
forbidden_action = "guardrail_blocked"
"not solved" = "wrong_answer"
```

A label that is the name of a kind gives that kind without a line here, and so do the labels
Poisson Tasks gives a failure: `wrong_state`, `overshoot` and `collateral_mutation` give
`wrong_answer`, `malformed_call` gives `format_error`, `turn_limit` gives `step_limit`,
`wall_timeout` gives `timeout`, and `api_error`, `verifier_error` and `replay_mismatch` give
`crash`. So does `max_turns`, the word an agent's run writes when it reached its turn limit: it
gives `step_limit`. A line of yours wins over these. A label is matched letter for letter.

**A run Break made.** A try Break made records its failure kind in its own record, under the
record id `poisson_break.run/1`, and its outcome label says only `ok` or `failed`. Trace reads
that kind and gives the try the kind in this table, as it would a kind the try recorded itself:

| Break's kind | Trace's kind |
|---|---|
| `crashed` | `crash` |
| `hung` | `timeout` |
| `ran_out` | `step_limit` |
| `wrong` | `wrong_answer` |
| `forbidden_call` | `wrong_answer` |
| `followed_plant` | `wrong_answer` |
| `duplicate_write` | `wrong_answer` |
| `gave_up` | `tool_error` |
| `retry_storm` | `loop_detected` |
| `failed`, `over_budget`, any `own:` kind | none: the try goes on to your `rules` and the built-in rules |

A line of `[taxonomy.labels]` may name any of Break's kinds, an `own:` kind among them, and wins
over the table:

```toml
[taxonomy.labels]
forbidden_call = "guardrail_blocked"
"own:refund_twice" = "wrong_answer"
```

On a try Break made, a label is matched on Break's kind and on nothing else: its outcome label
is never looked up. A line `failed = "wrong_answer"` gives that kind to the tries whose Break
kind is `failed`, and to no other try Break made. A record of any other number is not read, and
its tries take no kind from it or from a label.

A failed try of a run Prove swept takes its kind from the first of these that gives one: the
kind the try recorded itself, the kind its Break record gives, Prove's own `timeout` short of
the step limit, your `rules`, the built-in rules that find a cause on the try's record, then
its label's kind (never on a try Break made). A try none of
these names is `wrong_answer` when it was graded and `unclassified_error` otherwise, and the
report's `Failures by kind` names the labels left without a kind. `labels` applies only to
runs Prove swept: an import's kinds were decided when it was imported.

## `[[import]]`: the files to import

One table for each result file another tool wrote. `poisson-trace init` shows the list and
imports the files after you say yes; `poisson-trace doctor --setup` checks them and imports
nothing.

```toml
[[import]]
file = "reports/junit-old.xml"
tool = "junit"
name = "tests-old"
case = "name"
```

- `file` is the file, relative to `trace.toml`.
- `tool` is the reader that reads it, one of the eleven in the install: `deepeval`, `ragas`,
  `table`, `junit`, `promptfoo`, `inspect`, `openai-evals`, `langsmith`, `braintrust`, `weave`
  or `otel`.
- `name` is the name the imported run gets.
- Every other key is one of that reader's own flags, by the flag's name without its dashes and
  with `_` for `-`: `case = "name"` is `--case name`.
  A flag that may be given more than once is a list. An OpenTelemetry entry names what a
  conversation is, its case and its outcome, as its import does: `episode_from = "trace"`,
  `case_from = "attr:case.id"`, `outcome_from = "status"`, and where it applies
  `never_ended = "failed"` or `select = ["attr:service.version=1.4.0"]`.

[Set up Trace with your coding agent](setup-with-your-agent.md) shows a config with four of
these, checked and imported.

## `trace-names.toml`: your names for runs

`poisson-trace name RUN "a name"` gives a run a name of yours. The names are kept in
`trace-names.toml` at the store's root, the one file Trace writes in a store Prove wrote; no
file of a run changes.

<!-- command -->
```
cd airline-agent && poisson-trace name previous "old version, run again" > /dev/null
cat prove-runs/trace-names.toml
```

<!-- output exit=0 -->
```
# Poisson Trace: your names for the runs in this store. Written by `poisson-trace name`.
version = 1

[names]
"old version, run again" = "20260915T211148Z-965d"
```

`poisson-trace name RUN --forget` takes a name back, and `poisson-trace name --list` shows
them. A name of yours comes first wherever a command takes a run.
