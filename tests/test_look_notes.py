"""DH.13 to DH.15, DH.27 to DH.29: the shared look file, Trace's notes beside it, and the pages and
changelog that say what this release changed.

- **DH.13** ``docs/cli-look.md`` is the rules the Poisson Labs tools share, copied whole: its
  SHA-256 is ``SHARED_SHA256``, 337 lines and 18,883 bytes. Lane: NP.
- **DH.14** ``docs/cli-look-notes.md`` exists and names ``where``'s own meaning. It holds
  exactly one entry for each difference of ``OPEN_DIFFERENCES`` and no other. An entry is the
  part of the page under its own heading that holds ``Recorded:``; it has four parts, each
  found by its label: the rule's number and its words quoted from ``cli-look.md``
  (``Rule N:``), what Trace does instead (``Trace:``), ``Recorded: 0.5.1``, and ``Ends:`` in
  one of the two forms of ``ENDS``. No part of the page says a rule holds, and none holds a word
  that only means something inside the company (``INSIDE``). Lane: NP.
- **DH.15** The notes page is among the pages the docs checks read (``docs_support``'s listing
  and ``tools/docs_check.py``'s), and ``STANDARDS`` is exactly ``("cli-look.md",)`` in both.
  Lane: NP.
- **DH.27** ``docs/how-it-decides.md`` names both marks of a try the harness failed, ``infra:``
  and Prove's ``infra: ``, and says when they can differ. Lane: NP.
- **DH.28** Neither ``tests/fixtures/pacing/main-pins.json`` nor
  ``tests/fixtures/weave-reader/main-pins.json`` has an ``app`` key, and neither folder's
  ``make_main_pins.py`` writes one. Lane: NP.
- **DH.29** The CHANGELOG's entry for 0.5.1 stands only under entries for later versions; it
  and each entry above it is ``unreleased`` until the package's version reaches it, and dated
  from then. Found by its version, it holds one
  line for each item of ``CHANGES``, each found by its words, under its heading. Its line on
  Python names as tested exactly the classifiers' Pythons. Lane: NP.

``OPEN_DIFFERENCES`` is where Trace does not yet do what a rule says, found by reading each rule
against Trace and by running rule 16 clause by clause on terminals: each difference by the rules
it is under and the words its entry holds.
"""

from __future__ import annotations

import hashlib
import json
import re
import tomllib

import pytest
from conftest import FIXTURES
from docs_support import STANDARDS, docs_check, run_pages

ROOT = FIXTURES.parent.parent
DOCS = ROOT / "docs"
LOOK = DOCS / "cli-look.md"
NOTES = DOCS / "cli-look-notes.md"
CHANGELOG = ROOT / "CHANGELOG.md"

SHARED_SHA256 = "fed12546b9c36d5dafaa7c75f33f81b025594a6aebd24a1a4d85e6533ecd358e"

#: Each open difference: the rules it is under, and the words its entry holds.
OPEN_DIFFERENCES: dict[str, tuple[frozenset[int], tuple[str, ...]]] = {
    "doctor --setup not ready prints no verdict line": (frozenset({1, 3}), ("doctor --setup",)),
    "exit 1 prints no refusal document, and refused is in no set": (frozenset({9}), ("exit 1", "`refused`")),
    "exit 3 prints no document": (frozenset({9}), ("exit 3",)),
    "numbers in Trace's own forms": (frozenset({10}), ()),
    "no questionary for init's menus": (frozenset({16}), ("questionary",)),
    "fix-check's next: is advice, not one command": (frozenset({13}), ("fix-check",)),
    "a verb's options before the verb": (frozenset({15}), ("before the verb", "import")),
}
#: The two forms of ``Ends:``.
ENDS = (
    re.compile(r"^in Trace \d+\.\d+\.\d+\.?$"),
    re.compile(r"^in a later minor release of Trace, not before 0\.6\.0; that release's changelog entry "
               r"will name this line\.?$"),
)
#: Words that only mean something inside the company (the repository text rules' list).
INSIDE = re.compile(
    r"(?i)\b(?:taylor|rulings?|ruled|per the brief|yes/no|owed|sessions?|dispatch\w*|vault|specs?|findings?"
    r"|decisions?|approv\w+|chats?|prompts?|claude)\b|§|\bDH[.-]Q?\d|\bAI\b"
)


def flat(text: str) -> str:
    return " ".join(text.split())


# ---------- DH.13 ----------


def test_dh_13_the_look_file_is_the_shared_copy_whole() -> None:
    data = LOOK.read_bytes()
    assert hashlib.sha256(data).hexdigest() == SHARED_SHA256
    assert len(data) == 18_883 and data.count(b"\n") == 337 and data.endswith(b"\n")


# ---------- DH.14 ----------


def rule_text(number: int) -> str:
    """The words of one numbered rule of the look file, flattened."""
    text = LOOK.read_text(encoding="utf-8")
    starts = [(int(m.group(1)), m.start()) for m in re.finditer(r"^(\d+)\. \*\*", text, re.M)]
    for i, (n, at) in enumerate(starts):
        if n == number:
            end = starts[i + 1][1] if i + 1 < len(starts) else len(text)
            heading = re.search(r"^## ", text[at:end], re.M)
            return flat(text[at: at + heading.start()] if heading else text[at:end])
    raise AssertionError(f"the look file has no rule {number}")


def entries() -> list[str]:
    """Each part of the notes page under a heading of its own that holds ``Recorded:``, without
    its heading and with its markdown emphasis dropped."""
    text = NOTES.read_text(encoding="utf-8")
    parts = [part.split("\n", 1)[1] if "\n" in part else "" for part in re.split(r"^#+ ", text, flags=re.M)[1:]]
    return [part.replace("**", "") for part in parts if "Recorded:" in part]


def labelled(entry: str, label: str) -> list[str]:
    """The text after each ``label:`` that opens a line or a list item, to the next label."""
    found = []
    for m in re.finditer(rf"^(?:- )?{label}:\s*(.*?)(?=^(?:- )?[A-Z][a-z]+(?: \d+)?:|\Z)", entry, re.M | re.S):
        found.append(flat(m.group(1)))
    return found


def rules_of(entry: str) -> frozenset[int]:
    return frozenset(int(n) for n in re.findall(r"^(?:- )?Rule (\d+):", entry, re.M))


def test_dh_14_the_notes_page_names_where_s_own_meaning() -> None:
    text = flat(NOTES.read_text(encoding="utf-8"))
    assert re.search(r"`where` means where runs fail", text), "the notes never say what where means in Trace"


def test_dh_14_one_entry_for_each_open_difference_and_no_other() -> None:
    found = entries()
    assert len(found) == len(OPEN_DIFFERENCES), [flat(e)[:80] for e in found]
    for name, (rules, words) in OPEN_DIFFERENCES.items():
        matched = [e for e in found if rules_of(e) == rules and all(w in flat(e) for w in words)]
        assert len(matched) == 1, (name, [flat(e)[:80] for e in matched])


def test_dh_14_each_entry_has_its_four_parts() -> None:
    for entry in entries():
        rules = rules_of(entry)
        assert rules, flat(entry)[:120]
        for number in rules:
            (said,) = labelled(entry, f"Rule {number}")
            quoted = re.findall(r"\"([^\"]+)\"", said)
            assert quoted and all(q.rstrip(" .…") in rule_text(number) for q in quoted), (number, said)
        (instead,) = labelled(entry, "Trace")
        assert len(instead.split()) >= 5, instead
        assert labelled(entry, "Recorded") == ["0.5.1"], flat(entry)[:120]
        (ends,) = labelled(entry, "Ends")
        assert any(form.match(ends) for form in ENDS), ends


def test_dh_14_no_part_says_a_rule_holds_and_no_inside_word() -> None:
    text = NOTES.read_text(encoding="utf-8")
    rows = [line for line in text.splitlines() if line.lstrip().startswith("|")]
    for part in [*entries(), *rows]:
        assert not re.search(r"(?i)\bholds\b|\bis met\b", part), f"a notes page lists only what does not hold: {flat(part)[:120]}"
    found = INSIDE.search(text)
    assert not found, found.group(0) if found else ""


# ---------- DH.15 ----------


def test_dh_15_the_docs_checks_read_the_notes_page() -> None:
    assert STANDARDS == ("cli-look.md",)
    assert docs_check.STANDARDS == ("cli-look.md",)
    assert NOTES in run_pages()
    assert NOTES.resolve() in [p.resolve() for p in docs_check.default_pages()]


# ---------- DH.27 ----------


def test_dh_27_both_infra_marks_and_when_they_differ() -> None:
    text = (DOCS / "how-it-decides.md").read_text(encoding="utf-8")
    paragraphs = [flat(p) for p in text.split("\n\n") if "`infra:`" in p or "`infra: `" in p]
    joined = " ".join(paragraphs)
    assert "`infra:`" in joined and "`infra: `" in joined, joined[:300]
    assert re.search(r"\bdiffer", joined), joined[:300]


# ---------- DH.28 ----------


@pytest.mark.parametrize("folder", ["pacing", "weave-reader"])
def test_dh_28_the_pins_hold_no_app_section(folder: str) -> None:
    held = json.loads((FIXTURES / folder / "main-pins.json").read_text(encoding="utf-8"))
    assert "app" not in held, list(held)
    maker = (FIXTURES / folder / "make_main_pins.py").read_text(encoding="utf-8")
    assert not re.search(r"""["']app["']""", maker) and "app_pins" not in maker


# ---------- DH.29 ----------

#: Each line the 0.5.1 entry holds: its heading, and the words that find it.
CHANGES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("Added", ("`trace`",)),
    ("Added", ("`import/1`", "`ui/1`", "What the command line promises")),
    ("Changed", ("`doctor --setup`", "4", "`poisson-trace init --agent --force`")),
    ("Changed", ("installs on Python 3.11 or later",)),
    ("Changed", ("`[[import]]`", "`lemma:`")),
    ("Changed", ("Tasks from 0.4.5", "Tasks 0.4.6")),
    ("Fixed", ("`fix-check`", "`changes`", "`/2`")),
    ("Fixed", ("`import otel`", "year 10000")),
    ("Docs", ("the shared command-line rules", "`--by`", "infra mark")),
)


def top_entry(version: str = "") -> tuple[str, str, dict[str, list[str]]]:
    """The newest entry, or the entry for ``version``: its version, its date word, and its
    lines by heading, each list item joined to one line."""
    text = CHANGELOG.read_text(encoding="utf-8")
    which = re.escape(version) if version else r"\S+"
    head = re.search(rf"^## ({which}) — (\S+)$", text, re.M)
    assert head, f"no entry {version}"
    rest = text[head.end():]
    nxt = re.search(r"^## ", rest, re.M)
    body = rest[: nxt.start()] if nxt else rest
    lines: dict[str, list[str]] = {}
    heading = ""
    for line in body.splitlines():
        if line.startswith("### "):
            heading = line[4:].strip()
            lines.setdefault(heading, [])
        elif line.startswith("- "):
            lines.setdefault(heading, []).append(line[2:])
        elif line.startswith("  ") and line.strip() and lines.get(heading):
            lines[heading][-1] += " " + line.strip()
    return head.group(1), head.group(2), lines


def classifier_pythons() -> list[str]:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    return sorted(c.rsplit(":: ", 1)[1] for c in project["classifiers"]
                  if re.fullmatch(r"Programming Language :: Python :: 3\.\d+", c))


def test_dh_29_the_entries_from_0_5_1_on_are_dated_by_the_version() -> None:
    def numbers(version: str) -> tuple[int, ...]:
        return tuple(int(part) for part in version.split("."))

    text = CHANGELOG.read_text(encoding="utf-8")
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    above = re.findall(r"^## (\S+) — (\S+)$", text[: text.index("\n## 0.5.1 — ")], re.M)
    version, said, _lines = top_entry("0.5.1")
    assert version == "0.5.1", version
    for entry, word in [*above, (version, said)]:
        assert numbers(entry) >= numbers("0.5.1"), (entry, word)
        if numbers(project["version"]) >= numbers(entry):
            assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", word), (entry, word)
        else:
            assert word == "unreleased", (entry, word)


@pytest.mark.parametrize(("heading", "words"), CHANGES, ids=[w[0] for _h, w in CHANGES])
def test_dh_29_one_line_for_each_item_under_its_heading(heading: str, words: tuple[str, ...]) -> None:
    _version, _said, lines = top_entry("0.5.1")
    under = lines.get(heading, [])
    holding = [line for line in under if all(w.lower() in line.lower() for w in words)]
    assert len(holding) == 1, (heading, words, under)


def test_dh_29_the_python_line_names_the_classifiers_pythons() -> None:
    """The newest entry that says which Pythons Trace is tested on names the classifiers' Pythons;
    0.5.1's, a released entry, names the three it was tested on."""
    def tested(version: str) -> list[list[str]]:
        _version, _said, lines = top_entry(version)
        said = [line[line.lower().index("tested on python"):] for line in lines.get("Changed", [])
                if "tested on python" in line.lower()]
        return [sorted(set(re.findall(r"\b3\.\d+\b", line))) for line in said]

    (released,) = tested("0.5.1")
    assert released == ["3.11", "3.12", "3.13"], released
    entries = re.findall(r"^## (\S+) — ", CHANGELOG.read_text(encoding="utf-8"), re.M)
    (newest,) = next(found for version in entries if (found := tested(version)))
    assert newest == classifier_pythons(), newest
