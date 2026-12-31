# Trace's notes on the command-line look

[The command-line look](cli-look.md) is shared by the Poisson Labs tools, word for word. This
page holds what is Trace's own beside it: what a verb means in Trace, and each place where Trace
does not yet do what a rule says, with the release that recorded it and what ends it.

## Trace's own meanings

- `where` means where runs fail: the step of a run's tries at which they fail. In Prove,
  `where` means where runs can execute. The two tools share the verb's name and not its
  meaning.
- At a terminal, `fix-check`, `compare`, `where` and `changes` print their first line once more
  just above `next:`. Their reports are longer than a screen, so the answer is still in view when
  the command ends. To a pipe or a file the first line is printed once, and `--json` is the same
  everywhere.

## Open differences

### `doctor --setup` when the setup is not ready

- **Rule 1:** "`doctor`, where a tool has it, says `ok` or `not ready`, and exits 4 when not
  ready."
- **Rule 3:** "The first line a verb prints on stdout is a verdict line"
- **Trace:** `poisson-trace doctor --setup` exits 4 when the setup is not ready, and prints
  nothing on stdout: an `error:` line naming the first check that failed, then one `next:`
  line for each check that failed, on stderr. With `--json` it prints its document, whose
  verdict is `not ready`.
- **Recorded:** 0.5.1
- **Ends:** in a later minor release of Trace, not before 0.6.0; that release's changelog entry
  will name this line.

### A refusal under `--json`

- **Rule 9:** "exits 1 and 130 print a refusal or stop document"
- **Trace:** a refusal, exit 1, prints nothing on stdout under `--json`; the refusal is the
  `error:` line on stderr. `refused` is in no document's set of verdict words.
- **Recorded:** 0.5.1
- **Ends:** in a later minor release of Trace, not before 0.6.0; that release's changelog entry
  will name this line.

### A failure after the work started, under `--json`

- **Rule 9:** "exits 0, 3 and 4 print the verb's own document"
- **Trace:** a failure after the work started, and an unexpected failure, exit 3 and print
  nothing on stdout under `--json`, only one `error:` line on stderr.
- **Recorded:** 0.5.1
- **Ends:** in a later minor release of Trace, not before 0.6.0; that release's changelog entry
  will name this line.

### A verb's options before the verb

- **Rule 15:** "a verb's options follow the verb"
- **Trace:** a verb's own options may also be written before the verb, and are read as if
  written after it: `poisson-trace --max-mde-hr 1.5 compare A B` is `poisson-trace compare A B
  --max-mde-hr 1.5`. The import does the same with a reader's options written before the
  tool, in `poisson-trace import` and `poisson-trace-import`.
- **Recorded:** 0.5.1
- **Ends:** in a later minor release of Trace, not before 0.6.0; that release's changelog entry
  will name this line.

### Numbers

- **Rule 10:** "rates and shares the tool computes to three decimals"; "a rate a person
  declared is printed as they wrote it"
- **Trace:** shares and declared rates are printed in Trace's own forms: `fix-check --max-mde
  0.20` prints "a 20-point drop", `compare --max-mde-hr 1.50` prints "1.5-fold", and the
  failures-by-kind table prints a share as a percentage, such as "41.2%".
- **Recorded:** 0.5.1
- **Ends:** in a later minor release of Trace, not before 0.6.0; that release's changelog entry
  will name this line.

### The advice line of `fix-check`

- **Rule 13:** "A verb with an obvious next step ends with `next: <exact command>`."
- **Trace:** when `fix-check` cannot tell yet, its report ends with a `next:` line of advice,
  such as `next: run 16 tries per input per version on these 6 inputs, then poisson-trace fix-check on the
  two new runs`. The step is to run your agent again, which is not one Trace command.
- **Recorded:** 0.5.1
- **Ends:** in a later minor release of Trace, not before 0.6.0; that release's changelog entry
  will name this line.

### Menus in `init`

- **Rule 16:** "the same facts in the same order, drawn with Rich and with questionary for a
  dialogue's menus"
- **Trace:** `poisson-trace init` asks two questions from a numbered list (which results to
  start with, and which outcomes are failures), answered by typing the numbers, in the pretty
  rendering as in the plain one. Trace does not use questionary.
- **Recorded:** 0.5.1
- **Ends:** in a later minor release of Trace, not before 0.6.0; that release's changelog entry
  will name this line.
