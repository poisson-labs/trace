"""What the pages and the helps say a verdict means is what the commands' rules decide.

- *no significant difference* is said by each command's own rule, and nowhere that the tries "rule
  out" a change: both read their range against the size asked about. ``compare`` also asks for enough
  failures and enough tries that did not fail, and ``fix-check``, where its range is rough, reads its
  smallest detectable drop.
- The repeats a report suggests are what to run next, not what "would settle" the question.
- ``changes``' rule on false alarms holds on average.
- ``compare`` is said to ask how often tries still going fail, on its page, in its help and in the README.
- A measure's verdict near the line can depend on the runs' names, and drawn numbers hold while NumPy
  keeps its random streams.
- The pages with a pull from a service say that a reader needs a key of their own, and the README
  that its blocks start from the clone's root.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from look_support import trace
from poisson_trace.paired import CANNOT_SAY

REPO = Path(__file__).resolve().parent.parent
PAGES = sorted(p for p in [REPO / "README.md", *(REPO / "docs").rglob("*.md")] if not p.name.startswith("cli-look"))
SKILL = REPO / "src" / "poisson_trace" / "skills" / "poisson-trace-setup" / "SKILL.md"
PULLS = {"README.md": "LANGSMITH_API_KEY", "docs/recipes/from-langsmith.md": "LANGSMITH_API_KEY",
         "docs/recipes/from-braintrust.md": "BRAINTRUST_API_KEY", "docs/recipes/from-weave.md": "WANDB_API_KEY"}


def _text(name: str | Path) -> str:
    return " ".join((REPO / name).read_text(encoding="utf-8").split())


def _help(verb: str) -> str:
    return " ".join(trace([verb, "--help"]).out.split())


@pytest.mark.parametrize("page", [*PAGES, SKILL], ids=lambda p: p.name)
def test_no_page_says_the_tries_rule_out_a_change_or_would_settle_it(page: Path) -> None:
    text = _text(page)
    for phrase in ("rule out a change", "rule that size out", "would settle", "would have passed", "sooner or later"):
        assert phrase not in text, phrase


def test_the_page_gives_no_significant_difference_for_each_command() -> None:
    text = _text("docs/how-it-decides.md")
    said = text.split("- *no significant difference*:", 1)[1].split("- *too small to tell*:", 1)[0]
    assert "the whole range lies inside the size you asked about" in said
    assert "In `compare`, each version must also have at least 20 failures and at least 10 tries that did not fail" in said
    assert "In `fix-check`, where the report calls that range rough" in said
    assert "at least 4 times in 5" not in said.split("In `fix-check`", 1)[0]


def test_the_helps_give_it_too() -> None:
    assert ("No significant difference means the whole range lies inside the size asked about, on enough tries, "
            "not that no change is there.") in _help("compare")
    assert ("No significant difference means the whole interval is smaller than --max-mde or, where the report calls the interval "
            "rough, that a drop that size would have been detected at least 4 times in 5.") in _help("fix-check")


def test_compare_is_said_to_ask_how_often_tries_still_running_fail() -> None:
    assert "whether, over all steps, tries still running fail more or less often after the change" in _help("compare")
    assert "- `poisson-trace compare`: whether, over all steps, tries still running fail more or less often" in _text("README.md")
    assert "says whether, over all steps, the tries still running fail more or less often" in _text("docs/commands.md")
    page = _text("docs/how-it-decides.md")
    assert "`compare` asks whether, over all steps, tries still going fail at a different rate" in page
    assert "can read as failing more often over all steps with the same number of failures" in page
    assert "## `compare`: how often tries still going fail, between two runs" in page
    assert "the report says that alone can cause the result" in page and "more than one in ten of the tries still going fail at a step" not in page


@pytest.mark.parametrize("page", [*PAGES, REPO / "CHANGELOG.md", SKILL], ids=lambda p: p.name)
def test_no_page_says_compares_answer_holds_at_each_step(page: Path) -> None:
    # the test pools the steps, so what it finds can be false of any one of them
    text = _text(page)
    for phrase in ("at each step, tries still", "at each step, the tries still", "still going at each step", "often at each step", "fail at each step"):
        assert phrase not in text.lower(), phrase


def test_wheres_help_says_what_a_capped_episode_is() -> None:
    said = _help("where")
    assert "censored" not in said and "an episode at the capture cap counts as still going up to its last recorded step" in said


@pytest.mark.parametrize("page", ["README.md", "docs/how-it-decides.md", "docs/recipes/check-a-fix.md", "docs/recipes/what-it-cannot-say.md"])
def test_a_run_built_to_the_suggested_repeats_can_still_be_too_small(page: str) -> None:
    assert "can still read *too small to tell*" in _text(page)


def test_the_false_alarm_rule_holds_on_average() -> None:
    assert "about one in twenty at most is a false alarm, on average" in _text("docs/how-it-decides.md")


def test_what_the_drawn_numbers_rest_on_is_said() -> None:
    assert "the verdict can depend on the names" in _text("docs/how-it-decides.md")
    assert "hold for as long as NumPy keeps the random streams it has today" in _text("docs/handover.md")


@pytest.mark.parametrize(("page", "key"), list(PULLS.items()))
def test_a_page_with_a_pull_says_the_reader_needs_a_key(page: str, key: str) -> None:
    text = _text(page)
    assert "you need your own key" in text and key in text and "needs no key" not in text and "need no key" not in text
    assert "runs with no key" not in text


def test_the_readme_says_its_blocks_start_from_the_clones_root() -> None:
    assert "Each example block starts from the clone's root" in _text("README.md")


def test_the_page_on_what_it_cannot_say_prints_every_sentence() -> None:
    text = _text("docs/recipes/what-it-cannot-say.md")
    assert "Every `fix-check` and `changes` report ends with these seven sentences:" in text and len(CANNOT_SAY) == 7
    for sentence in CANNOT_SAY:
        assert f"- {sentence}" in text, sentence
