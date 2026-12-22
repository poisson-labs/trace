"""A token count one model of a Weave call's summary left out is not recorded for the call.

``summary.usage`` names each model a call used with that model's counts. The call's count of
tokens in, out or in all is their sum over the models, and is known only when every model that
recorded such a count recorded that one: where one left it out, the sum of the others is a part,
and is not stored as the whole. A model that recorded no token count at all leaves the others'
sums as they are."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from weave_support import by_status, edited, imported, recs, rows_by_case

#: The first model of c02's summary in the committed candidate export: tokens in, out and in all.
FIRST = (86, 7, 93)
SIDES = ("input_tokens", "output_tokens", "total_tokens")


def _stored(tmp_path: Path, second: dict[str, Any]) -> dict[str, Any]:
    """c02 as stored, with a second model in its summary that recorded ``second``."""

    def edit(calls: list[dict[str, Any]]) -> None:
        row = rows_by_case(calls, "candidate")["c02"]
        first = next(iter(row["summary"]["usage"].values()))
        assert (first["prompt_tokens"], first["completion_tokens"], first["total_tokens"]) == FIRST
        row["summary"]["usage"]["other-model"] = second

    path = edited(tmp_path, "candidate", "pull", edit)
    imported(by_status(path, tmp_path / "st", "r"))
    return recs(tmp_path / "st", "r")["c02"]


@pytest.mark.parametrize("left_out", ["input_tokens", "output_tokens"])
def test_a_count_one_model_left_out_is_not_recorded(tmp_path: Path, left_out: str) -> None:
    second = {"input_tokens": 10, "output_tokens": 4, "total_tokens": 14, "requests": 1}
    del second[left_out]
    rec = _stored(tmp_path, second)
    want = {side: FIRST[i] + second[side] if side != left_out else None for i, side in enumerate(SIDES)}
    assert {side: rec[side] for side in SIDES} == want


def test_a_total_one_model_left_out_is_not_the_sum_of_the_totals_recorded(tmp_path: Path) -> None:
    rec = _stored(tmp_path, {"input_tokens": 10, "output_tokens": 4, "requests": 1})
    # every model recorded tokens in and out, so the row's total is theirs together (a row with
    # both sides and no total has the two added), not the one total a model recorded
    assert (rec["input_tokens"], rec["output_tokens"], rec["total_tokens"]) == (96, 11, 107)
    assert rec["total_tokens"] != FIRST[2]


def test_a_model_that_recorded_only_tokens_in_leaves_out_and_total_unrecorded(tmp_path: Path) -> None:
    rec = _stored(tmp_path, {"input_tokens": 10, "requests": 1})
    assert (rec["input_tokens"], rec["output_tokens"], rec["total_tokens"]) == (96, None, None)


def test_the_other_provider_s_names_count_as_recorded(tmp_path: Path) -> None:
    rec = _stored(tmp_path, {"prompt_tokens": 10, "completion_tokens": 4, "total_tokens": 14})
    assert (rec["input_tokens"], rec["output_tokens"], rec["total_tokens"]) == (96, 11, 107)


@pytest.mark.parametrize("second", [{"requests": 1}, {}, {"prompt_tokens_details": {"cached_tokens": 3}}],
                         ids=["requests alone", "nothing", "cached tokens alone"])
def test_a_model_that_recorded_no_count_changes_none(tmp_path: Path, second: dict[str, Any]) -> None:
    rec = _stored(tmp_path, second)
    assert (rec["input_tokens"], rec["output_tokens"], rec["total_tokens"]) == FIRST


def test_cached_tokens_are_summed_over_the_models_that_recorded_them(tmp_path: Path) -> None:
    rec = _stored(tmp_path, {"input_tokens": 10, "prompt_tokens_details": {"cached_tokens": 3}})
    assert rec["cached_tokens"] == 3 and rec["output_tokens"] is None
