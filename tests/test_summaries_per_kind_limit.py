"""TF15-S43: compare's per-kind column "would catch about 4 times in 5, by estimate" comes from each
kind's own log-rank, as the overall limit does: the cause-specific stratified log-rank's own sums
over that kind's step tables (``compare_ratio_support.limit``), in place of Schoenfeld's d_k / 4.
"""

from __future__ import annotations

import pytest

from compare_ratio_support import limit, tables_of
from conftest import TAU2, TAU2_A, TAU2_B, TAU2_EVENTS, compare, deaths_rows


def test_tf15_s43_tau2_one_kind_has_the_overall_limit() -> None:
    d = compare(TAU2, TAU2_A, TAU2_B, TAU2_EVENTS, 1.3, "--json").json()
    assert d["per_cause"][0]["mde_hazard_ratio"] == pytest.approx(d["comparison"]["mde_hazard_ratio"], rel=1e-9)
    assert d["per_cause"][0]["mde_hazard_ratio"] == pytest.approx(1.532343874253615, abs=1e-6)


def test_tf15_s43_each_kind_from_its_own_information(two_run_store) -> None:  # type: ignore[no-untyped-def]
    llm_a, tool_a = [2, 3, 5, 7, 9, 11] * 6, [4, 6, 8, 10] * 6
    llm_b, tool_b = [3, 4, 6, 9, 10] * 6, [2, 5, 7, 12, 14] * 6
    root = two_run_store(deaths_rows(llm_a) + deaths_rows(tool_a, kind="tool", start_rep=50),
                         deaths_rows(llm_b) + deaths_rows(tool_b, kind="tool", start_rep=50))
    d = compare(root, "a", "b", ["fail"], 100.0, "--json").json()
    rows = {r["cause"]: r["mde_hazard_ratio"] for r in d["per_cause"]}
    want = {
        # a death of the other kind is censored at its step
        "llm": limit(tables_of(*([("A", s, k == 0) for k in (0, 1) for s in run[k]] for run in ((llm_a, tool_a), (llm_b, tool_b))))),
        "tool": limit(tables_of(*([("A", s, k == 1) for k in (0, 1) for s in run[k]] for run in ((llm_a, tool_a), (llm_b, tool_b))))),
    }
    assert None not in want.values() and want["llm"] != want["tool"], want
    for kind, size in want.items():
        assert rows[kind] == pytest.approx(size, rel=1e-9), kind
