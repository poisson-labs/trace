"""What main prints, pinned for the OpenTelemetry reader's tests: the three outputs the reader
adds words of its own to, pinned from main as text, and the rule each moves by. Not collected.
``fixtures/otel-reader/make_main_pins.py`` takes the pins with this module alone, on main with no
OpenTelemetry reader in the install.

The newest pinned corpus (``label_kinds_pins``) holds every output a command prints at today's
bytes (PL-51 to PL-55). Three of them carry words this reader adds, whose wording is the
reader's own: those three are held here instead, each as main's text and the reader's additions
(``test_otel_unchanged.py``), and the label-kinds pins hold that main's text is the one they
pinned. Every other byte of each is main's:

``help: top`` (``poisson-trace --help``)
    The first paragraph counts the other tools as eleven where main's says ten; the paragraph
    that lists the tools whose files the import reads (``Results another tool wrote (...)``) names
    OpenTelemetry after Weave. Each of those two paragraphs may be wrapped again; every other
    paragraph is main's.
``help: import`` (``poisson-trace import --help``)
    Main's, with the reader's entry under ``tools:`` (its word and the start of its description,
    after Weave's) and its example under ``examples:`` (after Weave's), and nothing else.
``skill`` (``poisson-trace init --agent --print``)
    Main's, with words added to the step that finds the results on disk (OpenTelemetry trace
    files) and to the step that writes ``trace.toml`` (the reader's options), and no other line
    changed.
"""

from __future__ import annotations

import difflib
import re
from typing import Any

from signals_support import FIXTURES

OTEL_READER_FIXTURES = FIXTURES / "otel-reader"
PINS = OTEL_READER_FIXTURES / "main-pins.json"
#: The main the pins were taken on: 0.1.0, before the OpenTelemetry reader.
MAIN = "f8a5387"

#: Each case: (the label the label-kinds corpus gives it, where it runs, which command, its steps).
CHANGED: dict[str, tuple[str, str, list[list[str]]]] = {
    "help: top": ("work", "trace", [["--help"]]),
    "help: import": ("work", "trace", [["import", "--help"]]),
    "skill": ("work", "trace", [["init", "--agent", "--print"]]),
}
#: The label-kinds corpus' cases that are held here (its ``skill`` is a section of its own).
PIPED = ("help: top", "help: import")

#: The reader's options a ``[[import]]`` entry may name, as the setup skill must list them.
OPTIONS = ("episode_from", "case_from", "outcome_from", "never_ended", "select")


def paragraphs(text: str) -> list[str]:
    return text.split("\n\n")


def flat(text: str) -> str:
    """A paragraph with its line breaks and runs of spaces read as one space."""
    return re.sub(r"\s+", " ", text).strip()


def top_moved(main: str, now: str) -> list[str]:
    """What is wrong with the top help ``now`` against main's: empty when it is main's with the
    count and the tools' list moved as the module's opening says."""
    was, got = paragraphs(main), paragraphs(now)
    if len(was) != len(got):
        return [f"{len(got)} paragraphs where main has {len(was)}"]
    wrong = []
    for old, new in zip(was, got, strict=True):
        if old.startswith("Poisson Trace reads "):
            want = flat(old).replace("the results ten other tools wrote", "the results eleven other tools wrote")
            if want == flat(old) or flat(new) != want:
                wrong.append(f"the first paragraph is not main's with eleven other tools: {new!r}")
        elif old.startswith("Results another tool wrote ("):
            head, tail = flat(old).split(", Weave)", 1)
            if not re.fullmatch(re.escape(head) + r", Weave, OpenTelemetry(?: traces)?\)" + re.escape(tail), flat(new)):
                wrong.append(f"the tools' paragraph is not main's with OpenTelemetry after Weave: {new!r}")
        elif old.startswith("verbs:"):
            wrong += _verbs_moved(old, new)
        elif new != old:
            wrong.append(f"a paragraph main prints moved: {old[:60]!r}")
    return wrong


def _verbs_moved(old: str, new: str) -> list[str]:
    """The verbs paragraph: main's, with one entry for ``conversation`` (its line and the lines
    of its help under it) right after ``import``'s entry, and nothing else moved."""
    lines = new.split("\n")
    at = [i for i, line in enumerate(lines) if re.match(r"^    conversation(\s|$)", line)]
    if len(at) != 1:
        return [f"the verbs paragraph has {len(at)} entries for conversation: {new!r}"]
    end = at[0] + 1
    while end < len(lines) and lines[end].startswith(" " * 15):
        end += 1
    rest = lines[:at[0]] + lines[end:]
    if "\n".join(rest) != old:
        return [f"the verbs paragraph is not main's with conversation's entry added: {new!r}"]
    before = [line for line in lines[:at[0]] if re.match(r"^    \S", line)]
    if not before or not before[-1].startswith("    import "):
        return [f"conversation's entry does not follow import's: {new!r}"]
    return []


def import_moved(main: str, now: str) -> list[str]:
    """What is wrong with the import's help ``now`` against main's: empty when the lines added are
    the reader's entry, right after Weave's, and its example, right after Weave's."""
    old, new = main.split("\n"), now.split("\n")
    wrong = []
    added: list[tuple[int, list[str]]] = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(a=old, b=new, autojunk=False).get_opcodes():
        if op == "equal":
            continue
        if op != "insert":
            wrong.append(f"main's lines {old[i1:i2]!r} moved to {new[j1:j2]!r}")
            continue
        added.append((i1, new[j1:j2]))
    entries = [(at, lines) for at, lines in added if lines and re.match(r"^    otel {2,}\S", lines[0])]
    examples = [(at, lines) for at, lines in added if lines and lines[0].startswith("  poisson-trace import otel ")]
    if len(entries) != 1 or len(examples) != 1 or len(added) != 2:
        wrong.append(f"the lines added are not one entry and one example: {added!r}")
        return wrong
    for at, lines in (entries[0], examples[0]):
        before = [line for line in old[:at] if line.strip()][-1] if at else ""
        lead = "    weave " if lines is entries[0][1] else "  poisson-trace import weave "
        last_weave = max((k for k, line in enumerate(old[:at]) if line.startswith(lead)), default=-1)
        if last_weave < 0 or any(re.match(r"^    \S|^  poisson-trace import ", line) for line in old[last_weave + 1:at]):
            wrong.append(f"{lines[0]!r} does not follow Weave's ({before!r} before it)")
        if not all(re.match(r"^ {5,}\S", line) for line in lines[1:]):
            wrong.append(f"{lines!r} holds a line that is not its own")
    return wrong


def _step(line: str, number: int) -> bool:
    """Whether ``line`` is the setup's step ``number`` (``1. **The results already on disk.**``)."""
    return line.startswith(f"{number}. **")


def _item(text: str, number: int) -> str | None:
    found = [line for line in text.split("\n") if _step(line, number)]
    return found[0] if len(found) == 1 else None


def _bare(word: str) -> str:
    return re.sub(r"[,;:.)]+$", "", word)


def _tail(word: str) -> str:
    return word[len(_bare(word)):]


def skill_moved(main: str, now: str) -> list[str]:
    """What is wrong with the setup skill ``now`` against main's: empty when every line is main's
    but the steps numbered 1 and 5, and each of those is main's with words added only: OpenTelemetry
    trace files in the first, the reader's options in the second."""
    old, new = main.split("\n"), now.split("\n")
    wrong = []
    if len(old) != len(new):
        return [f"{len(new)} lines where main has {len(old)}"]
    for a, b in zip(old, new, strict=True):
        if a == b:
            continue
        if not (_step(a, 1) and _step(b, 1)) and not (_step(a, 5) and _step(b, 5)):
            wrong.append(f"a line main prints moved: {a[:70]!r}")
            continue
        words_a, words_b = a.split(" "), b.split(" ")
        ops = difflib.SequenceMatcher(a=words_a, b=words_b, autojunk=False).get_opcodes()
        changed = [(op, words_a[i1:i2], words_b[j1:j2]) for op, i1, i2, j1, j2 in ops if op != "equal"]
        # words are added; the word main ends a list with may give its closing marks to the last added
        for op, gone, came in changed:
            if op == "insert":
                continue
            if op == "replace" and len(gone) == 1 and came and _bare(came[0]) == _bare(gone[0]) and came[-1].endswith(_tail(gone[0])):
                continue
            wrong.append(f"main's words {gone!r} became {came!r}")
        added = " ".join(" ".join(came) for _, _, came in changed)
        if _step(a, 1) and "OpenTelemetry" not in added:
            wrong.append("the step that finds the results adds no OpenTelemetry trace files")
        if _step(a, 5) and not all(f"`{option}`" in added for option in OPTIONS):
            wrong.append(f"the step that writes trace.toml does not add the options {OPTIONS}")
    for number, word in ((1, "OpenTelemetry"), (5, "`episode_from`")):
        item = _item(now, number)
        if item is None or word not in item:
            wrong.append(f"step {number} does not name {word}")
    return wrong


RULES: dict[str, Any] = {"help: top": top_moved, "help: import": import_moved, "skill": skill_moved}
