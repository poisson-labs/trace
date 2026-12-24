"""What a fix check's Summary says its answer covers.

- Its range is about the inputs that were run: both sentences that give it say so, and one line says
  more tries on them do not make the answer hold for other inputs.
- An end of the range is not printed as the size it is set against when it is another number.
- An observed gap keeps its decimal, so a 10.5-point drop is not called a 10-point one.
- An input the check by input flags is named in the answer when the answer's own word does not speak
  for it: under a difference, one that moved against it; under no difference, any.
- The list of what the check cannot say has a line on Prove's comparison, which can read
  differently on the same two runs.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from fixcheck_support import fix_check, ok, pair_store
from summaries_support import caveats, first_line, section, summary

Tab = list[tuple[int, int, int, int]]
#: 600 of 1,200 against 528 of 1,200: the range is 2.0 to 9.98 points fewer.
JUST_INSIDE_TEN: Tab = [(50, 100, 44, 100)] * 12
#: 124 of 200 against 103 of 200, a drop of 10.5 points.
TEN_AND_A_HALF: Tab = [(3, 4, 2, 4)] * 24 + [(2, 4, 3, 4)] * 3 + [(2, 4, 2, 4)] * 23
#: Fewer failures over 40 inputs, and one input that went from 4 to 20 of 32.
ONE_WORSE: Tab = [(4, 32, 20, 32)] + [(16, 32, 6, 32)] * 12 + [(5, 32, 5, 32)] * 27
#: As many failures as before over 40 inputs, and one input that went from 4 to 20 of 32.
ONE_WORSE_NO_CHANGE: Tab = [(4, 32, 20, 32)] + [(5, 32, 4, 32)] * 16 + [(5, 32, 5, 32)] * 23


def _out(root: Path, tab: Tab, asked: str) -> str:
    return ok(fix_check(pair_store(root, tab), "old", "new", ["fail"], "--inputs", "all", "--max-mde", asked)).out


def _flip(tab: Tab) -> Tab:
    return [(c, d, a, b) for a, b, c, d in tab]


def _range(out: str) -> str:
    (line,) = [c for c in caveats(out) if "the results fit anything from" in c]
    return line


# ---------- these inputs ----------


def test_both_sentences_with_the_range_say_on_these_inputs(tmp_path: Path) -> None:
    out = _out(tmp_path, JUST_INSIDE_TEN, "0.05")
    assert _range(out).startswith("On these inputs, the results fit anything from ")
    quiet = _out(tmp_path / "quiet", ONE_WORSE_NO_CHANGE, "0.1")
    assert "; on these inputs, the results fit anything from " in summary(quiet)["Answer"]


@pytest.mark.parametrize("tab", [JUST_INSIDE_TEN, TEN_AND_A_HALF, [(2, 4, 1, 4)] * 3, [(0, 3, 0, 3)] * 10])
def test_one_line_says_more_tries_do_not_reach_other_inputs(tmp_path: Path, tab: Tab) -> None:
    said = caveats(_out(tmp_path, tab, "0.2"))
    assert said.count("This answer is about these inputs only. More tries on them do not make it hold for other inputs.") == 1


# ---------- the numbers beside a size ----------


def test_an_end_just_inside_the_size_asked_is_not_printed_as_that_size(tmp_path: Path) -> None:
    out = _out(tmp_path, JUST_INSIDE_TEN, "0.1")
    assert "from 2.0 to 9.98 fewer failures per 100 tries" in _range(out)
    assert _range(out).endswith("which does not include a 10-point drop.")
    assert any(c.startswith("The whole range is at most 9.98 points, under the 10 points you set") for c in caveats(out))
    more = _out(tmp_path / "more", _flip(JUST_INSIDE_TEN), "0.1")
    assert "from 2.0 to 9.98 more failures per 100 tries" in _range(more)


def test_an_end_far_from_the_size_asked_keeps_its_round_number(tmp_path: Path) -> None:
    assert "from 2.0 to 10 fewer failures per 100 tries" in _range(_out(tmp_path, JUST_INSIDE_TEN, "0.2"))


def test_a_drop_of_ten_and_a_half_points_is_not_a_ten_point_drop(tmp_path: Path) -> None:
    answer = summary(_out(tmp_path, TEN_AND_A_HALF, "0.16"))["Answer"]
    assert "a 10.5-point drop that could be chance" in answer
    assert "10-point drop" not in answer


# ---------- an input that moved the other way ----------


def test_an_input_that_moved_against_the_word_is_named_in_the_answer(tmp_path: Path) -> None:
    out = _out(tmp_path, ONE_WORSE, "0.05")
    assert first_line(out)[0] == "different" and summary(out)["Answer"].startswith("Fewer failures. ")
    assert summary(out)["Answer"].endswith("; 1 input clearly failed more in the new version (input i0).")
    back = _out(tmp_path / "back", _flip(ONE_WORSE), "0.05")
    assert summary(back)["Answer"].startswith("More failures. ")
    assert summary(back)["Answer"].endswith("; 1 input clearly failed less in the new version (input i0).")


def test_a_flagged_input_is_named_under_no_difference(tmp_path: Path) -> None:
    out = _out(tmp_path, ONE_WORSE_NO_CHANGE, "0.1")
    assert first_line(out)[0] == "no significant difference"
    assert summary(out)["Answer"].endswith("; 1 input clearly failed more in the new version (input i0).")


def test_a_flagged_input_is_named_when_it_is_too_small_to_tell(tmp_path: Path) -> None:
    out = _out(tmp_path, ONE_WORSE_NO_CHANGE, "0.01")
    assert first_line(out)[0] == "too small to tell"
    assert "; 1 input clearly failed more in the new version (input i0)" in summary(out)["Answer"]


def test_an_answer_with_no_such_input_names_none(tmp_path: Path) -> None:
    drop: Tab = [(30, 32, 2, 32)] * 12
    for n, (tab, asked) in enumerate(((drop, "0.1"), (JUST_INSIDE_TEN, "0.1"), (TEN_AND_A_HALF, "0.16"))):
        assert "clearly failed" not in summary(_out(tmp_path / str(n), tab, asked))["Answer"]


# ---------- Prove's comparison ----------


def test_the_list_of_what_it_cannot_say_ends_with_proves_comparison(tmp_path: Path) -> None:
    lines = section(_out(tmp_path, ONE_WORSE_NO_CHANGE, "0.1"), "What this cannot say")
    said = [line for line in lines if line.startswith("- ")]
    assert len(said) == 7
    assert re.fullmatch(r"- The fix check's verdict is about the total over all the inputs\. Prove's comparison judges each input on "
                        r"its own, so the two can give different words on the same two runs\.", said[-1])
