"""``compare`` names the tries that ended without failing, where they can cause the result.

- Tries that timed out are named where the two versions' shares of them differ by more than 5 in
  100, and not for one try in 80.
- Tries cut off at the step limit are named by the same trigger, beside the timeouts and in the
  same sentence, where the version with more of them is the one that reads as failing less often: a
  failure past the limit is not seen, so more cut-off tries cannot make a version fail more often.
- ``--json`` gains no key for either.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from conftest import Row, build_store, compare, roots
from summaries_support import summary

CELLS = "ABCD"
#: One version fails early and the other late: "different", in either order.
EARLY, LATE, PASS = (1, "fail"), (6, "fail"), (12, "ok")
TIMED_OUT = (12, None)


def _rows(tries: list[tuple[int, str | None]]) -> list[Row]:
    """The same twenty tries on each of four inputs: a try's steps and its outcome, None for a try
    that timed out."""
    assert len(tries) == 20
    return [Row({"cell": cell}, outcome, roots(["llm"] * steps), None if outcome else "timeout", replicate_index=i)
            for cell in CELLS for i, (steps, outcome) in enumerate(tries)]


def _answer(root: Path, before: list[Row], after: list[Row], cap: int | None = None) -> str:
    limit = {} if cap is None else {"cap": cap}
    build_store(root, "a", before, **limit)
    build_store(root, "b", after, **limit)
    ran = compare(root, "a", "b", ("fail",), 1.5)
    assert ran.code == 0, ran.text
    assert ran.out.startswith("different"), ran.out.splitlines()[0]
    return summary(ran.out)["Answer"]


def _with_timeouts(per_input: int) -> list[Row]:
    return _rows([*[EARLY] * 16, *[PASS] * (4 - per_input), *[TIMED_OUT] * per_input])


BEFORE = [*[LATE] * 4, *[PASS] * 16]


def test_one_try_of_eighty_is_not_named(tmp_path: Path) -> None:
    after = _with_timeouts(0)
    after[-1] = Row({"cell": "D"}, None, roots(["llm"] * 12), "timeout", replicate_index=19)
    assert "timed out" not in _answer(tmp_path, _rows(BEFORE), after)


def test_a_gap_of_five_in_a_hundred_is_not_named(tmp_path: Path) -> None:
    assert "timed out" not in _answer(tmp_path, _rows(BEFORE), _with_timeouts(1))


def test_a_gap_over_five_in_a_hundred_is_named(tmp_path: Path) -> None:
    said = _answer(tmp_path, _rows(BEFORE), _with_timeouts(2))
    assert said.endswith("More tries timed out after the change (8 after, 0 before); that alone can cause this result.")


# ---------- the step limit: 12 spans here ----------

#: Eight tries of twenty fail past the limit, so their failures are not recorded.
CUT_OFF = [*[(12, "fail")] * 8, *[(6, "ok")] * 12]
SEEN = [*[(3, "fail")] * 8, *[(6, "ok")] * 12]


def test_more_tries_cut_off_after_the_change_are_named(tmp_path: Path) -> None:
    said = _answer(tmp_path, _rows(SEEN), _rows(CUT_OFF), cap=12)
    assert said.endswith("More tries were cut off at the step limit after the change (32 after, 0 before); "
                         "that alone can cause this result.")


def test_more_tries_cut_off_before_the_change_are_named(tmp_path: Path) -> None:
    said = _answer(tmp_path, _rows(CUT_OFF), _rows(SEEN), cap=12)
    assert said.endswith("More tries were cut off at the step limit before the change (0 after, 32 before); "
                         "that alone can cause this result.")


def test_cut_off_tries_of_the_version_that_fails_more_are_not_a_cause(tmp_path: Path) -> None:
    before = [*[(3, "fail")] * 2, *[(6, "ok")] * 18]
    after = [*[(1, "fail")] * 14, *[(12, "ok")] * 6]
    assert "cut off" not in _answer(tmp_path, _rows(before), _rows(after), cap=12)


def test_a_gap_of_five_in_a_hundred_cut_off_is_not_named(tmp_path: Path) -> None:
    before = [*[(3, "fail")] * 12, *[(6, "ok")] * 8]
    after = [(12, "fail"), *[(6, "ok")] * 19]
    assert "cut off" not in _answer(tmp_path, _rows(before), _rows(after), cap=12)


def test_timeouts_and_cut_off_tries_are_one_sentence(tmp_path: Path) -> None:
    after = [*[(12, "fail")] * 6, *[(5, None)] * 2, *[(6, "ok")] * 12]
    said = _answer(tmp_path, _rows(SEEN), _rows(after), cap=12)
    assert said.endswith("More tries timed out after the change (8 after, 0 before) and more tries were cut off at the step limit "
                         "after the change (24 after, 0 before); either alone can cause this result.")


def test_three_causes_are_one_sentence(tmp_path: Path) -> None:
    after = [*[(12, "fail")] * 6, *[(5, None)] * 2, *[(9, "ok")] * 12]
    said = _answer(tmp_path, _rows(SEEN), _rows(after), cap=12)
    assert said.endswith("Passing tries ended later after the change (step 9.0 on average, 6.0 before), more tries timed out after the "
                         "change (8 after, 0 before) and more tries were cut off at the step limit after the change (24 after, 0 before); "
                         "any one of them alone can cause this result.")


@pytest.mark.parametrize("key", ["capped", "_ends"])
def test_the_json_gains_no_key(tmp_path: Path, key: str) -> None:
    build_store(tmp_path, "a", _rows(SEEN), cap=12)
    build_store(tmp_path, "b", _rows(CUT_OFF), cap=12)
    assert key not in compare(tmp_path, "a", "b", ("fail",), 1.5, "--json").json()
