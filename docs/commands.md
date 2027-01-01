# The commands

`poisson-trace` has thirteen verbs. This page shows the help of the command and of every verb,
whole and as the installed command prints it, in the order the command lists them. Before the
verbs, it says what they all share: how a run is named, where the store and the failures come
from, the forms a result prints in, and the exit codes.

## The command

<!-- command -->
```
poisson-trace --help
```

<!-- output exit=0 -->
```
usage: poisson-trace [-h] [--version] [--plain] [--store PATH] [--config PATH]
                     VERB ...

Poisson Trace reads the runs Prove has stored and the results eleven other tools wrote, and
says where in the workflow their episodes died, and whether a change made them fail less. A
store is the folder Prove writes its runs into; a run is one stored sweep, and its episodes are
its rows. Every number prints with what the runs could not have detected.

A run is named by a name you gave it with poisson-trace name; by the name it has from its
manifest, the record Prove keeps of it (its target, the day it started in UTC and a letter, such
as "tau2-airline 2026-09-15 a"); by latest or previous, the newest complete runs, or
latest:TARGET and previous:TARGET, a target's ("latest:tau2-airline"); by its number in the
runs listing ("#3"); or by its full id.

Results another tool wrote (DeepEval, Ragas, a table of results, JUnit reports, promptfoo,
Inspect, OpenAI Evals, LangSmith, Braintrust, Weave, OpenTelemetry traces) are read in
with poisson-trace import. where, compare, fix-check and changes also take a folder in a
run's place, when no stored run answers to the word: a run Prove stored, a store of one run,
or one tool's result files, read with the flags poisson-trace import takes for that tool.
Nothing is written; the folder's name is the run's name in the report.

To begin, run poisson-trace init: it finds the results already here, settles what counts as a
failure and writes trace.toml, from which every verb then takes its store and its failures.
Then poisson-trace doctor says whether this environment is ready.

options:
  -h, --help   show this help message and exit
  --version    print the versions of Trace, Prove and Python
  --plain      print plain text with no colour, as on a pipe; may come before
               or after the verb
  --store PATH
               with no verb, open the terminal app on this store, a folder or
               a name trace.toml gives (default: the store trace.toml names)
  --config PATH
               with no verb, open the terminal app on this config file
               (default: trace.toml in the current folder, if any)

verbs:
  VERB
    init       guided setup: finds your results, asks what counts as a
               failure, writes trace.toml
    runs       the runs of a store, newest first, with their names and numbers
    name       give a stored run a name of yours, take it back, or list the
               names
    where      where in the workflow the episodes of one stored run died
    compare    a before (A) and an after (B), compared
    fix-check  an old and a new version re-run on the same inputs, compared
    changes    the inputs whose failure share moved between two runs
    import     read in the results another tool wrote, as one new run of a
               store
    conversation
               print one conversation of your trace files as JSON, with its
               text; nothing is kept
    doctor     whether this environment is ready, and what to run when it is
               not
    handover   check a handover bundle --out wrote: every key of the table
    ui         build the pages over a store's runs and saved verdicts, opened
               from disk
    report     write a handover bundle's verdict as one HTML page into it

examples:
  poisson-trace runs --store prove-runs --event unsolved
  poisson-trace where previous --store prove-runs --event unsolved --at 20
  poisson-trace fix-check previous latest --store prove-runs --event unsolved \
      --inputs all --max-mde 0.2
```

`poisson-trace` with no verb opens the terminal app on a terminal ([the app](app.md)).
`python -m poisson_trace` is the same command.

## What every verb shares

**The store and the failures.** A store is a folder of runs, and the failures are the
outcomes that count as one. `--store` and `--event` give them on the command line, and
`--event` may be given more than once. With a `trace.toml` in the current folder, or the file
`--config` names, every verb takes both from it and needs neither flag
([the config page](config.md)). There is no default store.

**Naming a run.** Wherever a verb takes a run, it takes any of these:

- a name you gave it with `poisson-trace name`;
- the name it has from its manifest, such as `"tau2-airline 2026-09-15 a"`;
- latest or previous, the newest and the second newest complete run, and `latest:TARGET` or
  `previous:TARGET` for the same among one target's runs;
- its number in the `runs` listing, `#1` for the first row, which a shell needs quoted: `"#1"`;
- its full id.

A word that reaches no run, or two runs, is refused and never guessed. Latest and previous go by when
each run started, and are refused, naming the runs to give instead, where the start times
cannot order the runs: two runs that started at the same moment, an imported run whose
start is only the time its file was written, or a start with no time zone, or from a file's name,
within about a day of another. In place of a run,
`where`, `compare`, `fix-check` and `changes` also take a folder of another tool's result
files, read with the flags `poisson-trace import` takes for that tool, what `[signals]` stands in
for among them. Nothing is kept: the runs are read into a store made in the system's temporary
folder, which is removed before the command ends.

**What a verb prints.** The first line is the verdict: a word (`ok`, or one of *different*,
*no significant difference* and *too small to tell*) and a sentence. Then comes the report,
and last a line `next:` with the command to run next. Where that command needs a size to ask
about and your config sets none in `[check]`, the line carries one for you to change:
`--max-mde-hr 1.5` for `compare` and `--max-mde 0.2` for `fix-check`. On a pipe the report is
plain text. On a terminal the same facts are drawn with colour and wrapped to the window; `--plain` prints
the plain text there too, and so does `NO_COLOR` set to anything. `--json` prints the result
as one JSON document and nothing else, the same bytes whenever the inputs are the same.

A run Prove stored with a note, what `poisson-prove sweep --note` recorded as changed for it,
has the note on a line of its own directly under the run's line in the report: `note:` in
`where` and `compare`, `note (old):` and `note (new):` in `fix-check`, and `note (A):` and
`note (B):` in `changes`. The pages, the HTML report and the terminal app show it there too. A
note Prove reads as none is not shown, and `--json` does not carry it.

**Options that are everywhere.** `--help` on the command and on every verb. `--version`
prints the versions of Trace, Prove and Python. `--debug` prints the details of an
unexpected failure on stderr; without it they go to `~/.cache/poisson-trace/errors.log`, and
one line names that file. An option may come before or after the verb. An option cut short,
such as `--ev` for `--event`, is refused.

**Refusals.** A refusal or a mistake in the command line is one line on stderr that opens
`error:`, with nothing on stdout. Where a command would move you on, it follows on a line of
its own that opens `next:`. A store written in a newer format than this Trace reads is refused
before anything in it is read, in one line such as
`error: the store at prove-runs holds poisson.store/2, a newer format than this Trace reads (poisson.store/1)`.
An installed Prove that lacks something Trace imports from it is refused in one line with exit
code 1 and no `next:` line, such as
`error: Poisson Trace reads stored runs through Prove (the poisson-prove package, version 0.7.4 or later) and found poisson-prove 0.9.0, which has no poisson_prove.store.RunTally`,
and `doctor`'s Prove check fails on it with
`poisson-prove 0.9.0 is installed and has no poisson_prove.store.RunTally, which Trace imports from it`
and exit code 4. A store whose `.poisson/store.json` is not a store descriptor is refused in
one line with exit code 1, and nothing is read, saved or handed over: by `--save` and `--out`,
by every verb that reads the store, and by `ui`, `name` and `init`:
`error: prove-runs/.poisson/store.json is not a store descriptor (not a JSON object); nothing was written`,
or `(JSONDecodeError)` in the brackets for a file that is not JSON. `doctor` fails its config
check on such a store, with exit code 4 and that sentence after the config's name:
`config    trace.toml: prove-runs/.poisson/store.json is not a store descriptor (not a JSON object); nothing was written`.

## Exit codes

| code | meaning |
|---|---|
| `0` | the result is printed, whatever it says; *too small to tell* is a result |
| `1` | refused; nothing was written |
| `2` | the command line is wrong |
| `3` | a failure after work started, or an unexpected failure |
| `4` | a check you asked for did not pass: `doctor` not ready, `handover --check` not whole |
| `130` | stopped with Ctrl-C |

Codes `0` and `2` are stable: a script may rely on `0` for any printed result, *too small to
tell* included, and on `2` for a command line that is wrong.

## What the JSON promises

Every document `--json` prints, and the `result.json` of a bundle, opens with its schema id,
such as `poisson-trace.where/1`. Within one number no public key is renamed or removed, and
keys are only added. A public key is any key that does not start with an underscore; one that
does is internal and may change in any release. `poisson-trace.where/1`,
`poisson-trace.compare/1` and `poisson-trace.fix-check/2` are stable under this promise:
`where/1` and `compare/1` with `steps`, `timings` and `--timings-of`. The whole promise, and
what the main keys mean, are on [the handover page](handover.md#what-resultjson-promises).

## `poisson-trace init`

`init` sets Trace up in a folder: it finds the results there, asks which outcomes count as a failure, and writes `trace.toml`. It runs nothing. With `--agent` it writes a setup file for your coding agent instead ([Set up Trace with your coding agent](setup-with-your-agent.md)).

<!-- command -->
```
poisson-trace init --help
```

<!-- output exit=0 -->
```
usage: poisson-trace init [-h] [--agent] [--repo DIR] [--print] [--store PATH]
                          [--add-store PATH] [--event NAME]
                          [--names from=FORM] [--import] [--no-import]
                          [--metric NAME] [--cut recorded|X] [--below]
                          [--above] [--case name|input|position|var:NAME|test]
                          [--case-column COLUMN] [--outcome-column COLUMN]
                          [--failed VALUE] [--max-mde X] [--max-mde-hr X]
                          [--fail-on LIST] [--force] [--config PATH] [--yes]
                          [--json] [--debug]

Finds the results already in this folder's tree (the stores Prove wrote, and the
result files of the readers in this install), asks which store to start with when
there are several, or offers to import the result files when there is no store,
asks which outcomes count as a failure, shows the runs' names, and writes
trace.toml once, after the last answer. Every verb then takes its store and its
failures from it. It runs nothing, spends nothing and writes under no store but
the runs an import you agree to writes. Every question has a flag: with --yes it
asks nothing. It never searches the home folder or a folder above it.
On a trace.toml with [[import]] files not imported yet, as your coding agent
writes one, it shows them and asks whether to import them. With --agent, it
writes instead the setup your own coding agent follows (a skill and the prompt
to give it), in the two folders coding agents read skills from, and nothing else.

options:
  -h, --help            show this help message and exit
  --agent               write the setup your own coding agent follows, a skill
                        and its prompt, instead of setting up here; it makes
                        no model call and reads no key
  --repo DIR            with --agent: the repository to write the setup into
                        (default: this folder)
  --print               with --agent: print the skill and write nothing
                        (default: write the files)
  --store PATH          a store to set up, and nothing is searched;
                        repeatable: the first is the store every verb reads,
                        each other is named by its folder (default: the one
                        found here, or the one you pick)
  --add-store PATH      add the store at PATH to the config there already,
                        named by its folder; nothing else is asked or changed
                        (no default)
  --event NAME          an outcome that counts as a failure; repeatable
                        (default: the failures the newest 20 runs declare in
                        their own record; for a run that declares none, every
                        outcome whose name is not a word for success, shown
                        for you to confirm)
  --names from=FORM     how a run with no name of yours is named: from=target,
                        from=date or from=target-date (default: from=target)
  --import              import the result files found when there is no store,
                        without the question
  --no-import           leave them as they are and write the config with no
                        store
  --metric NAME         for the import: the metric, or the score column, to
                        read (no default)
  --cut recorded|X      for the import: where a score misses; recorded, for
                        DeepEval's own decision, or a number with --below or
                        --above (no default)
  --below               for the import: a score under the cut missed it
  --above               for the import: a score over the cut missed it
  --case name|input|position|var:NAME|test
                        for a DeepEval import: what identifies a test case
                        across versions (name, input or position); for JUnit
                        reports, name reads them by the test's name alone; for
                        a promptfoo import, var:NAME, the test variable NAME,
                        or test, the test's position (no default)
  --case-column COLUMN  for a Ragas import or a table's: the column that
                        identifies a case (no default)
  --outcome-column COLUMN
                        for a table's import: the column that holds each row's
                        outcome (no default)
  --failed VALUE        for a table's import: a value of the outcome column
                        that means a failure; repeatable (no default)
  --max-mde X           the largest detection limit fix-check and the check
                        accept, written to [check] (no default; written only
                        when given)
  --max-mde-hr X        the smallest change in the per-step failure rate that
                        would matter to you, as a ratio above 1: 1.5 is half
                        as often again, or as often divided by 1.5; written to
                        [check] (no default; written only when given)
  --fail-on LIST        the check's results that fail its job, comma-
                        separated: failed-more, too-small or both (no default;
                        written only when given)
  --force               replace a config that is there already
  --config PATH         the config file to write (default: trace.toml in the
                        current folder)
  --yes                 ask nothing: every answer from a flag or its default
  --json                print the JSON structure instead of the report
  --debug               on an unexpected failure, print its details on stderr
                        as well as in the log

examples:
  poisson-trace init
  poisson-trace init --yes --store prove-runs --event unsolved
  poisson-trace init --add-store imported
  poisson-trace init --agent
```

**How it searches.** `init` looks in the folder you run it in and the folders below it, six
deep, in name order, and reads at most 10,000 entries; it says so when it stops short. It
skips `.git`, `.venv`, `venv`, `node_modules`, `__pycache__`, `.work`, `site-packages` and
every folder whose name opens with a dot but `.deepeval`, and it follows no link. It never
searches your home folder or a folder above it: there, name the store with `--store`.

**What it asks.** On a terminal it asks on stderr and reads your answers a line at a time:
which store to start with, when it finds several; which outcomes count as a failure, showing
the outcomes of the newest 20 runs with a guess in brackets (every outcome whose name is not
a word for success, such as `solved`, `passed` or `met`); and, when it finds result files and
no store, whether to import them, with the import's own questions. An answer the files cannot be
read by is asked for again. A flag they cannot be read by, or tables that share too few columns
for any answer, end the setup before the first question. It writes `trace.toml`
once, after the last answer: until then, Ctrl-C leaves nothing behind. A `trace.toml` that is
there already is kept unless you give `--force`. Where stdin is not a terminal, `init` is
refused unless you give `--yes`, which takes every answer from its flag or its default.

## `poisson-trace runs`

`runs` lists the runs of a store, newest first, each with its name, its rows, how many of them failed, and whether it carries traces.

<!-- command -->
```
poisson-trace runs --help
```

<!-- output exit=0 -->
```
usage: poisson-trace runs [-h] [--store ROOT] [--event NAME] [--config PATH]
                          [--all] [--json] [--debug]

Lists the runs of a store, newest first: each complete run's number, its name, its
rows, how many of them failed for the --event names, whether any row carries a
trace (where and compare read traces; fix-check and changes do not need them), when
it started (UTC) and its status. The newest 50 complete runs are listed. A run's
number, such as "#1", names it to every verb.

options:
  -h, --help     show this help message and exit
  --store ROOT   the folder Prove stored the runs in, or the name of a store
                 trace.toml names (default: the store trace.toml names)
  --event NAME   an outcome that counts as a failure in the failed column;
                 repeatable (default: the failures trace.toml names, else
                 none, and the column is not counted)
  --config PATH  the config file to read (default: trace.toml in the current
                 folder, if any)
  --all          list every run, partial runs and those past the newest 50
                 included
  --json         print the JSON structure instead of the report
  --debug        on an unexpected failure, print its details on stderr as well
                 as in the log

examples:
  poisson-trace runs --store prove-runs --event unsolved
```

Where the runs carry no traces and two of them ran the same inputs, the last line is the
`fix-check` of those two, the older first, and runs as printed. When the start times cannot tell
which is older, the line holds `OLDER` and `NEWER` in place of the two names and says which runs
they are: put each name in its place, the older one first. Run as it stands, it stops with an
error. They cannot tell where one is only a file's own time, where both are one moment, or where
one was read with no zone, or from a file's name, and the two are within about a day of each
other. The lines `import`, `where` and `doctor` end on do the same.

A run that Poisson Break stored as part of a hunt is a fault put on an agent, not a version of
it. `runs` and `where` offer no comparison with one. `fix-check`, `compare` and `changes` refuse
`previous` and `latest` where the word reaches one, and say so: give the two versions by name. Name
two such runs yourself and `fix-check` compares them. `where latest` is about one run, so it
answers on a hunt's run as on any other.

## `poisson-trace name`

`name` gives a run a name of yours, takes one back, or lists them. The names are kept in `trace-names.toml` at the store's root ([the config page](config.md)).

<!-- command -->
```
poisson-trace name --help
```

<!-- output exit=0 -->
```
usage: poisson-trace name [-h] [--store ROOT] [--config PATH] [--forget]
                          [--list] [--debug]
                          [RUN] [NAME]

Gives a stored run a name of yours, which every verb then takes for the run and
every report shows. The names are kept in trace-names.toml at the store's root; no
run's own files change. --forget takes a name back, and the run goes by the name it
has from its manifest again. --list shows the names of yours.

positional arguments:
  RUN            the run to name, by its name, latest, previous or its number
                 in the runs listing ("#3")
  NAME           the name to give it, at most 80 characters

options:
  -h, --help     show this help message and exit
  --store ROOT   the folder Prove stored the runs in, or the name of a store
                 trace.toml names (default: the store trace.toml names)
  --config PATH  the config file to read (default: trace.toml in the current
                 folder, if any)
  --forget       take back the name of yours that RUN has
  --list         list the names of yours
  --debug        on an unexpected failure, print its details on stderr as well
                 as in the log

examples:
  poisson-trace name previous "tau2 old re-run" --store prove-runs
  poisson-trace name --list --store prove-runs
```

## `poisson-trace where`

`where` reads one run and says at which step, and at which kind of step, its failing tries stopped. It needs a run that carries traces. The recipe is [A first look](recipes/first-look.md).

<!-- command -->
```
poisson-trace where --help
```

<!-- output exit=0 -->
```
usage: poisson-trace where [-h] [--store ROOT] [--event NAME] [--config PATH]
                           [--by kind|step] [--at STEP] [--timings]
                           [--timings-of HASH:REPLICATE] [--scenario NAME]
                           [--boot B] [--seed S] [--svg FILE] [--force]
                           [--save] [--out DIR] [--json] [--debug]
                           RUN

The share of one stored run's episodes not yet failed at each step index, the
median step of the failed ones, and where they stopped, by kind of step. An
episode failed when its outcome is one of the --event names; finishing otherwise
and timing out are ends of their own, and an episode at the capture cap counts as
still going up to its last recorded step.

positional arguments:
  RUN                   the run, by its name, latest, previous or its number
                        in the runs listing ("#3"), or a folder of results

options:
  -h, --help            show this help message and exit
  --store ROOT          the folder Prove stored the runs in, or the name of a
                        store trace.toml names (default: the store trace.toml
                        names)
  --event NAME          an outcome that counts as a death; repeatable
                        (default: the failures trace.toml names)
  --config PATH         the config file to read (default: trace.toml in the
                        current folder, if any)
  --by kind|step        label the step an episode died at by the kind of its
                        last step, or by the nearest name above it: a step
                        name, a tool's, a graph node's or an agent's (default:
                        kind)
  --at STEP             a step to read the curve at; repeatable (no default)
  --timings             also put each conversation's step times in the JSON:
                        when each step started and how long it took (no
                        default: left out)
  --timings-of HASH:REPLICATE
                        also put in the JSON the step times of only the
                        conversation with this config hash and replicate
                        index; repeatable, and implies --timings (no default:
                        with --timings, every conversation)
  --scenario NAME       read only the conversations of this scenario: the
                        run's scenario value as Prove stored it, matched
                        exactly (no default: every conversation)
  --boot B              bootstrap resamples of the inputs, for the bands
                        (default: 1000)
  --seed S              the bootstrap's seed (default: 0)
  --svg FILE            also write the curve as an SVG file; a file that
                        exists is refused without --force (no default)
  --force               let --svg or --out replace what exists
  --save                save the verdict as an artifact in the runs' store,
                        under .poisson/artifacts (no default: nothing is
                        written without it)
  --out DIR             also write the saved verdict as a handover bundle into
                        DIR, created; a DIR that exists is refused without
                        --force (no default)
  --json                print the JSON structure instead of the report
  --debug               on an unexpected failure, print its details on stderr
                        as well as in the log

examples:
  poisson-trace where previous --store prove-runs --event unsolved --at 20
```

With `--json`, `where` also prints `steps`: for every step, how many tries reached it and how
many ended there. With `--timings` it adds `timings`, each try's step times, and with
`--timings-of HASH:REPLICATE` the `timings` of the tries named only. Neither key is in the
report. Their layout is on [the handover page](handover.md#steps-and-timings).

`--scenario NAME` reads only the conversations of one scenario: the rows whose `scenario`
value, as Prove stored it in the run's config, is NAME, matched exactly, with no change of case,
spaces or Unicode form. Every number is computed on those rows as if the run held no others:
the tally, the placement, the curve and its band, the kinds, `steps` and `timings`. `--event` is
still checked against the whole run, and an outcome the run carries and the scenario does not
is allowed, with a line saying so. The report names the scenario, and `--json` adds one key
after `run`, `scenario`, with the name, the scenario's rows and the run's rows; without the
option the output is what it was. A name is one line of at most 80 characters, given once. A
name the run does not hold (the names it holds are listed), a run with no scenarios and an
imported run are refused with exit code `1`. `fix-check` and `changes` read whole runs and do
not take it.

## `poisson-trace compare`

`compare` reads two runs, a before and an after, and says whether, over all steps, the tries still running fail more or less often in one than in the other. It needs runs that carry traces.

<!-- command -->
```
poisson-trace compare --help
```

<!-- output exit=0 -->
```
usage: poisson-trace compare [-h] [--store ROOT] [--event NAME]
                             [--config PATH] [--by kind|step] [--at STEP]
                             [--timings] [--timings-of HASH:REPLICATE]
                             [--scenario NAME] --max-mde-hr X [--alpha A]
                             [--verdicts FILE] [--save] [--out DIR] [--force]
                             [--json] [--debug]
                             A B

Two stored runs, a before (A) and an after (B), compared: whether, over all steps,
tries still running fail more or less often after the change, by the log-rank test
stratified by config cell over the cells both runs carry; the ratio of the two
rates and its range; and one of three lines: different, no significant difference,
or too small to tell. No significant difference means the whole range lies inside
the size asked about, on enough tries, not that no change is there. --max-mde-hr is
the smallest change that would matter to you, and it has no default.

positional arguments:
  A                     the run before the change, by its name, latest,
                        previous or its number in the runs listing ("#3"), or
                        a folder of results
  B                     the run after the change

options:
  -h, --help            show this help message and exit
  --store ROOT          the folder Prove stored the runs in, or the name of a
                        store trace.toml names (default: the store trace.toml
                        names)
  --event NAME          an outcome that counts as a death; repeatable
                        (default: the failures trace.toml names)
  --config PATH         the config file to read (default: trace.toml in the
                        current folder, if any)
  --by kind|step        label the step an episode died at by the kind of its
                        last step, or by the nearest name above it: a step
                        name, a tool's, a graph node's or an agent's (default:
                        kind)
  --at STEP             a step to read the curve at; repeatable (no default)
  --timings             also put each conversation's step times in the JSON:
                        when each step started and how long it took (no
                        default: left out)
  --timings-of HASH:REPLICATE
                        also put in the JSON the step times of only the
                        conversation with this config hash and replicate
                        index; repeatable, and implies --timings (no default:
                        with --timings, every conversation)
  --scenario NAME       read only the conversations of this scenario: the
                        run's scenario value as Prove stored it, matched
                        exactly (no default: every conversation)
  --max-mde-hr X        the smallest change in the per-step failure rate that
                        would matter to you, as a ratio above 1: 1.5 is half
                        as often again, or as often divided by 1.5 (default:
                        max_mde_hr in trace.toml's [check], else none)
  --alpha A             the test's level, from 0.000001 to 0.5 (default: 0.05)
  --verdicts FILE       a .csv or .jsonl of verdicts (case, outcome, score,
                        failure_kind) joined onto both runs where they
                        recorded none; nothing is written (no default)
  --save                save the verdict as an artifact in the runs' store,
                        under .poisson/artifacts (no default: nothing is
                        written without it)
  --out DIR             also write the saved verdict as a handover bundle into
                        DIR, created; a DIR that exists is refused without
                        --force (no default)
  --force               let --out replace a folder that exists
  --json                print the JSON structure instead of the report
  --debug               on an unexpected failure, print its details on stderr
                        as well as in the log

examples:
  poisson-trace compare "#3" previous --store prove-runs --event unsolved \
      --max-mde-hr 1.5
```

With `--json`, `compare` also prints `steps`, one list for each run on one shared step axis.
With `--timings` it adds each run's `timings`, and with `--timings-of HASH:REPLICATE` the
`timings` of the tries named only, in both runs: one name fetches a try and its pair. Their
layout is on [the handover page](handover.md#steps-and-timings).

`--scenario NAME` reads one scenario of both runs, as it does on `where`: the test, the cells,
the failures by kind, the measures and a saved verdict's charts are all computed on the two
scenarios' rows, and `--json` adds `scenario` after `runs`, with the name and each run's rows
under `a` and `b`. A `--verdicts` file is joined onto the whole runs before the scenario is
taken. Both runs must hold the scenario: a name one of them lacks is refused with exit code
`1`, as is an imported run or a run with no scenarios, and a scenario with no traces on a side
is refused as a run with no traces is.

An example, on the two runs of one airline agent under `tests/fixtures/tau2` in a clone of
the repository, ten minutes apart with nothing changed between them:

<!-- command -->
```
poisson-trace compare "tau2-airline 2026-09-15 a" "tau2-airline 2026-09-15 b" \
  --store tests/fixtures/tau2 --event unsolved --max-mde-hr 1.3
```

<!-- excerpt exit=0 -->
```
too small to tell  the range still reaches a 1.3-fold rise
```

<!-- excerpt exit=0 -->
```
hazard ratio, after against before: 1.09 (0.84 to 1.42, 95%); failures per try still going, pooled over steps and inputs, with a score range
```

The two runs are the same agent, and the verdict does not say they are the same: it says
the range of ratios these tries leave still reaches a rise of the size asked about, and the
report's Guidance block says how many tries of each input to run next.

## `poisson-trace fix-check`

`fix-check` reads an old and a new version run on the same inputs and says whether the new one fails less, with the old version as the control. It needs no traces. The recipe is [Check a fix](recipes/check-a-fix.md).

<!-- command -->
```
poisson-trace fix-check --help
```

<!-- output exit=0 -->
```
usage: poisson-trace fix-check [-h] [--store ROOT] [--event NAME]
                               [--config PATH] [--alpha A] [--top N]
                               [--failing-from RUN] [--min-failures M]
                               [--inputs all] --max-mde X [--seed S]
                               [--measures] [--max-change MEASURE=N%]
                               [--verdicts FILE] [--save] [--out DIR]
                               [--force] [--json] [--debug]
                               OLD NEW

An old and a new version, each re-run on the same inputs, compared input by input
with the old version as the control: how often the old version failed again with
nothing changed, the exact stratified test, the difference with its interval, the
smallest change the design could have detected, and one of three lines: different,
no significant difference, or too small to tell. No significant difference means the
whole interval is smaller than --max-mde or, where the report calls the interval
rough, that a drop that size would have been detected at least 4 times in 5. An
input is one config cell of the sweep. Which inputs are compared has no default
(--failing-from or --inputs all), and neither has --max-mde.

positional arguments:
  OLD                   the old version's run, by its name, latest, previous
                        or its number in the runs listing ("#3"), or a folder
                        of results
  NEW                   the new version's run

options:
  -h, --help            show this help message and exit
  --store ROOT          the folder Prove stored the runs in, or the name of a
                        store trace.toml names (default: the store trace.toml
                        names)
  --event NAME          an outcome that counts as a failure; repeatable
                        (default: the failures trace.toml names)
  --config PATH         the config file to read (default: trace.toml in the
                        current folder, if any)
  --alpha A             the tests' level (default: 0.05)
  --top N               the inputs the report's table shows; every flagged
                        input shows, whatever N is, and --json lists all
                        (default: 10)
  --failing-from RUN    compare the inputs that failed in RUN, a third run
                        that is neither OLD nor NEW (no default)
  --min-failures M      with --failing-from, the failures an input needs in
                        RUN to be compared (default: 1)
  --inputs all          all: compare every input either run carries (no
                        default)
  --max-mde X           the largest detection limit you accept, as a share of
                        failures: 0.2 is twenty points (default: max_mde in
                        trace.toml's [check], else none)
  --seed S              the seed of the by-input reading's draws (default: 0)
  --measures            also compare the runs' time, length, tokens and cost,
                        case by case, in a section of the report (no default:
                        the section prints only when asked)
  --max-change MEASURE=N%
                        the change in a measure's mean you accept as none, as
                        a share of the old mean, such as wall_time_s=10%;
                        repeatable, and implies --measures (default:
                        max_change in trace.toml's [check], else none)
  --verdicts FILE       a .csv or .jsonl of verdicts (case, outcome, score,
                        failure_kind) joined onto both runs where they
                        recorded none; nothing is written (no default)
  --save                save the verdict as an artifact in the runs' store,
                        under .poisson/artifacts (no default: nothing is
                        written without it)
  --out DIR             also write the saved verdict as a handover bundle into
                        DIR, created; a DIR that exists is refused without
                        --force (no default)
  --force               let --out replace a folder that exists
  --json                print the JSON structure instead of the report
  --debug               on an unexpected failure, print its details on stderr
                        as well as in the log

examples:
  poisson-trace fix-check previous latest --store prove-runs --event unsolved \
      --inputs all --max-mde 0.2
```

## `poisson-trace changes`

`changes` reads two runs input by input and names the inputs whose share of failures moved. It needs no traces.

<!-- command -->
```
poisson-trace changes --help
```

<!-- output exit=0 -->
```
usage: poisson-trace changes [-h] [--store ROOT] [--event NAME]
                             [--config PATH] [--alpha A] [--top N]
                             [--verdicts FILE] [--save] [--out DIR] [--force]
                             [--json] [--debug]
                             A B

Lists the inputs whose failure share moved between two runs, each with Fisher's
exact test and a Benjamini-Hochberg correction across the inputs, and says which
changes this design could not have flagged. An input is one config cell.

positional arguments:
  A                the first run, by its name, latest, previous or its number
                   in the runs listing ("#3"), or a folder of results
  B                the second run

options:
  -h, --help       show this help message and exit
  --store ROOT     the folder Prove stored the runs in, or the name of a store
                   trace.toml names (default: the store trace.toml names)
  --event NAME     an outcome that counts as a failure; repeatable (default:
                   the failures trace.toml names)
  --config PATH    the config file to read (default: trace.toml in the current
                   folder, if any)
  --alpha A        the tests' level (default: 0.05)
  --top N          the inputs the report's table shows; every flagged input
                   shows, whatever N is, and --json lists all (default: 10)
  --verdicts FILE  a .csv or .jsonl of verdicts (case, outcome, score,
                   failure_kind) joined onto both runs where they recorded
                   none; nothing is written (no default)
  --save           save the verdict as an artifact in the runs' store, under
                   .poisson/artifacts (no default: nothing is written without
                   it)
  --out DIR        also write the saved verdict as a handover bundle into DIR,
                   created; a DIR that exists is refused without --force (no
                   default)
  --force          let --out replace a folder that exists
  --json           print the JSON structure instead of the report
  --debug          on an unexpected failure, print its details on stderr as
                   well as in the log

examples:
  poisson-trace changes previous latest --store prove-runs --event unsolved
```

## `poisson-trace import`

`import` reads the result files another tool wrote and writes them as one new run of a store,
one import for each version. The verbs above then read that run like any other.
`poisson-trace-import` is the same command under its earlier name, and it stays.

<!-- command -->
```
poisson-trace import --help
```

<!-- output exit=0 -->
```
usage: poisson-trace import [-h] [--version] [--plain] TOOL ...

Read the result files another tool already wrote and write them as one new run of a store in
Prove's format, for Poisson Trace's verbs to read. One import is one version: import the old
version and the new one into the same store, then compare them with poisson-trace fix-check.
A store is the folder Prove keeps runs in; a case is one test case or question of the tool's
files, and the rows that share a case are its repeats.

A folder of results may be given in place of the files, and in place of the tool too
(poisson-trace import ./results --store trace-store): its files are found by the readers'
own detectors and read as one run, named after the folder unless --run names it.

options:
  -h, --help      show this help message and exit
  --version       print the versions of Trace, Prove and Python
  --plain         print plain text with no colour, as on a pipe; may come
                  before or after the tool

tools:
  TOOL
    deepeval      DeepEval's saved test runs, as DeepEval 4.2.6 writes them.
    ragas         Ragas's per-row score tables, saved as CSV, JSON Lines, JSON
                  or Parquet.
    table         Any table of results a tool or a script saved: CSV, JSON
                  Lines, JSON or Parquet.
    junit         JUnit XML reports, as pytest, Jest, Go, Maven and CI systems
                  write them.
    promptfoo     promptfoo results, as ``promptfoo eval -o results.json`` (or
                  ``.jsonl``) writes them.
    inspect       Inspect AI logs: the ``.eval`` archive, the ``.json`` log,
                  and an unpacked ``.eval`` folder.
    openai-evals  OpenAI Evals records, as ``oaieval ... --record_path
                  log.jsonl`` writes them.
    langsmith     LangSmith runs: the API's answers, the langsmith command's
                  exports and an experiment's CSV.
    braintrust    Braintrust experiments: the API's answers, and the JSON and
                  CSV an experiment's page downloads.
    weave         W&B Weave evaluations: the calls Weave's service answers
                  with, and the files its Traces page
    otel          OpenTelemetry traces: OTLP JSON, JSON Lines or protobuf, in
                  GenAI or OpenInference conventions.

examples:
  poisson-trace import deepeval results/test_run_20260905_185407.json \
      --store trace-store --run before --metric "Tests Passed" --cut recorded --case name
  poisson-trace import ragas base-scores.jsonl --store trace-store --run base \
      --metric faithfulness --cut 0.5 --below --case-column question_id
  poisson-trace import table results-old.csv --store trace-store --run old \
      --case-column case --outcome-column outcome --failed failed --failed crashed
  poisson-trace import junit reports/old.xml --store trace-store --run old
  poisson-trace import promptfoo results.json --store trace-store --run old --prompt 1 --case var:case
  poisson-trace import inspect logs/old.eval --store trace-store --run old
  poisson-trace import openai-evals old.jsonl --store trace-store --run old
  poisson-trace import langsmith old.json --store trace-store --run old --case-from example --outcome-from feedback:exact --cut 0.5 --below
  poisson-trace import braintrust old.json --store trace-store --run old --case-from input --outcome-from score:exact --cut 0.5 --below
  poisson-trace import weave old.jsonl --store trace-store --run old --case-from example --outcome-from score:exact --cut 0.5 --below
  poisson-trace import otel traces/old.jsonl --store trace-store --run old --episode-from trace --case-from attr:case.id --outcome-from status
```

Each tool has flags of its own, which `poisson-trace import TOOL --help` lists and its page
explains:

- [DeepEval](integrations/deepeval.md): `poisson-trace import deepeval`
- [Ragas](integrations/ragas.md): `poisson-trace import ragas`
- [Tables](integrations/table.md): `poisson-trace import table`
- [JUnit](integrations/junit.md): `poisson-trace import junit`
- [promptfoo](integrations/promptfoo.md): `poisson-trace import promptfoo`
- [Inspect](integrations/inspect.md): `poisson-trace import inspect`
- [OpenAI Evals](integrations/openai-evals.md): `poisson-trace import openai-evals`
- [LangSmith](integrations/langsmith.md): `poisson-trace import langsmith`
- [Braintrust](integrations/braintrust.md): `poisson-trace import braintrust`
- [Weave](integrations/weave.md): `poisson-trace import weave`
- [OpenTelemetry](integrations/otel.md): `poisson-trace import otel`

LangSmith, Braintrust and Weave can also be pulled with your key, by an address in place of
the files. Each of the three pages says how.

## `poisson-trace conversation`

`conversation` prints one conversation of your trace files as one JSON document: what the
customer wrote, the tool calls with their arguments and results, whether the conversation
ended, and what the files did not hold. This is the one command that prints text from your
traces. It prints to standard output and keeps nothing.

<!-- command -->
```
poisson-trace conversation --help
```

<!-- output exit=0 -->
```
usage: poisson-trace conversation [-h] --conversation ID --with-text --json
                                  [--readers]
                                  READER ...

Print one conversation of your trace files to standard output as one JSON document: the
customer's turns, the tool calls with their arguments and results, whether it ended, and what
the files did not hold. This is the one command that prints text from your traces. It prints to
standard output and keeps nothing: no file is written, no store is made, nothing is sent.

The files are read as poisson-trace import READER reads them, so the reader's own options are
given as they were given to the import; poisson-trace conversation READER --help lists them.
The conversation is named by its id in the files, which the rows imported from them hold as
source_id.

options:
  -h, --help         show this help message and exit
  --conversation ID  the conversation's id in the files, as an imported row
                     holds it in source_id: the next word, whatever it begins
                     with (no default)
  --with-text        say that the customer's text, the tool arguments and the
                     tool results are to be printed; without it nothing is
                     opened and nothing is printed (no default)
  --json             print the conversation as JSON, the one form it is
                     printed in (required)
  --readers          print the readers that read conversations and read no
                     file; given with --json alone

readers:
  READER
    langsmith        LangSmith runs: the API's answers, the langsmith
                     command's exports and an experiment's CSV.
    otel             OpenTelemetry traces: OTLP JSON, JSON Lines or protobuf,
                     in GenAI or OpenInference conventions.

examples:
  poisson-trace conversation otel traces/new.jsonl --episode-from trace \
      --case-from attr:case.id --outcome-from status --conversation ID --with-text --json
  poisson-trace conversation --readers --json
```

The form is the import's, with three words of its own:

<!-- skip reason="the words in capitals are yours to fill in" -->
```
poisson-trace conversation READER FILE [FILE ...] THE-READER-OPTIONS \
  --conversation ID --with-text --json
```

- `READER` is `langsmith` or `otel`: the ones that read conversations.
  `poisson-trace conversation --readers --json` prints them and reads no file.
- The files, or the one folder in their place, and the reader's own options are the ones the
  import of those files took: `--episode-from`, `--case-from`, `--outcome-from`, `--select`
  and the rest, with `[signals]` of `trace.toml` standing in as it does for an import.
  `poisson-trace conversation READER --help` lists them. `--store` and `--run` are not taken:
  no run is written.
- `--conversation ID` names the conversation by its id in the files: the trace's id, the value
  the traces share under `--episode-from attr:KEY`, or the root run's id. An imported row
  holds it as `source_id` in its `meta["trace_signals"]` record; a row imported from the CSV an
  experiment's page downloads from LangSmith, which holds no runs, holds null there. The id is
  the word after `--conversation`, whatever it begins with.
- `--with-text` says you want the text printed. Without it the command refuses before it
  opens any file, the config included. It is read from the command line alone, never from a
  config or the environment.
- `--json` is required: JSON is the one form the conversation is printed in.

One conversation of the committed OpenTelemetry capture:

<!-- command -->
```
poisson-trace conversation otel tests/fixtures/ingest/otel/crash/crash.jsonl \
  --episode-from trace --case-from attr:case.id --outcome-from status \
  --conversation fca45c6569974a933d27d38b52fff29f --with-text --json
```

<!-- output exit=0 varies -->
```
{
  "schema": "poisson-trace.conversation/1",
  "reader": "otel",
  "versions": {
    "trace": "…",
    "prove": "…"
  },
  "id": "fca45c6569974a933d27d38b52fff29f",
  "case": "c01",
  "turns": [
    "PLANTED-PROMPT-c01 Is widget-c01 in stock, and when does it ship?"
  ],
  "tool_calls": [
    {
      "name": "check_stock",
      "arguments": {
        "item": "widget-c01",
        "note": "PLANTED-ARG"
      },
      "result": "PLANTED-RESULT widget-c01: 7 in stock",
      "status": "ok",
      "at": "2026-11-30T15:19:56.638763Z"
    },
    {
      "name": "search_docs",
      "arguments": {
        "query": "PLANTED-ARG widget-c01 shipping"
      },
      "result": "PLANTED-DOC widget-c01 ships in 2 days from the north warehouse. PLANTED-RESULT",
      "status": "ok",
      "at": "2026-11-30T15:19:56.670642Z"
    }
  ],
  "ended": true,
  "not_held": [],
  "capture_setting": null,
  "note": [],
  "readers": [
    "langsmith",
    "otel"
  ]
}
```

What each key holds:

| key | what it is |
|---|---|
| `schema` | `poisson-trace.conversation/1`, first |
| `reader` | the reader that read the files |
| `versions` | the versions of Trace and Prove that printed it |
| `id` | the conversation's id, equal to the `--conversation` word |
| `case` | the case the import writes for this conversation under the same options, or null |
| `turns` | what the customer wrote, in order: only messages whose role is `user` |
| `tool_calls` | the tool calls in start order, each with `name`, `arguments`, `result`, `status` (`ok` or `error`) and `at`, its start in UTC |
| `ended` | whether the conversation ended |
| `not_held` | which of `customer_text`, `tool_arguments` and `tool_results` the files did not hold |
| `capture_setting` | the setting that makes the source hold what is missing, or null when nothing is |
| `note` | fixed sentences with counts, such as how many model calls were left out; never text from the files |
| `readers` | the readers that read conversations in this install |

`arguments` and `result` are null where the files hold none. A model's replies, system
instructions, retrieved documents, error messages and every other attribute are never printed.
The reader's page says where turns and tool text are read from:
[OpenTelemetry](integrations/otel.md) and [LangSmith](integrations/langsmith.md).

It writes nothing: no store, no run, no cache, no temporary file and no errors log. It opens
only the files you gave and the config, for reading, opens no connection and starts no other
program. An unexpected failure prints one line that names the kind of failure and nothing
else, and exits 3; there is no `--debug` here, since a traceback can carry the text being
read. Ctrl-C under `--json` prints a document holding `schema`, the verdict `stopped`,
`sentence` and `next`, and without `--json` the plain `stopped` line; it exits 130.

A refusal is one `error:` line on standard error and nothing on standard output. The line
never holds a word from the files or the conversation's id. They are checked in this order:

| when | exit code | what the line says |
|---|---|---|
| `--readers` with a reader, a file or any option but `--json` | 2 | `--readers` is given with `--json` alone |
| no `--json` | 2 | conversation prints JSON alone |
| no reader | 2 | no reader was given, and which it takes |
| a reader that reads no conversations | 1 | which readers it takes, and the `--readers` command to run next |
| `--store` or `--run` | 2 | conversation writes no run |
| `--conversation` left out, given twice, empty, or given with no word after it | 2 | it takes one id, once |
| no `--with-text` | 1 | what would be printed, and that `--with-text` prints it |
| a config that cannot be read, a required option left out, a wrong value, an option it does not have | 2 | the parser's own words, as on `import` |
| an address such as `langsmith:NAME` in the files' place | 1 | it reads files and never pulls |
| Prove is not installed at a version Trace reads | 1 | as `import` says it, with the command that installs it |
| a file or folder that is not there or cannot be read | 1 | the first such name, as you wrote it |
| `langsmith` given an experiment page's CSV | 1 | a CSV holds no runs, so no turns |
| the reader cannot read the files as given | 1 | `poisson-trace import READER` prints the reason |
| no conversation of the files has that id | 1 | how many conversations were read |
| the id could mean more than one conversation of the files | 1 | how many, and that none was printed |

When the reader cannot read the files, run the import of the same files to see why: its
refusal names the file, the key or the run, which this command leaves out because they can be
a customer's own.

## `poisson-trace doctor`

`doctor` says whether this environment is ready, one line for each thing it checks, and exits 4 when it is not. It fixes nothing and asks nothing. `--setup` also checks the files a `trace.toml` lists to import.

<!-- command -->
```
poisson-trace doctor --help
```

<!-- output exit=0 -->
```
usage: poisson-trace doctor [-h] [--config PATH] [--setup] [--json] [--debug]

Says whether this environment is ready for Trace, one line for each thing it
checks: the Python running it, the Trace package and where it was imported from,
Prove, the config file and the stores it names, the names of yours, and the
readers of other tools' files in the install. A line that fails ends with the
command to run. It fixes nothing and asks nothing; it exits 4 when not ready.
With --setup it is the check a coding agent runs on the trace.toml it wrote:
the same, read as a setup needs it, and each [[import]] file not imported yet
read with its reader; ready exits 0, not ready 4 with error: and next: lines on
stderr, a wrong setting 2.

options:
  -h, --help     show this help message and exit
  --config PATH  the config file to read (default: trace.toml in the current
                 folder, if any)
  --setup        check a trace.toml written for review, its [[import]] files
                 included, with the setup check's exit codes (0 ready, 4 not
                 ready, 2 a wrong setting)
  --json         print the JSON structure instead of the report
  --debug        on an unexpected failure, print its details on stderr as well
                 as in the log

examples:
  poisson-trace doctor
  poisson-trace doctor --config team.toml
  poisson-trace doctor --setup
```

## `poisson-trace handover`

`handover` checks a bundle that `--out DIR` wrote: every file against the digest listed for it. It exits 0 when the bundle is whole and exits 4 when it is not ([the handover page](handover.md)).

<!-- command -->
```
poisson-trace handover --help
```

<!-- output exit=0 -->
```
usage: poisson-trace handover [-h] --check DIR [--debug]

Checks a handover bundle that where, compare, fix-check or changes wrote with
--out DIR: every file handover.json and artifact.json list is there with its
digest and size, result.json is the verb's JSON with every key the handover
promises, report.md opens with the verdict line, and nothing in it is content
Trace never hands over. It exits 4 with the first failing line when the bundle
does not hold what it promises, and 1 when DIR is not a bundle.

options:
  -h, --help   show this help message and exit
  --check DIR  the bundle to check
  --debug      on an unexpected failure, print its details on stderr as well
               as in the log

examples:
  poisson-trace handover --check verdicts/fix-check-2026-11-04
```

## `poisson-trace ui`

`ui` builds Trace's pages over a store's runs and saved verdicts, as files that open from disk, and prints where they are.

<!-- command -->
```
poisson-trace ui --help
```

<!-- output exit=0 -->
```
usage: poisson-trace ui [-h] [--open] [--store ROOT] [--config PATH] [--json]
                        [--debug]

Builds Trace's pages in the store's .poisson/ui/trace/: the runs and the saved
verdicts, each verdict's page and what it cannot say, opened from disk with
nothing loaded from the network. With a config, every store it names gets its
pages, and they link one another. Prove's own dashboard beside them is never
touched. Every command that saves a verdict rebuilds the pages too.

options:
  -h, --help     show this help message and exit
  --open         open the pages in the browser (default: not opened)
  --store ROOT   the folder Prove stored the runs in, or the name of a store
                 trace.toml names (default: the store trace.toml names)
  --config PATH  the config file to read (default: trace.toml in the current
                 folder, if any)
  --json         print the JSON structure instead of the report
  --debug        on an unexpected failure, print its details on stderr as well
                 as in the log

examples:
  poisson-trace ui
  poisson-trace ui --open
```

## `poisson-trace report`

`report` writes one HTML page into a bundle, the verdict as a page that opens from disk with nothing else present. The recipe is [A page to send](recipes/a-page-to-send.md).

<!-- command -->
```
poisson-trace report --help
```

<!-- output exit=0 -->
```
usage: poisson-trace report [-h] [--open] [--force] [--debug] DIR

Writes report.html into a bundle that where, compare, fix-check or changes wrote
with --out DIR: the verdict's page as the static UI shows it, self-contained, with
no script and nothing loaded from the network, and lists it in handover.json. A
bundle that does not hold what it promises is refused first, as handover --check
refuses it.

positional arguments:
  DIR         the bundle --out wrote (no default)

options:
  -h, --help  show this help message and exit
  --open      open the page in the browser; a report.html that is there is
              opened as it is, not written again (default: not opened)
  --force     replace a report.html that is there (default: refused, or opened
              with --open)
  --debug     on an unexpected failure, print its details on stderr as well as
              in the log

examples:
  poisson-trace report verdicts/fix-check-2026-11-04
  poisson-trace report verdicts/fix-check-2026-11-04 --open
```
