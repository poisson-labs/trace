"""What an import's refusals repeat of a file, name in it and give as the cause.

- RW-1: a start that is not a time, in any of the four files that carry one, is shown where it is
  one short word, and else by its length: never printed whole.
- RW-2: a verdict's named score or feedback is refused by its quoted name, or by the length of a
  name that is long or holds a space, before the value.
- RW-3: a verdicts file that cannot be read is refused with the system's own cause.
"""

from __future__ import annotations

import json
import os
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from otel_support import batch, conversation, nothing_written, otel_argv, refused, request, write, write_json
from signals_support import run_import
from three_tools_support import in_argv, oe_argv, pf_argv, write_in, write_oe, write_pf

RUN = "r"
LONG = "a text of several words " * 20


# ---------- RW-1 ----------


def _junit(folder: Path, stamp: str) -> tuple[list[str], str]:
    path = write(folder / "in" / "j.xml",
                 f'<testsuite name="s" timestamp="{stamp}"><testcase name="a"/></testsuite>')
    return ["junit", str(path), "--store", str(folder / "s"), "--run", RUN], f"{path} holds a suite timestamp"


def _promptfoo(folder: Path, stamp: str) -> tuple[list[str], str]:
    def edit(doc: dict[str, Any]) -> None:
        for held in (doc, doc["results"]):
            if "timestamp" in held:
                held["timestamp"] = stamp

    path = write_pf(folder / "in" / "r.json", edit)
    return pf_argv(path, folder / "s", RUN), f"{path} holds a timestamp"


def _inspect(folder: Path, stamp: str) -> tuple[list[str], str]:
    path = write_in(folder / "in" / "log.json", lambda doc: doc["eval"].update(created=stamp))
    return in_argv(path, folder / "s", RUN), f"{path} holds an eval.created"


def _openai_evals(folder: Path, stamp: str) -> tuple[list[str], str]:
    def edit(lines: list[dict[str, Any]]) -> None:
        for line in lines:
            if "spec" in line:
                line["spec"]["created_at"] = stamp

    path = write_oe(folder / "in" / "e.jsonl", edit)
    return oe_argv(path, folder / "s", RUN), f"{path} holds a spec created_at"


FILES: dict[str, Callable[[Path, str], tuple[list[str], str]]] = {
    "junit": _junit, "promptfoo": _promptfoo, "inspect": _inspect, "openai-evals": _openai_evals}


@pytest.mark.parametrize(("stamp", "said"), [
    ("yesterday", '"yesterday"'), ("x" * 25, "a value of 25 characters"), (LONG, f"a value of {len(LONG)} characters")],
    ids=["one word", "one long word", "a long text"])
@pytest.mark.parametrize("tool", list(FILES))
def test_rw_1_a_start_that_is_not_a_time(tmp_path: Path, tool: str, stamp: str, said: str) -> None:
    argv, held = FILES[tool](tmp_path, stamp)
    got = run_import(argv)
    assert refused(got) == f"error: {held} that is not a time: {said}"
    assert LONG.strip() not in got.err
    assert nothing_written(tmp_path / "s")


# ---------- RW-2 and RW-3 ----------


def _with_verdicts(folder: Path, verdicts: Path) -> str:
    path = write_json(folder / "in" / "t.json", request(batch(conversation(1, "c01").spans)))
    line = refused(run_import(otel_argv(path, folder / "s", RUN, "--verdicts", verdicts, outcome="verdicts")))
    assert nothing_written(folder / "s")
    return line


@pytest.mark.parametrize(("held", "said"), [
    ({"scores": {"a": "high"}}, 'gives the score "a" as "high", which is not a number'),
    ({"scores": {"a": LONG}}, f'gives the score "a" as a value of {len(LONG)} characters, which is not a number'),
    ({"scores": {"a": None}}, 'gives the score "a" as null, which is not a number'),
    ({"scores": {"to the point": "high"}}, 'gives the score with a name of 12 characters as "high", which is not a number'),
    ({"scores": {LONG: "high"}},
     f'gives the score with a name of {len(LONG)} characters as "high", which is not a number'),
    ({"feedback": {"a": [1]}}, 'gives the feedback "a" as a value that is not a number, text or true or false'),
    ({"feedback": {LONG: [1]}},
     f"gives the feedback with a name of {len(LONG)} characters as a value that is not a number, text or true or false"),
])
def test_rw_2_a_named_score_or_feedback(tmp_path: Path, held: dict[str, Any], said: str) -> None:
    path = write(tmp_path / "v.jsonl", json.dumps({"case": "c01", "outcome": "pass", **held}) + "\n")
    assert _with_verdicts(tmp_path, path) == f"error: line 1 of the verdicts file {path} {said}; nothing was written"


def test_rw_3_a_verdicts_file_that_is_not_there(tmp_path: Path) -> None:
    path = tmp_path / "gone.jsonl"
    assert _with_verdicts(tmp_path, path) == (
        f"error: the verdicts file {path} could not be read: No such file or directory; nothing was written")


@pytest.mark.skipif(not hasattr(os, "geteuid") or os.geteuid() == 0, reason="root reads any file")
def test_rw_3_a_verdicts_file_that_may_not_be_read(tmp_path: Path) -> None:
    path = write(tmp_path / "v.jsonl", '{"case": "c01", "outcome": "pass"}\n')
    path.chmod(0)
    try:
        line = _with_verdicts(tmp_path, path)
    finally:
        path.chmod(0o600)
    assert line == f"error: the verdicts file {path} could not be read: Permission denied; nothing was written"
