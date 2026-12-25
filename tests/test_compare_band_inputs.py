"""``compare``'s bands say how many inputs they rest on, in ``where``'s words.

``compare --at`` prints a band on the difference between the two runs, and the page and the picture
of a saved comparison draw a band on each run's curve. Each is made by resampling inputs, so each
gives their number; with under ten it says the band is too narrow to rely on; with one input there
is nothing to resample, so no band is printed. ``--json`` keeps its keys and its values."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from conftest import Row, build_store, compare, roots
from poisson_trace import pages

TOO_NARROW = "with under 10 inputs it is too narrow to rely on"
NO_BAND = "no band: it would come from resampling inputs, and there is only 1"


def _run(root: Path, run: str, inputs: range, last: int) -> None:
    """Four tries on each input: two fail, at steps 1 and 3, and two pass at the last step; in every
    second input a third fails, so that the inputs differ."""
    build_store(root, run, [
        Row({"input": f"i{n}"}, "fail" if i < 2 + n % 2 else "ok", roots(["llm"] * (1, 3, last, last)[i]), replicate_index=i)
        for n in inputs for i in range(4)])


def _pair(root: Path, before: range, after: range | None = None) -> Path:
    _run(root, "a", before, 9)
    _run(root, "b", before if after is None else after, 5)
    return root


def _caption(out: str) -> str:
    (line,) = [line for line in out.splitlines() if line.startswith("Share of tries not yet failed by a step")]
    return line


def _row(out: str) -> str:
    (line,) = [line for line in out.splitlines() if line.startswith("not yet failed by step 3:")]
    return line


@pytest.mark.parametrize(("inputs", "few"), [(2, True), (9, True), (10, False), (12, False)])
def test_the_band_at_a_step_gives_the_number_of_inputs(tmp_path: Path, inputs: int, few: bool) -> None:
    out = compare(_pair(tmp_path, range(inputs)), "a", "b", ("fail",), 1.5, "--at", "3").out
    assert f"band: bootstrap 95%, resampling inputs ({inputs} here), both runs' tries on an input drawn together, B = 2,000" in _caption(out)
    assert (TOO_NARROW in _caption(out)) is few
    assert re.search(r"\(-?\d\.\d{3} – -?\d\.\d{3}\)$", _row(out)), _row(out)


def test_the_inputs_counted_are_those_of_either_run(tmp_path: Path) -> None:
    """The band draws from the inputs of both runs, those one run has alone among them."""
    out = compare(_pair(tmp_path, range(0, 11), range(1, 12)), "a", "b", ("fail",), 1.5, "--at", "3").out
    assert "resampling inputs (12 here)" in _caption(out)


def test_one_input_prints_no_band_at_a_step(tmp_path: Path) -> None:
    out = compare(_pair(tmp_path, range(1)), "a", "b", ("fail",), 1.5, "--at", "3").out
    assert _caption(out).endswith(f"; {NO_BAND}.")
    assert _row(out).endswith("(no band)")


def test_the_json_of_one_input_keeps_its_band_keys(tmp_path: Path) -> None:
    doc = compare(_pair(tmp_path, range(1)), "a", "b", ("fail",), 1.5, "--at", "3", "--json").json()
    (row,) = doc["at"]
    assert set(row) == {"step", "survival_a", "survival_b", "diff", "lo", "hi"}
    assert row["lo"] == row["hi"] == row["diff"]
    assert not [key for key in doc if key.startswith("_")]


# ---------- the page and the picture of a saved comparison ----------


def _titles(root: Path) -> tuple[str, str]:
    """The curves' title in the picture saved and the caption on the page."""
    assert compare(root, "a", "b", ("fail",), 1.5, "--save").code == 0
    (picture,) = (root / ".poisson" / "artifacts" / "compare").rglob("curves.svg")
    (page,) = (root / ".poisson" / "ui" / "trace" / "compare").glob("*.html")
    title = re.search(r'<title id="curves-title">([^<]*)</title>', picture.read_text(encoding="utf-8"))
    caption = re.search(r'<figure id="curves"><figcaption>(.*?)</figcaption>', page.read_text(encoding="utf-8"))
    assert title and caption
    return title.group(1), caption.group(1)


@pytest.mark.parametrize("inputs", [1, 7, 12])
def test_the_curves_say_the_same_on_the_page_and_in_the_picture(tmp_path: Path, inputs: int) -> None:
    for said in _titles(_pair(tmp_path, range(inputs))):
        assert (NO_BAND in said) is (inputs == 1), said
        assert (f"resampling inputs ({inputs} here), B = " in said) is (inputs > 1), said
        assert (TOO_NARROW in said) is (inputs == 7), said


def test_two_runs_on_different_inputs_give_both_numbers(tmp_path: Path) -> None:
    for said in _titles(_pair(tmp_path, range(12), range(1, 12))):
        assert "resampling inputs (12 before, 11 after), B = " in said and TOO_NARROW not in said, said


def test_the_words_for_a_run_of_one_input_beside_a_run_of_more() -> None:
    def words(before: int, after: int) -> str:
        return pages.curve_words(["fail"], {"b": 1000, "seed": 0}, "step", inputs=(before, after))

    assert words(1, 12).endswith(f"resampling inputs (1 before, 12 after), B = 1,000, seed = 0; before has {NO_BAND}")
    assert words(4, 1).endswith(f"seed = 0; after has {NO_BAND}; {TOO_NARROW}")


def test_a_saved_comparison_with_no_counts_is_still_drawn() -> None:
    assert pages.curve_inputs({}) is None
    assert pages.curve_words(["fail"], {"b": 1000, "seed": 0}, "step").endswith("resampling inputs, B = 1,000, seed = 0")
