"""What recording a conversation's service and its memory calls leaves as it was.

- SF.19: an import prints what it did, but for the count of attribute keys left out on a file that
  holds a service's keys as a span's own attributes.
- SF.20: ``conversation`` prints what it did of every conversation of every capture.
- SF.21: the handover page names the six keys, the four attributes of a stored span, and the list
  of memory operations as an open one, with what a word a reader does not know means.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from conversation_support import R_OTEL, Capture
from otel_support import primary
from service_fields_support import (
    ATTRS,
    LEFT_OUT,
    R_OPENLIT,
    R_PHOENIX_V1,
    SEVEN,
    SIX,
    by_name,
    capture_argv,
    left_out,
    other_readers,
    pins,
    run_in,
    sha,
    shown_capture,
    shown_conversations,
    shown_import,
    with_left_out,
)
from test_conversation_rows import READERS_ALL

REPO = Path(__file__).resolve().parent.parent
#: How many fewer keys OpenLIT's files leave out: a span's own ``service.name`` and its older
#: environment, on its model calls.
FEWER = {capture.name: 2 for capture in R_OPENLIT}


# ---------- SF.19 ----------


@pytest.mark.parametrize("capture", (*R_OTEL, *R_PHOENIX_V1), ids=by_name)
def test_sf_19_an_import_prints_what_it_did(tmp_path: Path, capture: Capture) -> None:
    before = pins()["left out"][capture.name]
    shown = shown_capture(tmp_path, capture)
    assert [left_out(text) for text in shown] == [before - FEWER.get(capture.name, 0)] * 2
    assert [sha(with_left_out(text, before)) for text in shown] == pins()["import"][capture.name], shown[0]


@pytest.mark.parametrize("reader", READERS_ALL)
def test_sf_19_every_other_reader_s_import_prints_what_it_did(tmp_path: Path, reader: str) -> None:
    argv, cwd = other_readers(tmp_path)[reader]
    text, doc = shown_import(tmp_path, argv, cwd)
    assert [sha(text), sha(doc)] == pins()["import"][reader], text


def test_sf_19_the_docs_count_of_keys_left_out_stands(tmp_path: Path) -> None:
    page = (REPO / "docs" / "integrations" / "otel.md").read_text(encoding="utf-8")
    assert re.findall(rf"(?m)^- {LEFT_OUT}: (\d+)$", page) == ["12", "12"]
    for version in ("old", "new"):
        (capture,) = [c for c in R_OTEL if c.files[0] == primary("strands", version)]
        ran = run_in(tmp_path / version, capture_argv(capture))
        assert left_out(ran.out) == 12, version


# ---------- SF.20 ----------


@pytest.mark.parametrize("capture", R_OTEL, ids=by_name)
def test_sf_20_conversation_prints_what_it_did(tmp_path: Path, capture: Capture) -> None:
    assert shown_conversations(tmp_path, capture) == pins()["conversation"][capture.name]


# ---------- SF.21 ----------


def _record_s_part() -> str:
    page = (REPO / "docs" / "handover.md").read_text(encoding="utf-8")
    start = page.index("**`poisson.trace-signals/1`**")
    return page[start:page.index("\n## ", start)]


def test_sf_21_the_handover_page_s_table_names_the_six() -> None:
    rows = [line for line in _record_s_part().splitlines() if line.startswith("|")]
    table = "\n".join(rows)
    assert rows and not [key for key in SIX if f"`{key}`" not in table]


def _sentences() -> list[str]:
    prose = " ".join(line for line in _record_s_part().splitlines() if not line.startswith("|"))
    return re.split(r"(?<=[.:]) (?=[A-Z`])", " ".join(prose.split()))


def test_sf_21_it_names_the_four_attributes_of_a_stored_span() -> None:
    said = [s for s in _sentences() if all(f"`{attr}`" in s for attr in ATTRS)]
    assert said and any("span" in s for s in said)


def test_sf_21_it_says_the_operations_are_an_open_list() -> None:
    """The seven operations and MLflow's ``memory``, that the list is open, and that a word a
    reader does not know is still a memory call."""
    part = " ".join(_sentences())
    assert not [word for word in (*SEVEN, "memory", "operation") if f"`{word}`" not in part]
    assert re.search(r"\bopen list\b|\blist is open\b", part)
    unknown = [s for s in _sentences() if re.search(r"\b(does not|do not) know\b", s)]
    assert any("memory call" in s for s in unknown)


def test_sf_21_an_earlier_version_s_run_has_none_of_the_six() -> None:
    said = [s for s in _sentences() if "earlier version" in s]
    assert said and not [key for key in SIX if not any(f"`{key}`" in s for s in said)]
