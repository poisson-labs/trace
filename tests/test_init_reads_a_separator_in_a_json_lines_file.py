"""``init`` reads a promptfoo JSON Lines file by its line feeds, as the import it writes does.

A line separator (U+2028), a paragraph separator (U+2029) or a next line (U+0085) as it is in a
test's variables ended the line, so ``init`` passed over the whole file and proposed a prompt and a
case nobody has."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from poisson_trace.setup import _promptfoo_guess


def _result(case: str, said: str) -> dict[str, object]:
    return {"promptIdx": 0, "testIdx": 0, "vars": {"case": case, "q": said}, "success": True}


@pytest.mark.parametrize("separator", ["\u2028", "\u2029", "\x85", " "],
                         ids=["a line separator", "a paragraph separator", "a next line", "a space"])
def test_the_prompt_and_the_case_are_read_from_every_line(tmp_path: Path, separator: str) -> None:
    path = tmp_path / "results.jsonl"
    rows = [_result("a", f"line{separator}break"), _result("b", "plain")]
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\r\n" for r in rows) + "\r\n",
                    encoding="utf-8", newline="")
    assert _promptfoo_guess(path) == {"case": "var:case"}
