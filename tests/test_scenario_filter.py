"""SF.1 to SF.21 and SF.23 to SF.36: ``--scenario NAME`` on ``where`` and ``compare``, and
``scenario=`` in Python (SF.22, the promise of the ``scenario`` keys, is
``test_scenario_filter_promise.py``).

The runs read are the scenario filter fixture's (``tests/fixtures/scenario-filter``, see its
``make.py``), copied in as ``sf`` beside the suite's workspace; ``cs`` and ``tau2`` beside them
when named. Each scenario of ``M`` has a twin run holding exactly ``M``'s rows of it, so a
filtered reading is held whole against the reading of a run that holds only those rows.

**The option**

- SF.1: ``where --help`` and ``compare --help`` list ``--scenario NAME``; ``fix-check``,
  ``changes`` and ``runs`` refuse it as an unknown option; a ``trace.toml`` holding ``scenario``
  is refused as any unknown setting.
- SF.2: without ``--scenario`` no document holds a ``scenario`` key and no settings hold one;
  the lab's two unfiltered calls print byte for byte what main printed.

**The subset**

- SF.3: ``where M --scenario X`` is ``where M-X``, and ``compare M M2 --scenario X`` is
  ``compare M-X M2-X``, once the runs' ids, names and targets and the filter's own words are set
  aside: JSON, ``result.json``, the text and ``report.md``.
- SF.4: the scenarios' tallies, placements and steps add up to the whole run's.
- SF.5: the scenario's tally is Prove's count of its rows (``"infra: "`` with the space).
- SF.6, SF.7: the ``scenario`` key's place and numbers, on ``where`` and ``compare``.

**Matching and names**

- SF.8: exact match, code point for code point.
- SF.9, SF.10: a name the run does not hold: exit 1, the names it holds listed, nothing written.
- SF.11, SF.12: a run with no scenarios, and an imported run: exit 1, each its own sentence.
- SF.13: the order of the checks.
- SF.14, SF.15: the parser's lines: empty, over 80 characters, a control character, twice.

**Events and timings**

- SF.16: an event the run carries and the scenario does not is allowed, with a line saying so.
- SF.17: ``--timings-of`` names are checked against the scenario's conversations.

**compare**

- SF.18: ``compare``'s refusals in their order, and its event notes on the subsets.

**Saving and the check**

- SF.19: settings and ids: unfiltered as main's, filtered with ``scenario`` in its place.
- SF.20: the bundle of a filtered reading: check, ``result.json``, ``report.md``, settings,
  ``table.parquet`` and the compare curves.
- SF.21: ``handover --check`` holds the ``scenario`` object's shape.

**The words**

- SF.23: the report's lines naming the scenario. SF.24: next commands carry ``--scenario``.
- SF.25: a scenario with no traces. SF.26: the API. SF.27: the pages. SF.28: no new exit code,
  the exit tables as main's. SF.29: the ``cs`` scenarios. SF.30: an 80-character name. SF.31: the docs check.
- SF.32: the failure kinds and measures of a filtered ``compare``, and its verdicts join.
- SF.33: the order of the notes and detail lines. SF.34: the terminal app. SF.35: the charts.
- SF.36: ``compare`` of a scenario with no traces on either side.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
from collections.abc import Callable, Mapping, Sequence
from functools import cache
from pathlib import Path
from typing import Any

import pytest
from api_support import STARTS, VERBS_ARGV, api, attempt, cli
from conftest import CS, CS_EVENTS, CS_RECORD, CS_REPLAY, FIXTURES, TAU2_A, TAU2_B
from look_support import REPO
from saved_support import reseal_descriptor
from scenario_filter_support import (
    CHARTS,
    COMPLAINT,
    FIXTURE,
    FLOW1,
    FLOW2,
    FLOW3,
    LAB,
    M_NAMES,
    SAVING,
    TWINS,
    artifact_settings,
    bundled,
    chart_digest,
    chart_path,
    compare_argv,
    details,
    digest,
    doc,
    fresh,
    normalised_json,
    normalised_text,
    pair_of,
    ran,
    read_only,
    result_of,
    scenario_line,
    stored_rows,
    tally,
    where_argv,
)
from test_api_unchanged import run_case
from test_json_promise import public_keys

MAIN_PINS = json.loads((FIXTURE / "main-pins.json").read_text(encoding="utf-8"))

HELP = ("read only the conversations of this scenario: the run's scenario value as Prove stored "
        "it, matched exactly (no default: every conversation)")

#: The configs of ``M``'s rows, as the fixture writes them.
GOLD = {"scenario": COMPLAINT, "tier": "gold"}
SILVER = {"scenario": COMPLAINT, "tier": "silver"}
EASY = {"scenario": FLOW1, "difficulty": 0.2}
TRIP = {"scenario": FLOW3}
#: A placed conversation of each traced scenario of ``M``: (config, replicate).
PLACED = {COMPLAINT: (GOLD, 0), FLOW1: (EASY, 0), FLOW3: (TRIP, 2)}
#: The rows each scenario holds, in ``M`` (19 rows) and ``M2`` (18).
M_ROWS = {COMPLAINT: 6, FLOW1: 6, FLOW2: 3, FLOW3: 4}
M2_ROWS = {COMPLAINT: 5, FLOW1: 6, FLOW2: 3, FLOW3: 4}
M_LISTED = "its scenarios are flow1_seat_change, flow2_cancel, flow3_disrupted_trip and on_time_complaint"

NFC = "café"
NFD = "café"
#: ``N``'s selectable names and the rows each holds.
N_COUNTS = {"on_time_complaint ": 1, 'say "hi"': 2, NFC: 2, "on time complaint": 1, "On_time_complaint": 2,
            NFD: 1, "on_time_complaint": 3}
LINE_BREAK = "line\nbreak"
N_LISTED = ('its scenarios are On_time_complaint, "café", "café", "line\\nbreak", "on time complaint", '
            'on_time_complaint, "on_time_complaint " and "say \\"hi\\""')

CS_SCENARIOS = ("cs-baggage-policy", "cs-cancel-trip", "cs-compensation-claim", "cs-flight-status", "cs-off-topic",
                "cs-rebook-after-delay", "cs-seat-change", "cs-wifi-question")
CS_EV = [w for e in CS_EVENTS for w in ("--event", e)]
TAU2_PILOT = "20260917T140219Z-2b2d"

NOT_A_SCENARIO_OBJECT = "result.json's scenario is not a scenario object"
NOT_A_PAIR = "0123456789abcdef:0"
EMPTY = '"" is not a scenario name; give the name as the run stores it, such as on_time_complaint'
TOO_LONG = "a scenario name is at most 80 characters; this one has 81"
CONTROL = "a scenario name is one line of text with no control character"
NOT_ONE_NAME = "scenario takes one scenario name, as the flag's NAME is read"
APP_CONFIG = 'version = 1\n\n[store]\npath = "sf"\n\n[events]\nfailed = ["unresolved"]\n\n[check]\nmax_mde_hr = 2\n'


# ---------- helpers ----------


def _refused(out: Any, code: int, message: str, following: str) -> None:
    """A refusal as the command prints it: stdout empty, the two lines on stderr."""
    assert (out.code, out.out) == (code, ""), out.text
    assert out.err == f"error: {message}\n  next: {following}\n", out.err


def _first_error(out: Any) -> str:
    return out.err.splitlines()[0] if out.err else ""


def _help_entry(text: str, flag: str) -> str:
    """An option's entry in a help page, its lines joined with single spaces."""
    lines = text.splitlines()
    found = [i for i, line in enumerate(lines) if line.strip() == flag or line.strip().startswith(f"{flag} ")]
    assert found, f"the help lists no {flag}"
    entry = [lines[found[0]].strip()]
    for line in lines[found[0] + 1:]:
        if not line.strip() or line.strip().startswith("-") or not line.startswith(" " * 8):
            break
        entry.append(line.strip())
    return " ".join(" ".join(entry).split())


def _today(work: Path, argv: Sequence[str]) -> tuple[str, str]:
    """The run's word and the whole-run next command, as today's ``--timings-of`` refusal prints
    them for the run ``argv`` reads."""
    out = cli(work, [*argv, "--timings-of", NOT_A_PAIR])
    assert out.code == 1, out.text
    first, second = out.err.splitlines()
    word = first.split(", which is not a conversation of the run ", 1)[1]
    return word, second.removeprefix("  next: ").removesuffix(" --timings --json")


def _missing(value: Any) -> bool:
    return value is None or (isinstance(value, float) and math.isnan(value))


def _counted(rows: Sequence[Mapping[str, Any]]) -> dict[str, int]:
    """Rows counted by Prove's rule: an outcome is with_outcome; else ``timeout`` timed_out,
    ``infra: `` (with the space) infra, anything else other."""
    got = {"rows": len(rows), "with_outcome": 0, "no_outcome": 0, "timed_out": 0, "infra": 0, "other": 0}
    for row in rows:
        if not _missing(row["outcome"]):
            got["with_outcome"] += 1
            continue
        got["no_outcome"] += 1
        error = "" if _missing(row["error"]) else str(row["error"])
        if error == "timeout":
            got["timed_out"] += 1
        elif error.startswith("infra: "):
            got["infra"] += 1
        else:
            got["other"] += 1
    return got


def _flat(value: Any, path: str = "") -> dict[str, int]:
    """A nested mapping of counts as ``{path: count}``, zeros left out."""
    if isinstance(value, Mapping):
        out: dict[str, int] = {}
        for k, v in value.items():
            out.update(_flat(v, f"{path}/{k}"))
        return out
    if isinstance(value, bool) or not isinstance(value, int):
        return {}
    return {path: value} if value else {}


def _summed(parts: Sequence[Mapping[str, int]]) -> dict[str, int]:
    out: dict[str, int] = {}
    for part in parts:
        for k, v in part.items():
            out[k] = out.get(k, 0) + v
    return {k: v for k, v in out.items() if v}


def _report(bundle: Path) -> str:
    return (bundle / "report.md").read_text(encoding="utf-8")


def _section(text: str, heading: str) -> list[str]:
    lines = text.splitlines()
    at = lines.index(heading)
    out = [lines[at]]
    for line in lines[at + 1:]:
        if line.startswith("## "):
            break
        out.append(line)
    return out


def _saved(work: Path, argv: Sequence[str]) -> str:
    """The id ``--save`` saves a verdict under."""
    out = cli(work, [*argv, "--save", "--json"])
    assert out.code == 0, out.text
    return str(json.loads(out.out)["saved"]).rsplit("/", 1)[1]


def _artifact(work: Path, kind: str, ident: str) -> Any:
    return json.loads((work / "sf" / ".poisson" / "artifacts" / kind / ident / "artifact.json").read_text(encoding="utf-8"))


def _snapshot(folder: Path) -> dict[str, str]:
    if not folder.exists():
        return {}
    return {p.relative_to(folder).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(folder.rglob("*")) if p.is_file()}


def _check(bundle: Path) -> Any:
    return cli(bundle.parent, ["handover", "--check", bundle.name])


def _edited(bundle: Path, name: str, change: Callable[[Any], None]) -> Path:
    """A copy of ``bundle`` with its ``result.json`` changed and its descriptor sealed again."""
    copy = bundle.parent / name
    shutil.copytree(bundle, copy)
    result = result_of(copy)
    change(result)
    (copy / "result.json").write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    reseal_descriptor(copy)
    return copy


def _table(bundle: Path) -> tuple[list[str], list[dict[str, Any]]]:
    import pyarrow.parquet as pq

    table = pq.read_table(bundle / "table.parquet")
    rows = [{k: v for k, v in row.items() if k != "artifact_id"} for row in table.to_pylist()]
    return table.column_names, rows


def _commands(lines: Sequence[str]) -> list[str]:
    return [c for line in lines for c in re.findall(r"`(poisson-trace [^`]*)`", line)]


def _texts(svg: str) -> list[str]:
    return re.findall(r"<text[^>]*>([^<]*)</text>", svg)


def _strings(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, Mapping):
        return [s for v in value.values() for s in _strings(v)]
    if isinstance(value, list):
        return [s for v in value for s in _strings(v)]
    return []


def _keys(value: Any) -> list[str]:
    if isinstance(value, Mapping):
        return [*value, *(k for v in value.values() for k in _keys(v))]
    if isinstance(value, list):
        return [k for v in value for k in _keys(v)]
    return []


@cache
def _langsmith() -> Path:
    """The two LangSmith captures imported into a store of their own, once in each process."""
    import atexit
    import tempfile

    root = Path(tempfile.mkdtemp(prefix="scenario-filter-ls-"))
    atexit.register(shutil.rmtree, root, ignore_errors=True)
    work = root / "work"
    work.mkdir()
    shutil.copytree(FIXTURES / "ingest" / "langsmith", work / "ls")
    for run, version in (("old", "baseline"), ("new", "candidate")):
        made = cli(work, ["import", "langsmith", f"ls/api/{version}.runs-v2.json", f"ls/api/{version}.feedback.json",
                          "--store", "lst", "--run", run, "--case-from", "example", "--outcome-from", "feedback:exact",
                          "--cut", "0.5", "--below"])
        assert made.code == 0, made.text
    return work


def _f3b(tmp: Path) -> Path:
    """A copy of the fixture's store holding a JUnit import ``ju`` and a table import ``tb``."""
    work = fresh(tmp)
    for argv in (["import", "junit", "files/humaneval-a.xml", "--store", "sf", "--run", "ju", "--started", STARTS[0]],
                 ["import", "table", "old.csv", "--store", "sf", "--run", "tb", "--case-column", "case",
                  "--outcome-column", "outcome", "--failed", "failed", "--started", STARTS[1]]):
        made = cli(work, argv)
        assert made.code == 0, made.text
    return work


# ---------- SF.1 ----------


@pytest.mark.parametrize("verb", ["where", "compare"])
def test_sf_1_where_and_compare_list_scenario(verb: str) -> None:
    out = ran([verb, "--help"])
    assert out.code == 0, out.text
    assert _help_entry(out.out, "--scenario") == f"--scenario NAME {HELP}"


@pytest.mark.parametrize("verb", ["fix-check", "changes", "runs"])
def test_sf_1_the_other_verbs_refuse_it_as_an_unknown_option(verb: str) -> None:
    out = ran([*VERBS_ARGV[verb], "--scenario", "x"])
    assert (out.code, out.out) == (2, ""), out.text
    assert _first_error(out) == "error: unrecognized arguments: --scenario x", out.err


def test_sf_1_a_config_naming_a_scenario_is_refused_as_an_unknown_setting(tmp_path: Path) -> None:
    work = fresh(tmp_path)
    (work / "t.toml").write_text(f'version = 1\nscenario = "{COMPLAINT}"\n', encoding="utf-8")
    out = cli(work, where_argv("M", "--config", "t.toml"))
    assert (out.code, out.out) == (1, ""), out.text
    assert _first_error(out).startswith('error: t.toml line 2: "scenario" is not a setting; '), out.err


# ---------- SF.2 ----------

UNFILTERED = [k for k in VERBS_ARGV if k.split()[0] in ("where", "compare")]


@pytest.mark.parametrize("case", UNFILTERED)
def test_sf_2_without_scenario_no_workspace_document_holds_the_key(case: str) -> None:
    held = doc(VERBS_ARGV[case])
    assert not [k for k in public_keys(held) if k.startswith("/scenario")]


@pytest.mark.parametrize("argv", [where_argv("M"), where_argv("M", "--timings"), compare_argv("M", "M2"),
                                  compare_argv("M", "M2", "--timings")], ids=["where", "where timings", "compare",
                                                                               "compare timings"])
def test_sf_2_without_scenario_no_fixture_document_or_setting_holds_the_key(tmp_path: Path, argv: list[str]) -> None:
    assert not [k for k in public_keys(doc(argv)) if k.startswith("/scenario")]
    bundle = bundled(fresh(tmp_path), argv)
    assert not [k for k in public_keys(result_of(bundle)) if k.startswith("/scenario")]
    settings = json.loads((bundle / "artifact.json").read_text(encoding="utf-8"))["settings"]
    assert "scenario" not in settings and "scenario" not in settings["from"]


@pytest.mark.parametrize("label", list(LAB))
def test_sf_2_the_lab_s_unfiltered_calls_print_what_main_prints(label: str) -> None:
    work = read_only()
    got = cli(work / "lab", LAB[label])
    assert [got.code, digest(got.out, work), digest(got.err, work)] == MAIN_PINS["lab"][label]


# ---------- SF.3 ----------


def _where_twin(x: str, *extra: str) -> tuple[tuple[list[str], list[tuple[int, str]]], tuple[list[str], list[tuple[int, str]]]]:
    twin, event = TWINS[x]
    return ((where_argv("M", "--scenario", x, *extra, event=event), [(1, "M")]),
            (where_argv(twin, *extra, event=event), [(1, twin)]))


def _compare_twin(x: str, *extra: str) -> tuple[tuple[list[str], list[tuple[int, str]]], tuple[list[str], list[tuple[int, str]]]]:
    twin = TWINS[x][0]
    return ((compare_argv("M", "M2", "--scenario", x, *extra), [(1, "M"), (2, "M2")]),
            (compare_argv(twin, f"M2-{twin.split('-', 1)[1]}", *extra), [(1, twin), (2, f"M2-{twin.split('-', 1)[1]}")]))


def _unoffered(read: Any) -> Any:
    """A reading of ``where`` without the pair it offers to compare. The run and its twin stand in
    one store, so each is offered with another run of it; SF.24 holds what the command carries."""
    if isinstance(read, str):
        return [line for line in read.splitlines()
                if not line.startswith(("- Next: ", "next: ", "Trace can't tell which of "))]
    return {k: [s for s in v if s[0] != "Next"] if k == "summary" else v for k, v in read.items() if k != "next"}


def _held_equal(tmp: Path, x: str, pair: Any, forms: Sequence[str]) -> None:
    """The filtered reading and its twin's, equal once normalised, in each form asked."""
    (filtered, f_runs), (twin, t_runs) = pair
    held = _unoffered if filtered[0] == "where" else lambda read: read
    if "json" in forms:
        assert held(normalised_json(doc(filtered), f_runs, x)) == held(normalised_json(doc(twin), t_runs))
    if "text" in forms:
        f, t = ran(filtered), ran(twin)
        assert (f.code, t.code) == (0, 0), (f.text, t.text)
        assert held(normalised_text(f.out, f_runs, x)) == held(normalised_text(t.out, t_runs))
    if "out" in forms:
        work = fresh(tmp)
        a, b = bundled(work, filtered, "a"), bundled(work, twin, "b")
        assert held(normalised_json(result_of(a), f_runs, x)) == held(normalised_json(result_of(b), t_runs))
        assert held(normalised_text(_report(a), f_runs, x)) == held(normalised_text(_report(b), t_runs))


@pytest.mark.parametrize("by", ["kind", "step"])
@pytest.mark.parametrize("x", [COMPLAINT, FLOW1])
def test_sf_3_where_of_a_scenario_is_where_of_a_run_holding_its_rows(tmp_path: Path, x: str, by: str) -> None:
    _held_equal(tmp_path, x, _where_twin(x, "--by", by), ("json", "text", "out"))


@pytest.mark.parametrize("x", [COMPLAINT, FLOW1])
def test_sf_3_with_timings(x: str) -> None:
    _held_equal(Path(), x, _where_twin(x, "--timings"), ("json", "text"))


@pytest.mark.parametrize("x", [COMPLAINT, FLOW1])
def test_sf_3_with_timings_of_a_placed_pair(x: str) -> None:
    config, replicate = PLACED[x]
    _held_equal(Path(), x, _where_twin(x, "--timings-of", pair_of("M", config, replicate)), ("json", "text"))


def test_sf_3_compare_of_a_scenario_is_compare_of_two_runs_holding_its_rows() -> None:
    _held_equal(Path(), COMPLAINT, _compare_twin(COMPLAINT, "--by", "step"), ("json", "text"))


SLOW_EXTRA = {"plain": (), "at": ("--at", "2", "--at", "4"), "timings": ("--timings",), "timings-of": ("{pair}",),
              "boot": ("--boot", "200", "--seed", "7"), "alpha": ("--alpha", "0.1")}
#: The settings each verb takes: ``where`` has no level, ``compare`` no bootstrap.
WHERE_EXTRA = [label for label in SLOW_EXTRA if label != "alpha"]
COMPARE_EXTRA = [label for label in SLOW_EXTRA if label != "boot"]


def _extra(x: str, label: str) -> tuple[str, ...]:
    if label == "timings-of":
        config, replicate = PLACED[x]
        return ("--timings-of", pair_of("M", config, replicate))
    return SLOW_EXTRA[label]


@pytest.mark.slow
@pytest.mark.parametrize("label", WHERE_EXTRA)
@pytest.mark.parametrize("by", ["kind", "step"])
@pytest.mark.parametrize("x", list(TWINS))
def test_sf_3_every_traced_scenario_every_setting_and_the_bundle(tmp_path: Path, x: str, by: str, label: str) -> None:
    _held_equal(tmp_path, x, _where_twin(x, "--by", by, *_extra(x, label)), ("json", "text", "out"))


@pytest.mark.slow
@pytest.mark.parametrize("label", COMPARE_EXTRA)
@pytest.mark.parametrize("by", ["kind", "step"])
def test_sf_3_compare_every_setting_and_the_bundle(tmp_path: Path, by: str, label: str) -> None:
    _held_equal(tmp_path, COMPLAINT, _compare_twin(COMPLAINT, "--by", by, *_extra(COMPLAINT, label)),
                ("json", "text", "out"))


# ---------- SF.4 ----------


@pytest.mark.parametrize("by", ["kind", "step"])
def test_sf_4_the_scenarios_of_m_add_up_to_the_run(by: str) -> None:
    whole = doc(where_argv("M", "--by", by))
    parts = [doc(where_argv("M", "--scenario", x, "--by", by)) for x in M_NAMES]
    assert _summed([p["run"]["tally"] for p in parts]) == _summed([tally("M")]) == _summed([whole["run"]["tally"]])
    assert _summed([_flat(p["run"]["placement"]) for p in parts]) == _flat(whole["run"]["placement"])
    for k, step in enumerate(whole["steps"]):
        reached = sum(p["steps"][k]["reached"] for p in parts if k < len(p["steps"]))
        assert reached == step["reached"], (k + 1, reached, step["reached"])


def test_sf_4_the_names_of_n_and_its_unselectable_rows_add_up_to_the_run() -> None:
    parts = [doc(where_argv("N", "--scenario", name))["run"]["tally"] for name in N_COUNTS]
    rest = [r for r in stored_rows("N")
            if not (isinstance(r["config"].get("scenario"), str) and r["config"]["scenario"] in N_COUNTS)]
    assert len(rest) == 4  # the line break, the number, the empty name and no scenario
    assert _summed([*parts, _counted(rest)]) == _summed([tally("N")])


@pytest.mark.parametrize("run", [CS_RECORD, CS_REPLAY])
def test_sf_4_the_eight_scenarios_of_a_cs_run_add_up_to_it(run: str) -> None:
    from poisson_prove.store import Store

    argv = ["where", run, "--store", "cs", *CS_EV]
    whole = doc(argv)
    parts = [doc([*argv, "--scenario", s]) for s in CS_SCENARIOS]
    assert _summed([p["run"]["tally"] for p in parts]) == _summed([dict(Store(CS).tally(run).to_dict())])
    assert _summed([_flat(p["run"]["placement"]) for p in parts]) == _flat(whole["run"]["placement"])


# ---------- SF.5 ----------


@pytest.mark.parametrize("x", list(TWINS))
def test_sf_5_the_scenario_s_tally_is_prove_s_tally_of_its_twin(x: str) -> None:
    twin, event = TWINS[x]
    assert doc(where_argv("M", "--scenario", x, event=event))["run"]["tally"] == tally(twin)


def test_sf_5_infra_with_the_space_is_infra_and_without_it_other() -> None:
    got = doc(where_argv("M", "--scenario", FLOW1))["run"]["tally"]
    assert (got["infra"], got["other"]) == (1, 1) == (tally("M-flow1")["infra"], tally("M-flow1")["other"])


# ---------- SF.6, SF.7 ----------


def _held_scenario_key(document: Any, x: str) -> None:
    keys = list(document)
    assert keys[keys.index("run") + 1] == "scenario", keys
    s = document["scenario"]
    assert s["name"] == x
    assert s["rows"] == document["run"]["tally"]["rows"] == M_ROWS[x]
    assert s["run_rows"] == tally("M")["rows"]
    assert s["rows"] <= s["run_rows"]


@pytest.mark.parametrize("x", M_NAMES)
def test_sf_6_the_scenario_key_follows_run_and_counts_the_rows(x: str) -> None:
    _held_scenario_key(doc(where_argv("M", "--scenario", x)), x)


def test_sf_6_result_json_carries_the_same_key(tmp_path: Path) -> None:
    _held_scenario_key(result_of(bundled(fresh(tmp_path), where_argv("M", "--scenario", COMPLAINT))), COMPLAINT)


def test_sf_7_compare_s_scenario_key_follows_runs_with_each_side_s_counts() -> None:
    d = doc(compare_argv("M", "M2", "--scenario", COMPLAINT))
    keys = list(d)
    assert keys[keys.index("runs") + 1] == "scenario", keys
    s = d["scenario"]
    assert s["name"] == COMPLAINT
    for side, run, rows in (("a", "M", M_ROWS), ("b", "M2", M2_ROWS)):
        assert s[side]["rows"] == d["runs"][side]["tally"]["rows"] == rows[COMPLAINT]
        assert s[side]["run_rows"] == tally(run)["rows"]
        assert s[side]["rows"] <= s[side]["run_rows"]


# ---------- SF.8 ----------


@pytest.mark.parametrize("name", list(N_COUNTS), ids=[repr(n) for n in N_COUNTS])
def test_sf_8_a_name_selects_only_its_own_rows(name: str) -> None:
    d = doc(where_argv("N", "--scenario", name))
    own = [r for r in stored_rows("N") if r["config"].get("scenario") == name]
    assert d["scenario"]["rows"] == len(own) == N_COUNTS[name]
    assert d["run"]["tally"] == _counted(own)


@pytest.mark.parametrize("name", ["3", "3.0"])
def test_sf_8_a_number_is_no_name(name: str) -> None:
    """A stored number is no scenario, however its text is written: it is neither matched nor
    listed."""
    _refused(ran(where_argv("N", "--scenario", name)), 1, f"the run N has no scenario {name}; {N_LISTED}",
             "poisson-trace where N --store sf --event unresolved")


# ---------- SF.9 ----------

UNHELD = "on_time_complain"
UNHELD_MESSAGE = f"the run M has no scenario {UNHELD}; {M_LISTED}"


def test_sf_9_a_name_the_run_does_not_hold_is_exit_1() -> None:
    _refused(ran(where_argv("M", "--scenario", UNHELD)), 1, UNHELD_MESSAGE,
             "poisson-trace where M --store sf --event unresolved")


@pytest.mark.parametrize("write", [("--out", "d"), ("--save",), ("--svg", "c.svg")], ids=["out", "save", "svg"])
def test_sf_9_and_nothing_is_written(tmp_path: Path, write: tuple[str, ...]) -> None:
    work = fresh(tmp_path)
    before = _snapshot(work / "sf")
    out = cli(work, where_argv("M", "--scenario", UNHELD, *write))
    assert (out.code, out.out) == (1, ""), out.text
    assert _first_error(out) == f"error: {UNHELD_MESSAGE}", out.err
    assert not (work / "d").exists() and not (work / "c.svg").exists()
    assert _snapshot(work / "sf") == before


# ---------- SF.10 ----------


@pytest.mark.parametrize("run, listed", [
    ("M", M_LISTED),
    ("Q", "its scenarios are s01, s02, s03, s04, s05, s06, s07, s08, s09, s10 and 2 more"),
    ("N", N_LISTED),
    ("M-complaint", "its one scenario is on_time_complaint"),
], ids=["M", "Q", "N", "M-complaint"])
def test_sf_10_the_names_the_run_holds_are_listed(run: str, listed: str) -> None:
    _refused(ran(where_argv(run, "--scenario", "nope")), 1, f"the run {run} has no scenario nope; {listed}",
             f"poisson-trace where {run} --store sf --event unresolved")


# ---------- SF.11 ----------

NO_SCENARIOS = "has no scenarios: none of its conversations was stored with a scenario value, so --scenario has nothing to choose"


@pytest.mark.parametrize("store, run, event", [("tau2", TAU2_A, "unsolved"), ("tau2", TAU2_B, "unsolved"),
                                               ("tau2", TAU2_PILOT, "unsolved"), ("sf", "P", "unsolved"),
                                               ("sf", "P2", "unsolved")],
                         ids=["tau2 a", "tau2 b", "tau2 pilot", "P", "P2"])
def test_sf_11_a_run_with_no_scenario_axis_is_exit_1(store: str, run: str, event: str) -> None:
    argv = ["where", run, "--store", store, "--event", event]
    word, following = _today(read_only(), argv)
    _refused(ran([*argv, "--scenario", "x"]), 1, f"the run {word} {NO_SCENARIOS}", following)


# ---------- SF.12 ----------


def _imported(word: str, tool: str) -> str:
    return (f"the run {word} was imported from {tool}, and an imported run has no scenarios, so --scenario has "
            "nothing to choose")


@pytest.mark.parametrize("argv, tool", [
    (["where", "ja", "--store", "jstore", "--event", "missed"], "junit"),
    (["where", "new", "--store", "tables", "--event", "missed"], "table"),
    (["where", "files/junit-folder", "--event", "met"], "junit"),
], ids=["junit", "table", "folder"])
def test_sf_12_an_imported_run_is_exit_1_naming_its_tool(argv: list[str], tool: str) -> None:
    word, following = _today(read_only(), argv)
    _refused(ran([*argv, "--scenario", "x"]), 1, _imported(word, tool), following)


def test_sf_12_a_langsmith_import_is_exit_1_naming_its_tool() -> None:
    work = _langsmith()
    argv = ["where", "new", "--store", "lst", "--event", "missed"]
    word, following = _today(work, argv)
    _refused(cli(work, [*argv, "--scenario", "x"]), 1, _imported(word, "langsmith"), following)


# ---------- SF.13 ----------


def test_sf_13_a_mistyped_scenario_is_refused_before_a_mistyped_event() -> None:
    out = ran(where_argv("M", "--scenario", "nope", event="nope"))
    assert (out.code, out.out) == (1, ""), out.text
    assert _first_error(out) == f"error: the run M has no scenario nope; {M_LISTED}", out.err


def test_sf_13_and_before_an_unheld_timings_of() -> None:
    out = ran(where_argv("M", "--scenario", "nope", "--timings-of", NOT_A_PAIR))
    assert (out.code, out.out) == (1, ""), out.text
    assert _first_error(out) == f"error: the run M has no scenario nope; {M_LISTED}", out.err


def test_sf_13_an_import_with_an_unknown_name_is_the_import_s_refusal(tmp_path: Path) -> None:
    work = _f3b(tmp_path)
    out = cli(work, ["where", "ju", "--store", "sf", "--event", "missed", "--scenario", "nope"])
    assert (out.code, out.out) == (1, ""), out.text
    assert _first_error(out) == f"error: {_imported('ju', 'junit')}", out.err


def test_sf_13_an_unknown_run_is_today_s_refusal() -> None:
    today = ran(where_argv("nosuch"))
    out = ran(where_argv("nosuch", "--scenario", COMPLAINT))
    assert today.code == 1
    assert (out.code, out.out, out.err) == (today.code, "", today.err)


def test_sf_13_a_missing_verdicts_file_is_refused_before_the_scenario() -> None:
    today = ran(compare_argv("M", "M2", "--verdicts", "missing.jsonl"))
    out = ran(compare_argv("M", "M2", "--scenario", "nope", "--verdicts", "missing.jsonl"))
    assert today.code == 1
    assert (out.code, out.out) == (today.code, ""), out.text
    assert _first_error(out) == _first_error(today), out.err


BOTH_UNTRACED = (f"the scenario {FLOW2} of M and of M2 has no traces, so compare has no step to place their episodes "
                 "on; fix-check compares the runs by their outcomes")


def test_sf_13_an_untraced_scenario_is_refused_before_a_mistyped_event() -> None:
    out = ran(compare_argv("M", "M2", "--scenario", FLOW2, event="nope"))
    assert (out.code, out.out) == (1, ""), out.text
    assert _first_error(out) == f"error: {BOTH_UNTRACED}", out.err


# ---------- SF.14 ----------


@pytest.mark.parametrize("verb", ["where", "compare"])
@pytest.mark.parametrize("name, sentence", [("", EMPTY), ("x" * 81, TOO_LONG), ("a\nb", CONTROL), ("a\x07b", CONTROL)],
                         ids=["empty", "81", "line break", "bell"])
def test_sf_14_the_parser_refuses_a_name_no_run_can_hold(verb: str, name: str, sentence: str) -> None:
    argv = where_argv("M", "--scenario", name) if verb == "where" else compare_argv("M", "M2", "--scenario", name)
    _refused(ran(argv), 2, f"argument --scenario: {sentence}", f"poisson-trace {verb} --help")


@pytest.mark.parametrize("name", ["a\tb", "z" * 80], ids=["tab", "80"])
def test_sf_14_a_tab_and_80_characters_pass_the_parser(name: str) -> None:
    out = ran(where_argv("M", "--scenario", name))
    assert (out.code, out.out) == (1, ""), out.text


def test_sf_14_a_held_80_character_name_is_read_and_a_held_81_is_not() -> None:
    assert ran(where_argv("L", "--scenario", "l" * 80)).code == 0
    out = ran(where_argv("L", "--scenario", "m" * 81))
    assert (out.code, _first_error(out)) == (2, f"error: argument --scenario: {TOO_LONG}"), out.text


# ---------- SF.15 ----------


@pytest.mark.parametrize("verb", ["where", "compare"])
@pytest.mark.parametrize("second", ["a", "b"])
def test_sf_15_scenario_given_twice_is_exit_2(verb: str, second: str) -> None:
    words = ["--scenario", "a", "--scenario", second]
    argv = where_argv("M", *words) if verb == "where" else compare_argv("M", "M2", *words)
    _refused(ran(argv), 2, f"argument --scenario: given twice; {verb} reads one scenario at a time",
             f"poisson-trace {verb} --help")


# ---------- SF.16 ----------


def _missing_event(x: str, events: str) -> str:
    return f"the scenario {x} carries no {events}; the run's other conversations do"


@pytest.mark.parametrize("events, words", [
    (["unresolved", "gave_up"], "outcome unresolved"),
    (["unresolved", "escalated"], "outcomes escalated and unresolved"),
], ids=["one", "two"])
def test_sf_16_an_event_the_scenario_lacks_is_allowed_and_said(tmp_path: Path, events: list[str], words: str) -> None:
    argv = ["where", "M", "--store", "sf", *(w for e in events for w in ("--event", e)), "--scenario", FLOW3]
    lines = [scenario_line(FLOW3, 4, 19), _missing_event(FLOW3, words)]
    out = ran(argv)
    assert out.code == 0, out.text
    assert details(out.out)[:2] == [f"  {line}" for line in lines]
    assert result_of(bundled(fresh(tmp_path), argv))["note"][:2] == lines
    printed = json.dumps(doc(argv), ensure_ascii=False)
    assert all(line not in printed for line in lines)


def test_sf_16_an_event_no_row_of_the_run_carries_is_today_s_refusal() -> None:
    out = ran(where_argv("M", "--scenario", FLOW3, event="nope"))
    assert (out.code, out.out) == (1, ""), out.text
    assert _first_error(out) == ("error: unknown event nope; the run carries the outcomes: escalated, gave_up, "
                                 "resolved, unresolved"), out.err


# ---------- SF.17 ----------


def test_sf_17_a_pair_of_another_scenario_is_refused() -> None:
    pair = pair_of("M", EASY, 0)
    _refused(ran(where_argv("M", "--scenario", COMPLAINT, "--timings-of", pair)), 1,
             f"--timings-of names {pair}, which is not a conversation of the scenario {COMPLAINT} of the run M",
             f"poisson-trace where M --store sf --event unresolved --scenario {COMPLAINT} --timings --json")


def test_sf_17_a_held_pair_not_placed_is_not_listed_with_its_word() -> None:
    pair = pair_of("M", SILVER, 1)
    timings = doc(where_argv("M", "--scenario", COMPLAINT, "--timings-of", pair))["timings"]
    h, r = pair.split(":")
    assert {"config_hash": h, "replicate_index": int(r), "why": "no leaf span"} in timings["not_listed"]


def test_sf_17_on_compare_a_pair_only_a_holds_is_not_in_b_s_run() -> None:
    pair = pair_of("M", SILVER, 2)
    timings = doc(compare_argv("M", "M2", "--scenario", COMPLAINT, "--timings-of", pair))["timings"]
    h, r = pair.split(":")
    assert {"config_hash": h, "replicate_index": int(r), "why": "not in the run"} in timings["b"]["not_listed"]
    assert timings["a"]["listed"] == 1


# ---------- SF.18 ----------


def _next_compare(a: str, b: str, event: str = "unresolved") -> str:
    return f"poisson-trace compare {a} {b} --store sf --event {event} --max-mde-hr 2"


@pytest.mark.parametrize("a, b, name, message", [
    ("M", "R", COMPLAINT, f"the run R has no scenario {COMPLAINT}, which M has; R's scenarios are flow1_seat_change, "
                          "flow2_cancel and flow3_disrupted_trip"),
    ("R", "M", COMPLAINT, f"the run R has no scenario {COMPLAINT}, which M has; R's scenarios are flow1_seat_change, "
                          "flow2_cancel and flow3_disrupted_trip"),
    ("M", "R", "nope", f"the runs M and R have no scenario nope; their scenarios are {M_LISTED.split(' are ', 1)[1]}"),
    ("M", "P", COMPLAINT, f"the run P {NO_SCENARIOS}"),
    ("P", "P2", "x", "the runs P and P2 have no scenarios: none of their conversations was stored with a scenario "
                     "value, so --scenario has nothing to choose"),
], ids=["one side", "one side, a lacking", "neither", "no scenarios before one side", "both no scenarios"])
def test_sf_18_compare_s_refusals_in_their_order(a: str, b: str, name: str, message: str) -> None:
    _refused(ran(compare_argv(a, b, "--scenario", name)), 1, message, _next_compare(a, b))


@pytest.mark.parametrize("a, b, message", [
    ("ju", "tb", "the runs ju and tb were imported from junit and table, and an imported run has no scenarios, so "
                 "--scenario has nothing to choose"),
    ("ju", "M", _imported("ju", "junit")),
    ("M", "ju", _imported("ju", "junit")),
    ("ju", "P", _imported("ju", "junit")),
], ids=["two tools", "import and M", "M and import", "import and P"])
def test_sf_18_an_import_on_either_side_is_refused_first(tmp_path: Path, a: str, b: str, message: str) -> None:
    work = _f3b(tmp_path)
    _refused(cli(work, compare_argv(a, b, "--scenario", COMPLAINT, event="missed")), 1, message,
             _next_compare(a, b, "missed"))


def test_sf_18_the_event_notes_are_the_subsets() -> None:
    out = ran(compare_argv("M", "M2", "--scenario", COMPLAINT, "--event", "escalated"))
    assert out.code == 0, out.text
    assert "- event escalated: carried by A only" in out.out.splitlines()


# ---------- SF.19 ----------


@pytest.mark.parametrize("label", SAVING)
def test_sf_19_unfiltered_settings_are_main_s(tmp_path: Path, label: str) -> None:
    _got, work = run_case(tmp_path, label)
    settings = artifact_settings(work)
    assert settings == MAIN_PINS["settings"][label]
    assert all("scenario" not in s for s in settings.values())


def test_sf_19_one_id_per_scenario_none_the_whole_run_s(tmp_path: Path) -> None:
    work = fresh(tmp_path)
    ids = [_saved(work, where_argv("M", "--scenario", x)) for x in M_NAMES]
    whole = _saved(work, where_argv("M"))
    assert len(set(ids)) == len(ids) and whole not in ids


def test_sf_19_the_order_options_are_typed_in_leaves_the_id(tmp_path: Path) -> None:
    one = _saved(fresh(tmp_path / "a"), ["where", "M", "--scenario", COMPLAINT, "--store", "sf", "--event", "unresolved"])
    two = _saved(fresh(tmp_path / "b"), ["where", "M", "--event", "unresolved", "--store", "sf", "--scenario", COMPLAINT])
    assert one == two


@pytest.mark.parametrize("verb, after", [("where", "seed"), ("compare", "verdicts")])
def test_sf_19_the_setting_s_place_and_where_it_came_from(tmp_path: Path, verb: str, after: str) -> None:
    work = fresh(tmp_path)
    if verb == "where":
        argv = where_argv("M", "--timings")
    else:
        argv = compare_argv("M", "M2", "--timings", "--verdicts", "verdicts.jsonl")
    plain = _artifact(work, verb, _saved(work, argv))["settings"]
    filtered = _artifact(work, verb, _saved(work, [*argv, "--scenario", COMPLAINT]))["settings"]
    keys = list(plain)
    keys.insert(keys.index(after) + 1, "scenario")
    assert list(filtered) == keys
    assert keys.index("scenario") < keys.index("timings")
    assert filtered["scenario"] == COMPLAINT
    assert filtered["from"]["scenario"] == "flag"
    assert {k: v for k, v in filtered["from"].items() if k != "scenario"} == plain["from"]
    assert {k: v for k, v in filtered.items() if k not in ("scenario", "from")} == {
        k: v for k, v in plain.items() if k != "from"}


# ---------- SF.20 ----------


@pytest.mark.parametrize("verb", ["where", "compare"])
def test_sf_20_a_filtered_bundle(tmp_path: Path, verb: str) -> None:
    work = fresh(tmp_path)
    if verb == "where":
        plain, twin = where_argv("M"), where_argv("M-complaint")
        runs, twin_runs = [(1, "M")], [(1, "M-complaint")]
        lines = [f"- scenario: {COMPLAINT} · 6 of the run's 19 rows"]
        h1 = f"# Poisson Trace · where runs die · M · scenario {COMPLAINT}"
        said = scenario_line(COMPLAINT, 6, 19)
    else:
        plain, twin = compare_argv("M", "M2"), compare_argv("M-complaint", "M2-complaint")
        runs, twin_runs = [(1, "M"), (2, "M2")], [(1, "M-complaint"), (2, "M2-complaint")]
        lines = [f"- scenario (A): {COMPLAINT} · 6 of the run's 19 rows",
                 f"- scenario (B): {COMPLAINT} · 5 of the run's 18 rows"]
        h1 = f"# Poisson Trace · compare · M (before) and M2 (after) · scenario {COMPLAINT}"
        said = f"reads the scenario {COMPLAINT} only: 6 of A's 19 rows and 5 of B's 18 rows"
    bundle = bundled(work, [*plain, "--scenario", COMPLAINT], "b")
    check = _check(bundle)
    assert check.code == 0, check.text
    assert result_of(bundle)["scenario"]["name"] == COMPLAINT
    report = _report(bundle).splitlines()
    assert report[1] == f"  {said}"
    assert h1 in report and all(line in report for line in lines)
    settings = json.loads((bundle / "artifact.json").read_text(encoding="utf-8"))["settings"]
    assert settings["scenario"] == COMPLAINT
    columns, rows = _table(bundle)
    plain_columns, _ = _table(bundled(work, plain, "p"))
    twin_columns, twin_rows = _table(bundled(work, twin, "t"))
    assert columns == plain_columns == twin_columns
    assert normalised_json(rows, runs) == normalised_json(twin_rows, twin_runs)


def test_sf_20_compare_s_bundled_curves_are_the_scenario_s(tmp_path: Path) -> None:
    bundle = bundled(fresh(tmp_path), compare_argv("M", "M2", "--scenario", COMPLAINT))
    curves = json.loads((bundle / "charts" / "curves.json").read_text(encoding="utf-8"))
    by_arm = {r["arm"]: r["curve"] for r in curves["runs"]}
    assert by_arm["a"] == doc(where_argv("M", "--scenario", COMPLAINT))["curve"]
    assert by_arm["b"] == doc(where_argv("M2", "--scenario", COMPLAINT))["curve"]


# ---------- SF.21 ----------


@pytest.fixture
def where_bundle(tmp_path: Path) -> Path:
    return bundled(fresh(tmp_path), where_argv("M", "--scenario", COMPLAINT), "w")


def _set(path: Sequence[str], value: Any) -> Callable[[Any], None]:
    def change(result: Any) -> None:
        held = result
        for key in path[:-1]:
            held = held[key]
        held[path[-1]] = value

    return change


def _drop(path: Sequence[str]) -> Callable[[Any], None]:
    def change(result: Any) -> None:
        held = result
        for key in path[:-1]:
            held = held[key]
        del held[path[-1]]

    return change


@pytest.mark.parametrize("change", [
    _set(["scenario"], COMPLAINT), _drop(["scenario", "rows"]), _set(["scenario", "rows"], "120"),
    _set(["scenario", "rows"], True), _set(["scenario", "rows"], -1), _set(["scenario", "name"], ""),
    _set(["scenario", "run_rows"], 1.5),
], ids=["a string", "no rows", "rows as text", "rows true", "rows -1", "an empty name", "run_rows not whole"])
def test_sf_21_a_scenario_that_is_not_the_object_fails_the_check(where_bundle: Path, change: Any) -> None:
    edited = _edited(where_bundle, "edited", change)
    out = _check(edited)
    assert out.code == 4, out.text
    assert out.out.splitlines()[0] == f"not valid  {NOT_A_SCENARIO_OBJECT}", out.out


@pytest.mark.parametrize("change", [_set(["scenario", "added"], "x"), _set(["scenario", "rows"], 0)],
                         ids=["an added key", "rows 0"])
def test_sf_21_an_added_key_and_rows_0_pass(where_bundle: Path, change: Any) -> None:
    out = _check(_edited(where_bundle, "edited", change))
    assert out.code == 0, out.text


def test_sf_21_a_bundle_without_the_key_passes(tmp_path: Path) -> None:
    out = _check(bundled(fresh(tmp_path), where_argv("M"), "w"))
    assert out.code == 0, out.text


@pytest.mark.parametrize("change", [_drop(["scenario", "a", "rows"]), _set(["scenario", "b", "rows"], True),
                                    _drop(["scenario", "b"])], ids=["a without rows", "b rows true", "no b"])
def test_sf_21_compare_s_two_sides_are_held(tmp_path: Path, change: Any) -> None:
    bundle = bundled(fresh(tmp_path), compare_argv("M", "M2", "--scenario", COMPLAINT), "c")
    out = _check(_edited(bundle, "edited", change))
    assert out.code == 4, out.text
    assert out.out.splitlines()[0] == f"not valid  {NOT_A_SCENARIO_OBJECT}", out.out


# ---------- SF.23 ----------


def test_sf_23_where_s_lines_naming_the_scenario() -> None:
    out = ran(where_argv("M", "--scenario", COMPLAINT))
    assert out.code == 0, out.text
    lines = out.out.splitlines()
    assert details(out.out)[0] == f"  {scenario_line(COMPLAINT, 6, 19)}"
    assert f"# Poisson Trace · where runs die · M · scenario {COMPLAINT}" in lines
    run = next(i for i, line in enumerate(lines) if line.startswith("- run: M "))
    assert lines[run + 1] == f"- scenario: {COMPLAINT} · 6 of the run's 19 rows"
    assert any(line.startswith("- the scenario's tally: rows 6 · ") for line in lines)
    assert not any(line.startswith("- Prove's tally: ") for line in lines)


def test_sf_23_compare_s_lines_naming_the_scenario() -> None:
    out = ran(compare_argv("M", "M2", "--scenario", COMPLAINT))
    assert out.code == 0, out.text
    lines = out.out.splitlines()
    assert details(out.out)[0] == f"  reads the scenario {COMPLAINT} only: 6 of A's 19 rows and 5 of B's 18 rows"
    assert f"# Poisson Trace · compare · M (before) and M2 (after) · scenario {COMPLAINT}" in lines
    for side, run, said in (("A", "M", "6 of the run's 19 rows"), ("B", "M2", "5 of the run's 18 rows")):
        at = next(i for i, line in enumerate(lines) if line.startswith(f"- run: {run} ("))
        assert lines[at + 1] == f"- scenario ({side}): {COMPLAINT} · {said}"
    assert sum(line.startswith("- the scenario's tally: ") for line in lines) == 2


# ---------- SF.24 ----------


def _carries(commands: Sequence[str], option: str) -> None:
    for command in commands:
        words = command.split()
        if words[1] in ("where", "compare") and len(words) > 2:
            assert option in command, command
        if words[1] == "fix-check":
            assert "--scenario" not in command, command


@pytest.mark.parametrize("argv, option", [
    (where_argv("M", "--scenario", COMPLAINT), f" --scenario {COMPLAINT}"),
    (where_argv("N", "--scenario", "on time complaint"), ' --scenario "on time complaint"'),
    (compare_argv("M", "M2", "--scenario", COMPLAINT), f" --scenario {COMPLAINT}"),
], ids=["where", "where quoted", "compare"])
def test_sf_24_next_commands_carry_the_scenario(tmp_path: Path, argv: list[str], option: str) -> None:
    result = result_of(bundled(fresh(tmp_path), argv))
    summary = [value for _label, value in result["summary"]]
    commands = [*_commands(summary), result["next"]]
    if argv[0] == "where":
        # compare on the fixture's runs offers fix-check alone, which carries none
        assert any(c.split()[1] in ("where", "compare") and option in c for c in commands), commands
    _carries(commands, option)
    out = ran(argv)
    _carries([*_commands(out.out.splitlines()), out.out.splitlines()[-1].removeprefix("next: ")], option)


# ---------- SF.25 ----------

UNTRACED_NOTE = (f"This run has no traces in the scenario {FLOW2}, so there is no step to place it on; fix-check and "
                 "changes read the whole run.")


def test_sf_25_a_scenario_with_no_traces() -> None:
    d = doc(where_argv("M", "--scenario", FLOW2))
    assert d["steps"] == [] and d["curve"] == [] and d["note"] == UNTRACED_NOTE
    out = ran(where_argv("M", "--scenario", FLOW2))
    assert out.code == 0, out.text
    lines = out.out.splitlines()
    assert lines[0] == f"ok  this run has no traces in the scenario {FLOW2}, so there is no step to place its failures on"
    assert (f"- Answer: Nothing to place. This run has no traces in the scenario {FLOW2} (it was stored without "
            "traces), so its tries carry no steps.") in lines


def test_sf_25_svg_is_refused(tmp_path: Path) -> None:
    work = fresh(tmp_path)
    out = cli(work, where_argv("M", "--scenario", FLOW2, "--svg", "c.svg"))
    assert (out.code, out.out) == (1, ""), out.text
    assert _first_error(out) == (f"error: M has no traces in the scenario {FLOW2}, so there is no curve for --svg to "
                                 "draw; fix-check and changes read the whole run"), out.err
    assert not (work / "c.svg").exists()


# ---------- SF.26 ----------


def _api_where(**kw: Any) -> Any:
    return lambda: api().where("sf", "M", event=["unresolved"], **kw)


def _api_compare(**kw: Any) -> Any:
    return lambda: api().compare("sf", "M", "M2", event=["unresolved"], max_mde_hr=2, **kw)


def test_sf_26_the_api_is_the_command() -> None:
    work = read_only()
    got = attempt(_api_where(scenario=COMPLAINT), work).result
    assert got.to_json() == ran(where_argv("M", "--scenario", COMPLAINT, "--json")).out
    assert got.scenario == {"name": COMPLAINT, "rows": 6, "run_rows": 19}
    got = attempt(_api_compare(scenario=COMPLAINT), work).result
    assert got.to_json() == ran(compare_argv("M", "M2", "--scenario", COMPLAINT, "--json")).out
    assert got.scenario["name"] == COMPLAINT


@pytest.mark.parametrize("verb", ["where", "compare"])
def test_sf_26_none_is_the_call_without_it(verb: str) -> None:
    call = _api_where if verb == "where" else _api_compare
    work = read_only()
    without = attempt(call(), work).result
    assert attempt(call(scenario=None), work).result.to_json() == without.to_json()
    assert without.scenario is None


@pytest.mark.parametrize("verb", ["where", "compare"])
@pytest.mark.parametrize("value, sentence", [("", EMPTY), (3, NOT_ONE_NAME), (["a"], NOT_ONE_NAME),
                                             (("a",), NOT_ONE_NAME), ("x" * 81, TOO_LONG)],
                         ids=["empty", "a number", "a list", "a tuple", "81"])
def test_sf_26_a_value_the_flag_refuses_is_a_value_error(verb: str, value: Any, sentence: str) -> None:
    call = _api_where if verb == "where" else _api_compare
    with pytest.raises(ValueError) as caught:
        attempt(call(scenario=value), read_only())
    said = str(caught.value)
    assert said == sentence if sentence == NOT_ONE_NAME else said.endswith(sentence), said


@pytest.mark.parametrize("verb", ["where", "compare"])
def test_sf_26_a_name_not_held_is_a_refusal_with_exit_1(verb: str) -> None:
    call = _api_where if verb == "where" else _api_compare
    got = attempt(call(scenario="nope"), read_only()).refusal
    out = ran(where_argv("M", "--scenario", "nope") if verb == "where" else compare_argv("M", "M2", "--scenario", "nope"))
    assert got is not None and got.exit_code == 1
    message, following = out.err.splitlines()
    assert got.message == message.removeprefix("error: ")
    assert got.next == (following.removeprefix("  next: "),)


# ---------- SF.27 ----------


def test_sf_27_the_pages_link_the_whole_run_s_where_and_name_the_scenario(tmp_path: Path) -> None:
    from pages_support import pages_of, read_file, ui

    work = fresh(tmp_path)
    whole = _saved(work, where_argv("M"))
    filtered = _saved(work, where_argv("M", "--scenario", COMPLAINT))
    for ident, at in ((whole, "2026-12-07T10:00:00Z"), (filtered, "2026-12-07T11:00:00Z")):
        path = work / "sf" / ".poisson" / "artifacts" / "where" / ident / "artifact.json"
        held = json.loads(path.read_text(encoding="utf-8"))
        held["created_at"] = at
        path.write_text(json.dumps(held, indent=2) + "\n", encoding="utf-8")
    assert ui(work, "--store", "sf").code == 0
    page = read_file(pages_of(work / "sf") / "index.html")
    links = [e.attrs.get("href") for e in page.elements if e.tag == "a" and e.text == "M"]
    assert f"where/{whole}.html" in links and f"where/{filtered}.html" not in links
    rows = [b for b, t in zip(page.blocks, page.block_tags, strict=True) if t == "tr"]
    assert any(r.startswith(f"where | M · scenario {COMPLAINT} | ") and filtered[:12] in r for r in rows), rows
    assert any(r.startswith("where | M | ") and whole[:12] in r for r in rows), rows


# ---------- SF.28 ----------

#: The rows of the "Exit codes" tables of docs/cli-look.md and docs/commands.md, as main has them;
#: cli-look.md's are the shared copy's, whose refusal row says a refusal may write its own records.
MAIN_EXIT_ROWS = {
    "docs/cli-look.md": [
        '| 0 | done: the result is printed, whatever it says |',
        '| 1 | refused: nothing was spent; a refusal may write its own records |',
        '| 2 | the command line is wrong (usage) |',
        '| 3 | stopped or failed after work started, or an unexpected failure; what was kept is printed |',
        '| 4 | a check you asked for did not pass |',
        '| 130 | interrupted |',
    ],
    "docs/commands.md": [
        '| `0` | the result is printed, whatever it says; *too small to tell* is a result |',
        '| `1` | refused; nothing was written |',
        '| `2` | the command line is wrong |',
        '| `3` | a failure after work started, or an unexpected failure |',
        '| `4` | a check you asked for did not pass: `doctor` not ready, `handover --check` not whole |',
        '| `130` | stopped with Ctrl-C |',
    ],
}


def _exit_rows(path: Path) -> list[str]:
    """The rows of a page's "Exit codes" table."""
    table = path.read_text(encoding="utf-8").split("## Exit codes", 1)[1].split("\n## ", 1)[0]
    return [line for line in table.splitlines() if line.startswith("| ") and not line.startswith("| code ")]


def test_sf_28_the_exit_tables_are_main_s() -> None:
    """The scenario refusals take the refusal's code, 1: no row is added to either table."""
    for page, rows in MAIN_EXIT_ROWS.items():
        assert _exit_rows(REPO / page) == rows, page


def test_sf_28_no_code_is_added() -> None:
    from look_support import EXIT_CODES

    assert set(EXIT_CODES) == {0, 1, 2, 3, 4, 130}
    out = ran(where_argv("M", "--scenario", "nope"))
    assert out.code == 1, out.text


# ---------- SF.29 ----------


@pytest.mark.parametrize("scenario", CS_SCENARIOS)
@pytest.mark.parametrize("run", [CS_RECORD, CS_REPLAY], ids=["record", "replay"])
def test_sf_29_every_cs_scenario_is_read(run: str, scenario: str) -> None:
    out = ran(["where", run, "--store", "cs", *CS_EV, "--scenario", scenario])
    assert out.code == 0, out.text


# ---------- SF.30 ----------


@pytest.mark.parametrize("verb", ["where", "compare"])
def test_sf_30_an_80_character_name_bundles_whole(tmp_path: Path, verb: str) -> None:
    name = "l" * 80
    argv = where_argv("L", "--scenario", name) if verb == "where" else compare_argv("L", "L2", "--scenario", name)
    bundle = bundled(fresh(tmp_path), argv)
    out = _check(bundle)
    assert out.code == 0, out.text
    result = result_of(bundle)
    assert max(len(s) for s in _strings(result)) <= 400
    for document in (result, json.loads((bundle / "artifact.json").read_text(encoding="utf-8"))):
        assert name not in _keys(document)


# ---------- SF.31 ----------


#: The pages the option is written on.
PAGES = ("docs/commands.md", "docs/cli-look.md", "docs/handover.md", "docs/python.md", "docs/app.md")


def _docs_check(*pages: str) -> None:
    """``tools/docs_check.py`` over ``pages`` (every page when none), with this interpreter's
    ``poisson-trace`` first on ``PATH``."""
    env = {**os.environ, "PATH": f"{Path(sys.executable).parent}{os.pathsep}{os.environ.get('PATH', '')}"}
    env.pop("CI", None)
    done = subprocess.run([sys.executable, "tools/docs_check.py", *pages], cwd=REPO, capture_output=True, text=True,
                          env=env)
    assert done.returncode == 0, done.stdout + done.stderr


def test_sf_31_the_docs_check_passes_on_the_pages_the_option_is_written_on() -> None:
    _docs_check(*PAGES)


@pytest.mark.slow
def test_sf_31_the_docs_check_passes_on_every_page() -> None:
    _docs_check()


@pytest.mark.parametrize("verb", ["where", "compare"])
def test_sf_31_the_help_blocks_carry_scenario(verb: str) -> None:
    text = (REPO / "docs" / "commands.md").read_text(encoding="utf-8")
    live = ran([verb, "--help"]).out
    assert "--scenario NAME" in live
    assert live.strip() in text


# ---------- SF.32 ----------


@pytest.mark.parametrize("verdicts", [False, True], ids=["plain", "verdicts"])
def test_sf_32_failure_kinds_and_measures_are_the_scenario_s(tmp_path: Path, verdicts: bool) -> None:
    extra = ("--verdicts", "verdicts.jsonl") if verdicts else ()
    (filtered, f_runs), (twin, t_runs) = _compare_twin(COMPLAINT, *extra)
    one, two = doc(filtered), doc(twin)
    assert normalised_json(one["failure_taxonomy_diff"], f_runs, COMPLAINT) == normalised_json(
        two["failure_taxonomy_diff"], t_runs)
    work = fresh(tmp_path)
    a, b = result_of(bundled(work, filtered, "a")), result_of(bundled(work, twin, "b"))
    for key in ("failure_taxonomy_diff", "continuous_measures"):
        assert normalised_json(a[key], f_runs, COMPLAINT) == normalised_json(b[key], t_runs), key
    heading = "## Failures by kind"
    assert normalised_text("\n".join(_section(_report(work / "a"), heading)), f_runs, COMPLAINT) == normalised_text(
        "\n".join(_section(_report(work / "b"), heading)), t_runs)
    if verdicts:
        assert one["verdicts"] == doc(compare_argv("M", "M2", *extra))["verdicts"]


# ---------- SF.33 ----------


def test_sf_33_the_scenario_line_comes_first(tmp_path: Path) -> None:
    work = fresh(tmp_path)
    bundle = bundled(work, where_argv("M", "--scenario", FLOW2), "w")
    said = scenario_line(FLOW2, 3, 19)
    assert result_of(bundle)["note"][:2] == [said, UNTRACED_NOTE]
    report = _report(bundle).splitlines()
    assert report[0].startswith("ok  ") and report[1] == f"  {said}"
    bundle = bundled(work, compare_argv("M", "M2", "--scenario", COMPLAINT, "--verdicts", "verdicts.jsonl"), "c")
    report = _report(bundle).splitlines()
    said = f"  reads the scenario {COMPLAINT} only: 6 of A's 19 rows and 5 of B's 18 rows"
    join = next(i for i, line in enumerate(report) if line.startswith("  verdicts  "))
    assert report.index(said) < join


# ---------- SF.34 ----------


@pytest.fixture
def app_work(tmp_path: Path) -> tuple[Path, dict[str, str | None]]:
    """A copy of the fixture with a trace.toml naming it, three verdicts saved (a filtered
    where and compare, an unfiltered where) and a filtered where of the untraced scenario."""
    work = fresh(tmp_path)
    (work / "trace.toml").write_text(APP_CONFIG, encoding="utf-8")
    saved = {
        _saved(work, where_argv("M", "--scenario", COMPLAINT)): COMPLAINT,
        _saved(work, compare_argv("M", "M2", "--scenario", COMPLAINT)): COMPLAINT,
        _saved(work, where_argv("M")): None,
        _saved(work, where_argv("M", "--scenario", FLOW2)): FLOW2,
    }
    return work, saved


def _row_of(lines: Sequence[str], ident: str) -> int:
    (at,) = [i for i, line in enumerate(lines) if ident[:12] in line]
    return at


def test_sf_34_the_rows_name_their_scenario(app_work: tuple[Path, dict[str, str | None]]) -> None:
    from app_support import drive

    work, saved = app_work
    for keys in (["<snap>"], ["r", "<snap>"]):
        g = drive(work, keys, size=(160, 50)).grids[0]
        for ident, scenario in saved.items():
            line = g.body[_row_of(g.body, ident)]
            assert (f" · scenario {scenario}" in line) is (scenario is not None), line


@pytest.mark.parametrize("which", ["where", "compare", "unfiltered"])
def test_sf_34_enter_works_the_verdict_out_as_it_was_read(app_work: tuple[Path, dict[str, str | None]],
                                                          which: str) -> None:
    from app_support import drive

    work, saved = app_work
    ident = list(saved)[["where", "compare", "unfiltered"].index(which)]
    home = drive(work, ["<snap>"], size=(160, 50)).grids[0]
    down = _row_of(home.rows, ident) - home.focused()[0]
    s = drive(work, ["down"] * down + ["enter"], size=(160, 50))
    verb = "api.compare" if which == "compare" else "api.where"
    _args, kwargs = s.spy.called(verb)[-1]
    if which == "unfiltered":
        assert "scenario" not in kwargs, kwargs
    else:
        assert kwargs.get("scenario") == COMPLAINT, kwargs
    assert s.last.message == f"saved  {'compare' if which == 'compare' else 'where'} {ident[:12]}"


def test_sf_34_an_untraced_scenario_opens_with_its_note(app_work: tuple[Path, dict[str, str | None]]) -> None:
    from app_support import drive, norm

    work, saved = app_work
    ident = next(i for i, s in saved.items() if s == FLOW2)
    home = drive(work, ["<snap>"], size=(160, 50)).grids[0]
    down = _row_of(home.rows, ident) - home.focused()[0]
    s = drive(work, ["down"] * down + ["enter"], size=(160, 50))
    assert norm(UNTRACED_NOTE) in s.last.body_text(), s.last.text()


def test_sf_34_saved_verdicts_carry_the_scenario(app_work: tuple[Path, dict[str, str | None]]) -> None:
    from poisson_trace import core

    work, saved = app_work
    assert {v.id: v.scenario for v in core.saved_verdicts(work / "sf")} == saved


# ---------- SF.35 ----------


def test_sf_35_the_curve_names_the_scenario(tmp_path: Path) -> None:
    work = fresh(tmp_path)
    line = f"M · scenario {COMPLAINT} · sf-m"
    out = cli(work, where_argv("M", "--scenario", COMPLAINT, "--svg", "c.svg"))
    assert out.code == 0, out.text
    assert line in _texts((work / "c.svg").read_text(encoding="utf-8"))
    ident = _saved(work, where_argv("M", "--scenario", COMPLAINT))
    saved = work / "sf" / ".poisson" / "artifacts" / "where" / ident / "charts" / "curve.svg"
    assert line in _texts(saved.read_text(encoding="utf-8"))
    ident = _saved(work, compare_argv("M", "M2", "--scenario", COMPLAINT))
    curves = work / "sf" / ".poisson" / "artifacts" / "compare" / ident / "charts" / "curves.svg"
    (title,) = re.findall(r'<title id="curves-title">([^<]*)</title>', curves.read_text(encoding="utf-8"))
    assert title.endswith(f" · scenario {COMPLAINT}"), title


@pytest.mark.parametrize("label", list(CHARTS))
def test_sf_35_unfiltered_charts_are_main_s(tmp_path: Path, label: str) -> None:
    argv, written = CHARTS[label]
    work = fresh(tmp_path)
    out = cli(work, argv)
    assert out.code == 0, out.text
    assert chart_digest(chart_path(work, written)) == MAIN_PINS["charts"][label]


# ---------- SF.36 ----------


@pytest.mark.parametrize("write", [(), ("--out", "d"), ("--save",)], ids=["plain", "out", "save"])
def test_sf_36_compare_of_a_scenario_untraced_on_both_sides(tmp_path: Path, write: tuple[str, ...]) -> None:
    work = fresh(tmp_path)
    before = _snapshot(work / "sf")
    _refused(cli(work, compare_argv("M", "M2", "--scenario", FLOW2, *write)), 1, BOTH_UNTRACED,
             "poisson-trace fix-check M M2 --store sf --event unresolved --inputs all")
    assert not (work / "d").exists()
    assert _snapshot(work / "sf") == before
