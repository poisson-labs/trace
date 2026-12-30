"""``compare`` names the tries that ended without failing, where they can cause the result.

- Tries that timed out are named where the two versions' shares of them differ by more than 5 in
  100, and not for one try in 80.
- Tries cut off at the step limit are named by the same trigger, beside the timeouts and in the
  same sentence, where the version with more of them is the one that reads as failing less often: a
  failure past the limit is not seen, so more cut-off tries cannot make a version fail more often.
- The sentence is the first line of "Before you act on this" and no part of the Answer, so that a
  saved result with every cause named still passes Trace's own check on its length.
- ``--json`` gains no key for either.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from conftest import Row, build_store, compare, roots, run_cli
from summaries_support import caveats, summary

CELLS = "ABCD"
#: One version fails early and the other late: "different", in either order.
EARLY, LATE, PASS = (1, "fail"), (6, "fail"), (12, "ok")
TIMED_OUT = (12, None)
ALONE = "alone can cause this result."
LONGEST = 400  # docs/handover.md: no text of a saved result is longer


def _rows(tries: list[tuple[int, str | None]]) -> list[Row]:
    """The same twenty tries on each of four inputs: a try's steps and its outcome, None for a try
    that timed out."""
    assert len(tries) == 20
    return [Row({"cell": cell}, outcome, roots(["llm"] * steps), None if outcome else "timeout", replicate_index=i)
            for cell in CELLS for i, (steps, outcome) in enumerate(tries)]


def _causes(root: Path, before: list[Row], after: list[Row], cap: int | None = None, *more: str) -> str:
    """What the report says can cause the result besides failures: the first line of "Before you
    act on this" where it names a cause, and nothing where it names none. No other line says it,
    and the Answer never does."""
    limit = {} if cap is None else {"cap": cap}
    build_store(root, "a", before, **limit)
    build_store(root, "b", after, **limit)
    ran = compare(root, "a", "b", ("fail",), 1.5, *more)
    assert ran.code == 0, ran.text
    assert ran.out.startswith("different"), ran.out.splitlines()[0]
    assert ALONE not in summary(ran.out)["Answer"]
    first, *rest = caveats(ran.out)
    assert not any(ALONE in line for line in rest), rest
    return first if first.endswith(ALONE) else ""


def _with_timeouts(per_input: int) -> list[Row]:
    return _rows([*[EARLY] * 16, *[PASS] * (4 - per_input), *[TIMED_OUT] * per_input])


BEFORE = [*[LATE] * 4, *[PASS] * 16]


def test_one_try_of_eighty_is_not_named(tmp_path: Path) -> None:
    after = _with_timeouts(0)
    after[-1] = Row({"cell": "D"}, None, roots(["llm"] * 12), "timeout", replicate_index=19)
    assert "timed out" not in _causes(tmp_path, _rows(BEFORE), after)


def test_a_gap_of_five_in_a_hundred_is_not_named(tmp_path: Path) -> None:
    assert "timed out" not in _causes(tmp_path, _rows(BEFORE), _with_timeouts(1))


def test_a_gap_over_five_in_a_hundred_is_named(tmp_path: Path) -> None:
    said = _causes(tmp_path, _rows(BEFORE), _with_timeouts(2))
    assert said == "More tries timed out after the change (8 after, 0 before); that alone can cause this result."


# ---------- the step limit: 12 spans here ----------

#: Eight tries of twenty fail past the limit, so their failures are not recorded.
CUT_OFF = [*[(12, "fail")] * 8, *[(6, "ok")] * 12]
SEEN = [*[(3, "fail")] * 8, *[(6, "ok")] * 12]


def test_more_tries_cut_off_after_the_change_are_named(tmp_path: Path) -> None:
    said = _causes(tmp_path, _rows(SEEN), _rows(CUT_OFF), cap=12)
    assert said == ("More tries were cut off at the step limit after the change (32 after, 0 before); "
                    "that alone can cause this result.")


def test_more_tries_cut_off_before_the_change_are_named(tmp_path: Path) -> None:
    said = _causes(tmp_path, _rows(CUT_OFF), _rows(SEEN), cap=12)
    assert said == ("More tries were cut off at the step limit before the change (0 after, 32 before); "
                    "that alone can cause this result.")


def test_cut_off_tries_of_the_version_that_fails_more_are_not_a_cause(tmp_path: Path) -> None:
    before = [*[(3, "fail")] * 2, *[(6, "ok")] * 18]
    after = [*[(1, "fail")] * 14, *[(12, "ok")] * 6]
    assert "cut off" not in _causes(tmp_path, _rows(before), _rows(after), cap=12)


def test_a_gap_of_five_in_a_hundred_cut_off_is_not_named(tmp_path: Path) -> None:
    before = [*[(3, "fail")] * 12, *[(6, "ok")] * 8]
    after = [(12, "fail"), *[(6, "ok")] * 19]
    assert "cut off" not in _causes(tmp_path, _rows(before), _rows(after), cap=12)


def test_timeouts_and_cut_off_tries_are_one_sentence(tmp_path: Path) -> None:
    after = [*[(12, "fail")] * 6, *[(5, None)] * 2, *[(6, "ok")] * 12]
    said = _causes(tmp_path, _rows(SEEN), _rows(after), cap=12)
    assert said == ("More tries timed out after the change (8 after, 0 before) and more tries were cut off at the step limit "
                    "after the change (24 after, 0 before); either alone can cause this result.")


def test_three_causes_are_one_sentence(tmp_path: Path) -> None:
    after = [*[(12, "fail")] * 6, *[(5, None)] * 2, *[(9, "ok")] * 12]
    said = _causes(tmp_path, _rows(SEEN), _rows(after), cap=12)
    assert said == ("Passing tries ended later after the change (step 9.0 on average, 6.0 before), more tries timed out after the "
                    "change (8 after, 0 before) and more tries were cut off at the step limit after the change (24 after, 0 before); "
                    "any one of them alone can cause this result.")


def _texts(held: object) -> list[str]:
    if isinstance(held, dict):
        return [t for v in held.values() for t in _texts(v)]
    if isinstance(held, list):
        return [t for v in held for t in _texts(v)]
    return [held] if isinstance(held, str) else []


def test_a_result_with_three_causes_passes_its_own_check_once_saved(tmp_path: Path) -> None:
    after = [*[(12, "fail")] * 6, *[(5, None)] * 2, *[(9, "ok")] * 12]
    said = _causes(tmp_path / "st", _rows(SEEN), _rows(after), 12, "--out", str(tmp_path / "bundle"))
    assert said.endswith("any one of them " + ALONE)
    result = json.loads((tmp_path / "bundle" / "result.json").read_text(encoding="utf-8"))
    assert result["before_you_act"][0] == said and ALONE not in dict(result["summary"])["Answer"]
    longest = max(_texts(result), key=len)
    assert len(longest) <= LONGEST, (len(longest), longest)
    checked = run_cli(["handover", "--check", str(tmp_path / "bundle")])
    assert checked.code == 0, checked.err


@pytest.mark.parametrize("key", ["capped", "_ends"])
def test_the_json_gains_no_key(tmp_path: Path, key: str) -> None:
    build_store(tmp_path, "a", _rows(SEEN), cap=12)
    build_store(tmp_path, "b", _rows(CUT_OFF), cap=12)
    assert key not in compare(tmp_path, "a", "b", ("fail",), 1.5, "--json").json()
