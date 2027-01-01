"""Lines of the reports, the listing and the app's home that said something else than what is there.

- ``runs`` said "newest first" of runs whose starts do not tell which is newer.
- ``where --by step`` called a tool named ``tool`` "a tool call", the words for a kind of step.
- a run named old was "old old", and the tries to add were "repeats per arm".
- ``fix-check`` ended on its own help page.
- ``compare`` printed ``p = 0.00e+00``, a range ``from under 0.0001 up``, and on its chart two
  labels over each other and a ratio past 10,000 in full.
- the app's home sent the user to ``runs``, whose list it shows, and broke a long command in two."""

from __future__ import annotations

import argparse
import re
from pathlib import Path

import pytest

import test_unknown_order_names_no_order as order
from app_support import drive
from compare_ratio_support import store_of
from conftest import Row, build_store, compare, span
from look_support import trace
from names_support import R, make_runs, stamp
from poisson_trace import _app, core, pages, report

HALF = ("fail", "ok") * 6


# ---------- runs ----------


@pytest.mark.parametrize("how", ["one moment", "a file's own time", "no zone"])
def test_runs_does_not_say_newest_first_of_starts_that_do_not_tell(tmp_path: Path, how: str) -> None:
    order._import(tmp_path, ("before", "after"), how)
    first = order._run(tmp_path, "runs", "--store", "st").out.splitlines()[0]
    assert first == ("ok  2 runs in st (by start time, which leaves some of their order open); 2 named by you, 0 named from "
                     "their manifests")


def test_runs_says_newest_first_of_starts_that_tell(tmp_path: Path) -> None:
    order._import(tmp_path, ("before", "after"), "known")
    assert " in st (newest first); " in order._run(tmp_path, "runs", "--store", "st").out.splitlines()[0]


# ---------- where ----------


def _tool_named_tool(root: Path) -> str:
    rows = [Row({"cell": str(i)}, "fail", [span("r1", None, "llm", 1), span("r2", None, "tool", 2, step_name=name)])
            for i, name in enumerate(["tool", "tool", "search"])]
    build_store(root, "r", rows)
    return str(root)


def test_a_tool_named_tool_goes_by_its_name_under_by_step(tmp_path: Path) -> None:
    line = ["where", "r", "--store", _tool_named_tool(tmp_path / "st"), "--event", "fail"]
    assert "their last steps: 2 at tool and 1 at search" in trace([*line, "--by", "step"]).out
    assert "each one's last step was a tool call" in trace(line).out


# ---------- the two versions ----------


@pytest.mark.parametrize(("verb", "names", "said"), [
    (["fix-check", "--inputs", "all", "--max-mde", "0.2"], ("old", "new"), "- Compared: old against new, on the same 12 inputs"),
    (["fix-check", "--inputs", "all", "--max-mde", "0.2"], ("v1", "v2"), "- Compared: old v1 against new v2, on"),
    (["compare", "--max-mde-hr", "2"], ("before", "after"), "- Compared: before against after, on the same 12 inputs"),
    (["changes"], ("a", "b"), "- Compared: A against B, input by input"),
])
def test_a_version_named_for_its_side_is_said_once(tmp_path: Path, verb: list[str], names: tuple[str, str], said: str) -> None:
    store = str(make_runs(tmp_path / "st", [R("one", stamp(1, 10), rows=HALF), R("two", stamp(2, 10), rows=HALF)]))
    for name, run in zip(names, ("one", "two"), strict=True):
        assert trace(["name", run, name, "--store", store]).code == 0
    ran = trace([verb[0], *names, "--store", store, "--event", "fail", *verb[1:]])
    assert said in ran.out, ran.text


def test_the_tries_to_add_are_said_in_the_words_of_the_page(tmp_path: Path) -> None:
    store = str(make_runs(tmp_path / "st", [R("one", stamp(1, 10), rows=HALF), R("two", stamp(2, 10), rows=HALF)]))
    out = trace(["fix-check", "one", "two", "--store", store, "--event", "fail", "--inputs", "all", "--max-mde", "0.2"]).out
    n = re.search(r"^next: run (\d+) tries per input per version on these 12 inputs, then poisson-trace fix-check on the two new runs$", out, re.M)
    assert n is not None, out
    assert f"- tries: {n.group(1)} per input per version on these 12 inputs would bring the limit to 20 points" in out
    assert "per arm" not in out
    # the other way to the same limit: more inputs, with the tries on each as they are
    assert re.search(r"^- inputs: \d+ inputs like these, each tried as often as now, would do the same$", out, re.M), out
    only_inputs = {"repeats": None, "inputs": 40, "accepts_at": None}
    assert core._fix_check_next(None, argparse.Namespace(), None, None, only_inputs, 12) == (
        "run 40 inputs like these, each tried as often as now, then poisson-trace fix-check on the two new runs")


@pytest.mark.parametrize(("old", "new", "said"), [
    (("ok",) * 2, ("ok",) * 2, "run both versions on at least 3 inputs, with the same number of tries on each, then "),
    (("fail", "fail", "fail"), ("ok", "ok", "ok"), None),
])
def test_fix_check_ends_on_no_help_page(tmp_path: Path, old: tuple[str, ...], new: tuple[str, ...], said: str | None) -> None:
    from poisson_prove.trace import Declaration

    for run, rows in (("one", old), ("two", new)):
        build_store(tmp_path / "st", run, [Row({"case": str(i)}, o, None) for i, o in enumerate(rows)],
                    declared=Declaration(steps=["s"], outcomes=["ok", "fail"], gates=[]))
    out = trace(["fix-check", "one", "two", "--store", str(tmp_path / "st"), "--event", "fail", "--inputs", "all", "--max-mde", "0.2"]).out
    last = out.splitlines()[-1]
    assert last.startswith("next: ") and "--help" not in last, out
    assert said is None or last.startswith(f"next: {said}poisson-trace fix-check"), last


# ---------- compare ----------


def _compared(root: Path, tables: list[tuple[int, int, int, int]], asked: float) -> tuple[str, str]:
    got = compare(store_of(root / "st", tables), "a", "b", ["fail"], asked, "--out", str(root / "b"))
    assert got.code == 0, got.text
    return got.out, (root / "b" / "charts" / "hazard-ratio.svg").read_text(encoding="utf-8")


def test_a_p_too_small_for_a_number_is_said_as_a_bound(tmp_path: Path) -> None:
    out, _ = _compared(tmp_path, [(1000, 1000, 1, 1000)], 1.5)
    assert "e+00" not in out and out.count("p < 1e-300") == 2, out
    assert re.search(r"\| < 1e-300 \| < 1e-300 \|", out), out


def test_a_low_end_under_what_is_printed_is_said_as_such() -> None:
    assert report._and_up(report._thousandths(0.00004)) == "under 0.0001 and up"
    assert report._and_up(report._thousandths(0.263)) == "from 0.263 up"


def _labels(drawn: str, word: str) -> list[tuple[float, str]]:
    found = re.findall(r'<text[^>]* x="([\d.]+)"[^>]*>(' + word + r" [^<]*)<", drawn)
    return [(float(x), text) for x, text in found]


def test_two_limits_near_1_share_one_label(tmp_path: Path) -> None:
    _, drawn = _compared(tmp_path, [(500, 1000, 505, 1000)] * 4, 1.04)
    for word in ("limit", "asked"):
        labels = _labels(drawn, word)
        assert len(labels) == 1 and " and " in labels[0][1], labels
    assert drawn.count('class="thr"') >= 2 and drawn.count('class="asked"') == 2


@pytest.mark.parametrize(("ratio", "said"), [(55_005_000.0, "▲ over 10,000"), (2603.801, "▲ 2603.801"), (0.00002, "▼ under 0.0001")])
def test_a_ratio_past_10_000_is_marked_as_the_answer_says_it(ratio: float, said: str) -> None:
    hazard = {"hazard_ratio": ratio, "hazard_ratio_lo": ratio / 2, "hazard_ratio_hi": ratio * 2, "mde_hazard_ratio": 1.2,
              "max_mde_hr": 1.5}
    assert f">{said}<" in pages.hazard_svg("h", hazard, title="t", standalone=True)


# ---------- the app's home ----------


@pytest.mark.parametrize(("how", "line"), [
    ("known", "poisson-trace fix-check before after --inputs all --max-mde 0.2"),
    ("one moment", "poisson-trace fix-check OLDER NEWER --inputs all --max-mde 0.2")])
def test_the_home_with_two_runs_ready_names_the_command_that_compares_them(tmp_path: Path, how: str, line: str) -> None:
    order._import(tmp_path, ("before", "after"), how)
    (tmp_path / "trace.toml").write_text('version = 1\n\n[store]\npath = "st"\n\n[events]\nfailed = ["missed"]\n', encoding="utf-8")
    rows = [row.rstrip() for row in drive(tmp_path, [], size=(120, 24)).last.rows]
    assert f"  next      {line}" in rows, rows
    # a line longer than the window goes on under itself
    beside = (" order Trace can't tell which of after and before is older: put them in place of OLDER and NEWER, "
              "the older one first. ")
    assert (beside in " ".join(" ".join(rows).split())) is (how == "one moment"), rows


def test_the_home_with_no_failures_named_still_points_at_runs(tmp_path: Path) -> None:
    order._import(tmp_path, ("before", "after"), "known")
    (tmp_path / "trace.toml").write_text('version = 1\n\n[store]\npath = "st"\n', encoding="utf-8")
    assert not any("--help" in row for row in drive(tmp_path, [], size=(120, 24)).last.rows)


def test_the_home_keeps_its_own_line_where_runs_ends_on_no_comparison() -> None:
    for listed in ("poisson-trace where --help", "poisson-trace fix-check --help", "poisson-trace where b"):
        assert _app._home_next("poisson-trace runs", listed, ()) == ("poisson-trace runs", "")
    assert _app._home_next("poisson-trace runs", "poisson-trace fix-check a b", ()) == ("poisson-trace fix-check a b", "")
