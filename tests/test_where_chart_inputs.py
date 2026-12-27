"""The curve on ``where``'s page says how many inputs its band rests on in its title, as the
caption beside it does: with under ten the band is too narrow to rely on, and with one there is no
band."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from conftest import Row, build_store, roots, where

FEW = "; with under 10 inputs it is too narrow to rely on"


def _page(root: Path, inputs: int) -> str:
    build_store(root, "a", [
        Row({"input": f"i{n}"}, "fail" if i < 2 + n % 2 else "ok", roots(["llm"] * (3, 5, 6, 6)[i]), replicate_index=i)
        for n in range(inputs) for i in range(4)])
    assert where(root, "a", ("fail",), "--save").code == 0
    (page,) = (root / ".poisson" / "ui" / "trace" / "where").glob("*.html")
    return page.read_text(encoding="utf-8")


def _title(page: str) -> str:
    (title,) = set(re.findall(r"<title[^>]*>(Share of tries not yet failed[^<]*)</title>", page))
    return title


@pytest.mark.parametrize(("inputs", "few"), [(12, ""), (10, ""), (7, FEW)])
def test_the_title_gives_the_number_of_inputs(tmp_path: Path, inputs: int, few: str) -> None:
    page = _page(tmp_path, inputs)
    assert _title(page).endswith(f"95% band by bootstrap resampling inputs ({inputs} here), B = 1,000, seed = 0{few}")
    assert f"resampling inputs ({inputs} here), B = 1,000, seed = 0{few}" in re.sub(r"<title.*?</title>", "", page)


def test_one_input_has_no_band_in_the_title(tmp_path: Path) -> None:
    title = _title(_page(tmp_path, 1))
    assert title.endswith("; no band: it would come from resampling inputs, and there is only 1") and "95%" not in title
