"""What ``compare`` says its test found, and what it counts.

- The test pools the steps: it asks how often the tries still going fail over all of them. The first
  line, the answer, the direction and the verdict line say that. They never say it of each step,
  where it can be false, nor that failures come sooner or later.
  The document's ``direction`` keeps the words it has had: programs look for them.
- A try counts only up to its last step. Where the passing tries ended sooner in the version that
  reads as failing more often (or later in the one that reads as failing less often), or one run
  timed out more, the first line of "Before you act on this" says that alone can cause the result;
  where neither is so no line does. The Answer does not carry the sentence.
- The table by kind counts the failures its own test read: those on the inputs both runs hold.
- One input and one try are spoken of in the singular.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path

import pytest

from conftest import CELL_A, CELL_B, TAU2, TAU2_A, TAU2_B, TAU2_EVENTS, Row, build_store, compare, roots
from summaries_support import bold_line, caveats, first_line, summary

CELLS = tuple({"cell": c} for c in "ABCD")
MORE = "over all steps, tries still running fail more often after the change"
LESS = "over all steps, tries still running fail less often after the change"
ALONE = "alone can cause this result."
Try = tuple[int, str | None]


def _rows(tries: Sequence[Try], cells: Sequence[dict[str, str]] = CELLS) -> list[Row]:
    """Each input's tries: the steps a try took and its outcome, None one that timed out."""
    return [Row(cell, outcome, roots(["llm"] * steps), None if outcome else "timeout", replicate_index=i)
            for cell in cells for i, (steps, outcome) in enumerate(tries)]


def _pair(root: Path, before: Sequence[Row], after: Sequence[Row]) -> Path:
    build_store(root, "a", before)
    build_store(root, "b", after)
    return root


def _said(root: Path, a: str = "a", b: str = "b") -> tuple[str, str, str]:
    """The first line's word and sentence, and the whole report."""
    found = compare(root, a, b, ("fail",), 1.5)
    assert found.code == 0, found.text
    return (*first_line(found.out), found.out)


#: Half the tries fail, at the same steps in both; the passing tries end at step 12 or at step 3.
FAILED: tuple[Try, ...] = tuple((1 + i % 5, "fail") for i in range(10))
LONG: tuple[Try, ...] = (*FAILED, *[(12, "ok")] * 10)
SHORT: tuple[Try, ...] = (*FAILED, *[(3, "ok")] * 10)


@pytest.fixture
def shorter(tmp_path: Path) -> Path:
    return _pair(tmp_path / "st", _rows(LONG), _rows(SHORT))


def test_the_first_line_says_what_the_test_found(shorter: Path) -> None:
    assert _said(shorter)[:2] == ("different", MORE)
    assert _said(shorter, "b", "a")[:2] == ("different", LESS)


def test_a_run_counted_in_turns_says_turns(tmp_path: Path) -> None:
    root = tmp_path / "st"
    build_store(root, "a", _rows(LONG), t_unit="turns")
    build_store(root, "b", _rows(SHORT), t_unit="turns")
    word, sentence, out = _said(root)
    assert (word, sentence) == ("different", MORE.replace("steps", "turns"))
    assert summary(out)["Answer"].startswith("Over all turns, tries still running fail more often after the change. ")
    assert "direction: over all turns, tries still running fail more often in B (after) than in A (before)" in out
    assert any(c.startswith("This asks whether tries still going fail more or less often over all turns. ") for c in caveats(out))
    assert "over all steps" not in out.lower()


def test_nothing_in_the_report_says_sooner_later_or_earlier_of_failures(shorter: Path) -> None:
    for a, b in (("a", "b"), ("b", "a")):
        out = _said(shorter, a, b)[2]
        for phrase in ("failures come", "die earlier", "die later", "sooner or later"):
            assert phrase not in out, phrase


#: ``comparison.direction`` in a document, by what the after version did: words another program looks for.
STORED = {
    "more": "runs die later in A (before) than in B (after): runs die earlier in B",
    "less": "runs die earlier in A (before) than in B (after): runs die later in B",
    "": "no direction",
}


@pytest.mark.parametrize("a,b,often", [("a", "b", "more"), ("b", "a", "less"), ("a", "c", "")])
def test_the_document_keeps_its_direction_and_the_printed_lines_say_how_often(shorter: Path, tmp_path: Path, a: str, b: str, often: str) -> None:
    build_store(shorter, "c", _rows(LONG))
    said = f"over all steps, tries still running fail {often} often in B (after) than in A (before)" if often else "no direction"
    out = _said(shorter, a, b)[2]
    assert [line for line in out.splitlines() if line.startswith("direction: ")] == [f"direction: {said}"]
    if often:
        assert bold_line(out).startswith(f"different: {said} (log-rank, stratified by cell, p = ")
    # what --json prints, the handover's result.json and the saved verdict each hold the same words
    extra = ("--json", "--out", str(tmp_path / "bundle"), "--save")
    printed = compare(shorter, a, b, ("fail",), 1.5, *extra)
    assert printed.code == 0, printed.text
    kept = [tmp_path / "bundle" / "result.json", *(shorter / ".poisson" / "artifacts").rglob("*.json")]
    held = [json.loads(printed.out), *(json.loads(p.read_text(encoding="utf-8")) for p in kept)]
    found = [d["comparison"]["direction"] for d in held if "comparison" in d]
    assert len(found) == 3 and set(found) == {STORED[often]}, found


def test_the_first_caution_says_shorter_passing_tries_alone_can_cause_it(shorter: Path) -> None:
    out = _said(shorter)[2]
    answer = summary(out)["Answer"]
    assert answer.startswith(MORE[0].upper() + MORE[1:] + ". ") and ALONE not in answer
    assert caveats(out)[0] == "Passing tries ended sooner after the change (step 3.0 on average, 12.0 before); that " + ALONE
    back = _said(shorter, "b", "a")[2]
    assert caveats(back)[0] == "Passing tries ended later after the change (step 12.0 on average, 3.0 before); that " + ALONE
    assert ALONE not in summary(back)["Answer"]


def test_passing_tries_that_ended_the_other_way_are_not_named(tmp_path: Path) -> None:
    # after: every try fails at once and the few that pass run longer, which pulls the other way
    root = _pair(tmp_path / "st", _rows([*[(5, "fail")] * 4, *[(6, "ok")] * 16]), _rows([*[(1, "fail")] * 16, *[(12, "ok")] * 4]))
    word, sentence, out = _said(root)
    assert (word, sentence) == ("different", MORE)
    assert ALONE not in out


def test_the_first_caution_says_more_timeouts_alone_can_cause_it(tmp_path: Path) -> None:
    root = _pair(tmp_path / "st", _rows([(3, "fail")] * 8), _rows([(3, None)] * 8))
    word, sentence, out = _said(root)
    assert (word, sentence) == ("different", LESS)
    assert caveats(out)[0] == "More tries timed out after the change (32 after, 0 before); that " + ALONE
    assert ALONE not in summary(out)["Answer"]


def test_both_causes_are_one_sentence(tmp_path: Path) -> None:
    root = _pair(tmp_path / "st", _rows(LONG), _rows([*FAILED, *[(3, "ok")] * 8, *[(3, None)] * 2]))
    out = _said(root)[2]
    assert caveats(out)[0] == ("Passing tries ended sooner after the change (step 3.0 on average, 12.0 before) and more tries "
                               "timed out after the change (8 after, 0 before); either " + ALONE)
    assert ALONE not in summary(out)["Answer"]


def test_the_same_lengths_and_timeouts_name_no_other_cause(tmp_path: Path) -> None:
    root = _pair(tmp_path / "st", _rows([*[(2, "fail")] * 2, *[(6, "ok")] * 18]), _rows([*[(2, "fail")] * 14, *[(6, "ok")] * 6]))
    word, sentence, out = _said(root)
    assert (word, sentence) == ("different", MORE)
    assert ALONE not in out


def test_a_result_that_is_no_difference_names_no_cause() -> None:
    out = compare(TAU2, TAU2_A, TAU2_B, TAU2_EVENTS, 1.3).out
    assert first_line(out)[0] != "different" and ALONE not in out


# ---------- the table by kind ----------


def test_the_table_by_kind_counts_the_inputs_both_runs_hold(tmp_path: Path) -> None:
    tries: tuple[Try, ...] = ((2, "fail"), (3, "fail"), (3, "fail"), (4, "ok"))
    root = _pair(tmp_path / "st", _rows(tries, (CELL_A, CELL_B)), _rows(tries, (CELL_A,)))
    for a, b, want in (("a", "b", (3, 3)), ("b", "a", (3, 3))):
        doc = compare(root, a, b, ("fail",), 1.5, "--json").json()
        assert [(r["cause"], r["deaths_a"], r["deaths_b"]) for r in doc["per_cause"]] == [("llm", *want)]
        assert doc["comparison"]["observed_a"] == want[0]
    assert "| llm | 3 | 3 |" in _said(root)[2]


# ---------- one of a thing ----------


def test_one_input_and_one_try_are_singular(tmp_path: Path) -> None:
    root = _pair(tmp_path / "st", _rows([(2, "fail")], (CELL_A,)), _rows([(3, "ok")], (CELL_A,)))
    out = _said(root)[2]
    assert "on the same 1 input: 1 try each." in summary(out)["Compared"]
    assert "times on this input with your own harness" in summary(out)["Next"]
    for slip in ("1 tries each", "these 1 input", "each of this"):
        assert slip not in out, slip
