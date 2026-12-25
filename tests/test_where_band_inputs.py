"""``where``'s band says how many inputs it rests on, and its report says "failed" and "capped" in
plain words.

- The band is made by resampling the run's inputs. The caption gives their number; under ten it
  says the band is too narrow to rely on; with one input there is nothing to resample, so no band is
  printed, in the report, in the picture and on the page. ``--json`` keeps its keys and its values.
- The sentences a reader sees do not say "censored", "died" or "a death".
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from conftest import TAU2, TAU2_A, TAU2_B, TAU2_EVENTS, Row, build_store, compare, roots, run_cli, where
from summaries_support import section

TOO_NARROW = "with under 10 inputs it is too narrow to rely on"
NO_BAND = "no band: it would come from resampling inputs, and there is only 1"


def _run(root: Path, inputs: int) -> Path:
    """A run whose inputs each have four tries: two fail, at steps 3 and 5, and two pass at step 6; in
    every second input a third fails, so that the inputs differ."""
    build_store(root, "a", [
        Row({"input": f"i{n}"}, "fail" if i < 2 + n % 2 else "ok", roots(["llm"] * (3, 5, 6, 6)[i]), replicate_index=i)
        for n in range(inputs) for i in range(4)])
    return root


def _captions(out: str) -> list[str]:
    found = [line for line in out.splitlines() if line.startswith("Aalen–Johansen")]
    assert len(found) == 2, found
    return found


@pytest.mark.parametrize(("inputs", "few"), [(2, True), (9, True), (10, False), (12, False)])
def test_both_captions_give_the_number_of_inputs(tmp_path: Path, inputs: int, few: bool) -> None:
    for line in _captions(where(_run(tmp_path / "st", inputs), "a", ("fail",)).out):
        assert f"band: bootstrap 95%, resampling inputs ({inputs} here), B = 1,000, seed = 0" in line
        assert (TOO_NARROW in line) is few, line


def test_the_inputs_counted_are_those_on_the_curve(tmp_path: Path) -> None:
    root = tmp_path / "st"
    build_store(root, "a", [Row({"input": f"i{n}"}, "fail" if i else "ok", roots(["llm"] * (2 + i)) if n < 11 else None, replicate_index=i)
                            for n in range(12) for i in range(2)])
    for line in _captions(where(root, "a", ("fail",)).out):
        assert "(11 here)" in line


def test_one_input_prints_no_band_and_says_why(tmp_path: Path) -> None:
    out = where(_run(tmp_path / "st", 1), "a", ("fail",), "--at", "4").out
    assert all(line.endswith(f"; {NO_BAND}.") for line in _captions(out))
    assert "| 3 | 4 | 1 | 0.750 | – |" in out and "| llm | 2 | 0.500 | – |" in out
    assert "not yet failed by step 4: 0.750 (no band)" in out
    assert not re.search(r"\d\.\d{3} – \d\.\d{3}", out)


def test_the_json_of_one_input_keeps_its_band_keys(tmp_path: Path) -> None:
    doc = where(_run(tmp_path / "st", 1), "a", ("fail",), "--json").json()
    assert [(p["step"], p["lo"], p["hi"]) for p in doc["curve"]] == [(3, 0.75, 0.75), (5, 0.5, 0.5)]
    assert not [key for key in doc if key.startswith("_")]


@pytest.mark.parametrize("inputs", [1, 7, 12])
def test_the_picture_says_the_same(tmp_path: Path, inputs: int) -> None:
    picture = tmp_path / "curve.svg"
    drawn = run_cli(["where", "a", "--store", str(_run(tmp_path / "st", inputs)), "--event", "fail", "--svg", str(picture)])
    assert drawn.code == 0, drawn.text
    svg = picture.read_text(encoding="utf-8")
    assert ("<polygon" in svg) is (inputs > 1)
    assert (NO_BAND in svg) is (inputs == 1)
    assert (f"resampling inputs ({inputs} here)" in svg) is (inputs > 1)
    assert (TOO_NARROW in svg) is (inputs == 7)


def test_the_page_draws_no_band_for_one_input() -> None:
    from poisson_trace import pages

    def series(lo: float, hi: float) -> list[dict[str, object]]:
        return [{"cls": "after", "name": "a", "curve": [{"step": 3, "at_risk": 4, "died": 1, "survival": 0.75, "lo": lo, "hi": hi}]}]

    def drawn(lo: float, hi: float) -> str:
        return pages.curves_svg("curve", series(lo, hi), unit="step", title="t", standalone=False)

    assert 'class="band' in drawn(0.5, 1.0) and "(0.500 – 1.000)" in drawn(0.5, 1.0)
    assert 'class="band' not in drawn(0.75, 0.75) and "(no band)" in drawn(0.75, 0.75)
    assert pages.curve_rows(series(0.5, 1.0), "step")[1][-1] == "0.500 – 1.000"
    assert pages.curve_rows(series(0.75, 0.75), "step")[1][-1] == "–"


# ---------- plain words ----------


def test_the_sentences_a_reader_sees_use_plain_words(tmp_path: Path) -> None:
    for out in (where(TAU2, TAU2_A, TAU2_EVENTS).out, compare(TAU2, TAU2_A, TAU2_B, TAU2_EVENTS, 1.3).out):
        assert "censored" not in out
        for line in section(out, "What this cannot say"):
            assert not re.search(r"\b(?:died|dies|deaths?|optimistic)\b", line), line


def test_what_a_capped_run_is_is_said() -> None:
    said = section(where(TAU2, TAU2_A, TAU2_EVENTS).out, "What this cannot say")
    assert ("- A capped run is one whose recording hit the limit on steps, so what it did next is not known. If it would have failed "
            "soon after, the share failed is higher than shown. A run that timed out ends where it stopped, counted beside the kinds "
            "and not as a failure; the header counts both.") in said
    assert said[0] == ("- The step index is where the run stopped, not why. A run that failed at a tool step may have gone wrong three "
                       "steps earlier.")
