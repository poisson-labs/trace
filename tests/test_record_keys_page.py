"""The pages say what an imported row's record holds: every key of it, in its order, and which
LangSmith files fill the three keys that name a conversation."""

from __future__ import annotations

import re
from pathlib import Path

import langsmith_support as ls
import pytest
from conversation_support import imported_records

from poisson_trace.ingest.writer import RECORD_KEYS

REPO = Path(__file__).resolve().parent.parent
THREE = ("source_id", "started_at", "ended")
SIX = ("service_name", "service_namespace", "service_version", "deployment_environment", "memory_call_count",
       "memory_calls")


def _flat(name: str) -> str:
    return " ".join((REPO / name).read_text(encoding="utf-8").split())


def test_the_handover_page_lists_every_key_of_the_record_in_its_order() -> None:
    text = _flat("docs/handover.md")
    start = text.index("**`poisson.trace-signals/1`**")
    # the list of the keys is the paragraph's, before the table of the ones read by name
    listing = text[start:text.index("| key |", start)]
    named = [key for key in re.findall(r"`([a-z_]+)`", listing) if key in RECORD_KEYS]
    assert tuple(dict.fromkeys(named)) == RECORD_KEYS
    assert RECORD_KEYS[-9:] == (*THREE, *SIX)


#: Each form a LangSmith export takes, and whether its rows name their conversation.
FORMS = {"v1": True, "v2": True, "cli-runs": True, "cli-traces": True, "ui": False}


@pytest.mark.parametrize("form", list(FORMS))
def test_which_langsmith_files_fill_the_three_keys(tmp_path: Path, form: str) -> None:
    flags = ["--case-from", "input" if form == "ui" else "metadata:ls_example_case",
             "--outcome-from", "feedback:exact", "--cut", "0.5", "--below"]
    rows = imported_records(tmp_path, "langsmith", ls.export("candidate", form), flags)
    assert rows
    for row in rows:
        assert all((row[key] is not None) == FORMS[form] for key in THREE), {key: row[key] for key in THREE}


@pytest.mark.parametrize("page", ["docs/handover.md", "docs/integrations/langsmith.md", "docs/commands.md", "CHANGELOG.md"])
def test_the_pages_say_that_the_experiment_s_csv_does_not(page: str) -> None:
    text = _flat(page)
    if page == "CHANGELOG.md":
        text = text[text.index("## 0.6.0"):text.index("## 0.5.3")]
    said = [m.start() for m in re.finditer(r"CSV an experiment's page downloads", text)]
    assert any("null" in text[max(0, at - 300):at + 300] and "`source_id`" in text[max(0, at - 300):at + 300]
               for at in said), page
