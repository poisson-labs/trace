"""OR-48, OR-50, OR-51 and OR-53: what the verbs read of an imported trace, the listing rule, one
task across every tool, and the pages.

- OR-48: ``where --json --timings`` on an imported capture carries ``steps`` and ``timings`` with
  ``parents``, and no value under either equals a span name, a tool name or a case's text of the
  run (values compared whole, since names such as ``chat`` are also words a kind is told by).
- OR-50: every tool named in a heading of ``docs/integrations/otel.md`` has its folder under
  ``ingest/otel/`` with its lines in ``PROVENANCE.md`` and ``SHA256SUMS``, and a test here
  imports it; every such folder is named on the page. Sole catch for a page that names a tool
  nobody captured.
- OR-51: the (case, outcome) pairs of every tool's old and new imports, read by the answer the
  harness recorded, are the same for every tool, and ``fix-check OLD NEW --inputs all`` gives the
  same counts, test and verdict from each tool's pair. Steps are printed per tool and not held
  equal: each instrumentation records the run its own way.
- OR-53: the page's and the recipe's command blocks run in the docs check on the captures and
  print what the page shows.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest

from otel_support import (
    HEADINGS, OTEL, STARTED, TOOLS, by_answer, data_files, imported, input_text, otlp, primary, stored_name,
    tool_name, traces_of,
)

DOCS = OTEL.parents[3] / "docs"
PAGE = DOCS / "integrations" / "otel.md"
RECIPE = DOCS / "recipes" / "from-opentelemetry.md"
FIXTURES = OTEL.parent.parent
#: The words a kind, a cause or an end is told by in ``steps`` and ``timings``.
KIND_WORDS = frozenset(("llm", "tool", "retrieval", "db", "http", "agent", "other", "unknown", "died", "ended", "timed out", "capped"))


def _strings(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [s for v in value.values() for s in _strings(v)] + [k for k in value if isinstance(k, str)]
    if isinstance(value, list):
        return [s for v in value for s in _strings(v)]
    return []


# ---------- OR-48 ----------


@pytest.mark.parametrize("tool", ["crewai", "agent-framework"])
@pytest.mark.parametrize("version", ["old", "new"])
def test_or_48_where_s_steps_and_timings_name_no_span_tool_or_case_text(tmp_path_factory: Any, tool: str, version: str) -> None:
    from conftest import run_cli

    from otel_support import world

    root, _ = world(tmp_path_factory, tool, version, "answer")
    ran = run_cli(["where", "r", "--store", str(root), "--event", "missed", "--json", "--timings"])
    assert ran.code == 0, ran.err
    doc = json.loads(ran.out)
    assert isinstance(doc["steps"], list) and doc["steps"]
    timings = doc["timings"]
    assert timings["conversations"] and all(c["parents"] is not None for c in timings["conversations"])
    spans = otlp(primary(tool, version))
    names = {s.name for s in spans} | {stored_name(s.name) for s in spans}
    names |= {tool_name(s) for s in spans} | {stored_name(tool_name(s)) for s in spans}
    texts = {t for t in (input_text(group) for group in traces_of(spans).values()) if t}
    forbidden = (names | texts) - KIND_WORDS
    held = set(_strings(doc["steps"])) | set(_strings(timings))
    assert not held & forbidden, sorted(held & forbidden)


# ---------- OR-50 ----------


def _headings(text: str) -> list[tuple[int, str]]:
    out = []
    in_code = False
    for line in text.split("\n"):
        if line.startswith("```"):
            in_code = not in_code
        found = None if in_code else re.match(r"^(#{1,6}) (.+?)\s*$", line)
        if found:
            out.append((len(found.group(1)), found.group(2)))
    return out


def test_or_50_every_tool_named_on_the_page_was_captured_and_every_capture_is_named() -> None:
    text = PAGE.read_text(encoding="utf-8")
    heads = _headings(text)
    first = next((i for i, (_, title) in enumerate(heads) if title == HEADINGS[TOOLS[0]]), None)
    assert first is not None, f"the page has no heading {HEADINGS[TOOLS[0]]!r}"
    level = heads[first][0]
    section = []
    for depth, title in heads[first:]:
        if depth < level:
            break
        if depth == level:
            section.append(title)
    assert section == [HEADINGS[t] for t in TOOLS], f"the tools' sections are {section}, one per captured tool, in order"
    named = {title for _, title in heads}
    by_heading = {v: k for k, v in HEADINGS.items()}
    sums = (FIXTURES / "SHA256SUMS").read_text(encoding="utf-8")
    provenance = (FIXTURES / "PROVENANCE.md").read_text(encoding="utf-8")
    for title in named & set(by_heading):
        folder = by_heading[title]
        assert (OTEL / folder).is_dir() and primary(folder, "old").is_file() and primary(folder, "new").is_file(), folder
        assert f"{folder}/" in provenance, folder
        for path in data_files():
            if path.parent.name == folder:
                assert path.relative_to(FIXTURES).as_posix() in sums, path
        assert f"tests/fixtures/ingest/otel/{folder}/" in text, f"the page shows no command on {folder}/"
    assert TOOLS == tuple(HEADINGS), "every captured tool is imported by these tests (they run over TOOLS)"


# ---------- OR-51 ----------


def _pair(tmp: Path, tool: str) -> tuple[list[tuple[str, str]], dict[str, Any], str]:
    from look_support import trace

    store = tmp / tool
    pairs = []
    for version in ("old", "new"):
        imported([*by_answer(primary(tool, version), store, version), "--started", STARTED])
        from otel_support import outcomes

        pairs += [(version, *p) for p in outcomes(store, version)]  # type: ignore[arg-type]
    ran = trace(["fix-check", "old", "new", "--store", str(store), "--event", "missed", "--inputs", "all", "--max-mde", "0.2", "--json"])
    assert ran.code == 0, ran.err
    doc = json.loads(ran.out)
    held = {"verdict": doc["verdict"], "test": doc["test"], "difference": doc["difference"], "rows": doc["rows"],
            "tally": {side: doc["runs"][side]["tally"] for side in ("old", "new")}}
    steps = trace(["where", "old", "--store", str(store), "--event", "missed"]).out
    return pairs, held, steps  # type: ignore[return-value]


def test_or_51_one_task_every_tool(tmp_path: Path) -> None:
    got = {tool: _pair(tmp_path, tool) for tool in TOOLS}
    first = got[TOOLS[0]]
    for tool, (pairs, held, steps) in got.items():
        assert pairs == first[0], tool
        assert held == first[1], (tool, held)
        print(f"{tool}: where on the old version\n{steps}")
    assert first[1]["test"]["observed_new"] is not None and "p" in first[1]["test"]


# ---------- OR-53 ----------


@pytest.mark.parametrize("page", [PAGE, RECIPE], ids=["the page", "the recipe"])
def test_or_53_the_page_and_the_recipe_run_on_the_captures(tmp_path: Path, page: Path) -> None:
    from docs_support import expected_pages, holds, parse, read, run_page, run_pages, why

    assert page in expected_pages() and page in run_pages()
    blocks = parse(read(page))[0]
    commands = [b for b in blocks if b.kind == "command" and "poisson-trace import otel " in b.body]
    assert commands and all("tests/fixtures/ingest/otel/" in b.body for b in commands), [b.body for b in commands]
    if page == RECIPE:
        assert len(commands) >= 2 and any("fix-check" in b.body and "--max-mde 0.2" in b.body for b in blocks if b.kind == "command")
        assert any(re.search(r"\bpoisson-trace where\b", b.body) for b in blocks if b.kind == "command")
        assert len(read(page).splitlines()) < 150
    for checked in run_page(page, tmp_path):
        assert holds(checked), why(page, checked)


def test_or_53_the_page_says_what_it_reads_and_what_it_keeps() -> None:
    text = PAGE.read_text(encoding="utf-8")
    assert text.startswith("# OpenTelemetry\n")
    for word in ("pip install 'poisson-trace[otel]'", "--episode-from", "--case-from", "--outcome-from", "--never-ended", "GenAI",
                 "OpenInference", "Development"):
        assert word in text, word
    for setting in ("OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT", "OTEL_TRACES_EXPORTER"):
        assert setting in text, setting

