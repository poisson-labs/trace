"""An event name a run declares is known to it, as a name a row carries is, across the five
commands that take ``--event``: ``where``, ``compare``, ``fix-check``, ``changes`` and ``runs``.

A run declares a name when its manifest's ``declared`` lists it among its ``outcomes``,
``failures`` or ``successes``. A name no row carries and no run declares is refused as before,
with the same text. An imported run declares nothing.

The runs read are ``rf-declared`` (three tries, all ``resolved``) and ``rf-carried`` (three
tries in two scenarios, one ``unresolved``) of ``tests/fixtures/reader-follow-up/store``, both
declaring the failures ``forbidden_action`` and ``unresolved`` and the success ``resolved`` and
no outcomes; the run ``rf-old`` of ``tests/fixtures/reader-follow-up/old-import``; and, where two
runs must share their inputs for a command to answer, a pair built here with Prove's writer under
the same declaration. Every test is in the pull-request lane; none needs a key, the network or
Break installed."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

from conftest import WHERE_KEYS, Row, build_store, roots
from reader_follow_up_support import OLD_IMPORT, OLD_RUN, OTLP, STORE, import_argv

from api_support import Ran, cli, cli_import

DECLARED = "forbidden_action"
CARRIED = "unresolved"
#: names no run here carries or declares
UNKNOWN = ("unresolvd", "nope")
F_RF_OUTCOMES = "app_error, max_turns, resolved, unresolved"
MDE_HR = ("--max-mde-hr", "50")
MDE = ("--inputs", "all", "--max-mde", "0.9")
PAIR_INPUTS = 6
PAIR_FAILED = {(0, 0), (1, 1), (2, 0), (3, 2)}


def _events(*names: str) -> list[str]:
    return [w for name in names for w in ("--event", name)]


def _store(tmp_path: Path) -> Path:
    """A copy of F-RF-store, so nothing a command writes reaches the fixture."""
    shutil.copytree(STORE, tmp_path / "store")
    return tmp_path


def _pair(tmp_path: Path) -> Path:
    """Two runs over the same six inputs, three tries each, every try traced, both declaring what
    ``rf-declared`` declares: ``clean``, every try ``resolved``; ``failing``, four tries
    ``unresolved``. No row carries ``forbidden_action``."""
    from poisson_prove.trace import Declaration

    declared = Declaration(failures=[DECLARED, CARRIED], successes=["resolved"])

    def rows(failed: set[tuple[int, int]]) -> list[Row]:
        return [
            Row({"input": f"i{k}"}, CARRIED if (k, j) in failed else "resolved",
                roots(["agent", "llm", "tool"]), replicate_index=j, seed=100 * k + j, t=3.0)
            for k in range(PAIR_INPUTS) for j in range(3)
        ]

    build_store(tmp_path / "pair", "clean", rows(set()), declared=declared, run_salt="pair")
    build_store(tmp_path / "pair", "failing", rows(PAIR_FAILED), declared=declared, run_salt="pair")
    return tmp_path


def _apart(tmp_path: Path) -> Path:
    """Two runs over the same six inputs that declare different things, so a name is known to one
    run of the call and not the other: ``outcomes`` declares the outcomes ``escalated``,
    ``resolved`` and ``unresolved`` and carries only ``resolved``; ``successes`` declares the
    successes ``resolved`` and ``handed_back`` and carries ``resolved`` and four ``unresolved``,
    which is no word for success."""
    from poisson_prove.trace import Declaration

    def rows(failed: set[tuple[int, int]]) -> list[Row]:
        return [
            Row({"input": f"i{k}"}, CARRIED if (k, j) in failed else "resolved",
                roots(["agent", "llm", "tool"]), replicate_index=j, seed=100 * k + j, t=3.0)
            for k in range(PAIR_INPUTS) for j in range(3)
        ]

    build_store(tmp_path / "apart", "outcomes", rows(set()), run_salt="apart",
                declared=Declaration(outcomes=["escalated", "resolved", CARRIED]))
    build_store(tmp_path / "apart", "successes", rows(PAIR_FAILED), run_salt="apart",
                declared=Declaration(successes=["handed_back", "resolved"]))
    return tmp_path


def _first_error(ran: Ran) -> str:
    return next(line for line in ran.err.splitlines() if line.startswith("error: "))


def _refused_unknown(ran: Ran, names: str, outcomes: str, *, carry: str = "the runs carry") -> None:
    assert (ran.code, ran.out) == (1, ""), ran.text
    assert _first_error(ran) == f"error: unknown event {names}; {carry} the outcomes: {outcomes}", ran.err


def _doc(ran: Ran) -> dict[str, Any]:
    assert ran.code == 0, ran.text
    doc: dict[str, Any] = json.loads(ran.out)
    return doc


# ---------- RF.32: where ----------


def test_rf_32_where_answers_for_a_declared_event_no_try_carries(tmp_path: Path) -> None:
    """``rf-declared`` declares ``unresolved`` and carries only ``resolved``: ``where`` answers
    that none of its tries failed, with the whole ``where/1`` document, as it answers for a
    carried event with no failure."""
    work = _store(tmp_path)
    doc = _doc(cli(work, ["where", "rf-declared", "--store", "store", *_events(CARRIED), "--json"]))
    assert doc["schema"] == "poisson-trace.where/1"
    assert doc["verdict"] == "ok"
    assert doc["sentence"] == "none of 3 tries failed (unresolved)"
    assert doc["events"] == [CARRIED]
    carried = _doc(cli(work, ["where", "rf-carried", "--store", "store", *_events(CARRIED), "--json"]))
    assert list(doc) == list(carried) == [k for k in WHERE_KEYS if k != "declared"]
    text = cli(work, ["where", "rf-declared", "--store", "store", *_events(CARRIED)])
    assert text.code == 0, text.text
    assert text.out.splitlines()[0] == "ok  none of 3 tries failed (unresolved)"


def test_rf_32_where_still_refuses_a_name_neither_declared_nor_carried(tmp_path: Path) -> None:
    work = _store(tmp_path)
    for name in UNKNOWN:
        ran = cli(work, ["where", "rf-declared", "--store", "store", *_events(name)])
        _refused_unknown(ran, name, "resolved", carry="the run carries")
    # beside a declared name, only the unknown one is named
    ran = cli(work, ["where", "rf-declared", "--store", "store", *_events(CARRIED, "unresolvd")])
    _refused_unknown(ran, "unresolvd", "resolved", carry="the run carries")
    ran = cli(work, ["where", "rf-carried", "--store", "store", *_events(DECLARED, "nope")])
    _refused_unknown(ran, "nope", "resolved, unresolved", carry="the run carries")


def test_rf_32_the_scenario_line_names_only_events_another_conversation_carries(tmp_path: Path) -> None:
    """``rf-carried``'s scenario ``returns`` carries no failure; its scenario ``stock`` carries
    ``unresolved``. The line "the run's other conversations do" names ``unresolved`` and never
    ``forbidden_action``, which the run declares and no conversation carries."""
    work = _store(tmp_path)
    ran = cli(work, ["where", "rf-carried", "--store", "store", "--scenario", "returns",
                     *_events(CARRIED, DECLARED)])
    assert ran.code == 0, ran.text
    said = [line.strip() for line in ran.out.splitlines() if "the run's other conversations do" in line]
    assert said == ["the scenario returns carries no outcome unresolved; the run's other conversations do"], ran.out
    assert ran.out.splitlines()[0] == "ok  none of 2 tries failed (forbidden_action or unresolved)"
    # the scenario that carries unresolved has no such line: forbidden_action is not said of it
    ran = cli(work, ["where", "rf-carried", "--store", "store", "--scenario", "stock",
                     *_events(CARRIED, DECLARED)])
    assert ran.code == 0, ran.text
    assert "the run's other conversations do" not in ran.text, ran.text
    assert "carries no outcome forbidden_action" not in ran.text, ran.text
    # a declared event alone, in a scenario: the answer, and no line about the other conversations
    ran = cli(work, ["where", "rf-carried", "--store", "store", "--scenario", "returns", *_events(DECLARED)])
    assert ran.code == 0, ran.text
    assert ran.out.splitlines()[0] == "ok  none of 2 tries failed (forbidden_action)"
    assert "the run's other conversations do" not in ran.text, ran.text


def test_rf_32_where_knows_a_declared_outcome_and_a_declared_success(tmp_path: Path) -> None:
    """A name is declared when it is among the declaration's outcomes, failures or successes: an
    outcome word alone, and a success word alone, are each known."""
    work = _apart(tmp_path)
    for run, name in (("outcomes", "escalated"), ("successes", "handed_back")):
        ran = cli(work, ["where", run, "--store", "apart", *_events(name)])
        assert ran.code == 0, (run, ran.text)
        assert ran.out.splitlines()[0] == f"ok  none of 18 tries failed ({name})", ran.out
    # a name the other run declares is not known to this one
    ran = cli(work, ["where", "outcomes", "--store", "apart", *_events("handed_back")])
    _refused_unknown(ran, "handed_back", "resolved", carry="the run carries")


# ---------- RF.33: compare ----------


def test_rf_33_compare_answers_for_a_declared_event_one_run_carries(tmp_path: Path) -> None:
    """Both runs declare ``unresolved``; only ``failing`` carries it. ``compare`` answers, and
    notes the side that carries it."""
    work = _pair(tmp_path)
    ran = cli(work, ["compare", "clean", "failing", "--store", "pair", *_events(CARRIED), *MDE_HR, "--json"])
    doc = _doc(ran)
    assert doc["schema"] == "poisson-trace.compare/1"
    assert doc["events"] == [CARRIED]
    text = cli(work, ["compare", "clean", "failing", "--store", "pair", *_events(CARRIED), *MDE_HR])
    assert text.code == 0, text.text
    assert "event unresolved: carried by B only" in text.out, text.out
    # with a declared event no run carries beside it, it still answers
    both = cli(work, ["compare", "clean", "failing", "--store", "pair", *_events(CARRIED, DECLARED), *MDE_HR])
    assert both.code == 0, both.text


def test_rf_33_compare_of_a_declared_event_neither_run_carries_is_the_no_death_refusal(tmp_path: Path) -> None:
    refusal = ("error: no death in either run for the events forbidden_action; there is no curve to "
               "compare")
    work = _pair(tmp_path)
    ran = cli(work, ["compare", "clean", "failing", "--store", "pair", *_events(DECLARED), *MDE_HR])
    assert (ran.code, ran.out) == (1, ""), ran.text
    assert _first_error(ran) == refusal, ran.err
    # the same on F-RF-store's two runs
    work = _store(tmp_path)
    ran = cli(work, ["compare", "rf-declared", "rf-carried", "--store", "store", *_events(DECLARED), *MDE_HR])
    assert (ran.code, ran.out) == (1, ""), ran.text
    assert _first_error(ran) == refusal, ran.err


def test_rf_33_compare_refuses_a_name_neither_declared_nor_carried(tmp_path: Path) -> None:
    work = _store(tmp_path)
    for name in UNKNOWN:
        ran = cli(work, ["compare", "rf-declared", "rf-carried", "--store", "store", *_events(name), *MDE_HR])
        _refused_unknown(ran, name, "resolved, unresolved")
    ran = cli(work, ["compare", "rf-declared", "rf-carried", "--store", "store",
                     *_events(DECLARED, "nope"), *MDE_HR])
    _refused_unknown(ran, "nope", "resolved, unresolved")
    work = _pair(tmp_path)
    ran = cli(work, ["compare", "clean", "failing", "--store", "pair", *_events(CARRIED, "nope"), *MDE_HR])
    _refused_unknown(ran, "nope", "resolved, unresolved")


def test_rf_33_compare_knows_a_name_either_run_declares(tmp_path: Path) -> None:
    """A name is refused only when it is known to no run named in the call: declared by B alone,
    or by A alone, it is known."""
    work = _apart(tmp_path)
    for name in ("handed_back", "escalated"):
        ran = cli(work, ["compare", "outcomes", "successes", "--store", "apart", *_events(name), *MDE_HR])
        assert (ran.code, ran.out) == (1, ""), ran.text
        assert _first_error(ran) == (f"error: no death in either run for the events {name}; there is no "
                                     "curve to compare"), ran.err


# ---------- RF.34: fix-check, changes, runs, and an imported run ----------


def test_rf_34_fix_check_accepts_a_declared_event_neither_run_carries(tmp_path: Path) -> None:
    """``failing`` carries ``unresolved``, which is no word for success, so before this change
    fix-check refused ``forbidden_action`` as a possible misspelling. Declared, it is accepted and
    noted as carried by neither run."""
    work = _pair(tmp_path)
    ran = cli(work, ["fix-check", "clean", "failing", "--store", "pair", *_events(DECLARED), *MDE])
    assert ran.code == 0, ran.text
    assert "- event forbidden_action: carried by neither run" in ran.out.splitlines(), ran.out
    doc = _doc(cli(work, ["fix-check", "clean", "failing", "--store", "pair", *_events(DECLARED), *MDE, "--json"]))
    assert doc["schema"] == "poisson-trace.fix-check/2"
    ran = cli(work, ["fix-check", "clean", "failing", "--store", "pair", *_events(DECLARED, CARRIED), *MDE])
    assert ran.code == 0, ran.text
    lines = ran.out.splitlines()
    assert "- event forbidden_action: carried by neither run" in lines, ran.out
    assert "- event unresolved: carried by the new run only" in lines, ran.out
    # F-RF-store's two runs share no input: the name passes the event check and the refusal is
    # the one about inputs, not the unknown event
    work = _store(tmp_path)
    ran = cli(work, ["fix-check", "rf-declared", "rf-carried", "--store", "store", *_events(DECLARED), *MDE])
    assert (ran.code, ran.out) == (1, ""), ran.text
    assert _first_error(ran).startswith("error: no input is left to compare"), ran.err


def test_rf_34_changes_accepts_a_declared_event_neither_run_carries(tmp_path: Path) -> None:
    work = _pair(tmp_path)
    ran = cli(work, ["changes", "clean", "failing", "--store", "pair", *_events(DECLARED)])
    assert ran.code == 0, ran.text
    assert "- event forbidden_action: carried by neither run" in ran.out.splitlines(), ran.out
    doc = _doc(cli(work, ["changes", "clean", "failing", "--store", "pair", *_events(DECLARED), "--json"]))
    assert doc["schema"] == "poisson-trace.changes/2"
    ran = cli(work, ["changes", "clean", "failing", "--store", "pair", *_events(DECLARED, CARRIED)])
    assert ran.code == 0, ran.text
    lines = ran.out.splitlines()
    assert "- event forbidden_action: carried by neither run" in lines, ran.out
    assert "- event unresolved: carried by the B run only" in lines, ran.out
    work = _store(tmp_path)
    ran = cli(work, ["changes", "rf-declared", "rf-carried", "--store", "store", *_events(DECLARED)])
    assert (ran.code, ran.out) == (1, ""), ran.text
    assert _first_error(ran) == ("error: no input has a run with an outcome in both runs, so there is "
                                 "nothing to compare"), ran.err


def test_rf_34_fix_check_and_changes_refuse_a_name_neither_declared_nor_carried(tmp_path: Path) -> None:
    for work, store, a, b in ((_pair(tmp_path), "pair", "clean", "failing"),
                              (_store(tmp_path), "store", "rf-declared", "rf-carried")):
        for name in UNKNOWN:
            ran = cli(work, ["fix-check", a, b, "--store", store, *_events(name), *MDE])
            _refused_unknown(ran, name, "resolved, unresolved")
            ran = cli(work, ["changes", a, b, "--store", store, *_events(name)])
            _refused_unknown(ran, name, "resolved, unresolved")
        ran = cli(work, ["fix-check", a, b, "--store", store, *_events(DECLARED, "nope"), *MDE])
        _refused_unknown(ran, "nope", "resolved, unresolved")
        ran = cli(work, ["changes", a, b, "--store", store, *_events(DECLARED, "nope")])
        _refused_unknown(ran, "nope", "resolved, unresolved")


def test_rf_34_fix_check_and_changes_know_a_name_either_run_declares(tmp_path: Path) -> None:
    """``successes`` carries ``unresolved``, no word for success, so a name neither run carries is
    known only through a declaration. ``escalated`` is declared by the first run alone,
    ``handed_back`` by the second alone; each is accepted, in either order, and noted."""
    work = _apart(tmp_path)
    for a, b in (("outcomes", "successes"), ("successes", "outcomes")):
        for name in ("escalated", "handed_back"):
            for argv in (["fix-check", a, b, "--store", "apart", *_events(name), *MDE],
                         ["changes", a, b, "--store", "apart", *_events(name)]):
                ran = cli(work, argv)
                assert ran.code == 0, (argv, ran.text)
                assert f"- event {name}: carried by neither run" in ran.out.splitlines(), (argv, ran.out)


def test_rf_34_runs_counts_a_declared_name_as_known(tmp_path: Path) -> None:
    """``runs`` refuses only when every name given is known to no run listed. ``forbidden_action``
    is declared by two runs of the store and carried by none."""
    work = _store(tmp_path)
    listed = cli(work, ["runs", "--store", "store", *_events(DECLARED), "--json"])
    doc = _doc(listed)
    assert doc["schema"] == "poisson-trace.runs/1"
    assert {r["name"]: r["failed"] for r in doc["runs"]} == {"rf-a": 0, "rf-declared": 0, "rf-carried": 0}
    # one declared name beside an unknown one lists
    doc = _doc(cli(work, ["runs", "--store", "store", *_events(DECLARED, "nope"), "--json"]))
    assert {r["name"] for r in doc["runs"]} == {"rf-a", "rf-declared", "rf-carried"}
    # as before: one carried name beside an unknown one lists
    doc = _doc(cli(work, ["runs", "--store", "store", *_events(CARRIED, "nope"), "--json"]))
    assert {r["name"]: r["failed"] for r in doc["runs"]} == {"rf-a": 2, "rf-declared": 0, "rf-carried": 1}
    # as before: only unknown names refuse
    for names in (("nope",), UNKNOWN):
        ran = cli(work, ["runs", "--store", "store", *_events(*names)])
        _refused_unknown(ran, ", ".join(names), F_RF_OUTCOMES, carry="the runs listed carry")


def test_rf_34_an_imported_run_still_refuses_a_name_it_does_not_carry(tmp_path: Path) -> None:
    """An imported run declares nothing: a name it does not carry is refused by every command,
    the declared names of F-RF-store's runs among them."""
    store = tmp_path / "old"
    shutil.copytree(OLD_IMPORT, store)
    got = cli_import(tmp_path, import_argv(OTLP / "old.jsonl", "rf-new", "old"))
    assert got.code == 0, got.err
    for manifest in (store / OLD_RUN / "manifest.json", store / "rf-new" / "manifest.json"):
        assert json.loads(manifest.read_text(encoding="utf-8"))["declared"] is None
    for name in (DECLARED, CARRIED):
        ran = cli(tmp_path, ["where", OLD_RUN, "--store", "old", *_events(name)])
        _refused_unknown(ran, name, "missed", carry="the run carries")
        ran = cli(tmp_path, ["runs", "--store", "old", *_events(name)])
        _refused_unknown(ran, name, "missed", carry="the runs listed carry")
        two = [OLD_RUN, "rf-new", "--store", "old", *_events(name)]
        for argv in (["compare", *two, *MDE_HR], ["fix-check", *two, *MDE], ["changes", *two]):
            ran = cli(tmp_path, argv)
            assert (ran.code, ran.out) == (1, ""), (argv, ran.text)
            assert _first_error(ran).startswith(f"error: unknown event {name}; the runs carry the outcomes: "), ran.err
