"""CR.8, CR.16 to CR.18, CR.23 and CR.24: the ratio, its range and what decided, as the JSON, the
Python result, the saved table, the chart and the page carry them.

- CR.8: the range is at one minus ``--alpha``, and every place that names its level names that one.
- CR.16: keys are added and none is taken away: three in ``compare``'s comparison, three in the fix
  check. A stopped command's document is as it was. The chart's payload is eight keys.
- CR.17: ``decided_by`` is the rule that gave the verdict.
- CR.18: the fix check's ``reliable`` and ``rough`` say what its report says.
- CR.23: an end of 0, or no upper end, is drawn open with an arrow and written so.
- CR.24: the saved table holds the JSON's values, the range at its own level, and a null's reason.
"""

from __future__ import annotations

import dataclasses
import json
import math
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from compare_ratio_support import DIFFERENT, METHOD, NO_DIFFERENCE, SAME_INPUT, TOO_SMALL, Table, ends, store_of, tries_of, write_run
from conftest import COMPARE_KEYS, compare, deaths_rows, norm, run_cli
from fixcheck_support import fix_check, pair_store
from summaries_support import bold_line

Bundles = Callable[..., Path]

SHORT: list[Table] = [(60, 200, 74, 200)]
NONE_BEFORE: list[Table] = [(0, 40, 6, 40)]
NONE_AFTER: list[Table] = [(6, 40, 0, 40)]
LEVEL_PAIR: list[Table] = [(20, 40, 20, 40)]
NO_VARIATION: list[Table] = [(20, 20, 20, 20)]
FEW: list[Table] = [(6, 20, 6, 20)]

#: ``compare``'s comparison as poisson-trace 0.7.0 gives it, and what is added
HELD = ("cells", "excluded_cells", "observed_a", "expected_a", "variance", "statistic", "p", "alpha", "direction", "paired",
        "hazard_ratio", "hazard_ratio_lo", "hazard_ratio_hi", "mde_hazard_ratio", "max_mde_hr", "verdict", "guidance")
ADDED = {"decided_by", "hazard_ratio_method", "hazard_ratio_level"}
FIX_HELD = ("schema", "verdict", "sentence", "prove", "runs", "gap_seconds", "events", "inputs", "rows", "control", "test", "difference",
            "by_input", "consistency", "limits", "direction", "guidance", "changes", "cannot_say", "failure_taxonomy_diff", "next")
FIX_DIFFERENCE = ("points", "lo", "hi", "variance", "interval")
CHART = {"hazard_ratio", "hazard_ratio_lo", "hazard_ratio_hi", "mde_hazard_ratio", "max_mde_hr", "alpha", "cells", "level"}


def _stored(root: Path, tables: list[Table]) -> Path:
    """The pair's store. A run none of whose tries failed gets one failure on an input the other
    run does not hold: a chart draws each run's own curve, and asks for the failure by name."""
    tries = dict(zip("ab", tries_of(tables), strict=True))
    for run, held in tries.items():
        own = [] if any(died for _, _, died in held) else [(f"only in {run}", 1, True)]
        write_run(root, run, [*held, *own])
    return root


@pytest.fixture(scope="module")
def bundles(tmp_path_factory: pytest.TempPathFactory) -> Bundles:
    """The bundle ``--out`` writes for a pair of runs, each made once."""
    made: dict[tuple[str, float, float], Path] = {}

    def bundle(tables: list[Table], size: float = 1.5, alpha: float = 0.05) -> Path:
        key = (str(tables), size, alpha)
        if key not in made:
            work = tmp_path_factory.mktemp("bundle")
            _stored(work / "st", tables)
            got = compare(work / "st", "a", "b", ["fail"], size, "--alpha", str(alpha), "--out", str(work / "bundle"))
            assert got.code == 0, got.text
            made[key] = work / "bundle"
        return made[key]

    return bundle


def _comparison(bundle: Path) -> dict[str, Any]:
    found: dict[str, Any] = json.loads((bundle / "result.json").read_text(encoding="utf-8"))["comparison"]
    return found


def _rows(bundle: Path) -> list[dict[str, Any]]:
    import pyarrow.parquet as pq

    rows: list[dict[str, Any]] = pq.read_table(bundle / "table.parquet").to_pylist()
    return rows


def _row(rows: list[dict[str, Any]], metric: str, cause: str | None = None) -> dict[str, Any]:
    (found,) = [r for r in rows if r["metric"] == metric and r["cause"] == cause and r["step"] is None]
    return found


# ---------- CR.8 ----------


@pytest.mark.parametrize(("alpha", "level"), [(0.05, "95%"), (0.01, "99%"), (0.1, "90%"), (0.025, "97.5%")])
def test_cr_8_every_place_names_the_range_s_own_level(bundles: Bundles, alpha: float, level: str) -> None:
    bundle = bundles(SHORT, 1.5, alpha)
    c = _comparison(bundle)
    assert c["hazard_ratio_level"] == 1.0 - alpha
    assert (c["hazard_ratio_lo"], c["hazard_ratio_hi"]) == pytest.approx(ends(SHORT, alpha), rel=1e-9)
    report = (bundle / "report.md").read_text(encoding="utf-8")
    lo, hi = c["hazard_ratio_lo"], c["hazard_ratio_hi"]
    assert f"hazard ratio, after against before: 1.23 ({lo:.2f} to {hi:.2f}, {level}); " in report
    assert f"the {level} range, {lo:.3f} to {hi:.3f}, " in bold_line(report)
    assert f"with a {level} range of {lo:.2f} to {hi:.2f} times" in report
    chart = json.loads((bundle / "charts" / "hazard-ratio.json").read_text(encoding="utf-8"))
    assert chart["level"] == 1.0 - alpha
    drawn = (bundle / "charts" / "hazard-ratio.svg").read_text(encoding="utf-8")
    assert f"with its {level} range" in drawn and f"{level} range {lo:.3f} to {hi:.3f}" in drawn
    rows = _rows(bundle)
    assert [_row(rows, m)["level"] for m in ("hr_lo", "hr_hi")] == [1.0 - alpha] * 2
    if level != "95%":
        hazard = [line for line in report.splitlines() if "hazard ratio, after" in line or "**" in line or line.startswith("- Answer")]
        assert not any("95%" in line for line in hazard) and "95%" not in drawn


# ---------- CR.16 ----------


def test_cr_16_compare_keeps_every_key_and_adds_three(tmp_path: Path) -> None:
    for name, tables in (("level", LEVEL_PAIR), ("none", NO_VARIATION)):
        d = compare(store_of(tmp_path / name, tables), "a", "b", ["fail"], 1.3, "--json").json()
        assert d["schema"] == "poisson-trace.compare/1" and tuple(d) == COMPARE_KEYS
        c = d["comparison"]
        assert set(c) == {*HELD, *ADDED} and [k for k in c if k in HELD] == list(HELD)
        assert c["hazard_ratio_method"] == METHOD and c["hazard_ratio_level"] == 0.95
        assert set(d["per_cause"][0]) == {"cause", "deaths_a", "deaths_b", "statistic", "p", "q", "mde_hazard_ratio"}
        assert set(c["guidance"]) == {"deaths", "runs", "inputs", "repeats", "accepts_at"}


def test_cr_16_the_fix_check_keeps_every_key_and_adds_three(tmp_path: Path) -> None:
    root = pair_store(tmp_path, [(2, 4, 2, 4)] * 12)
    d = fix_check(root, "old", "new", ["fail"], "--inputs", "all", "--max-mde", "0.5", "--json").json()
    assert d["schema"] == "poisson-trace.fix-check/2"
    assert set(d) == {*FIX_HELD, "decided_by"} and [k for k in d if k in FIX_HELD] == list(FIX_HELD)
    assert set(d["difference"]) == {*FIX_DIFFERENCE, "reliable", "rough"}
    assert [k for k in d["difference"] if k in FIX_DIFFERENCE] == list(FIX_DIFFERENCE)


@pytest.mark.parametrize(("verb", "argv"), [
    ("compare", ["--max-mde-hr", "1.5"]), ("fix-check", ["--inputs", "all", "--max-mde", "0.2"]),
])
def test_cr_16_a_stopped_command_s_document_is_as_it_was(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, verb: str, argv: list[str]) -> None:
    from poisson_trace import cli

    def stop(*_: object, **__: object) -> Any:
        raise KeyboardInterrupt

    monkeypatch.setattr(cli, "_build_parser", stop)
    got = run_cli([verb, "a", "b", "--store", str(tmp_path), "--event", "fail", *argv, "--json"])
    assert got.code == 130 and list(json.loads(got.out)) == ["schema", "verdict", "sentence", "next"]


def test_cr_16_the_chart_s_payload_is_eight_keys(bundles: Bundles) -> None:
    for tables in (SHORT, NONE_BEFORE, NONE_AFTER, NO_VARIATION):
        chart = json.loads((bundles(tables) / "charts" / "hazard-ratio.json").read_text(encoding="utf-8"))
        c = _comparison(bundles(tables))
        assert chart.pop("schema") == "poisson-trace.chart/1" and set(chart) == CHART
        assert chart.pop("level") == c["hazard_ratio_level"]
        assert all(chart[k] == c[k] for k in chart)


def test_cr_16_the_python_fix_check_has_what_decided_as_a_field(tmp_path: Path) -> None:
    from poisson_trace import api

    assert "decided_by" in {f.name for f in dataclasses.fields(api.FixCheckResult)}
    root = pair_store(tmp_path, [(2, 4, 2, 4)] * 12)
    found = api.fix_check(str(root), "old", "new", event=["fail"], inputs="all", max_mde=0.5)
    assert found.decided_by == json.loads(found.to_json())["decided_by"] == "range"


# ---------- CR.17 ----------


@pytest.mark.parametrize(("tables", "size", "verdict", "decided"), [
    ([(60, 200, 90, 200)], 1.5, DIFFERENT, "test"), (LEVEL_PAIR, 2, NO_DIFFERENCE, "range"), (LEVEL_PAIR, 1.3, TOO_SMALL, "range"),
    ([(7, 14, 7, 14)], 4, TOO_SMALL, "floor"), (NO_VARIATION, 1.3, TOO_SMALL, None),
], ids=["test", "range, inside", "range, not inside", "floor", "none"])
def test_cr_17_compare_names_the_rule_that_decided(tmp_path: Path, tables: list[Table], size: float, verdict: str, decided: str | None) -> None:
    c = compare(store_of(tmp_path, tables), "a", "b", ["fail"], size, "--json").json()["comparison"]
    assert (c["verdict"], c["decided_by"]) == (verdict, decided)


#: pairs for the fix check: the counts, the size asked, the verdict, what decided, and why the range is rough
FIXES: dict[str, tuple[list[Table], str, str, str, list[str]]] = {
    "test": ([(3, 4, 0, 4)] * 20, "0.5", DIFFERENT, "test", []),
    "range, inside": ([(2, 4, 2, 4)] * 60, "0.5", NO_DIFFERENCE, "range", []),
    "range, not inside": ([(2, 4, 2, 4)] * 60, "0.05", TOO_SMALL, "range", []),
    "limit, met": ([(20, 40, 20, 40)] * 3, "0.5", NO_DIFFERENCE, "limit", ["fewer than 10 inputs vary"]),
    "limit, not met": ([(1, 2, 1, 2)] * 3, "0.05", TOO_SMALL, "limit", ["fewer than 10 inputs vary"]),
    "one try on the new": ([(2, 4, 0, 1), (2, 4, 1, 1)] * 10, "0.05", TOO_SMALL, "limit", ["one try per input on the new version"]),
    "two reasons": ([(1, 4, 0, 1), (2, 4, 1, 1)] * 2, "0.05", TOO_SMALL, "limit",
                    ["fewer than 10 inputs vary", "one try per input on the new version"]),
    "nothing failed": ([(0, 4, 0, 4)] * 2, "0.05", TOO_SMALL, "limit", ["fewer than 3 inputs"]),
}


@pytest.mark.parametrize("name", list(FIXES))
def test_cr_17_the_fix_check_names_the_rule_that_decided(tmp_path: Path, name: str) -> None:
    tables, size, verdict, decided, _ = FIXES[name]
    if name == "nothing failed":
        tables = [*tables, (0, 4, 0, 4)][:2]
    d = _fixed(tmp_path, tables, size)[0]
    assert (d["verdict"], d["decided_by"]) == (verdict, decided)


def _fixed(root: Path, tables: list[Table], size: str) -> tuple[dict[str, Any], str]:
    from conftest import Row, build_store, roots

    pair_store(root, tables)
    if not any(t[0] or t[2] for t in tables):
        # an outcome the runs must carry: one failure in each, on an input the other has none of
        root = root / "with an event"
        for run, own in (("old", "x"), ("new", "y")):
            rows = [Row({"input": f"i{i}"}, "ok", roots(["llm"]), replicate_index=j) for i in range(len(tables)) for j in range(4)]
            build_store(root, run, [*rows, Row({"input": own}, "fail", roots(["llm"]))])
    argv = (root, "old", "new", ["fail"], "--inputs", "all", "--max-mde", size)
    got = fix_check(*argv, "--json")
    assert got.code == 0, got.text
    return got.json(), fix_check(*argv).out


# ---------- CR.18 ----------


@pytest.mark.parametrize("name", list(FIXES))
def test_cr_18_reliable_and_rough_are_the_report_s(tmp_path: Path, name: str) -> None:
    tables, size, _, _, why = FIXES[name]
    d, out = _fixed(tmp_path, tables, size)
    held = d["difference"]
    assert held["rough"] == why and isinstance(held["rough"], list)
    if held["lo"] is None:
        assert held["reliable"] is None
        return
    assert held["reliable"] is (not why)
    (line,) = [line for line in out.splitlines() if line.startswith("difference: ")]
    assert ("; rough here: " in line) == bool(why)
    if why:
        assert line.endswith(f"; rough here: {' and '.join(why)})"), line


def test_cr_18_with_no_range_reliable_is_null(tmp_path: Path) -> None:
    d, _ = _fixed(tmp_path, [(4, 4, 4, 4)] * 5, "0.2")
    held = d["difference"]
    assert (held["lo"] is None) == (held["reliable"] is None)
    d, _ = _fixed(tmp_path / "one", [(1, 1, 0, 1)], "0.5")
    held = d["difference"]
    assert (held["lo"] is None) == (held["reliable"] is None)


# ---------- CR.23 ----------


@pytest.mark.parametrize(("tables", "open_end"), [
    (NONE_BEFORE, "or more"), (NONE_AFTER, "or less"), (SHORT, None), (NO_VARIATION, None), ([(1, 1, 0, 1)] * 5, "or less"),
], ids=["no failure before", "none after", "both ends", "no variation", "no limit"])
@pytest.mark.parametrize("size", [1.5, 100.0])
def test_cr_23_an_open_end_is_drawn_with_an_arrow_and_written_so(
    bundles: Bundles, tables: list[Table], open_end: str | None, size: float
) -> None:
    from poisson_trace import pages

    bundle = bundles(tables, size)
    drawn = (bundle / "charts" / "hazard-ratio.svg").read_text(encoding="utf-8")
    chart = json.loads((bundle / "charts" / "hazard-ratio.json").read_text(encoding="utf-8"))
    head, row = pages.hazard_rows(chart)
    assert head[1] == "95% range" and head[2] == "would catch about 4 times in 5, by estimate"
    lo, hi = chart["hazard_ratio_lo"], chart["hazard_ratio_hi"]
    want = {"or more": f"{lo or 0:.3f} or more", "or less": f"{hi or 0:.3f} or less"}.get(
        open_end or "", "–" if lo is None else f"{lo:.3f} to {hi or 0:.3f}")
    assert row[1] == want
    assert ("▶" in drawn, "◀" in drawn) == (open_end == "or more", open_end == "or less")
    if lo is not None:
        assert f"95% range {want}" in drawn
        (x1, x2) = re.search(r'<line class="line after" x1="([\d.]+)" x2="([\d.]+)"', drawn).groups()  # type: ignore[union-attr]
        assert float(x1) < float(x2)
        assert (float(x2) == 640.0) if open_end == "or more" else (float(x1) == 60.0) if open_end == "or less" else True
    for text in (drawn, json.dumps(chart), " ".join([*head, *row])):
        assert not re.search(r"\b(nan|inf|infinity)\b", text, re.IGNORECASE), text


def test_cr_23_the_page_writes_the_open_end(tmp_path: Path) -> None:
    from pages_support import pages_of, read_file

    for name, tables, words, arrow in (("before", NONE_BEFORE, "or more", "▶"), ("after", NONE_AFTER, "or less", "◀")):
        root = _stored(tmp_path / name, tables)
        assert compare(root, "a", "b", ["fail"], 1.5, "--save").code == 0
        (page,) = [p for p in pages_of(root).rglob("*.html") if 'id="hazard-ratio"' in p.read_text(encoding="utf-8")]
        fig = read_file(page).inside("hazard-ratio")
        text = norm(" ".join(e.text for e in fig.all("td")))
        assert words in text and arrow in fig.source, (name, text)


# ---------- CR.24 ----------

NOTE_BEFORE = f"no failure before {SAME_INPUT}"


@pytest.mark.parametrize("alpha", [0.05, 0.01])
@pytest.mark.parametrize("tables", [SHORT, NONE_BEFORE, NONE_AFTER, NO_VARIATION, FEW], ids=["short", "none before", "none after", "none", "few"])
def test_cr_24_the_saved_rows_are_the_json_s(bundles: Bundles, tables: list[Table], alpha: float) -> None:
    bundle = bundles(tables, 1.5, alpha)
    c, rows = _comparison(bundle), _rows(bundle)
    for metric, key in (("hr", "hazard_ratio"), ("hr_lo", "hazard_ratio_lo"), ("hr_hi", "hazard_ratio_hi"), ("mde_hr", "mde_hazard_ratio")):
        row = _row(rows, metric)
        assert row["value"] == c[key] and (row["note"] is None) == (c[key] is not None), row
        assert row["level"] == (1.0 - alpha if metric in ("hr_lo", "hr_hi") else None), row
        if c[key] is None:
            why = "no information" if tables is NO_VARIATION else "the estimate gives no size" if metric == "mde_hr" else NOTE_BEFORE
            assert row["note"] == why, row


def test_cr_24_a_kind_s_own_null_limit_has_its_own_reason(two_run_store, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    # tool: three failures a side, some variation and no limit; llm: many
    many = [2, 3, 4, 5, 6] * 8
    root = two_run_store(
        deaths_rows(many) + deaths_rows([3, 4, 5], kind="tool", start_rep=60),
        deaths_rows([*many[1:], 3]) + deaths_rows([2, 4, 6], kind="tool", start_rep=60),
    )
    got = compare(root, "a", "b", ["fail"], 1.5, "--out", str(tmp_path / "bundle"))
    assert got.code == 0, got.text
    rows = _rows(tmp_path / "bundle")
    held = {r["cause"]: r["mde_hazard_ratio"] for r in json.loads((tmp_path / "bundle" / "result.json").read_text())["per_cause"]}
    assert held["llm"] is not None and held["tool"] is None
    assert _row(rows, "mde_hr", "tool")["note"] == "the estimate gives no size" and _row(rows, "mde_hr", "llm")["note"] is None
    (line,) = [line for line in got.out.splitlines() if line.startswith("| tool |") and line.count("|") == 8]
    assert line.endswith("| – |"), line


def test_cr_24_a_kind_with_no_variation_says_no_information(two_run_store, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    # every try still going at step 9 fails there as a tool, in both
    root = two_run_store(
        deaths_rows([2, 3, 4, 5]) + deaths_rows([9, 9], kind="tool", start_rep=10),
        deaths_rows([2, 2, 4, 6]) + deaths_rows([9, 9], kind="tool", start_rep=10),
    )
    got = compare(root, "a", "b", ["fail"], 1.5, "--out", str(tmp_path / "bundle"))
    assert got.code == 0, got.text
    assert _row(_rows(tmp_path / "bundle"), "mde_hr", "tool")["note"] == "no information"


def test_cr_24_the_curves_rows_keep_their_own_level(tmp_path: Path) -> None:
    root = store_of(tmp_path / "st", SHORT)
    got = compare(root, "a", "b", ["fail"], 1.5, "--alpha", "0.01", "--at", "1", "--out", str(tmp_path / "bundle"))
    assert got.code == 0, got.text
    levels = {r["metric"]: r["level"] for r in _rows(tmp_path / "bundle") if r["step"] is not None and r["metric"].endswith(("_lo", "_hi"))}
    assert levels and set(levels.values()) == {0.95}
    assert all(math.isfinite(v) for v in levels.values())
