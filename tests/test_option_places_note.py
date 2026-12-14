"""A verb's own options written before the verb: what Trace does, and the notes page's entry.

Rule 15 of ``docs/cli-look.md`` says a verb's options follow the verb. Trace takes a verb's
options before the verb as well, as if written after it, on ``poisson-trace`` and on its import
(``poisson-trace import``, ``poisson-trace-import``, before the tool). That is an open difference,
so ``docs/cli-look-notes.md`` holds one entry for it under rule 15 alone: the rule's words quoted,
what Trace does, ``Recorded: 0.5.1`` and ``Ends:`` in one of the page's two forms; and the
CHANGELOG's 0.5.1 entry has a line for it under Docs.

What Trace does is held here as it is today: the same words with the verb's options moved before
the verb print the same bytes and exit with the same code.

Lane: PR.
"""

from __future__ import annotations

import re
from pathlib import Path

from api_support import IMPORT_ARGV, cli, cli_import, workspace
from test_look_notes import CHANGELOG, ENDS, entries, flat, labelled, rule_text, rules_of

#: ``compare``'s words, with its own options after the verb.
COMPARE = ["compare", "agent before", "agent after", "--store", "store"]
COMPARE_OWN = ["--max-mde-hr", "1.5", "--event", "violated", "--event", "timeout"]


def test_a_verb_s_options_before_the_verb_are_taken_as_after_it(tmp_path: Path) -> None:
    after = cli(workspace(tmp_path, "after"), [*COMPARE, *COMPARE_OWN, "--json"])
    before = cli(workspace(tmp_path, "before"), [*COMPARE_OWN, *COMPARE, "--json"])
    assert after.code == 0, after.text
    assert (before.code, before.out, before.err) == (after.code, after.out, after.err)


def test_a_reader_s_options_before_the_tool_are_taken_as_after_it(tmp_path: Path) -> None:
    words = IMPORT_ARGV["table"]
    moved = ["--case-column", "case", "--outcome-column", "outcome", "--failed", "failed"]
    at = words.index(moved[0])
    assert words[at: at + len(moved)] == moved, words
    tool, rest = words[0], [*words[1:at], *words[at + len(moved):]]
    after = cli_import(workspace(tmp_path, "after"), [*words, "--json"])
    before = cli_import(workspace(tmp_path, "before"), [*moved, tool, *rest, "--json"])
    assert after.code == 0, after.text
    assert (before.code, before.out, before.err) == (after.code, after.out, after.err)


def _rule_15_entries() -> list[str]:
    return [e for e in entries() if rules_of(e) == frozenset({15})]


def test_the_notes_page_holds_one_entry_under_rule_15() -> None:
    found = _rule_15_entries()
    assert len(found) == 1, [flat(e)[:80] for e in entries()]
    (entry,) = found
    (said,) = labelled(entry, "Rule 15")
    quoted = re.findall(r"\"([^\"]+)\"", said)
    assert "a verb's options follow the verb" in quoted, said
    assert all(q.rstrip(" .…") in rule_text(15) for q in quoted), said
    (instead,) = labelled(entry, "Trace")
    assert "before the verb" in instead and "import" in instead, instead
    assert labelled(entry, "Recorded") == ["0.5.1"]
    (ends,) = labelled(entry, "Ends")
    assert any(form.match(ends) for form in ENDS), ends


def test_the_changelog_names_the_entry_under_docs() -> None:
    text = CHANGELOG.read_text(encoding="utf-8")
    entry = text[text.index("## 0.5.1"): text.index("## 0.5.0")]
    docs = flat(entry[entry.index("### Docs"):])
    assert "rule 15" in docs and "before the verb" in docs, docs[:400]
