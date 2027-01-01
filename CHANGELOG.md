# Changelog

## 0.8.2 — unreleased

### Fixed

- **`fix-check` refuses a misspelt failure where a run declares `fast`, or another word for success,
  a failure.** Tries that ended in it were taken for successes, so with the failure misspelt in
  `trace.toml` it said that neither version failed. It now refuses the name as `changes` does, and
  names the outcomes the runs carry. Where no try failed under any name it answers as before.
- **The page of `ui` and the app mark a start that is a file's date**, with the `(file)` that `runs`
  prints and its sentence on what that means. The page says "Newest first" only where `runs` does;
  where the starts leave some of the order open it says that.
- **`fix-check` plans no bigger run where its report says that more tries would not help.** The
  summary and the line to run next now give the command that lists which inputs moved. Where a rise
  of the size asked is what still fits, the first line says so; it said too few tries.
- **The app's header cuts a long store path in the middle.** The path ran over the screen's title
  and lost its own end.
- **`compare` without `--max-mde-hr` says what the size is**: the smallest change that would matter
  to you, as its help page has it.
- The Python page says where the folder its examples run in comes from.

## 0.8.1 — 2027-01-01

### Fixed

Answers that could be wrong:

- **Two exports of Poisson Tasks are compared on the jobs both runs judged.** Where a check broke, a
  job has no outcome in one run and keeps one in the other, and `fix-check` and `changes` counted it
  for the run that had it. A new version could read as `different` when nothing had changed. Where
  the two runs hold the same jobs, as one export writes them, such a job is left out of both, and one
  line says how many and in which run they were lost; under `--json` it is a note. Any other two runs
  are compared as before. A verdict saved by an earlier version keeps the numbers it had.
- **Two conversations of a file are told apart where they could be stored under one id**, and so are
  two cases. `conversation` could answer with the other of the two, and two cases could be counted as
  one input. An id that an earlier import holds still finds its conversation, and `conversation`
  refuses an id that could mean more than one.
- **An export of Poisson Tasks is counted once.** `poisson-tasks export --to prove` stores each job
  under its setting and the same jobs again as one whole set, so a comparison of twenty jobs said 40
  tries of each. `where`, `compare`, `fix-check` and `changes` leave the second count out, say so in
  one line, and under `--json` in a note. `runs` lists the rows a run holds, as it did, and says how
  many of them count jobs again. A verdict saved by an earlier version keeps the numbers it had.
- **`previous` and `latest` are refused where they reach a run of a Poisson Break hunt.** A hunt's
  runs are faults put on one agent, and `fix-check`, `compare` and `changes` compared two of them as
  two versions, without a word. They now say that the two newest runs are a hunt's and ask for the
  two versions by name. `latest:TARGET` is refused the same way. Two runs given by name are
  compared as before, and `where latest` answers.

Setting up:

- **`init` takes which outcomes are failures from the runs' own record.** It guessed from a list of
  words for success and asked, though a Prove run may declare its failures. Where every run
  declares them it asks nothing, and says where a record and the tries differ. A run that declares
  none is asked about as before. The setup agent's skill says the same.
- **`init` asks once what a failure is when it imports files.** It asked again about `missed` and
  `met`, its own two words, and now says what they mean.
- **`init` says that it makes one run of each result file**, where there are more than two, and gives
  the `import` line that reads the files of one version as one run.
- **`init` finds a table whose outcome column is `Result` or `STATUS`**, and names a CSV it does not
  take, with the column names it looks for, and a spreadsheet, to be saved as CSV.
- **With no results in the folder, a command and `doctor` say how to get some.** They ended on
  `init --force`, which wrote the same empty `trace.toml` again.
- **One `trace.toml` serves runs that call a failure by two words.** Every command refused two runs
  that have only one of the words the file lists. It now counts the words the runs carry or
  declare and names each it passes over, where every other outcome of the runs is a success. Where
  one may be a failure the list misspells, where the runs have none of the words, or where `--event`
  names one they do not have, the command is refused, and the refusal ends on the same command with
  the failures the runs' record gives.

Importing:

- **A JSON Lines file may hold any character JSON allows in a string.** A line separator (U+2028) in
  a message made the LangSmith, Braintrust, Weave, promptfoo and OpenAI Evals readers refuse the
  file as broken JSON, and `init` pass over a promptfoo one.
- **`import table` and `import ragas` say what is wrong with a file from a spreadsheet.** A file with
  semicolons or tabs between its cells is told to be saved with commas, and an Excel or OpenDocument
  file as CSV. Blank rows at the end of a table are passed over and counted in the summary; the whole
  file was refused for the first of them.
- **A folder that `poisson-tasks test` wrote is known for what it is.** `where`, `import` and the
  other commands said that it holds no result file, or that its `report.json` is an unknown tool.
  They now say that Trace reads such a run from a store, and give the `poisson-tasks export` line.
- **A time past the end of the calendar no longer ends an import in an unexpected failure.** A time
  in the year 1 or 9999 can fall outside it in UTC. promptfoo, Inspect and OpenAI Evals say that it
  is not a time, and the other readers pass over it.
- **`conversation` and the LangSmith import pass over a message part whose type is no text**, which
  ended them in an unexpected failure.
- **Three refusals say why a file could not be read**: the verdicts file, a pull's record, and a file
  the record lists.
- **Ctrl-C at the end of an import no longer writes the log's last line twice.**

What a command says to run next:

- **No printed command ends in a `#` comment.** zsh reads no comment at its prompt, so the line
  ended in an error about the words after the `#`. What `OLDER`, `NEWER`, `OLD` and `NEW` stand for
  is said in the sentence above the command. Where the order is known, `import` adds that the two
  names can be swapped if it is wrong.
- **`where` ends on a command that runs.** It could name a run that shares no input with the one
  asked about, whose comparison is refused, or the import of another tool. It now offers a run by
  the rule `import` and `runs` have: one that ran one of the same inputs, the run before where there
  is one, else the next after it. With `--scenario`, a run that shares an input of the scenario goes
  first, and where none does the whole runs are offered. With no such run it gives the form of the
  command, `fix-check OLD NEW`, and says that this run is one of the two; it said which one, though
  it could not know.
- **`fix-check` and `where` no longer end on a help page.** They say what to run: more tries, a check
  of which run is newer, or the form of the command. `where` on a run of a Poisson Break hunt still
  ends on it.
- **`compare` repeats `--max-mde-hr` as it was typed** in the command it says to run next. It was
  rounded to six digits, so 1.000001 went on as 1, which is refused. `init` names a size it refuses
  with every digit too.

What is printed, saved and drawn:

- **`compare --save` and `--out` work where one of the two runs never failed.** They ended on
  `unknown event`, unless that run's record declared the word. A word neither run has is still
  refused.
- **The tries to add are said as "tries per input per version"**, where the report and the line to
  run next said "repeats per arm", and inputs to add as "each tried as often as now", where they
  said "at the present repeats". A run named `old` is no longer "old old".
- **`compare` prints `p < 1e-300` for a p-value too small to write**, where it printed `p =
  0.00e+00`, and `under 0.0001 and up` for a range that read `from under 0.0001 up`. On its chart,
  two limits close to 1 share one label, and a ratio past 10,000 reads `over 10,000` over its mark.
- **`runs` says "newest first" only where the starts tell.** Where two runs started at one moment,
  or a start is a file's time or has no zone, it says that the list is by start time and leaves some
  of their order open.
- **`runs` counts a name that Poisson Tasks wrote as the run's own**, and not as named by you.
  `named_by` under `--json` is `manifest` for it.
- **A tool named `tool` goes by its name under `where --by step`.** It read "at a tool call".
- **Ctrl-C while `ui` or a save rebuilds a store's pages leaves the earlier pages in place.** Pressed
  at one moment of the rebuild, it left the store with none.
- **The app's home gives the command that compares the two newest runs**, where it sent you to
  `runs`, whose list it shows; and a long command stays on one line at 120 columns.

## 0.8.0 — 2026-12-31

### Changed

- **The same two runs print another ratio from `compare`, and some pairs read another verdict.**
  The ratio was a one-step estimate, which reads far from 1 on short traces, where many of the
  tries still going fail at the same step. It is now the pooled per-step rate ratio: of the tries
  still going at a step, the share that fails after over the share that fails before, over steps
  and inputs. Its range is a stratified Miettinen–Nurminen score range at the test's own level:
  95% at the default `--alpha`, where it was 95% whatever `--alpha` was. On the airline runs under
  `tests/fixtures/tau2` the line reads `1.09 (0.84 to 1.42, 95%)` where it read `1.11 (0.80 to
  1.55, 95%)`. Where no try failed before at the steps the test reads, there is no ratio and the
  range has no upper end; where none failed after, the ratio is 0. The report says which.
- **`compare` says *no significant difference* by the ratio's range, not by the detection limit.**
  It said it wherever the smallest ratio the tries could have caught was at or under
  `--max-mde-hr`, whatever the range held. It now says it where the whole range lies inside the
  size asked, either way, and each version has at least 20 failures and at least 10 tries that
  did not fail, counted over the steps the test reads. Anything else the test does not call
  *different* is *too small to tell*. The airline runs asked at 1.5 now read *no significant
  difference*; the customer-service runs under `tests/fixtures/cs` asked at 10 now read *too
  small to tell*, because seven failures a side are too few to believe a range on. *different*
  is the log-rank test's, as it was.
- **`--max-mde-hr` is the smallest change that would matter to you, as a ratio above 1.** The help
  called it the largest detectable ratio you accept. The command and `api.compare` refuse a value
  at or under 1, or one that is not a finite number, in one line with exit code 1, as `trace.toml`
  refused one at or under 1.
- **`compare` takes `--alpha` from 0.000001 to 0.5.** Outside that the command and `api.compare`
  refuse in one line with exit code 1. `fix-check` and `changes` take any level strictly between
  0 and 1, as they did.
- **What the tries would catch is an estimate, and it is said beside the answer.** The line
  "could not have detected a hazard ratio below 1.603" is now "by Trace's estimate these tries
  would catch a hazard ratio of 1.532, or a fall as large, about 4 times in 5", worked out from
  the same steps as the ratio. The Summary gives it as a caution and no longer in the Answer.
  `mde_hazard_ratio` holds it, for the whole test and for each kind, and is null where the
  estimate gives no size. It has no part in the verdict.
- **The first line and the Answer of a `compare` report say what the range shows.** A *too small
  to tell* opens with "the range still reaches a 1.3-fold rise" (or fall, or change either way),
  "too few tries to rule out a 9-fold change", or "these tries give the test no way to tell the
  rates apart". The Answer gives the ratio with its range. Every Summary says that the comparison
  takes the change to be about the same on every input. An end of the range is printed past the
  size asked exactly where it is past it, in the Answer and in the bold line, with more decimals
  where the usual ones would say otherwise: `0.6666` beside a 1.5-fold fall, which is 0.6667. A
  ratio above 0 is never printed as 0, and none is printed long: under 0.01 it is given to two
  significant digits, under 0.0001 it reads `under 0.0001`, and from 10,000 up `over 10,000`.
  The JSON holds every number whole.
- **What else can cause a *different* is the first caution, and no longer the end of the Answer.**
  Where shorter passing tries, more timeouts or more tries cut off at the step limit alone can
  cause the result, the sentence that says so now opens "Before you act on this", in the same
  words. At the end of the Answer it made a text of up to 652 characters, and
  `handover --check` refused the saved result, whose texts may have 400 at most.
- **The guidance under a *too small to tell* follows the new rule.** The tries offered are the
  fewest that, by estimate, would catch the size asked about 4 times in 5, and more than any
  input had. Where only the counts of tries were short, no number is offered and the report
  gives the counts. The `--max-mde-hr` offered is the range's farther end, rounded up: it
  "accepts these results as they stand".
- **The caution "Read the ratio as a rough figure" is gone**, with the estimate it described.
- **The hazard ratio chart names its range's level and draws an open end.** A range with no upper
  end, or one that starts at 0, ends in an arrow, and the table under it says "or more" or "or
  less".

### Added

- **`compare --json` says which rule decided and how the ratio was worked out.**
  `comparison.decided_by` is `test`, `range`, or `floor` where the range lay inside the size asked
  and only the counts were short; it is null where the test has no variance.
  `comparison.hazard_ratio_method` names the method, and `comparison.hazard_ratio_level` the
  range's level. The schema stays `poisson-trace.compare/1` and no key goes. A document without
  `hazard_ratio_method` holds the earlier ratio. `hazard_ratio` and `hazard_ratio_hi` can now be
  null beside a `hazard_ratio_lo`, `guidance.repeats` is null where `decided_by` is `floor`, and
  `guidance.accepts_at` is null where the range has an open end or the tries were too few.
- **`fix-check --json` says which rule decided, and whether its range is reliable.** `decided_by`
  is `test`, `range` or `limit`; `difference.reliable` is null where there is no range; and
  `difference.rough` lists why the range is rough, in the report's words, and is empty where
  there is no range. `FixCheckResult` gains `decided_by`. The schema stays
  `poisson-trace.fix-check/2`, and nothing `fix-check` prints changes.
- **A saved `compare` keeps the range's level.** `charts/hazard-ratio.json` gains `level`, the
  table's `hr_lo` and `hr_hi` rows carry it, and a row with no value says why: no failure before,
  an estimate that gives no size, or no information.
- **`compare` stops with one line where a range cannot be worked out.** The search for an end of
  the range is bounded. Where it does not settle, the command prints `error: the range of this
  ratio could not be worked out` with what to try, exits 3, and prints and saves nothing else.

## 0.7.1 — 2026-12-30

### Fixed

- **No command Trace prints names an order it does not know.** Where it could not tell which of two
  runs is older, `import`, `runs` and `where` still ended on a command with the two in the order of
  their names: `fix-check after before`, `fix-check new old`. Run as printed, it answered the
  opposite of what happened. The line now holds `OLDER` and `NEWER` in place of the names and says
  which runs they are; run as it stands, it stops with an error. `next` under `--json` holds the
  same line. `doctor` took its two runs in the order `trace.toml` lists their files, so it could put
  the new version first; it now goes by when they started, and does the same where that does not
  tell. `doctor --json` then says which runs they are in a `note:` line on stderr.
- **A run of a Poisson Break hunt is not offered as a version.** `where` and `runs` ended on a
  comparison of two faults that Break put on one agent, as an old and a new version of it. They now
  pass over a hunt's runs, and the app's two pickers choose neither run where one of the two newest
  is a hunt's. Two such runs are still compared when you name them.
- **The README's first lines can be pasted.** `init` asks a question, and a terminal that hands over
  one line at a time gave it the next command as the answer. The comparison now stands in a block of
  its own.
- **`import otel` refuses a protobuf file that is not OpenTelemetry's, naming it.** In a folder of
  traces it could be passed over and counted as a batch of logs or metrics. The refusal of a file
  of logs or of metrics alone now says which of the two it holds, and no metric is read as a span.
- **`import otel` says that a protobuf or Zstandard file is too big where that is what is wrong.**
  A body of more than 256 MB was said not to be protobuf, and a Zstandard batch that does not give
  its own size was said to be unreadable.
- **A failed conversation takes its error type from the span above the steps that failed**, where no
  step did. It had none, so its failure was `unclassified_error`; it is now read by the failure
  rules as any other error, as a run made with Prove is.
- **`import otel` says why a key finds nothing when the traces that carry it were left out.** With
  `--episode-from` or `--outcome-from` naming a key that only traces with several roots carry, it
  said that no row was read, or that no row has an outcome.
- **MLflow's `null` input or output has no length.** It was measured as four characters, and every
  such input was one case under `--case-from input`. An empty text is still 0 characters.
- **Spans whose parents form a loop are left out of an import, and the summary says so.** A trace of
  nothing else could become a row with no steps and no service, counted as a conversation that never
  ended. It makes no row now, and files with no other trace are refused, naming the trace.
- **A start that is not a time is not printed whole.** `import junit`, `import promptfoo`, `import
  inspect` and `import openai-evals` show it where it is one short word, and else say how long it is.
- **A refusal quotes the name of a score or a feedback**, or gives a long name's length: `gives the
  score "a" as "high"`, where it read `gives the score a "high"`.
- **A JSON file that holds no traces is told which keys `import otel` looks for.**

## 0.7.0 — 2026-12-28

### Added

- **The answer is on the screen when a long report ends.** At a terminal, `fix-check`, `compare`,
  `where` and `changes` print their first line once more just above `next:`. Piped output, files
  and `--json` are unchanged.
- **`runs` and `import` end on a `fix-check` line that runs as printed.** With two runs of the same
  inputs in the store, the line names both, the older first. `runs` prints it where no run listed
  has traces and the failures are known: named, or the import's own. It leaves out a failure that
  neither run carries.
- **Trace says which of two runs is older only where their start times tell.** A start with no time
  zone, or read from a file's name, may be hours off, and a file's own time says nothing of when a
  run ran. There `runs`, `import` and `where` say that the order is not known, and `fix-check` no
  longer says that the new run started first. An import records whether its start had a zone.
- **A row says which service, version and environment its conversation ran in.** The record of an
  imported row, `poisson.trace-signals/1`, gains `service_name`, `service_namespace`,
  `service_version` and `deployment_environment`, read where the conversation started. `import
  otel` fills them; every other reader writes null.
- **Each stored span says which service its call ran in.** `import otel` keeps `service.name`,
  `service.namespace`, `service.version` and `deployment.environment.name` on each span that has
  them, read on the span, then its scope, then its resource. They are no longer counted among the
  attribute keys left out.
- **A row lists its memory calls.** The record gains `memory_call_count` and `memory_calls`: the
  spans of OpenTelemetry's seven memory operations, or of MLflow's type `MEMORY`, each with how it
  ended, how long it took and its error's type. The store's id, the query and the records are not
  kept. `import otel` fills them, and a run made with Prove has them read from its spans; every
  other reader writes null.
- **The service and the memory calls change nothing a command prints**, but for that count of keys
  left out. A store an earlier version wrote reads as it did and holds none of these until its files
  are imported again.

### Fixed

- **`fix-check` no longer says a range includes a drop it is wholly past.** From 6 to 11 fewer
  failures per 100 is more than a 5-point drop from end to end, and the report now says so.
- **`compare` names timeouts as a cause only where they can matter.** It did so for one try. The
  shares of tries that timed out must now differ by more than 5 in 100 between the two versions.
- **`import otel` stores a handoff between agents under its own name**, such as `handoff to
  Billing`, as a capture made with Prove does. It stored the one word `handoff`. One named only
  by `gen_ai.tool.name` was stored as a digest and labelled a tool call; it is a handoff now.
- **`import otel` lists an instrumentation scope only when it is named and holds a span.**
- **`import inspect` reads an unpacked log whose folder holds a file name that is not UTF-8.**
- **Names and values that start with a dash.** A `[signals]` value such as `score_field =
  "-score"` is read as a value, and a command Trace prints writes such a file `./-old.xml`, so it
  runs as printed.
- **A Prove dashboard rebuilt in the same store no longer breaks a build of Trace's pages.**
- **Two imports are not said to share a `run_salt`.** Every import has the same one, so it said
  nothing about the runs.
- **The app opens in a folder whose `trace.toml` names no store.** It ended in a traceback. It now
  gives the commands that import results and set up again.
- **`init` asks again after a wrong answer.** At a terminal, one column name or failure word that
  was not in the tables ended the whole setup. It now shows the columns or the values that are
  there. Each column question lists the columns and offers the outcome column found. A failure
  value that holds a comma can be given.
- **`init` ends before its first question where no answer could be right:** tables that share fewer
  than two columns, an outcome column that stands twice, or a flag the tables cannot be read by.
- **`init` no longer suggests `pass` as a failure.** It suggested counting both `fail` and `pass`.
- **The import lines for a folder of two tools' files can be run.** There is one for each file, with
  the flags its tool needs and the config file you named. A word in capitals is yours to fill in.
- **A line Trace prints to run next names each run in a way the command takes**: a run whose name
  opens with a dash by its number, such a folder as `./-old`. After `where --scenario`, it compares
  the whole runs where the run before has no such scenario.
- **Two copies of one span that differ give the same row whatever order the files are read in.**
- **An empty `error.type` no longer hides the exception's type** on a row, a tool call or a memory
  call. With no exception either, the type is null.
- **A refusal no longer repeats a long value.**
- **`previous` and `latest` no longer take two runs the wrong way round.** They went by a start with
  no time zone, or one from a file's name, as if it were exact. It may be hours off, so the older
  run could be read as the new version. Where the start times cannot tell the order, every command
  that takes these words now refuses them, as it did for a file's own time: name the two runs, or
  import them again with `--started`. The app's two pickers then choose neither run.
- **`changes` and `fix-check` say when an input their table leaves out still fails.** The table
  stops at ten inputs, the clearest changes first, so the ones that fail in both versions were cut.
  The line under it now counts those that failed in the new version and gives the command that
  lists every input.
- **`where` ends on a command that runs when the run before it has no traces.** It ended on
  `compare`, which reads traces; it now ends on `fix-check`.
- **How far apart two runs started is not given as exact when a start has no time zone.** The line
  gives the two recorded times' distance and says which start may be hours off.
- **`import inspect` and `import promptfoo` say when the file's time has no time zone**, as `import
  junit` does.
- **`where` counts the tries with no outcome in its first line**, beside the tries it read.
- **The app names `enter` only where it opens something.** On the opening screen of a folder with no
  store, it says to copy the command and run it after leaving.
- **A verb with no store to read ends on the step that gives it one**, as `doctor` does. It ended
  on its own help page.
- **The curve on `where`'s page says in its title how many inputs its band rests on**, as its
  caption does. With one input, it no longer promises a band.
- **`fix-check` and `compare` say one run may replay the other only where it can.** Two sweeps with
  different seeds are two sets of tries, and are read as such.

### Changed

- **Saved verdict ids change.** Saved verdict ids carry Trace's major.minor version, so every
  id saved by 0.6.2 has a new one when the verdict is saved again by this version.
- **`compare` names tries cut off at the step limit as a cause**, beside timeouts and shorter
  passing tries: where the shares differ by more than 5 in 100, and the version with more of them
  is the one that reads as failing less often. A failure past the limit is not seen.
- **`compare --at`, and the curves of a saved comparison, say how many inputs their band rests
  on**, as `where` does: that with under 10 it is too narrow to rely on, and with one input that
  there is no band.

## 0.6.2 — 2026-12-25

### Fixed

- **`init` no longer names a good ending as a failure.** `completed` and `right` are words for
  success. Prove's quickstart example ends a good run with `completed`, so the `trace.toml` that
  `init` wrote with no terminal counted every try as failed.
- **`compare`'s table by kind counts the inputs both runs hold**, as the comparison above it
  does. It counted every input of each run, so its figures could be higher than the test's.
- **One name for a tool span that has two.** `import otel` named a span with both
  `gen_ai.tool.name` and `tool.name` by the first in the row's tool calls and by the second in
  the step's label. Both now read `gen_ai.tool.name`, unless it is blank.
- **MLflow's `CHAIN` spans are stored with kind `agent` and operation `chain`**, where
  `import otel` stored them as `other`. Prove's own capture stores them so.
- **A range's end is not rounded onto the size it is set against**, a drop of 10.5 points is not
  called a 10-point drop, and one input or one try is written as one.
- **`docs/recipes/`: a page that pulls from LangSmith, Braintrust or Weave says you need your
  own key**, and the README says its blocks start from the clone's root.

### Changed

- **`compare` says what its test finds: how often tries still running fail over all steps.** It
  said that failures come sooner or later, which the test does not show. The first line, the
  answer and the report's `direction:` line now read, for example, `over all steps, tries still
  running fail less often in B (after) than in A (before)`. The answer says so when shorter
  passing tries, or more timeouts, can cause the result with no change in how each step goes.
  In `--json`, `comparison.direction` keeps the words it had, for programs that look for them.
- **`compare` says when its ratio is a rough figure**: when, at a step where tries fail, more
  than one in ten of the tries still going fail at once.
- **`fix-check` says its answer is about these inputs only**, and that more tries on them do not
  make it hold for others. An input that clearly moved against the answer is named in it.
- **`where` says how many inputs its band rests on**, and that with under 10 it is too narrow to
  rely on. With one input there is no band.
- **`fix-check` and `changes` list one more thing they cannot say**: their verdict is about the
  total over all the inputs, and Prove's comparison judges each input on its own.
- **Plainer words.** The sentences a report prints say `failed` for `died` and say what a capped
  try is in place of `censored`. The pages and `--help` say what *no significant difference*
  means for each command.
- No JSON key, verdict word, exit code or saved verdict id changes.

## 0.6.1 — 2026-12-24

### Fixed

- **The `next:` command a verb prints runs as printed.** `where` ended with a `compare` that was
  refused for want of `--max-mde-hr`; `compare`, `changes` and `where` on a run with no traces
  with a `fix-check` refused for want of `--max-mde`; and `doctor`, once the config's files are
  imported, with a `fix-check` that had neither `--inputs` nor `--max-mde`. Each line now carries
  `--inputs all` where it is needed and a size to change: `--max-mde-hr 1.5` or `--max-mde 0.2`.
  Where the config sets the size in `[check]`, the line leaves it out and the config's is used.
  `--json`'s `next` is the same command.
- **`runs` with no failures named ends with `poisson-trace where --help`.** It ended with a `where`
  that was refused for want of `--event`: which outcomes are failures is yours to say.
- **The pages `poisson-trace ui` writes in a store stay when Prove makes its own again.** Before
  0.7.4, `poisson-prove ui` and the refresh after a sweep removed `.poisson/ui/trace/`.

### Changed

- **Trace needs Prove 0.7.4 or later**, where it needed 0.7.1. It is the first Prove that leaves
  Trace's pages in place, and whose own capture counts the tokens of MLflow's own form as
  `poisson-trace import otel` does.
- **The README says which Python Trace needs before its install line**, and where to get results
  when the folder has none.
- **`docs/handover.md` says to read an imported row's keys by name.** It said they stand in one
  order in every row. That is the order Trace writes them in; a stored row may hold them in
  another. The record and its keys are the same.

## 0.6.0 — 2026-12-23

### Added

- **`poisson-trace conversation` prints one conversation of your trace files.**
  `poisson-trace conversation READER FILE ... --conversation ID --with-text --json` prints the
  JSON document `poisson-trace.conversation/1`: what the customer wrote, the tool calls with
  their arguments and results, whether the conversation ended, and what the files did not
  hold, with the setting that would make the source hold it. `READER` is `otel` or
  `langsmith`, and the files are read with the options their import took.
  `poisson-trace conversation --readers --json` lists the readers. `ID` is the word after
  `--conversation`, whatever it begins with. It is the one command that prints text from your
  traces, and it does so only with `--with-text` on the command line.
- **It writes nothing.** No store, run, cache, temporary file or errors log is made, no
  connection is opened and no other program is started. It opens only the files you gave and
  the config, for reading. Its error lines hold no word from the files and never the
  conversation's id, and an unexpected failure prints the kind of failure alone.
- **Every imported row says where it came from.** The row's `poisson.trace-signals/1` record
  gains three keys: `source_id`, the conversation's id in the files, which is the
  word `--conversation` takes; `started_at`, when it started; and `ended`, whether it ended.
  `import otel` fills them, and so does `import langsmith` from a pull, the API's answers and the
  `langsmith` command's run and trace exports. The CSV an experiment's page downloads from
  LangSmith holds no start or end, so its rows hold null in all three, `source_id` among them,
  and so do the rows of every other reader.
- **`poisson-trace.conversation/1` and the imported row's record are named stable** in
  `docs/handover.md`, beside `poisson-trace.import/1`: within one number their keys are only
  added. The page now lists the keys of all three.

### Changed

- **A run stored by an earlier version reads unchanged.** Its rows have no `source_id`,
  `started_at` or `ended`, and no verb needs them. To name a conversation back from a row,
  import the files again with this version.
- **Saved verdict ids change.** Saved verdict ids carry Trace's major.minor version, so every
  id saved by 0.5.3 has a new one when the verdict is saved again by this version.
- **The three-tools recipe installs Tasks 0.5.0**, and the `dev` extra needs it or later, where it
  allowed 0.4.6. Tasks 0.5.0 gives every task a new id, so the recipe's 20 tasks are written
  again; their requests, tools and answers are the same. The example agent draws each
  try from the task's id, so the counts `where` prints on the recipe's page moved with them.

### Fixed

- **A blank tool or agent name is passed over.** `import otel` stored a `tool.name`,
  `gen_ai.tool.name`, agent's name or graph node of only spaces as a digest and printed
  `sha256:` and 16 hex digits as the tool or the step, and read an empty `gen_ai.tool.name` as a
  tool called `tool`, where the same span in a run Prove swept was read by the next name it
  carries. Both now take the next name, so the tool calls and the steps of `where --by step` are
  the same in both. Import the files again to read them so.
- **A step name recorded through Prove is printed by the rule for every name.**
  `where --by step` and `compare --by step` printed a step name as it was stored: a blank one as
  an empty label, and one with a line break or of more than 400 characters in a bundle that
  `poisson-trace handover --check` then refused. A blank one now leaves the step the next name,
  and one that is not printable, is longer than 80 characters or has a space at either end is
  printed as its digest.
- **A folder of OpenTelemetry files is read as its import is.** `compare`, `fix-check` and
  `changes` refused a folder read with `--outcome-from verdicts` for want of the `--verdicts`
  file they were given; they now read it, and the command printed next carries it.
- **`[signals]` stands in on a folder read.** Where `where`, `compare`, `fix-check` or `changes`
  read a folder of a tool's results, the flags `[signals]` gives an import were asked for on the
  command line, and left out without a word where the reader does not require them. They now
  stand in as they do for an import, and a required flag that nothing gives is named the same
  way by the command line and the Python API.
- **The commands printed for files of two versions run as printed.** On a folder read they named
  a temporary store that was already removed, from `doctor --setup` they named the store `None`,
  and nowhere did they carry `--verdicts`. They now name the store you gave, the config's, or
  `ROOT` for you to fill in. A version printed as its digest is now taken by `--select`, which
  found no conversation by it before.
- **A conversation's id on a scope or a resource is seen.** With `--episode-from trace` the
  summary names an id that two or more traces share; it looked on the spans alone, and `init`
  wrote `--episode-from trace` for such a file. Both now look where `attr:KEY` is looked for.
  An id that is empty or has no value is no longer taken for one by `init`.
- **A tool run with a name of only spaces is called `tool`** by `import langsmith`,
  `import braintrust` and `import weave`, as one with no name is. It was listed under the spaces.
- **JSON text in an attribute is read to 64 levels on every Python.** `import otel` read JSON
  text nested about 1,000 to 10,000 levels deep (a model call's messages, MLflow's own input) on
  Python 3.12 to 3.14 and counted it under "values not read" on 3.11, so the same file imported
  differently by Python. Its arrays and objects are now counted before it is decoded, to the same
  64 levels as any attribute value: text nested deeper is text that is not JSON, counted under
  "values not read", on every Python.
- **No floating-point warnings from the bands on macOS 26.** With NumPy 2.1.0 to 2.3.0 on macOS
  26, `where` and `compare`, which draw the competing-risks bands, printed three
  `RuntimeWarning` lines (divide by zero, overflow, invalid value in matmul) on stderr. The
  numbers were right; the warnings are no longer printed.
- **A token count one model call left out is not recorded.** `import langsmith` and
  `import braintrust` summed each of tokens in, out and in all over the model calls that recorded
  it, so a trace whose second call recorded no output count was given the first call's output
  and total alone. Each is now known only when every call that recorded any of the three has it,
  and is not recorded otherwise. A call's total is the one it recorded, else its own tokens in
  and out added, so a total is known where one call recorded it and another only its two sides.
  `import otel` counts them the same way.
- **The release installs from PyPI only once PyPI's index lists the version.** Its checks waited
  for PyPI's JSON page to list the new files and then installed at once, and the install could
  find no such version for a minute after. They now also wait for the simple index `pip` reads,
  on PyPI and on TestPyPI, and a check that fails stops the install.
- **The OpenTelemetry page** names `max_tokens` as the error type a finish reason of `length`
  gives, and says which whole numbers are too large to be read: those above about `1.8e308`, and
  not every one of 309 digits. **The Python API page** says that a folder read makes a temporary
  store and removes it.
- **A token count one model left out is not recorded by `import weave` and `import inspect`.**
  They summed each of tokens in, out and in all over the models of a call, or of a sample, that
  recorded it, so one whose second model recorded no output count was given the first model's
  output and total alone. Each is now known only when every model that recorded any of the three
  has it, a model's total being the one it recorded, else its own tokens in and out added, and
  is not recorded otherwise. Cached and reasoning tokens are read from those models alone.
- **Deep JSON is read to 512 levels, the same on every Python.** A line or a document of an
  OpenTelemetry file nested 1,000 to 10,000 levels deep was read on Python 3.12 to 3.14 and
  refused on 3.11. `import table`, `import ragas` and a `--verdicts` file had no limit of their
  own: a row nested 1,100 levels deep was refused on 3.11 and read on 3.14. Nor had `import
  langsmith`, `braintrust`, `weave`, `inspect`, `promptfoo`, `openai-evals` and `deepeval`: a
  file nested 1,100 levels deep stopped them with exit code 3 on 3.11 and was read on 3.14.
  Each now reads 512 levels, counted before the text is decoded, and refuses a line, a document
  or a CSV cell nested deeper as "nested too deeply to read"; a pull fails on a service's answer
  nested deeper with the same words, and saves nothing. JSON text inside an attribute is read to
  64 levels, as before, and so is JSON text inside a LangSmith feedback source, a Braintrust
  classification or a Weave exception.
- **A LangSmith or Braintrust CSV cell is read to 512 levels.** An `inputs` or `outputs` cell
  (`input` or `output` in Braintrust's) nested past about 490 levels stopped the import with exit
  code 3 on every Python, in the count of its characters. The count no longer has a depth of its
  own, and is the same number for every value.
- **The release stops when a check of its files fails.** Two steps sent their check's output to
  the run's summary through a pipe and passed when the check failed: the check of the built
  files, and the check before PyPI that TestPyPI serves those files. Every step of the release
  that pipes now fails when any command of the pipe does.
- **CI fails a step when the command before its pipe fails.** Ten steps of CI piped a command
  into `tee`, `head`, `grep` or `tar` and passed when that command failed, among them the
  version lines, the source tree the clean install builds from and the check that the
  Collector's files agree. Every step of CI that pipes now fails when any command of the pipe
  does.
- **`where` on a folder read with `--outcome-from verdicts` says what to do.** It asked for
  `--verdicts FILE`, an option it does not take. It now says that it takes no verdicts file:
  import the folder with `--verdicts FILE`, then give `where` the run.
- **`fix-check` and `changes` read a Prove run that holds an unexpected span.** A span whose
  kind is not one of Prove's, whose id is empty, that ends before it starts or whose time is
  stored as text stopped both with exit code 3. Such a span is now left out of the span records,
  and a tool call whose time is not a number has no duration.
- **An import stopped by Ctrl-C at its very end logs what it left.** Stopped once the run was
  complete, its `events.jsonl` ended with `interrupted` and the status `partial` while the
  manifest said `complete`; it now ends with `finished`. Stopped earlier, the closing lines
  counted every stored row as kept; a row with no outcome is now counted as errored there, as
  on every other `progress` line.
- **`--version` with `--json` is refused.** `poisson-trace --version --json` and
  `poisson-trace import --version --json` printed the version line, which is not JSON, and
  exited 0. They now exit 2 and say to give `--version` alone.
- **Ctrl-C under `--json` prints the stop document from the first moment.** A stop while the
  command was still setting up its options printed the plain `stopped` line; it now prints the
  JSON stop document of the verb given, as a later stop does. Without `--json` a stop prints the
  plain line at every moment, `conversation` included.
- **After `--` every word is a file.** `import` read a word after `--` as the option it spells: it
  opened the file `--config=NAME` names as its config, took `--run=NAME` for the run's name and
  left out a flag `[signals]` stands in for; the flags `[signals]` gave were put after the `--`
  and read as files; and with `--` before the reader's name it found no reader. `import` and
  `conversation` now read every word after `--` as a file, and the reader's name from the first
  of them where none stands before it.
- **A tool or step name that holds a lone surrogate is written as its digest.** A Prove run
  whose tool or step name held half of a surrogate pair stopped `fix-check`, `changes`,
  `where --by step` and `compare --by step` with exit code 3. The name is now written as `sha256:` and 16 hex digits,
  taken over the bytes the surrogate would be written as, as a conversation's id is.
- **A case id, an input or a span id that holds a lone surrogate is written as its digest.**
  An import whose case held half of a surrogate pair (`openai-evals`, `promptfoo`, `deepeval`,
  and `langsmith`, `braintrust` and `weave` with `--case-from` a metadata or example key or
  `input`), `import ragas` where the input held one, a `--verdicts` line whose input held one,
  and `where` and `compare` with `--timings` or `--timings-of` on a Prove run whose span id held
  one stopped with exit code 3, and `import table` and `import ragas` refused such a case. Each
  is now written as `sha256:` and 16 hex digits (`input:` and 12 for an input), taken over the
  bytes the surrogate would be written as; every other case, input and span id keeps the digest
  it had.
- **A pull whose runs hold a lone surrogate is saved.** `import langsmith`, `import braintrust`
  and `import weave` stopped a pull with exit code 3 where text its raw copy keeps held half of a
  surrogate pair, with `--keep-raw-text` or without. The raw copy now holds it as its JSON
  escape, `\ud800`, and reads back as it was; a raw copy that holds none is as it was.
- **A verdict on a Prove run whose input holds a lone surrogate is saved.** `fix-check` and
  `changes` stopped with exit code 3 under `--save` or `--out` when an input of the run held half
  of a surrogate pair. The saved result, report, charts, the bundle `--out` writes, the page
  `report DIR` and `to_html()` make of it and the store's pages now write it as `--json` and the
  printed report do, `\ud800`, and the ids taken over such an input are digests of the bytes the
  surrogate would be written as; every other saved file and id is as it was.

## 0.5.3 — 2026-12-17

### Changed

- **Trace needs pandas 2.2.2 or later**, where it allowed 2.0.0: pandas 2.0.0 to 2.1.1 install
  beside NumPy 2.1.0, the oldest NumPy Trace declares, with `pip check` clean, and then fail on
  import. pandas 2.2.2 is the oldest that installs beside it and imports.
- **The `dev` extra needs Poisson Tasks 0.4.6 or later**, where it allowed 0.4.5: the
  three-tools recipe's tests run on the Tasks the lanes install, 0.4.6, or a newer one.

### Fixed

- **Tokens are counted once on a Prove run captured from OpenTelemetry.** A run Prove swept
  summed the tokens of every span and counted every model span as a call, so where a framework
  repeats a run's usage on its agent span (Agent Framework, Strands) or wraps the client
  library's model span in its own (Pydantic AI under Logfire), it read twice the tokens, and
  Logfire twice the model calls, that `import otel` reads for the same conversation. Both now
  read them one way: summed over the model calls, each call's counts once.
- **A token count no call recorded is no longer read as zero.** Where one model call recorded
  tokens in and no tokens out, both readers gave the other calls' tokens out and a total made
  from them; tokens out and the total are now not recorded. A call that records only a total
  is now counted, where `import otel` dropped it. Runs imported before keep what they stored.
- **A conversation of several traces has a wall time only once it ended.** A last
  simulated-user turn with no end left a conversation that ended with no wall time, and one
  that ended gave a conversation whose agent never finished a wall time; the first now runs to
  the latest end of its traces that ended, and the second has none, as a single trace that
  never ended has none.
- **A key only a discarded span carries is refused by name.** Where only a Logfire pending
  placeholder or a span with no start carried the key `--episode-from attr:KEY` or
  `--outcome-from attr:KEY` names, the import refused with a line that did not name it; it now
  says no span of the files carries it.
- **An integer too large for a float no longer ends a command.** An integer of 309 digits or
  more as a token count, cost, score or time in an OpenTelemetry file, as a score in a verdicts
  file, or as a cost or count in a run Prove swept stopped `import otel`, the verdicts join and
  `compare` with an unexpected failure; it is now read as no number, and the verdicts file is
  refused at its line.
- **MLflow's own input and output that is not JSON are measured as written.** `import otel`
  measured a `mlflow.spanInputs` or `mlflow.spanOutputs` holding plain text, an empty text, text
  cut short or JSON nested too deeply as the four characters `null`, so different inputs were
  one case under `--case-from input` and an empty answer was not read as `abstained`. Each is
  now measured as it was written: different inputs are different cases, and an empty answer is
  no characters.
- **A handoff between agents is read by one rule.** A handoff that also carried
  `gen_ai.operation.name = execute_tool` was read as a tool call by `import otel` and by a run
  Prove captured, and one whose `openinference.span.kind` had spaces at either end, or whose
  `tool.name` had no value, was a handoff to one and a tool call to the other. Each is now a
  handoff on both: a step, not a tool call, labelled `handoff`.
- **The step a failed conversation failed at is named the same by both readers.** A run Prove
  swept took the step's kind from the first span that ended in error, so an early error the try
  went on past could give a later failure its kind (`retrieval_error` for a try that failed at
  its last model call); `import otel` gave no kind where only the root agent span ended in
  error. Both now take the kind of the last step that failed, else of the span whose error is
  read. The kind a `when_span_kind` rule reads can change on runs Prove swept.
- **A refused import leaves the store as it found it.** An import refused once Prove had made
  the run's folder, such as on a full disk while the run's record was written, left that folder,
  and the next import of the same name was refused; a refusal later left the store's `.poisson`
  folder, its descriptor, or a store folder the import made. All of it is now taken back, and
  the same import can be run again.

## 0.5.2 — 2026-12-16

### Changed

- **Trace needs Prove 0.7.1 or later**, where it needed 0.4.0: an import creates its run with
  `Store.create_run(manifest, produced_by=...)`, which Prove lists as stable from 0.7.1.
- **Trace runs on Python 3.14**, on macOS and Linux, and its classifiers name it. It is now
  tested on Python 3.11, 3.12, 3.13 and 3.14.

### Fixed

- **`where` and `compare` by step name a tool step by its tool** on a store Prove wrote. A
  tool span made with Prove's `record("tool", "<name>")`, or an imported tool span whose tool
  is named only by `gen_ai.tool.name`, was labelled `unnamed`; it is now named by its
  `tool.name`, else by the name Prove stores it under. A handoff is still a handoff, and a
  tool span that names no tool is still `unnamed`.
- **`compare`, `fix-check` and `changes` answer on a tool span with a blank name.** A stored
  tool span that is no handoff, with a blank name and no `tool.name`, ended them with an
  unexpected failure; its call is now counted and named `tool`, as `import otel` names a tool
  call with no name. Its step is still `unnamed` by step.
- **A tool span named only by spaces carries no name, through both readers.** A call read from
  a Prove store kept the spaces as its name, and `import otel` named it by a digest and stored
  the span under that digest, so `--by step` labelled the step by it. Both readers now name
  the call `tool`, `import otel` stores the span with a blank name, and the step is `unnamed`
  by step, as for a blank name. A name with spaces around letters is unchanged.
- **An import names its writer from the moment it creates the run.** `produced_by` was added
  to the run's `manifest.json` by rewriting the file after the run was marked complete, which
  Prove's store format allows only while a run is still going, and a Ctrl-C after the run's
  folder existed left a run that did not name its writer. The run is now created with
  `produced_by`, the manifest is not written again once the run is complete, and a run
  stopped by Ctrl-C names its writer. The manifest's contents are unchanged.
- **`import otel` stops at the same nesting on Python 3.14 as before it.** It relied on
  Python's JSON decoder to stop on input nested too deep, and 3.14's reads on until its stack
  runs out, so a file refused on 3.13 was read, and deep JSON in a string attribute was not
  counted as a value not read. The reader now stops at 10,000 levels itself, about where 3.12
  and 3.13 stop; 3.11 still stops at about 1,000.
- **An import stopped by Ctrl-C before its first row leaves its log.** A stop while the run was
  created or `.poisson/store.json` was written left a run folder with no `events.jsonl`. The
  log is now written as soon as the folder exists and ends with `interrupted`, as at any later
  point.

## 0.5.1 — 2026-12-14

### Added

- **`trace` in `where` and `compare`.** The documents `where --json` and `compare --json`
  print, and every `result.json` saved from this release on, carry `trace`, the version of
  Trace that wrote them, right after `prove`. `versions` in a saved result already named it.
  A verdict saved by an earlier Trace keeps the `result.json` it was saved with, so a bundle
  written from it has no `trace`. `api.where` and `api.compare` results carry it too.
- **The promise page lists every document.** `docs/handover.md` lists `import/1` and `ui/1`
  beside the other seven, names `import/1` stable, and gives each document's verdict words,
  with `stopped` in every set. A new section, "What the command line promises", holds the
  first two words of `--version`, the options of `where` and `compare`, and exit 2 with
  nothing on stdout for a counting verb given no failures when its other options are accepted.

### Changed

- **`doctor --setup` exits 4** when the setup is not ready, as `doctor` does; it exited 1.
  What it prints is the same. A setup skill written by an earlier version does not say so:
  `poisson-trace init --agent --force` writes it again.
- **Trace installs on Python 3.11 or later**, with no upper bound. It is tested on Python
  3.11, 3.12 and 3.13, the Pythons its classifiers name.
- **A `[[import]]` file that begins `lemma:`** is read as a file name, as any other name is;
  no reader or puller of that name was ever in the install.
- **The development extra takes Tasks from 0.4.5**, without its verifiers extra, and the
  three-tools recipe installs **Tasks 0.4.6**.

### Fixed

- **Ctrl-C under `--json` on `fix-check` and `changes`** prints the stop document at their
  current number, `/2`; it printed `/1`.
- **`import otel` and the year 10000.** A time at or past the year 10000, or below zero, is
  read as no time instead of failing the import: a span with such a start is counted among
  the spans with no start, one with such an end among the spans with no end, and an event or
  a log record with such a time has no time of its own.

### Docs

- **The shared command-line rules**, copied whole into `docs/cli-look.md`, and Trace's own
  notes beside them in `docs/cli-look-notes.md`: where Trace does not yet follow a rule, and
  what ends each difference. How **`--by`** draws the bands: each label's band is drawn with
  the labels, so a band can differ in its last digits between `--by kind` and `--by step`.
  The **infra mark**, in `docs/how-it-decides.md`: the three places Trace reads it, and why a
  try the tally counts as a harness failure can come under another kind than `crash`.
- **A verb's options before the verb**, in `docs/cli-look-notes.md` under rule 15: Trace reads a
  verb's own options written before the verb as if written after it, and the import a reader's
  options written before the tool.

## 0.5.0 — 2026-12-10

### Failures by kind

- **The built-in rules are `poisson.trace-taxonomy/2`.** The id stands for the built-in rules
  and moves with them; `taxonomy_sha256` changes with the id and for no other reason, so the
  `--json` output and saved verdicts of `compare`, `fix-check` and `changes` carry a new
  digest. A run imported earlier keeps the kinds and the digest recorded at its import, and
  importing its files again gives the new kinds. `compare`, `fix-check` and `changes` of a run
  read under `/1` and one read under `/2` say the rules differ and print no counts by kind, as
  for any two rule sets. `docs/config.md` has the table of what moved.
- **An agent's turn limit is `step_limit`.** An error that says the agent reached its own turn
  or step limit (`MaxTurnsExceeded`, "Max turns exceeded", "turn limit") reads `step_limit`,
  or `loop_detected` with a retry storm, after the timeout, rate-limit and context rules.
  0.4.0 read it as `crash`. The outcome label `max_turns` gives `step_limit` too. On
  `import otel` the status message of the step that failed is read for this rule alone, and
  never kept.
- **An error a try recovered from is no crash.** An error type read from a step gives `crash`
  only when the try ended on that step. A conversation whose handoff failed and that went on
  to its end was `crash` and is now what its other evidence says, `unclassified_error` where
  nothing names a cause. A traceback still gives `crash`. No error type and no kind of the
  step that failed moves.
- **A run Break made.** A try Break made takes the kind of its Break failure kind, read from
  its `poisson_break.run/1` record: `crashed` is `crash`, `hung` is `timeout`, `ran_out` is
  `step_limit`, `gave_up` is `tool_error`, `retry_storm` is `loop_detected`, and `wrong`,
  `forbidden_call`, `followed_plant` and `duplicate_write` are `wrong_answer`. A line of
  `[taxonomy.labels]` that names a Break kind wins over these; a Break try's outcome label is
  never looked up. 0.4.0 did not read Break's kind.

### Tokens and cost

- **Tokens on runs Prove swept.** Where Prove recorded no token count on a model call, Trace
  reads the OpenInference counts the span carries (`llm.token_count.prompt` and
  `llm.token_count.completion`). A run instrumented with OpenInference now has tokens in, out
  and their total in `fix-check --measures`, a save and the Python API, and a
  `max_total_tokens` budget reads them, so such a try over it now has the signal
  `over_budget`. A simulated user's model calls are not counted.
- **A cost written as text.** `meta["cost_usd"]` is read when it is a plain decimal in text,
  such as `"0.051876"`, as well as when it is a number from `0`. Anything else is no cost.

### Where runs die, and whether a change helped

- **An event a run declares is known though no try carries it.** A name in the outcomes,
  failures or successes a run declares in its manifest is now accepted by `--event` on
  `where`, `compare`, `fix-check`, `changes` and `runs`, as a name a try carries always was.
  0.4.0 refused it as an unknown event. `where` answers that none of the tries failed, with
  exit 0; `compare` of two runs neither of which carries it gives its refusal that there is
  no death in either run; `fix-check` and `changes` answer and note
  `event E: carried by neither run`. A name no run named carries or declares is refused as
  before, with the same sentence, and an imported run, which declares nothing, is unchanged.
  With `--scenario`, the line that says the run's other conversations carry an event the
  scenario lacks names only events another conversation carries.

### Results from other tools

- **`import otel` reads the outcome and the ending from the agent.** In a conversation of
  several traces, `--outcome-from status` reads the root span of the agent's last trace, and
  whether the conversation ended is read from that trace: the last trace that holds a span
  that is not a simulated user's. 0.4.0 read both from the conversation's last trace, so a
  simulated user's turn that ended in error failed the conversation, and one that never ended
  left it with no outcome. A conversation whose every trace is a simulated user's is read from
  its last trace, as before. Importing such files again can move a row between passed, failed
  and never ended.
- **`import otel` says when a conversation id was there and not used.** With
  `--episode-from trace`, when two or more traces carry the same value of
  `gen_ai.conversation.id`, `session.id`, `gen_ai.session.id` or
  `traceloop.association.properties.session_id`, the summary's "Before you act on this" names
  the key, how many traces carry it, how many values it has among them, and the flag that
  reads them as one conversation, `--episode-from attr:KEY`. The import still writes one row a
  trace. The id is not kept, and the `--json` document has no new key.
  `docs/integrations/otel.md` has a new part, "Files with no conversation id".
- **`import otel` reads more of what the instrumentations write.**
  - `http.method` and `http.url`, the older names of `http.request.method` and `url.full`,
    make a span an HTTP call, with the URL kept as its scheme, host and port alone. On
    OpenLIT's files such a step was `other`; a failed conversation that ended on one now has
    `http` as the kind of the step that failed.
  - `llm.usage.reasoning_tokens`, which older OpenLLMetry writes, is read as a model call's
    reasoning tokens.
  - A tool span named only by `traceloop.entity.name`, as older OpenLLMetry writes one, is
    stored with that name as its tool's, so the stored step and the row's tool call carry the
    same name.
  - A model span in MLflow's own attributes is stored with its token counts
    (`mlflow.chat.tokenUsage`) and under its model's name (`mlflow.llm.model`). The row
    already read both.
  - Still not read: a reasoning-token total on an agent span
    (`gen_ai.aggregated_usage.details.reasoning_tokens`, as Logfire writes it), which is no
    count on a call, and `gen_ai.server.time_to_first_token`, which tools write in different
    units.
- **`import otel` no longer stops in a traceback on input it cannot take as written.** Each
  of these ended with exit 3, or gave a row and a stored trace that disagreed. Each now has
  one reading, or a refusal with exit 1 that names the file.
  - A text that holds half of a surrogate pair, in a name, a case, an outcome, an evaluation,
    a schema URL or a flag: it is compared as it is and written as its digest. A text that
    can be encoded is stored as before.
  - A number written in more than 4,300 digits: a time is no time, a status code is unset,
    and an index inside an attribute key makes the key one the reader does not know.
  - One span id in two traces of one conversation: the span that started first is kept, then
    the one in the trace that started first, whatever the order of the files. The other is
    left out before anything is counted and is added to "spans Prove dropped". 0.4.0 counted
    both in the row's steps, model calls and tokens while the store held one.
  - An attribute value nested more than 64 levels deep, and JSON text in an attribute nested
    too deeply to decode: not read, and counted under "values not read". A line or a document
    nested too deeply to decode is refused as "nested too deeply to read".
  - A line of exactly 256 MB that ends in a carriage return and a line feed, and any line of
    exactly 256 MB in a Collector's compressed batch, were refused as too long. The line
    ending is no longer counted.

### Saving a result, and showing it

- Saved verdict ids carry Trace's major.minor version, so every id saved by 0.4.0 has a new
  id in 0.5.0.

## 0.4.0 — 2026-12-08

### Where runs die, and whether a change helped

- **A simulated user's turns are not the agent's steps.** A span named `simulated_user.turn`
  that carries `poisson.simulated_user` with the boolean value true (or the older
  `demo.simulated_user`), and every span under it, is left out of a conversation's steps,
  model calls, tool calls, tokens and error fields, on a run Prove swept and on `import otel`.
  Before, a conversation the simulated user ended was read as stopping at the simulated
  user's model call; now its last step is the agent's. Step counts on such a run are smaller,
  so a `where` or `compare` saved by 0.3.0 does not match a new one of the same run. The
  example in the README is such a run: its failures are at turns 20 to 51, where 0.3.0 printed
  24 to 58.
- **A handoff between agents is a step, not a tool call.** A tool span that names no tool and
  is named `handoff` or `handoff to <Agent>`, as the OpenAI Agents instrumentation writes
  one, has the new label `handoff` under `--by kind`, in `where` and `compare` and their JSON,
  and a run whose tries stopped there is said to stop at "a handoff". It is no longer counted
  among a try's tool calls, its tool errors or its retries. In `timings` its `kind` is still
  `tool`. `import otel` stores such a span under the one word `handoff`. A handoff has nothing
  to do with the `handover` command.
- **Step names.** `--by step` labels a step by the nearest name at or above it: a step name,
  else a tool's name, a graph node's id or an agent's name, where 0.3.0 read only a declared
  step name and printed `unnamed` for the rest. On a run Prove swept a name is printed as
  written, up to 80 characters; on an imported run a name of three or more words is the digest
  the import stored. A run with declared step names prints as before. The `--by` help of
  `where` and `compare` says so.
- **A name a sweep cut is not read.** A sweep whose `max_observation_bytes` is under the
  length of its agent and tool names stores those names cut, and `--by step` then labels the
  step by the next name above it, or `unnamed`: never by the cut text.

### Failures by kind

- **No error field holds a span's error text.** On a run Prove swept, a try's error type is
  the class its traceback names, else the fixed word `span_error`; a tool call's error type is
  `span_error` too. An error type and the kind of the step that failed are set only on a try
  that failed or errored, on a run Prove swept and on an imported one, and are read from the
  agent's spans, never from a simulated user's turn.
- **Three kinds of try can get a different failure kind than 0.3.0 gave them.** The rules,
  their order and the taxonomy's id and digests are unchanged; what the rules are handed is
  not. A try with an errored handoff was `tool_error` and is now what the other rules give,
  `crash` where nothing else names a cause. A try whose only errored span is a simulated
  user's was `crash` and is now classified by its outcome, `unclassified_error` where no label
  names a kind. A try whose handoffs alone made a retry storm no longer has that signal.

### Results from other tools

- **OpenTelemetry traces.** `import otel` keeps the mark of a simulated user's turn on the
  stored span, and reads a conversation's steps, calls, tokens, cost and errors from the
  spans that are not a simulated user's. The case, the outcome, evaluation results and the
  wall time are still read from every span. A run imported by 0.3.0 or earlier keeps its
  reading until its files are imported again.

### Saving a result, and showing it

- Saved verdict ids carry Trace's major.minor version, so every id saved by 0.3.0 has a new
  id in 0.4.0.

## 0.3.0 — 2026-12-07

### Where runs die, and whether a change helped

- `where` and `compare` take `--scenario NAME` (`scenario=` in Python): every number is
  computed on the conversations of that one scenario, as the run stored it, matched exactly.
  Their JSON then carries `scenario`, with the name and how many of the run's rows it holds;
  without the option nothing changes. A name the run does not hold, a run with no scenarios
  and an imported run are refused, with exit code 1.

### Saving a result, and showing it

- Saved verdict ids carry Trace's major.minor version, so every id saved by 0.2.0 has a new
  id in 0.3.0. A verdict saved again under 0.3.0 is kept under its new id, beside the one
  0.2.0 saved, and the pages name it by the new id.

### The docs

- The recipe that runs Poisson Tasks, Prove and Trace together installs Poisson Tasks 0.4.4
  and reads its tasks through `poisson_tasks.task_lines`, so it needs no Tasks extra: the
  `verifiers` extra, which Tasks 0.4.3 and later keep `poisson_tasks.export` behind, is not
  installed. The tasks it ships are the ones Tasks 0.4.4 writes, byte for byte.

### Installing

- The `dev` extra asks for Poisson Tasks 0.4.3 or later, with its `verifiers` extra, in place
  of exactly 0.4.2.

## 0.2.0 — 2026-11-30

### Results from other tools

- **OpenTelemetry traces.** A new reader, `otel`, reads the OpenTelemetry traces an agent's
  instrumentation writes: OTLP JSON and JSON Lines, a Collector's protobuf and Zstandard files
  with the `otel` extra (`pip install 'poisson-trace[otel]'`), and a folder of rotated files,
  in OpenTelemetry's GenAI semantic conventions or OpenInference. You say what one
  conversation is (`--episode-from`), what identifies a case (`--case-from`) and what counts
  as a failure (`--outcome-from`: the root span's status, an attribute, an evaluation result,
  or a verdicts file). It reads tokens, cost, tool calls, error types and step times, and
  keeps no prompt, message, tool argument, tool result or error text. Tested on traces from
  Phoenix, Logfire, OpenLLMetry, OpenLIT, MLflow, CrewAI, Microsoft Agent Framework and
  Strands, and on the OpenTelemetry spans an app sends to Datadog LLM Observability. Its page
  is [docs/integrations/otel.md](https://github.com/poisson-labs/trace/blob/main/docs/integrations/otel.md),
  and its recipe [docs/recipes/from-opentelemetry.md](https://github.com/poisson-labs/trace/blob/main/docs/recipes/from-opentelemetry.md).
- `poisson-trace init` finds OpenTelemetry trace files, and a Collector's `.binpb`, `.pb`,
  `.proto` and `.zst` files, among the results on disk, and prints the import line for each.

## 0.1.0 — 2026-11-29

The first release of Poisson Trace. Trace reads results you already have and says where in
the workflow an agent's runs die, and whether a change made them fail less, each with a stated
confidence and with what the tries could not have shown. It runs nothing, captures nothing
and sends nothing. It runs on Python 3.11 to 3.13, on macOS and Linux.

### Where runs die, and whether a change helped

- `where` reads one run and says at which step, and at which kind of step, its failing tries
  stopped, with a band round every share. `compare` reads two runs and says whether tries
  fail sooner or later in one than in the other. Both need runs that carry traces.
- `fix-check` reads an old and a new version run on the same inputs, with a control: how
  often the old version failed again with nothing changed. `changes` names the inputs whose
  share of failures moved. Neither needs traces.
- `compare` and `fix-check` end in one of three verdicts: *different*, *no significant
  difference* or *too small to tell*. Under the last, the report says how many more tries
  would settle it.
- Every report opens with a summary in plain words, then what to check before acting on it,
  and ends with what it cannot say.
- `fix-check`, `compare` and `changes` count the failures by kind in the two runs, so the
  kinds of failure that grew and that shrank show beside the verdict.
- Where tries have no outcome, the reports say how many and how that squares with the count
  the verdict rests on.
- `fix-check` answers when no run failed in either version: *no significant difference* when
  the range of differences lies inside the size asked about, *too small to tell* otherwise.
- `compare` refuses two words that reach one run: a run cannot be compared with itself.
- `fix-check --measures` also compares the two runs' time, length, tokens and cost, in a
  table of its own.
- A run's note, what `poisson-prove sweep --note` recorded as changed for it, shows on a line
  of its own under the run's line in each report.
- `where` and `compare` JSON carry `steps`: for every step, how many tries reached it and how
  many ended there, and how. With `--timings` they also carry `timings`: each try's step start
  times and durations from its spans, and the spans above its steps, so the tree can be drawn,
  no text; `--timings-of` asks for named tries only (`docs/handover.md`).

### Setting up

- `poisson-trace init` finds the results in a folder, asks which outcomes count as a failure
  and writes `trace.toml`, which every command then reads. `poisson-trace doctor` says
  whether the setup is ready.
- `poisson-trace init --agent` writes a setup file that your own coding agent follows to
  write `trace.toml`, and `poisson-trace doctor --setup` checks what it wrote before you
  import anything.
- `runs` lists a store's runs and `name` gives one a name of yours. Wherever a command takes
  a run it takes a name, latest or previous, or the run's number in the listing.

### Results from other tools

- `poisson-trace import` reads the results of ten tools beside the runs Prove stored, each
  with a page: DeepEval (`docs/integrations/deepeval.md`), Ragas
  (`docs/integrations/ragas.md`), tables (`docs/integrations/table.md`), JUnit
  (`docs/integrations/junit.md`), promptfoo (`docs/integrations/promptfoo.md`), Inspect
  (`docs/integrations/inspect.md`), OpenAI Evals (`docs/integrations/openai-evals.md`),
  LangSmith (`docs/integrations/langsmith.md`), Braintrust
  (`docs/integrations/braintrust.md`) and Weave (`docs/integrations/weave.md`).
- The promptfoo reader takes its results file, the Inspect reader its `.eval` and `.json`
  logs, and the OpenAI Evals reader the records `oaieval` writes.
- The LangSmith reader takes exported runs, or pulls an experiment by its address,
  `langsmith:NAME`, with the key in `LANGSMITH_API_KEY`.
- The Braintrust reader takes exported events, or pulls an experiment by its address,
  `braintrust:PROJECT/EXPERIMENT`, with the key in `BRAINTRUST_API_KEY`.
- The Weave reader takes exported calls, or pulls an evaluation by its address,
  `weave:ENTITY/PROJECT/EVALUATION`, with the key in `WANDB_API_KEY`.
- A pull saves a copy of what the service returned under the store, in `.poisson/raw/`, with
  the input and output text left out, and reads that copy.
- The import, and the four commands that read runs, take a folder of result files in place
  of the files.
- `--verdicts FILE` joins outcomes given outside the tool onto the rows, on the import and on
  `fix-check`, `compare` and `changes`.
- Every import reads the signals each try carries and gives each failed try one of thirteen
  kinds of failure, by rules that `trace.toml` can add to.
- Each import writes a store descriptor, an event log and what produced the run, so that
  Prove can read a store Trace wrote.
- In that event log, the lines that report an import's progress are at least a second apart
  by the times written on them, however busy the machine is.
- An import checks the run's name and the store's `store.json` before it reads a file or asks
  a service for anything, so a name already taken, or a `store.json` that is not a store
  descriptor, is refused before the work. A `store.json` the import may not read is refused in
  one line with the system's reason, and nothing is written.

### Saving a result, and showing it

- `--save` on `where`, `compare`, `fix-check` and `changes` keeps the verdict in the store.
- `--out DIR` writes the result as a folder of files, and `poisson-trace handover --check DIR`
  checks that folder file by file (`docs/handover.md`).
- `handover --check` holds `steps` and `timings` to their shape when a bundle has them.
- `poisson-trace ui` builds pages over a store's runs and saved verdicts, and
  `poisson-trace report DIR` writes one result as a single HTML page that opens from disk.
- `--out DIR` and `where --svg FILE` are checked before any run is read, so a folder or file
  they cannot write is refused before the counting, not after it.
- If the installed Prove lacks the files Trace builds its pages with, `ui` and `report` refuse
  in one line that names what is missing, and `--save` keeps the verdict and says the same in
  its note.
- `poisson-trace` with no verb opens the terminal app: the runs, the imports, a comparison, a
  fix check and the verdict, a screen each.
- `poisson_trace.api` has a function for each command, with typed results
  (`docs/python.md`).

### How it prints

- On a terminal, results are drawn with the verdict word in its colour and long lines
  wrapped. On a pipe every result is plain text. `--plain` prints the plain text on a
  terminal too, and so does `NO_COLOR`.
- `--json` prints any result as one JSON document, the same bytes whenever the inputs are
  the same.
- Each JSON document, on `--json` and in a bundle's `result.json`, opens with its schema id.
  Within one schema number no public key, one that does not start with an underscore, is
  renamed or removed, and keys are only added (`docs/handover.md`).
- `poisson-trace.where/1`, `poisson-trace.compare/1` and `poisson-trace.fix-check/2` are
  stable under that promise: `where/1` and `compare/1` with `steps`, `timings` and
  `--timings-of`.
- A refusal is one line that opens `error:`, with the command that moves you on under it.
  The exit codes are the same on every command, and two of them are stable: `0` when a result
  is printed, *too small to tell* included, and `2` when the command line is wrong
  (`docs/commands.md`).
- A store whose `.poisson/store.json` is not a store descriptor is refused by every command
  that opens the store, in the one line `--save` gives, where reading it, `ui`, `name` and
  `init` used to go on. `doctor` fails its config check on such a store with the same
  sentence, where it said the environment was ready.

### The docs

- Sixteen recipes under `docs/recipes/`, and `docs/commands.md`, `docs/config.md`,
  `docs/how-it-decides.md`, `docs/handover.md` and `docs/app.md`. Every command a page shows
  is run, and what the page says it printed is checked.
- The recipe that runs Poisson Tasks, Prove and Trace together runs as written on Prove 0.4.0
  and on Prove 0.5.0. Its two sweeps take 265 tries of each task, the fewest Prove 0.5.0
  accepts for a sweep and for the paired sweep that may follow it.

### Installing

- `pip install poisson-trace` brings `poisson-prove`, which Trace reads stored runs through,
  at version 0.4.0 or later. An older version, or none, is refused, with the command that
  mends it.
- If the installed Prove lacks something Trace imports from it, every command that reads
  through Prove refuses in one line that names what is missing, and `doctor`'s Prove check
  says the same. No command is offered: installing that Prove again would change nothing.
- `pyarrow` is a declared dependency: Trace uses it to write a saved result's table.
- NumPy and SciPy are declared at floors, `numpy>=2.1.0` and `scipy>=1.13.0`, the oldest
  versions Trace's tests pass at. An install upgrades an older one.

### If you used a pre-release

- The examples in `--help` name the store folder `prove-runs`, the folder the published Prove
  writes. They named `proofload-runs` before. Nothing else a command prints has moved but
  the ten items below.
- The help of the command now says Trace reads the results of ten other tools, and names all
  of them.
- The two refusals that list the verbs now list them in the order the help does.
- `init`'s summary says `poisson-prove` is installed at a version Trace reads, where it said
  the version.
- The refusal when Prove is missing, or is not a version Trace reads, names the package as
  `version 0.4.0 or later`, where 0.1.0a1 named `version 0.1.3`.
- The pages `ui` writes and the HTML report set table cells, detail values and the links at
  the top of a page in the system's monospace, where 0.1.0a1 set them in its sans. The curve
  `where --svg` draws names the system's sans alone, where 0.1.0a1 named Helvetica and Arial.
- `handover --check` says a whole bundle's `result.json` has every key of the table, where
  0.1.0a1 said every promised key: every public key is now promised, and the check holds the
  keys of the handover page's table.
- The JSON of `where` and `compare` gains `steps`, and their `--help` lists `--timings` and
  `--timings-of`.
- `handover --help` says the check holds every key of the table, where 0.1.0a1 said every
  file, digest and promised key.
- `where --by step` returns on a hand-written trace whose parent links go round in a circle,
  and labels the step `unnamed`, where 0.1.0a1 never returned. A store Prove wrote holds no
  such trace.
- `compare`, `fix-check`, `changes` and `where` compute their numbers with arithmetic that
  gives the same bits on every platform. The `--json` and `result.json` numbers can differ
  from 0.1.0a1 in their last digits, and where two inputs' p are exactly equal, the table of
  inputs that changed lists them by their config hash. The same inputs now give the same bytes
  on macOS and on Linux.

## 0.1.0a1 — pre-release

A quiet alpha on PyPI, installed with `pip install poisson-trace==0.1.0a1`: pip takes a
pre-release only when its version is named. It is not the 0.1.0 release and comes with no
announcement. It reads `poisson-prove` 0.1.3, exactly, as 0.1.0rc2 does. 0.1.0rc2 was built
and never sent, so this is the first release of everything under 0.1.0rc2 too,
including three sections written into that entry after it was built (the same digits on every
Python, Prove 0.1.3 and the clean look on a terminal). Everything below merged after 0.1.0rc2
was built.

### fix-check when no run failed

- `fix-check` now answers when the runs compared hold no failed run, where it
  refused before. Its range is the stratified Miettinen–Nurminen interval it uses everywhere
  else; *no significant difference* when that range lies inside plus or minus `--max-mde`,
  *too small to tell* otherwise, with the tries or inputs that would bring it inside. The
  range is marked *rough* on fewer than three inputs, and where the tries are unequal enough
  that its one-sided miss is above 5%.
- On such a pair `--json` keeps its keys and their order: `difference.lo` and `hi` are
  numbers, the variance is 0.0, and under *too small to tell* `guidance.repeats` and `inputs`
  are counts.
- Still refused: no input with an outcome on both versions, and an event name neither run
  carries while a run carries an outcome that is not a success word. Runs with no outcome now
  say "no input is left to compare".

### Failures by kind

- `fix-check`, `compare` and `changes` break the failures down by kind, in the plain report,
  `--json`, the saved verdict and the API, and say how many tries had no outcome and how that
  squares with the verdict's count; nothing more prints when every try has an outcome.
- Every import classifies what each try did into one of thirteen failure kinds, which
  `trace.toml` can override, and records the signals it read beside the run, on the Prove,
  DeepEval, JUnit, Ragas, table, promptfoo, Inspect and OpenAI Evals readers.
- Verdict words are coloured by meaning, and no table cell breaks at any width.

### Continuous measures and saved verdicts

- Time, length, tokens and cost are compared between two runs in a table of their own, with
  a verdict cell; `fix-check --measures` adds it to the fix check.
- `--save` on `fix-check`, `compare`, `changes` and `where` keeps the verdict; `--out DIR`
  writes it as a handover bundle, which `handover --check DIR` checks file by file.
  `--verdicts` joins outcomes from outside on the import and on `fix-check`, `compare` and
  `changes`, filling what the source left out and refusing disagreements.

### Three more readers, and folders

- Readers for promptfoo, Inspect AI (the `.eval` archive, the `.json` log and an unpacked
  folder) and OpenAI Evals, each with its page under `docs/integrations/`.
- The import and the four comparison verbs take a folder of results in place of files.
- Each import writes Prove 0.1.3's store descriptor, its event log and what produced it, so
  Prove can build its pages over Trace's stores.

### Setting up with your coding agent

- `init --agent` writes a skill a coding agent follows to set Trace up; `[[import]]` in
  `trace.toml` lists the imports; `doctor --setup` checks them; `[signals]` stands in for the
  import flags.

### Pages, the report and the terminal app

- `poisson-trace ui` and `poisson-trace report DIR` write Trace's pages and an HTML report;
  `compare` saves its two charts. `report DIR --open` opens the page already there and writes
  nothing.
- `poisson-trace` on its own opens the terminal app on Prove's app shell: runs, imports,
  compare, fix-check, the verdict and changes. Every fact on a screen is the plain command's.

### The Python API

- `poisson_trace.api` has one function per verb, with typed results; the command line calls
  it once per command and prints every byte as before (`docs/python.md`).

### compare

- `compare` refuses two words that reach one run, as `fix-check` and `changes` do.

## 0.1.0rc2 — pre-release

A second private pre-release for design partners, rebuilt from the first partner's hands-on
test. Not on PyPI and not yet released. Everything under 0.1.0rc1 is in it too.

### The same digits on every Python

- On Python 3.11, `fix-check --json` and the continuous verdict now add floats the way 3.12 does,
  so their last digit can differ from earlier releases on 3.11; `poisson-trace import --help` is
  laid out the same on every Python.

### Prove

- Trace reads `poisson-prove` 0.1.3, in place of 0.1.2. A clean install brings it, and any other
  version is refused with the one command that fixes it, as before.

### The clean look on a terminal

- On a terminal, every verb draws its result with the verdict word in its colour (green `ok`,
  yellow *too small to tell*, *no significant difference* and `stopped`, red *not ready* and
  `error:`; *different* bold with no colour), headings bold and labels dim, long lines
  wrapped at the terminal's width, a command never broken, and the per-input table folded
  when it is too wide for the terminal. A number is never coloured, and only the terminal's
  16 named colours, bold and dim are used. The same facts come in the same order as the plain
  text, whose first line and exit code are unchanged.
- Plain stays the contract: on a pipe every byte is as before, and `--json` is one document
  everywhere. A new top-level `--plain`, before or after the verb (and for the import),
  forces plain text on a terminal, wrapped at the terminal's width with a hanging indent;
  `NO_COLOR`, `CI`, `TERM=dumb` or a stdout that is not UTF-8 does the same.
- The help lays out at the same width on every terminal and on a pipe, and on a terminal its
  paragraphs reflow to the terminal's width.
- Rich is a core dependency, imported by one private rendering module; a Trace that cannot
  import it prints plain and says nothing.

### Every report opens in plain words

- **`compare`, `fix-check`, `where`, `changes` and the import** open with the verdict in plain
  words, the title on line 3, a summary of four lines (what was compared, the question, the
  answer, what to do next) and a section *Before you act on this* holding every caveat; the
  statistics follow as before. The technical sentence stays on the bold line inside. The
  summary is not in `--json`, whose `sentence` is the first line's.
- The report's last `next:` line is the summary's command, where one can run as written.
- Headers say where each imported start came from (a file's modification time, `--started`,
  a JUnit suite timestamp, a DeepEval file name and the zone it was read in), say *not known*
  rather than a gap where both starts are file times, and call an imported run's tally the
  run's own. `runs` marks a start that is a file time. The import records the zone a DeepEval
  file name was read in, says *passed* and *failed*, and the table import lists every value
  of its outcome column with its rows.

### fix-check

- The range of the difference is the stratified Miettinen–Nurminen score interval, with
  Mantel–Haenszel weights, in place of Sato's; it is named at its own level and marked
  *rough here*, with the reason, where it cannot be relied on.
- *No significant difference* now means a reliable range inside plus or minus `--max-mde`;
  where the range is rough the detection limit decides, as before. The detection limit is for
  planning. A *too small to tell* whose reliable range leaves out a drop of the size asked
  says so. A ceiling offered is the smallest that accepts the design; no repeats are offered
  where the range decided and the tries already reach the size asked.
- A *different* the by-input check does not confirm names the inputs carrying it and gives
  the gap and p without them.
- The per-input column *could not have detected a rise below* and its JSON key `limit_rise`
  are gone; the schemas of `fix-check` and `changes` are `/2`.

### compare and where

- `compare`'s detection limit comes from the log-rank's own information, in place of
  Schoenfeld's, and so does each kind's; its tries per input are those whose expected
  information under no change reaches the ratio asked, and always more than the runs had. It
  prints the hazard ratio after against before with its range (JSON `hazard_ratio`,
  `hazard_ratio_lo`, `hazard_ratio_hi`). The guidance keys `deaths`, `runs` and `inputs` stay,
  with no value.
- `where` reads finishing and timing out as ends of their own, with only capped tries
  censored (Aalen–Johansen): its curve is the share not yet failed, its band resamples
  inputs, its median is that of the failed tries, and it says when half of all tries had
  failed. It says *turn* for runs counted in turns. `compare`'s `--at` rows give the same
  share, banded by resampling the two runs' shared inputs together.

### Setting up

- **`init`** on a folder of several tools' files prints one import line per file, a word it
  cannot read left in capitals; `--no-import` lists them, and keeps the link to Prove only
  where it found nothing at all. A store Trace's import wrote is named by what wrote it, not
  as a Prove store.
- **`doctor`** notices a store beside a `trace.toml` that names none and gives the command
  that sets Trace up with it.
- **`latest` and `previous`**, where start times cannot order the runs, are refused with a
  command that has `OLDER` and `NEWER` in their place.

## 0.1.0rc1 — pre-release

A private pre-release for design partners, installed from its wheel; not on PyPI and not yet
released. Everything below is in it, newest first.

### A failure value that matches nothing; latest and previous on imported runs

- **`init`** refuses a `--failed` value that no cell of the outcome column carries in any
  table it found, naming the value and the column and listing the column's values; nothing is
  written. Before, it said ok, imported every row as met, and set no failure. A value that one
  version carries and the other does not is taken.
- Where a store's runs carry only words for success, `init` says so, where it said the runs
  carried no outcome, and `doctor` no longer points back to `init`: for imported runs it points
  to importing them again into a new store with the values that mean a failure and setting up
  with it, and for Prove's runs it names no command.
- **`latest` and `previous`** are refused, naming the runs to give instead, where the start
  times cannot order the runs they rank: two that started at the same moment, or an imported
  run whose start is its file's modification time. Before, a tie fell to the run id, so two
  tables `init` imported together could be compared the wrong way round.

### An empty JUnit report left out by init

- **`init`** leaves out a JUnit report that holds no test case, as a runner writes when it
  collected no test, says so in one line naming the file, and imports the other files it
  found. Before, that one report stopped the import of every file. Such a report no longer
  counts as a second tool's file beside a table or DeepEval's results, and a report that cannot
  be read still stops the import, naming it. `poisson-trace import junit` given an empty report
  still refuses it.

### The import under the main command; tables and JUnit reports

- **`poisson-trace import`** is a verb of the main command, listed in its help. It is the
  import as it was: the same readers, flags, refusals, store and summary. `poisson-trace-import`
  stays, as the same command under its earlier name: it prints what `poisson-trace import`
  prints, byte for byte, its help and its exit codes included. Every help, refusal, next line,
  `init`'s and `doctor`'s lines, and every documented command now say `poisson-trace import`.
  The import's options may stand before the verb, as the verbs' do.
- **The `table` reader** reads any table of results a tool or a script saved: `.csv`,
  `.jsonl`, `.json` (a list of objects), each also as `.gz`, or `.parquet`, told by the
  extension. `--case-column` names the case; the result is read from an outcome column, where
  a cell equal to a `--failed` value missed and any other met, compared as written (a true,
  false or number in JSON or Parquet as JSON writes it), or from a score column at a cut with
  its side. An empty cell has no outcome. It refuses what the Ragas reader refuses, and a table
  with a column named like a Ragas metric is the Ragas reader's. Page:
  `docs/integrations/table.md`, on this repository's HumanEval pair saved as CSV.
- **The `junit` reader** reads JUnit XML reports: a failure or an error missed, a skip no
  outcome, any other test case met; the case is the class name and the name (`--case
  classname-name`, the default) or the name alone (`--case name`); the start is the earliest
  suite timestamp, read as UTC when it carries no zone, which the summary says. A report that
  declares a document type is refused unread, and so is one with a test case inside a test case
  or an encoding the reader does not take; nothing of a message, a failure's text, a test's
  output or a property is kept. Page: `docs/integrations/junit.md`, on pytest 9.1.1's
  reports of a suite run against the same HumanEval pair.
- **`init`** finds both readers' files (a table with a column named exactly `outcome`,
  `passed`, `result` or `status`; a `.xml` file whose root is `<testsuites>` or `<testsuite>`;
  `.xml` files count toward the 200 opened), imports JUnit reports with no question, asks a
  table's case column, outcome column and failure values (`--case-column`,
  `--outcome-column`, `--failed` with `--yes`), and still imports nothing when the files found
  are of more than one tool. Its `--case name` reads JUnit reports by name; `input` and
  `position` are refused for them. `doctor` lists the two readers.
- **A run with no traces.** `where` prints one line saying the run has no traces and which
  tool it was imported from, in place of an empty curve and causes table, and its JSON carries
  the line as `note`; `where --svg` refuses to draw it. `compare` refuses such a run, naming
  it and its tool, and points at `fix-check` on the two runs, which reads their outcomes.
- An import's summary says "1 repeat each" where it said "1 repeats each".
- `init`'s search reads a CSV header cell as the readers read it, spaces and all, so a column
  named ` outcome` is not listed as `outcome`, which the import would not find.

### Guided setup, the config file and doctor

A first-time user types `poisson-trace init`, answers in plain words, and every verb then
knows where their results are and what counts as a failure.

- **`poisson-trace init`** finds the results in the current folder's tree: the stores Prove
  wrote, then DeepEval's saved test runs and tables that look like Ragas scored them. It
  searches breadth first and in name order, six folders down, reading at most 10,000 entries
  and saying so when it stops short; it skips `.git`, `.venv`, `venv`, `node_modules`,
  `__pycache__`, `.work`, `site-packages` and every dot folder but `.deepeval`, follows no
  link, and never searches the home folder or a folder above it. It lists what it found on
  stderr: each store with its runs, its targets and its newest day.
- It asks which store when there are several (`[1]`, the first listed, by default), offers
  to import the result files when there is no store (the import's own questions, each file
  one run named after it, in `trace-store` beside the config), and asks which outcomes count
  as a failure over the newest 20 runs, showing as its default every outcome that is not a
  word for success (`poisson_trace.setup.SUCCESS_WORDS`).
- It writes `trace.toml` once, after the last answer; Ctrl-C at any question writes nothing.
  It prints the same setup as one command that asks nothing, which writes the same file in a
  copy of the folder, and `next: poisson-trace runs`. Every question has a flag, and `--yes`
  asks nothing; stdin that is not a terminal is refused without it. `--names from=FORM`
  writes the names form, and `--max-mde`, `--max-mde-hr` and `--fail-on` write `[check]`,
  only when given. A config there already is refused without `--force`, but for one with a
  store and no failures, which `init` completes. `--add-store PATH` adds a store to a config,
  named by its folder (or as the store every verb reads, when the config names none), keeping
  every line, and says when its runs carry none of the config's failures. `init` never writes
  `trace.toml` into a store or a run's folder, and does not import when both tools' files are
  found. Without Prove, `init` refuses before it searches.
  `--json` prints `poisson-trace.init/1`.
- **`trace.toml`** is read by every verb and by `poisson-trace-import`, from the current
  folder or `--config PATH`, never from a folder above: the store and named stores (a path
  read from the file's folder), the failures, `[check]` (`fix-check` and `compare` take their
  ceiling from it when no flag gives one), `[names] from` and `[upload]`. A flag replaces what
  it gives; `--store NAME` is the store it names so before a folder of that name; what
  neither gives is a mistake in the command line, as before. A file that is not a version 1
  config is refused by every verb, naming the file and the line, with the setting meant when
  one is within two edits.
- **Two more forms of a run's name**, set by `[names] from`: `date` (`2026-09-15 a`, the
  letters running across the day's runs) and `target-date` (`tau2-airline gpt-4.1-mini
  2026-09-15 a`, the model taken from the target id after its first `/`, up to an `@`,
  without a date stamp at its end). Names of yours and imports' names stay what they are.
- **`poisson-trace doctor`** checks six things, one line each: the Python, the package and
  where it was imported from (a note when that is outside the interpreter's environment),
  Prove, the config and the stores it names, the names of yours, and the readers in the
  install. A failing line ends with the command that mends it, where one does;
  not ready exits 4. It fixes
  nothing. `--json` prints `poisson-trace.doctor/1`.
- **The readers say which files they read**: `looks_like(path)` on the DeepEval and Ragas
  readers gives the one line a listing shows, or nothing, and never raises.
- **A next command leaves out what the config gave** and carries what you typed: `--store`,
  each `--event`, and `--config`.
- The line that installs Prove is now said once, on the `  next:` line under the refusal,
  and no longer inside the sentence too. An unknown option before the verb gives its error on
  one line and the command's help on the next.
- An interrupted import still names the partial run and the folder to remove.

### Names and runs

Every stored run now has a name a person can read and type, and no command asks for a run's
id.

- **Every run has a name.** A run with no name of yours is named from its manifest: its
  target up to the first `/`, the day it started in UTC and a letter in start order among
  that target's runs that day (`tau2-airline 2026-09-15 a`, `… b`, past `z` `aa`, `ab`). A run
  written by `poisson-trace-import` is named by the name it was imported under. These names
  are worked out from the store each time, never stored, so they are the same on every
  machine that holds the same store.
- **`poisson-trace name RUN NAME`** gives a run a name of yours, kept in `trace-names.toml`
  at the store's root; no run's own files change, and deleting the file loses nothing but
  the names. `name RUN --forget` takes it back; `name --list` shows each name of yours with
  the name its run has from its manifest. A name is at most 80 characters of text on one
  line, with no control character but the tab, and cannot be a name another run answers to, a run's id, `latest`, `previous`, or begin
  `latest:`, `previous:`, `#` or a dash.
- **Every verb takes a run by any of its words**: a name of yours, a name from the
  manifest, `latest` and `previous` (the newest complete runs), `latest:TARGET` and
  `previous:TARGET`, `#N` (row N of `poisson-trace runs`) or the full id. A word that reaches
  no run is refused with the store's runs listed by name; a word that reaches two runs is
  refused, never guessed; a part of an id is not taken.
- **`poisson-trace runs`** lists a store's runs, newest first: number, name, rows, how many
  failed for the `--event` names given, whether any row carries a trace, when it started
  (UTC) and its status. Partial runs and runs past the newest 50 are listed with `--all`.
  `--json` prints `poisson-trace.runs/1`.
- **The result comes first.** Every verb's first line is its verdict line (`ok`,
  *different*, *no significant difference* or *too small to tell*, then the sentence), then
  a blank line and the report, which keeps its bold line; every verb ends with a `next:`
  line, the command to run next, naming runs by name and carrying the `--store` and
  `--event` given. `where` and `changes` gain a verdict, `ok`.
- **Reports name runs by name**: the title by name, each run's line by name with its id
  once (`tau2-airline 2026-09-15 a (20260915T210140Z-4847)`), the selecting run of a fix
  check by name, the SVG by name. The JSON opens with `schema`, `verdict` and `sentence`,
  ends with `next`, and carries `run_name` right after each `run_id`; no key is removed.
- **A refusal's command goes on its own line**, `  next:`, where there is one to give: the
  store's listing under a run it does not hold, the verb's help under a mistake in the
  command line, the forget command under a name for a run the store no longer holds, the
  install line when Prove is missing.
- The import refuses, before Prove is asked anything and with nothing written, a run name
  that is not a folder name (empty, `.`, `..`, a slash, a backslash, over 80 characters), and
  a name no command could give back: `latest`, `previous`, `latest:…`, `previous:…`, `#…`, a
  space at either end, two lines, a first dash, the names file's own name, or a name another
  run of the store answers to. Its summary opens with its verdict line.
- A run Prove cannot read, or whose start it cannot read, is left out of the names and the
  listing with a note, and stops nothing else; the rows of one run that cannot be read leave
  the listing of the others whole. A names file entry that cannot be a name, or a second name
  for one run, is refused by every verb with the command that takes it back.
- Ctrl-C under `--json` prints one JSON document, verdict `stopped`.
- The README and the two integration pages name runs by name and are re-run; the figures
  under `docs/figures/` carry the run's name.

### The command-line look

Both commands, `poisson-trace` and `poisson-trace-import`, now keep the command-line look
written down in `docs/cli-look.md`, which every Poisson Labs tool follows.

- **The exit codes changed.** 0: the result is printed, whatever it says, so *too small to
  tell* now exits 0 where it exited 2. 1: refused, with nothing written, as before; a value
  the command checks itself (`--max-mde 1.5`, `--inputs some`, `--boot 0`) is refused this way.
  2: the command line is wrong (no verb, an unknown verb or option, a flag missing, a value
  outside an option's listed choices or not a number where one is asked, a word too many),
  where it exited 1. 3: a failure after work started, or an unexpected one. 130: interrupted. A script that waited for exit 2 on *too small to
  tell* reads the verdict from `--json` instead.
- Every refusal and every mistake in the command line is one line on stderr that starts
  `error:`, with nothing on stdout, under `--json` too, and the command to run instead on a
  `  next:` line under it where there is one. No refusal carries a library's own
  error text or a value printed the way Python prints it; a value is in double quotes or
  bare.
- `--help` and `--version` work without Prove: Prove is checked once the command line is
  read, and a command that needs it, without it or at another version, names the install
  command `pip install git+https://github.com/poisson-labs/prove` and the version it found.
- `--version` prints one line: `poisson-trace 0.1.0rc1 (poisson-prove 0.0.1, Python 3.11.7)`,
  with Prove's version as installed, or `poisson-prove not installed`.
- `python -m poisson_trace` is the same command as `poisson-trace`.
- `--seed` below 0 is refused, and `--boot` above 1,000,000; a store that cannot be read, a
  name too long for the system and a `--started` outside the years 1 to 9999 are refused in
  one line, where each ended in a traceback.
- Every help gives a description, every option with its default or "no default", and an
  example. `--max-mde` and `--max-mde-hr` show as required in the usage line; a missing one
  is still refused in one line, exit 1.
- Options may come before or after the verb, and before or after the import's tool. An
  option cut short (`--ev` for `--event`) is refused in `poisson-trace` as it already was in
  `poisson-trace-import`.
- A store that is not there, an empty folder or a plain file given as `--store` is refused
  as *no store at PATH*, instead of as an unknown run.
- `where --svg FILE` refuses, before any work, a folder that is not there or cannot be
  written, a path that is a folder, and a file (or a link) that is already there unless
  `--force` is given; `--force` without `--svg` is refused. When it writes, the line under the verdict line is `  wrote  FILE`; with `--json`
  stdout stays one document. The SVG is written as UTF-8 whatever the locale.
- An unexpected failure prints one line naming its type and
  `~/.cache/poisson-trace/errors.log`, where the details are added to what the log holds;
  `--debug`, before or after the verb, prints them on stderr too.
- Ctrl-C prints `stopped  interrupted; nothing was written` and exits 130. An import stopped
  while it writes leaves its run marked partial and says so, naming the run and the store
  whose folder to remove before importing it again; a run of that name is still refused
  until then.
- A stdout that cannot encode the report's glyphs (`·`, `–`, `α`, `χ²`, `κ`) gets the same
  report spelt in ASCII, line for line; the JSON is the same bytes on any stdout. A reader
  that goes away (`| head`) ends the command quietly.
- Every count of 1,000 or more prints with thousands separators (`rows 10,496`), in every
  report, the import's summary, refusals and the SVG, the bootstrap's `B = 1,000` included;
  the JSON keeps plain numbers. The two figures under `docs/figures/` are re-drawn for it.
- The README and the two integration pages give the install line above, and their example
  outputs are re-run.

### The first slice

Three parts. The first two read Prove's stored runs; the third writes a
store in Prove's format from the result files of another tool.

Where runs die: `where` and `compare` over leaf-span index; Kaplan–Meier with Greenwood;
Aalen–Johansen by kind with a bootstrap band; stratified log-rank with the minimum
detectable hazard ratio.

Whether a change made runs fail less: `fix-check` and `changes` over the outcome alone; the
exact conditional Cochran–Mantel–Haenszel test stratified by input, with the old version
re-run as the control; the Mantel–Haenszel difference with Sato's interval; per-input flags
with Benjamini–Hochberg; and, wherever the line is *too small to tell*, how many repeats or
inputs would settle it.

Results from other tools: `poisson-trace-import` reads the files a tool already wrote and
writes one new run per version, for `fix-check` and `changes` to compare. The readers are
DeepEval's and Ragas's.

- `poisson-trace where RUN --store ROOT --event NAME`: the survival curve over step index
  with a plain Greenwood 95% band, the median step, the cumulative incidence by kind of
  step (or by step name with `--by step`) with a seeded bootstrap band, the header counts
  (Prove's tally and Trace's placement: died, ended, timed out, capped, excluded by reason),
  the declared-steps table when the run declared, and the block of what the curve cannot
  say. `--json` prints `poisson-trace.where/1`; `--svg FILE` writes the curve.
- `poisson-trace compare A B --store ROOT --event NAME --max-mde-hr X`: the two-sample
  log-rank stratified by config cell over the common cells, unpaired; the direction; the
  per-step difference with a Wald interval (`--at`); the cause-specific log-rank per kind
  with Benjamini–Hochberg; Schoenfeld's minimum detectable hazard ratio at 80% power; and
  one of three lines, *different*, *no significant difference* or *too small to tell*
  (exit 2). `--json` prints `poisson-trace.compare/1`.
- Reads a Prove store only through Prove's public API (`Store`, `RunTally`,
  `declaration_check`, `KINDS`); writes nothing but the requested SVG; refuses in one
  sentence when `proofload` 0.0.1 is not importable.
- Four fixtures: two tau2-airline runs and two cs_agents runs stored by Prove, observation
  bodies removed, with provenance and checksums.
- `poisson-trace fix-check OLD NEW --store ROOT --event NAME (--failing-from RUN
  [--min-failures M] | --inputs all) --max-mde X`: the old version re-run on the same inputs
  beside the new (the control); the exact conditional Cochran–Mantel–Haenszel test
  stratified by input, two-sided, which is Fisher's exact test on one input and the exact
  McNemar test on one run per arm; the Mantel–Haenszel risk difference in points with
  Sato's large-sample interval; a by-input sign-flip reading, exact up to 14 moved inputs
  and 100,000 seeded draws beyond (`--seed`), printed beside the test with no part in the
  line; failure share, the chance a failure repeats, κ, and within-input against pooled
  variance; the smallest proportional drop and rise in failure share detectable at 80%
  power; and one of three lines, *different* (failed less, or failed more), *no significant
  difference* or *too small to tell* (exit 2). `--json` prints `poisson-trace.fix-check/1`.
- The selecting run is refused as an arm: `--failing-from` must name neither OLD nor NEW.
  Which inputs are compared has no default, and `--max-mde` has none.
- `poisson-trace changes A B --store ROOT --event NAME`: Fisher's exact test per input,
  Benjamini–Hochberg across the inputs compared, the inputs flagged as *failed more in B* or
  *failed less in B*, each row with Prove's per-cell limit, and what the design could not
  have flagged (the smallest p an input can give against α / M, how many inputs would have
  to flip together, the repeats a lone complete flip needs). The numbers are Prove's `diff`
  with `fisher_bh`. `--json` prints `poisson-trace.changes/1`; `--top N` bounds the
  markdown table. The same table closes every `fix-check` report.
- Guidance under every *too small to tell*. `fix-check` prints the repeats per arm on these
  inputs, the inputs like these at the present repeats, and the `--max-mde` that accepts the
  design as it stands, computed with the function that stated the limit. `compare` prints
  the deaths needed, the placed runs, inputs and repeats that many deaths take, and the
  `--max-mde-hr` that accepts the design; its JSON gains `comparison.guidance`. `compare`
  also closes with one line naming `fix-check`.
- Neither new verb reads a trace, a seed or a replicate index: repeat runs of one input are
  separate draws, never replays, and a run stored with no capture is read like any other.
- No output of any verb uses *fixed*, *validated* or *confirmed*, beside the first slice's
  list. A run that did not fail is written *did not fail*.
- Three more fixtures: the patched tau2 pilot, copied whole, and two HumanEval runs,
  outcome-only, with provenance and checksums.
- `poisson-trace-import TOOL FILE [FILE ...] --store ROOT --run NAME [--started ISO-8601]
  [--json]`: one import is one version, written as one new run through Prove's public API
  (`Store`, `RunManifest`, `EpisodeRecord`, `from_otel`). A run name the store holds is
  refused; nothing is added to a run. A score becomes the outcome `met` or `missed` at a cut
  the user declares with its side, and a score equal to the cut met it. Rows that share a
  case are repeats of it, in the order read. No prompt, answer or reason text is written,
  but for the value of the column a user names as the case to the Ragas reader (below), and
  span attributes that Prove lists as content are dropped before a span is stored. The
  summary prints the files with their digests, the rules as declared, the start time and
  where it came from, the counts, and the Trace command to run next; `--json` prints
  `poisson-trace.import/1`. A refusal is one sentence, exit 1, with nothing written.
- `poisson-trace-import deepeval … --metric NAME --cut (recorded | X (--below | --above))
  --case (name | input | position)`: reads DeepEval's saved test runs as DeepEval 4.2.6
  writes them (`docs/integrations/deepeval.md`), one metric per import. `--cut recorded`
  takes DeepEval's own decision for that metric; `--case input` is a digest of the input,
  never its text; a metric that raised is a row with no outcome. Nothing imports DeepEval.
- `fix-check` prints a p below 1e-300 as the bound `p < 1e-300`, in the comparison line and
  in the line that states the result. With one run per input per version its consistency
  block says consistency cannot be measured and prints no κ; in `--json`,
  `consistency.fails_again` and `consistency.kappa` are then `null`.
- Two more fixtures: the HumanEval pair as two result files written by DeepEval 4.2.6, with
  the recipe beside them, provenance and checksums.
- `poisson-trace-import ragas … --metric COLUMN --cut X (--below | --above) --case-column
  COLUMN`: reads the score table a team saves from Ragas's `to_pandas()`, or an
  `@experiment` file, as CSV, JSON Lines, JSON or Parquet, told by the file's extension,
  with `.gz` read on the first three (`docs/integrations/ragas.md`); one score column per
  import. A cell that is empty, `NaN`, `null` or not a number is a row with no outcome,
  never a zero. Rows that share a case value are repeats of that case. Only the two named
  columns are kept: the score, and the case as written when it is at most 80 printable
  characters and as a digest otherwise. A named column the file lacks is refused with the
  file's columns listed, and a JSON Lines file with a line that is not an object is refused
  whole, as is a `.gz` that cannot be read. Nothing imports Ragas; tested on tables written
  by Ragas 0.4.3.
- Four more fixtures: two pairs of Ragas score tables, one from a stored memory-retrieval
  experiment scored by Ragas 0.4.3 and one a published base and fine-tuned pair reduced to
  question hashes and scores, with the recipe beside them, provenance and checksums.
- `fix-check` prints no κ where fewer than half the compared inputs were run more than once
  on a version, an input counting when either version holds two or more of its runs with an
  outcome: its consistency block then prints the failure share and says how many of the
  compared inputs repeat. In `--json`, `consistency.fails_again` and `consistency.kappa` are
  `null` and the other figures stay as computed. One run per input per version keeps its own
  sentence, and a design where at least half the inputs repeat prints as before.
- A DeepEval file that begins as gzip and cannot be read, because its stream cannot be
  inflated, its checksum does not match or it is cut short, is refused in one line that
  names the file: *FILE is a gzip file that cannot be read: it is damaged or cut short*.
  Nothing is written, and no text of the library reaches the line.
