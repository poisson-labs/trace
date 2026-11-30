# From OpenTelemetry

Your agent writes OpenTelemetry traces. You ran two versions of it on the same inputs, and the
new one failed less often. This recipe checks whether that is a real difference. It starts
from the trace files you already have and runs no agent.

## 1. The traces

Get each version's traces into a file: a Collector's `file` exporter writes them as JSON
Lines, and so does the Python SDK's JSON file exporter. The
[OpenTelemetry page](../integrations/otel.md) says how, and which tools' traces were tested.

Here the files are two runs of a small stock-desk agent built with Strands Agents, on eight
cases run twice each, as Strands' own instrumentation wrote them: `old.jsonl` and `new.jsonl`
in `tests/fixtures/ingest/otel/strands/` in a clone of the repository. The commands run from
the clone's root.

## 2. Import each version

One import is one version. A trace does not say which input it was run on or whether the
agent did its task, so say three things: what one conversation is, here one trace; what pairs
the two versions' conversations, here the `case.id` attribute the test harness set on each
root span; and what counts as failed, here a root span that ended in error.

<!-- command -->
```
poisson-trace import otel tests/fixtures/ingest/otel/strands/old.jsonl \
  --store ./store --run old --episode-from trace --case-from attr:case.id --outcome-from status
```

<!-- excerpt exit=0 -->
```
ok  wrote run old to ./store: 16 rows, 8 cases, 2 repeats each; 10 passed, 6 failed
```

<!-- command -->
```
poisson-trace import otel tests/fixtures/ingest/otel/strands/new.jsonl \
  --store ./store --run new --episode-from trace --case-from attr:case.id --outcome-from status
```

<!-- excerpt exit=0 -->
```
ok  wrote run new to ./store: 16 rows, 8 cases, 2 repeats each; 14 passed, 2 failed
```

Each import also keeps what the spans recorded of a conversation, without its text: its
tokens, its tool calls and retries, how long it took, and the type of each error.

## 3. Check the fix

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

Six failures down to two looks like a fix. On eight inputs run twice each it is too few to
tell from chance. The report's Guidance section says how many repeats of each input would be
enough: run both versions that many times and import them again.

## 4. Where the old version's failures stop

<!-- command -->
```
poisson-trace where old --store ./store --event missed
```

<!-- excerpt exit=0 -->
```
ok  6 of 16 tries failed; each one's last step was a model call (not necessarily the cause)
```

A step is a span with no span under it: a model call or a tool call, not the agent span that
wraps them.

## What this does not do

- It does not run your agent, a Collector or a model; it reads the trace files you have.
- It does not make a comparison out of one run: import both versions, on the same inputs.
- It does not know whether an answer was right. A root span with no error can hold a wrong
  answer: read the outcome from an attribute, an evaluation result or a verdicts file then.
- It keeps no prompt, message, tool argument, tool result or error text.
