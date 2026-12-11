"""OR-54: what the OpenTelemetry reader moves in what Trace printed and held before it, and no more.

- OR-54: the three outputs the reader adds words of its own to (``otel_pins``: the top help, the
  import's help and the setup skill) are each main's text with the reader's additions and nothing
  else, and main's text pinned here is the one the newest pinned corpus holds for each. The
  examples of a reader the install lacks name ``lemma``, which neither ``READERS`` (``otel``
  last) nor the pullers list and no module of the install carries; the readers the docs tests count are eleven tools (with
  Prove's stored runs, twelve sources), OpenTelemetry last, its page ``integrations/otel.md`` and
  its recipe ``from-opentelemetry.md``.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from otel_pins import CHANGED, MAIN, PINS, PIPED, RULES

PINNED: dict[str, Any] = json.loads(PINS.read_text(encoding="utf-8"))


# ---------- OR-54 ----------


def test_or_54_main_s_texts_are_the_ones_the_newest_corpus_pinned() -> None:
    from label_kinds_pins import PINS as NEWEST
    from label_kinds_pins import pin_corpus
    from recipe_pins import SKILL, digest_text_steps

    newest = json.loads(NEWEST.read_text(encoding="utf-8"))
    assert PINNED["main"] == MAIN and set(PINNED["changed"]) == set(CHANGED)
    corpus = pin_corpus()
    for label in PIPED:
        assert corpus[label] == CHANGED[label], label
        assert digest_text_steps([tuple(step) for step in PINNED["changed"][label]]) == newest["piped"][label], label
    assert SKILL == CHANGED["skill"]
    assert digest_text_steps([tuple(step) for step in PINNED["changed"]["skill"]]) == newest["skill"]


@pytest.mark.parametrize("label", list(CHANGED))
def test_or_54_each_output_is_main_s_with_the_reader_s_additions(tmp_path: Path, label: str) -> None:
    from docs_pins import ran_case

    got = ran_case(tmp_path, *CHANGED[label])
    main = PINNED["changed"][label]
    assert len(got) == len(main)
    for (code, out, err), (main_code, main_out, main_err) in zip(got, main, strict=True):
        assert (code, err) == (main_code, main_err), (label, err)
        wrong = RULES[label](main_out, out)
        assert wrong == [], f"{label}: " + "; ".join(wrong)


def test_or_54_lemma_is_the_reader_the_install_lacks() -> None:
    from poisson_trace.ingest.cli import READERS, present

    from poisson_trace.config import PULLERS

    assert READERS.index("weave") < READERS.index("otel") == len(READERS) - 1
    assert "lemma" not in READERS and "lemma" not in PULLERS
    assert "otel" in present() and "lemma" not in present()


def test_or_54_the_examples_of_a_tool_the_install_lacks_name_lemma() -> None:
    import braintrust_pins
    import docs_pins
    import langsmith_support
    import weave_pins
    from api_support import IMPORT_REFUSALS_ARGV
    from setup_support import ABSENT_READERS

    assert ABSENT_READERS == ("lemma",)
    for module in (braintrust_pins, docs_pins, langsmith_support, weave_pins):
        assert module.ABSENT[0] == "lemma", module.__name__
    assert IMPORT_REFUSALS_ARGV["a tool not in this install"][0][0] == "lemma"


def test_or_54_the_docs_count_eleven_tools_and_twelve_sources() -> None:
    from docs_support import API_TOOLS, INTEGRATIONS, RECIPES, TOOLS, WORDS

    assert len(WORDS) == 11 and WORDS[-1] == "otel" and API_TOOLS == WORDS[-4:-1]
    assert TOOLS[-1][:2] == ("otel", "OpenTelemetry")
    assert RECIPES["from-opentelemetry.md"] == "otel" and len(RECIPES) == 17
    assert INTEGRATIONS[-1].name == "otel.md" and len(INTEGRATIONS) == 11
