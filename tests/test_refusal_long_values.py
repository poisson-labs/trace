"""A refusal repeats a value from a file only where it is one short word or number."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from look_support import Ran, chdir, trace
from three_tools_support import IN_JSON

LONG = "a text of several words " * 20
SIZE = f"a value of {len(LONG)} characters"
ONE_WORD = "x" * 25
TABLE = ["import", "table", "t.csv", "--store", "st", "--run", "r", "--case-column", "case", "--outcome-column", "out",
         "--failed", "bad"]


def _refused(folder: Path, *argv: str) -> str:
    with chdir(folder):
        ran: Ran = trace(argv)
    assert (ran.code, ran.out) == (1, ""), ran.text
    assert LONG not in ran.err and LONG.strip() not in ran.err and ONE_WORD not in ran.err
    assert not (folder / "st").exists()
    return ran.err.splitlines()[0]


def _verdicts(folder: Path, doc: dict[str, Any]) -> str:
    (folder / "t.csv").write_text("case,out\nc0,ok\nc1,bad\n", encoding="utf-8")
    (folder / "v.jsonl").write_text(json.dumps(doc) + "\n", encoding="utf-8")
    return _refused(folder, *TABLE, "--verdicts", "v.jsonl")


@pytest.mark.parametrize(("doc", "said"), [
    ({"case": "c0", "score": LONG}, f"gives the score {SIZE}, which is not a number"),
    ({"case": "c0", "score": "0,7"}, 'gives the score "0,7", which is not a number'),
    ({"case": "c0", "score": ONE_WORD}, "gives the score a value of 25 characters, which is not a number"),
    ({"case": "c0", "score": "two words"}, "gives the score a value of 9 characters, which is not a number"),
    ({"case": "c0", "score": [LONG]}, "gives the score a list, which is not a number"),
    ({"case": "c0", "score": {"a": LONG}}, "gives the score an object, which is not a number"),
    ({"case": "c0", "outcome": LONG}, f"gives the outcome {SIZE}; an outcome is pass or fail"),
    ({"case": "c0", "outcome": "passed"}, 'gives the outcome "passed"; an outcome is pass or fail'),
    ({"case": "c0", "outcome": "fail", "failure_kind": LONG}, f"gives the failure kind {SIZE}, which is not one of the 13"),
    ({"case": "c0", "outcome": "fail", "failure_kind": "timout"}, 'gives the failure kind "timout", which is not one of the 13'),
    ({"case": [LONG], "outcome": "pass"}, "gives the case a list, which is not text"),
    ({"case": "c0", LONG: 1}, f"has a key with a name of {len(LONG)} characters; a verdict's keys are"),
    ({"case": "c0", "scor": 1}, 'has the key "scor"; a verdict\'s keys are'),
])
def test_a_verdict_s_refusal(tmp_path: Path, doc: dict[str, Any], said: str) -> None:
    assert f"line 1 of the verdicts file v.jsonl {said}" in _verdicts(tmp_path, doc)


def test_a_verdicts_table_s_column(tmp_path: Path) -> None:
    (tmp_path / "t.csv").write_text("case,out\nc0,ok\nc1,bad\n", encoding="utf-8")
    (tmp_path / "v.csv").write_text(f"case,{LONG}\nc0,1\n", encoding="utf-8")
    assert f"names a column with a name of {len(LONG.strip())} characters; " in _refused(
        tmp_path, *TABLE, "--verdicts", "v.csv").replace(f"{len(LONG)} characters", f"{len(LONG.strip())} characters")


@pytest.mark.parametrize(("column", "tail"), [
    ("steps", "which is not a whole number of steps"), ("cost_usd", "which is not a number of US dollars"),
    ("failure_kind", "which is not one of the failure kinds: "), ("error_span_kind", "which is not a span kind: ")])
@pytest.mark.parametrize(("cell", "said"), [(LONG, SIZE), ("many", "'many'"), (ONE_WORD, "a value of 25 characters")])
def test_a_table_s_cell(tmp_path: Path, column: str, tail: str, cell: str, said: str) -> None:
    (tmp_path / "t.csv").write_text(f'case,out,{column}\nc0,ok,"{cell}"\n', encoding="utf-8")
    assert f"row 1 of t.csv holds {said} in the column {column}, {tail}" in _refused(tmp_path, *TABLE)


@pytest.mark.parametrize(("more", "said"), [
    ([], "which --outcome correct does not read: "), (["--outcome", "score", "--cut", "0.5", "--below"], "not a number, so --outcome score")])
@pytest.mark.parametrize(("value", "shown"), [(LONG, SIZE), ("maybe", '"maybe"')])
def test_a_score_in_an_inspect_log(tmp_path: Path, more: list[str], said: str, value: str, shown: str) -> None:
    held = json.loads(IN_JSON.read_text(encoding="utf-8"))
    (score,) = held["samples"][0]["scores"].values()
    score["value"] = value
    (tmp_path / "log.json").write_text(json.dumps(held), encoding="utf-8")
    line = _refused(tmp_path, "import", "inspect", "log.json", "--store", "st", "--run", "r", *more)
    assert f"scorer gives {shown}, {said}" in line, line
    if not more:
        assert "the values here are " in line and shown in line.split("the values here are ")[1] and '"C"' in line, line
