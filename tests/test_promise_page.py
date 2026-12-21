"""DH.5 to DH.7, DH.10 to DH.12, DH.26, DH.31 to DH.33 and DH.41 to DH.45: what the handover
page promises a program that reads Trace, and the command line that keeps it.

``docs/handover.md`` lists the JSON documents Trace writes, names the stable ones, gives each
document's verdict words and says what its main keys mean; its section "What the command line
promises" holds the version line's first two words, the options of ``where`` and ``compare``,
the exit for a counting verb given no failures, and the deprecation window.

- **DH.5** The page's list names exactly nine ids: the seven of 0.5.0, ``import/1`` and
  ``ui/1``. The stable sentence names exactly four: ``where/1``, ``compare/1``,
  ``fix-check/2``, ``import/1``. (The promise test's named set is held to the page's list in
  ``test_json_promise.py``.) Lane: NP.
- **DH.6** The cases ``import table --json``, ``import junit --json`` and ``ui --json`` are
  pinned under ``import/1`` and ``ui/1`` with every public key they print. That each still holds
  them is ``test_json_promise.py``'s. Lane: NP here, PR there.
- **DH.7** The page says ``stopped`` is in every document's set and is the verdict at exit 130
  under ``--json``; no set on the page holds ``refused``. Lane: NP.
- **DH.10** ``--version`` prints one line whose first two words are ``poisson-trace`` and the
  installed version, with Prove present (PR) and with Prove's import blocked (NP). The page's
  ``--version`` bullet states the two words and holds no parenthesis.
- **DH.11** The page's options under ``where`` are exactly ``--store``, ``--event``,
  ``--json``, ``--svg``, ``--force``; under ``compare`` exactly ``--store``, ``--event``,
  ``--json``, ``--max-mde-hr``. Each is in that verb's parser; ``--event`` appends on both;
  ``--store``, ``--event``, ``--svg`` and ``--max-mde-hr`` take one value, ``--json`` and
  ``--force`` none. ``compare`` refuses ``--svg`` and ``where`` refuses ``--max-mde-hr``, each
  exit 2. Lane: NP.
- **DH.12** ``where``, ``compare``, ``fix-check`` and ``changes``, with ``--json`` and without,
  given no ``--event`` where no ``trace.toml`` is: exit 2, stdout empty, ``error: --event is
  required: no trace.toml here gives the failures`` then ``  next: poisson-trace <verb>
  --help``. With a ``trace.toml`` that names no failures: ``… trace.toml gives no failures``.
  Lane: PR.
- **DH.26** The page no longer says ``--by`` changes "the labels and nothing else"; it says
  each label's band is drawn with the labels. Lane: NP.
- **DH.31** The verdict words table has one row for each of the nine ids, and each row's words
  are exactly the closed set the code holds for that document's completed form
  (``VERDICT_SETS``). Lane: NP.
- **DH.32** The key table has a ``trace`` row; the page says the key is optional, that a reader
  must accept a ``where/1`` or ``compare/1`` document without it, names the two cases (a stop
  document; a ``result.json`` saved by an earlier Trace), and says ``versions.trace`` names the
  Trace that saved a ``result.json``. Lane: NP.
- **DH.33** "What the command line promises" holds the exit-2 bullet naming the four counting
  verbs and "nothing on stdout", and the sentence that a listed option is removed only through
  the deprecation window, with its two numbers (two minor releases, 14 days). Lane: NP.
- **DH.41** The promise pins hold ``/trace`` and ``/trace/version`` in the four groups of
  ``where/1`` and ``compare/1``, and so every case of those groups holds both. Lane: NP.
- **DH.43** For every verb, ``import`` included: ``<verb> --help --json`` exits 0, prints what
  ``<verb> --help`` prints, and nothing on stderr. Lane: NP.
- **DH.44** In every output of the look corpus, each problem's ``next:`` command (rule 4 of
  ``docs/cli-look.md``: the ``next:`` lines under an ``error:`` on stderr) starts with
  ``poisson-trace``, or is an install command where what is missing is an install. A report's
  ``next:`` on stdout may be advice rather than one command (``fix-check``'s, when it cannot
  tell yet): the notes page records that under rule 13. Lane: PR.
- **DH.45** Under ``--json``, a failure after the work started and an unexpected failure exit 3
  with stdout empty and one ``error:`` line. Lane: PR.
"""

from __future__ import annotations

import importlib.metadata
import re
from pathlib import Path
from typing import Any

import pytest
from api_support import IMPORT_ARGV, VERBS_ARGV, cli, cli_import, cli_parsers, workspace
from conftest import FIXTURES
from json_promise_pins import COMMON, EXTRA, SCHEMA
from look_support import chdir, corpus, prepare, run_item, run_sub, trace, trace_import

ROOT = FIXTURES.parent.parent
HANDOVER = ROOT / "docs" / "handover.md"
VERSION = importlib.metadata.version("poisson-trace")

NINE = ("poisson-trace.where/1", "poisson-trace.compare/1", "poisson-trace.runs/1",
        "poisson-trace.fix-check/2", "poisson-trace.changes/2", "poisson-trace.init/1",
        "poisson-trace.doctor/1", "poisson-trace.import/1", "poisson-trace.ui/1", "poisson-trace.conversation/1")
STABLE = ("poisson-trace.where/1", "poisson-trace.compare/1", "poisson-trace.fix-check/2",
          "poisson-trace.import/1", "poisson-trace.conversation/1")

#: The closed set of verdict words each document holds when the command did what was asked, as
#: the code writes them: ``saved.VERDICTS`` for the four counting verbs (read below); ``runs``
#: and ``ui`` write ``ok`` (``core``, ``api.build_pages``); ``init`` writes ``ok``
#: (``commands``, ``setup``); ``doctor`` ``ok`` or ``not ready`` (``doctor``); the import ``ok``
#: (``ingest.importing``).
VERDICT_SETS: dict[str, frozenset[str]] = {
    "poisson-trace.runs/1": frozenset({"ok"}),
    "poisson-trace.init/1": frozenset({"ok"}),
    "poisson-trace.doctor/1": frozenset({"ok", "not ready"}),
    "poisson-trace.import/1": frozenset({"ok"}),
    "poisson-trace.ui/1": frozenset({"ok"}),
    # a printed conversation carries no verdict: only its stop document does, ``stopped``
    "poisson-trace.conversation/1": frozenset(),
}
COUNTING = {"poisson-trace.where/1": "where", "poisson-trace.compare/1": "compare",
            "poisson-trace.fix-check/2": "fix-check", "poisson-trace.changes/2": "changes"}


def page() -> str:
    return HANDOVER.read_text(encoding="utf-8")


def flat(text: str) -> str:
    return " ".join(text.split())


def ids(text: str) -> list[str]:
    return re.findall(r"`(poisson-trace\.[a-z-]+/\d+)`", text)


def section(title: str) -> str:
    text = page()
    at = text.index(f"## {title}\n")
    rest = text[at + len(title) + 4:]
    end = re.search(r"^## ", rest, re.M)
    return rest[: end.start()] if end else rest


def bullets(text: str) -> list[str]:
    """The top-level bullets of a passage, each joined to one line."""
    found: list[str] = []
    for line in text.splitlines():
        if line.startswith("- "):
            found.append(line[2:])
        elif found and line.startswith("  ") and line.strip():
            found[-1] += " " + line.strip()
        elif not line.strip() and found:
            found.append("")
    return [b for b in found if b]


# ---------- DH.5 and DH.6: the list, the stable four, the new cases ----------


def test_dh_5_the_page_lists_the_nine_documents() -> None:
    text = flat(page())
    first = text.index("carries its schema id as its first key:")
    listed = ids(text[first:].split(". ", 1)[0])
    assert sorted(listed) == sorted(NINE) and len(listed) == len(set(listed)), listed


def test_dh_5_the_stable_sentence_names_four() -> None:
    text = flat(page())
    end = text.index("are stable under this promise")
    start = max(text.rfind(". ", 0, end), text.rfind("\n", 0, end))
    named = ids(text[start:end])
    assert sorted(named) == sorted(STABLE), named
    assert "poisson-trace.ui/1" not in named


def test_dh_6_the_new_cases_are_pinned_under_their_ids() -> None:
    assert SCHEMA["import table --json"] == SCHEMA["import junit --json"] == "poisson-trace.import/1"
    assert SCHEMA["ui --json"] == "poisson-trace.ui/1"
    held = set(COMMON["poisson-trace.import/1"])
    assert {"/schema", "/verdict", "/run", "/store", "/tool", "/files", "/rows", "/cases"} <= held
    assert set(COMMON["poisson-trace.ui/1"]) == {"/schema", "/verdict", "/sentence", "/location", "/next"}
    assert set(EXTRA["import table --json"]) and set(EXTRA["import junit --json"])


# ---------- DH.7 and DH.31: the verdict words ----------


def verdict_table() -> dict[str, list[str]]:
    """The page's table of verdict words: each document's id, and the words its row gives."""
    rows: dict[str, list[str]] = {}
    lines = page().splitlines()
    head = next(i for i, line in enumerate(lines) if re.match(r"^\|\s*document\s*\|\s*verdict words\s*\|", line))
    for line in lines[head + 2:]:
        if not line.startswith("|"):
            break
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        (doc,) = ids(cells[0])
        assert doc not in rows, f"{doc} has two rows"
        rows[doc] = re.findall(r"`([^`]+)`", cells[1])
    return rows


def code_sets() -> dict[str, frozenset[str]]:
    from poisson_trace import saved

    sets = dict(VERDICT_SETS)
    for schema, verb in COUNTING.items():
        sets[schema] = frozenset(saved.VERDICTS[verb])
    return sets


def test_dh_31_one_row_a_document_and_the_codes_words() -> None:
    rows = verdict_table()
    assert sorted(rows) == sorted(NINE), sorted(set(rows) ^ set(NINE))
    sets = code_sets()
    for doc, words in rows.items():
        assert len(words) == len(set(words)), (doc, words)
        if not sets[doc]:
            # a document whose completed form carries no verdict: its row names only the stop
            # document's word
            assert set(words) <= {"stopped"}, (doc, words)
            continue
        assert set(words) == sets[doc], (doc, words, sorted(sets[doc]))


def test_dh_7_stopped_is_in_every_set_and_refused_in_none() -> None:
    text = flat(page())
    said = [s for s in re.split(r"(?<=\.)\s", text) if "`stopped`" in s and "every" in s]
    assert said, "the page never says stopped is in every set"
    assert any("130" in s and "`--json`" in s for s in said), said
    for doc, words in verdict_table().items():
        assert "refused" not in words, doc
    table_text = "\n".join(line for line in page().splitlines() if line.startswith("| `poisson-trace."))
    assert "`refused`" not in table_text


# ---------- DH.10, DH.11, DH.33: what the command line promises ----------

PROMISES = "What the command line promises"


def test_dh_10_the_version_line_opens_with_the_two_words() -> None:
    ran = trace(["--version"])
    assert ran.code == 0 and len(ran.out.splitlines()) == 1, ran.out
    assert ran.out.split()[:2] == ["poisson-trace", VERSION], ran.out


def test_dh_10_the_two_words_hold_with_prove_blocked() -> None:
    ran = run_sub("trace", ["--version"], prove="absent")
    assert ran.code == 0 and len(ran.out.splitlines()) == 1, ran.text
    assert ran.out.split()[:2] == ["poisson-trace", VERSION], ran.out


def test_dh_10_the_page_promises_the_two_words_and_no_parenthesis() -> None:
    (said,) = [b for b in bullets(section(PROMISES)) if b.startswith("**`--version`**")]
    assert "`poisson-trace <version>`" in said or "poisson-trace <version>" in said, said
    assert "first two words" in said, said
    assert "(" not in said and ")" not in said, said


def _options(verb_head: str) -> list[str]:
    (said,) = [b for b in bullets(section(PROMISES)) if b.startswith(verb_head)]
    return re.findall(r"`(--[a-z][a-z-]*)", said)


OPTIONS = {
    "where": ("**`where RUN`**", ["--store", "--event", "--json", "--svg", "--force"]),
    "compare": ("**`compare A B`**", ["--store", "--event", "--json", "--max-mde-hr"]),
}
#: The options that take one value; the rest of OPTIONS take none.
VALUED = {"--store", "--event", "--svg", "--max-mde-hr"}


@pytest.mark.parametrize("verb", list(OPTIONS))
def test_dh_11_the_page_lists_exactly_the_promised_options(verb: str) -> None:
    head, promised = OPTIONS[verb]
    listed = _options(head)
    assert sorted(set(listed)) == sorted(promised), listed


@pytest.mark.parametrize("verb", list(OPTIONS))
def test_dh_11_each_listed_option_is_the_parsers(verb: str) -> None:
    _top, verbs = cli_parsers()
    actions = {flag: a for a in verbs[verb]._actions for flag in a.option_strings}
    for option in OPTIONS[verb][1]:
        assert option in actions, (verb, option)
        action = actions[option]
        if option in VALUED:
            assert action.nargs in (None, 1) and action.const is None, (verb, option, action.nargs)
        else:
            assert action.nargs == 0, (verb, option, action.nargs)
    assert type(actions["--event"]).__name__ == "_AppendAction", actions["--event"]


def test_dh_11_compare_refuses_svg_and_where_refuses_max_mde_hr(tmp_path: Path) -> None:
    work = workspace(tmp_path)
    for argv in ([*VERBS_ARGV["compare"], "--svg", "c.svg"], [*VERBS_ARGV["where"], "--max-mde-hr", "1.5"]):
        ran = cli(work, argv)
        assert ran.code == 2 and ran.out == "", (argv, ran.text)
        assert ran.err.startswith("error: "), ran.err


def test_dh_11_event_keeps_every_value(tmp_path: Path) -> None:
    import json

    work = workspace(tmp_path)
    for verb in OPTIONS:
        ran = cli(work, [*VERBS_ARGV[verb], "--json"])
        assert ran.code == 0, ran.text
        assert sorted(json.loads(ran.out)["events"]) == ["timeout", "violated"], verb


def test_dh_33_the_exit_2_bullet_and_the_deprecation_window() -> None:
    said = bullets(section(PROMISES))
    exit_2 = [b for b in said if "Exit 2" in b or "exit 2" in b]
    assert len(exit_2) == 1, exit_2
    for verb in ("where", "compare", "fix-check", "changes"):
        assert f"`{verb}`" in exit_2[0], (verb, exit_2[0])
    assert "nothing on stdout" in exit_2[0], exit_2[0]
    text = flat(section(PROMISES))
    window = [s for s in re.split(r"(?<=\.)\s", text) if "deprecation window" in s]
    assert window, "no sentence names the deprecation window"
    joined = " ".join(window)
    assert "two minor releases" in joined and "14 days" in joined, joined


# ---------- DH.12: a counting verb given no failures ----------

NO_EVENT = {
    "where": ["where", "agent after", "--store", "store"],
    "compare": ["compare", "agent before", "agent after", "--store", "store", "--max-mde-hr", "1.5"],
    "fix-check": ["fix-check", "agent before", "agent after", "--store", "store", "--inputs", "all", "--max-mde", "0.2"],
    "changes": ["changes", "agent before", "agent after", "--store", "store"],
}


@pytest.mark.parametrize("as_json", [False, True], ids=["plain", "json"])
@pytest.mark.parametrize("verb", list(NO_EVENT))
def test_dh_12_no_event_and_no_config_exits_2(tmp_path: Path, verb: str, as_json: bool) -> None:
    work = workspace(tmp_path)
    ran = cli(work, [*NO_EVENT[verb], *(["--json"] if as_json else [])])
    assert ran.code == 2 and ran.out == "", ran.text
    assert ran.err.splitlines()[:2] == [
        "error: --event is required: no trace.toml here gives the failures",
        f"  next: poisson-trace {verb} --help",
    ], ran.err


@pytest.mark.parametrize("as_json", [False, True], ids=["plain", "json"])
@pytest.mark.parametrize("verb", list(NO_EVENT))
def test_dh_12_a_config_naming_no_failures_exits_2(tmp_path: Path, verb: str, as_json: bool) -> None:
    work = workspace(tmp_path)
    (work / "trace.toml").write_text('version = 1\n\n[store]\npath = "store"\n', encoding="utf-8")
    argv = [w for w in NO_EVENT[verb] if w not in ("--store", "store")]
    ran = cli(work, [*argv, *(["--json"] if as_json else [])])
    assert ran.code == 2 and ran.out == "", ran.text
    assert ran.err.splitlines()[:2] == [
        "error: --event is required: trace.toml gives no failures",
        f"  next: poisson-trace {verb} --help",
    ], ran.err


# ---------- DH.26 and DH.32: --by, and the trace key ----------


def test_dh_26_by_changes_the_labels_and_the_bands_are_drawn_with_them() -> None:
    text = flat(page())
    assert "the labels and nothing else" not in text
    assert re.search(r"band is drawn with the labels", text), "the page never says how a band is drawn"


def test_dh_32_the_key_table_and_the_optional_trace() -> None:
    rows = [line for line in page().splitlines() if line.startswith("| `trace` |")]
    assert len(rows) == 1, rows
    # the paragraphs that speak of the key, outside the table
    said = [flat(p) for p in page().split("\n\n") if "`trace`" in p and not p.lstrip().startswith("|")]
    joined = " ".join(said)
    assert "optional" in joined, joined
    assert re.search(r"reader must accept a `poisson-trace\.where/1`|reader must accept a `where/1`", joined), joined
    assert "without it" in joined, joined
    assert "stop document" in joined, joined
    assert re.search(r"`result\.json` saved by an earlier\s+Trace", joined), joined
    assert re.search(r"`versions\.trace` (?:has )?name[sd]? the Trace that saved it", joined), joined


# ---------- DH.41: the pins of the trace key ----------

GROUPS = ("poisson-trace.where/1", "poisson-trace.where/1 result.json",
          "poisson-trace.compare/1", "poisson-trace.compare/1 result.json")


def test_dh_41_the_four_groups_pin_trace_and_its_version() -> None:
    for group in GROUPS:
        assert {"/trace", "/trace/version"} <= set(COMMON[group]), group
    for group in set(COMMON) - set(GROUPS):
        assert "/trace" not in COMMON[group], group


# ---------- DH.43: help under --json ----------


def _verbs() -> list[str]:
    _top, verbs = cli_parsers()
    return sorted(verbs)


@pytest.mark.parametrize("verb", [*_verbs(), "import"])
def test_dh_43_help_under_json_is_help(verb: str) -> None:
    plain = trace([verb, "--help"])
    asked = trace([verb, "--help", "--json"])
    assert plain.code == asked.code == 0, (plain.text, asked.text)
    assert asked.out == plain.out and asked.err == "", asked.text


def test_dh_43_the_import_commands_help_under_json_is_help() -> None:
    plain = trace_import(["--help"])
    asked = trace_import(["--help", "--json"])
    assert plain.code == asked.code == 0 and asked.out == plain.out and asked.err == "", asked.text


# ---------- DH.44: every problem's next: ----------

INSTALL = re.compile(r"^(?:python3? -m )?pip install ")


def test_dh_44_every_next_under_an_error_is_traces_own_or_an_install(tmp_path_factory: Any) -> None:
    work = prepare(tmp_path_factory.mktemp("dh44-corpus"))
    seen = 0
    with chdir(work):
        for item in corpus():
            ran = run_item(item)
            for line in ran.err.splitlines():
                if not line.lstrip().startswith("next:"):
                    continue
                seen += 1
                command = line.split("next:", 1)[1].strip()
                assert command.startswith("poisson-trace ") or INSTALL.match(command), (item.label, line)
    assert seen, "no next: line under an error in the corpus"


# ---------- DH.45: exit 3 under --json ----------


def _failed(*args: object, **kwargs: object) -> Any:
    from poisson_trace import look

    raise look.Failed("the disk filled while the run was written")


def _unexpected(*args: object, **kwargs: object) -> Any:
    raise RuntimeError("an unexpected failure")


@pytest.mark.parametrize("how", [_failed, _unexpected], ids=["failed", "unexpected"])
def test_dh_45_an_import_that_fails_under_json_exits_3(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, how: Any) -> None:
    import poisson_trace.ingest.table as reader

    work = workspace(tmp_path)
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setattr(reader, "read", how)
    ran = cli_import(work, [*IMPORT_ARGV["table"], "--json"])
    assert ran.code == 3 and ran.out == "", ran.text
    errors = [line for line in ran.err.splitlines() if line.startswith("error: ")]
    assert len(errors) == 1 and ran.err.splitlines()[0] == errors[0], ran.err


@pytest.mark.parametrize("how", [_failed, _unexpected], ids=["failed", "unexpected"])
def test_dh_45_a_verb_that_fails_under_json_exits_3(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, how: Any) -> None:
    import poisson_trace.api as api

    work = workspace(tmp_path)
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setattr(api, "where", how)
    ran = cli(work, [*VERBS_ARGV["where"], "--json"])
    assert ran.code == 3 and ran.out == "", ran.text
    errors = [line for line in ran.err.splitlines() if line.startswith("error: ")]
    assert len(errors) == 1 and ran.err.splitlines()[0] == errors[0], ran.err
