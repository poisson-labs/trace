"""The refusals of ``poisson-trace conversation``: each one's exit code and words, their order,
a conversation the files do not hold, the reader's own refusals, and the import's refusals the
command does not make.

- CV.31: every refusal gives its exit code and its line, word for word (the parser's and Prove's
  own words where those are the line), with ``conversations read: N`` for 1, 3 and 0.
- CV.32: a line wrong in two ways that can hold together prints the earlier refusal.
- CV.33: an id the files do not hold, and an id ``--select`` leaves out, are "no such
  conversation" with the count after ``--select``.
- CV.34: the reader's refusals while it reads the files print the command's one line, and
  ``import`` on the same files and declarations refuses too.
- CV.52: the refusals ``import`` makes after it has its list of conversations (an outcome, a
  score, two versions, a case, the verdicts file) are not made: a held id prints, an absent id is
  "no such conversation".
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from conversation_support import (
    CASE_KEY,
    LS,
    OTEL_DEFAULT,
    P_LS_DECLARATIONS,
    P_OTEL_DECLARATIONS,
    R_OFF,
    TAIL,
    RefusalCase,
    assert_refused,
    _batch,
    _jsonl,
    agent_root,
    child,
    conversation,
    conversations_of,
    document,
    import_in,
    p_ls,
    p_otel,
    p_refuse,
    refusal,
    refusal_cases,
    run_case,
    sid,
    tid,
)
from otel_support import EPOCH, MS

def _cases(tmp_path: Path) -> dict[str, RefusalCase]:
    return {c.name: c for c in refusal_cases(tmp_path)}


CASE_NAMES = (
    "readers with a reader", "readers with a file", "readers with another option", "no json", "no reader",
    "a reader of results", "no such reader", "store", "run", "conversation left out", "conversation twice",
    "conversation empty", "conversation with no word after it", "no with-text", "config not read",
    "a declaration missing", "a wrong value", "an option it does not have", "debug", "a folder with other files",
    "an address", "prove absent", "prove too old", "a file not there", "the page's csv",
    "the page's csv beside a run export", "reader: not-export", "reader: ls-twice", "reader: no-key",
    "reader: empty", "reader: empty-folder", "reader: prove-folder", "reader: select keeps none",
    "no such conversation", "no such run",
)
def test_cv_31_the_catalogue_names_every_case(tmp_path: Path) -> None:
    cases = refusal_cases(tmp_path)
    assert tuple(c.name for c in cases) == CASE_NAMES
    assert sorted({c.row for c in cases}) == list(range(1, 15))


@pytest.mark.parametrize("name", CASE_NAMES)
def test_cv_31_each_refusal_gives_its_code_and_its_line(tmp_path: Path, name: str) -> None:
    case = _cases(tmp_path)[name]
    assert_refused(case, *run_case(case))


def _two_roots(folder: Path) -> Path:
    """An OTLP file whose every trace has two spans without a parent: the reader reads no
    conversation from it, and refuses nothing."""
    spans = []
    for k in (0, 1):
        n = 2100 + k
        spans += [agent_root(tid(n), sid(n, 1), EPOCH + k * MS, **{CASE_KEY: "c01"}),
                  agent_root(tid(n), sid(n, 2), EPOCH + k * MS, **{CASE_KEY: "c02"})]
    return _jsonl(folder / "two-roots.jsonl", {"resourceSpans": [_batch(spans, {"service.name": "app"}, {})]})


def test_cv_31_no_such_conversation_counts_one_three_and_none(tmp_path: Path) -> None:
    p = p_otel(tmp_path / "p")
    one = conversation(tmp_path, *p.argv("conv-z", "--select", "attr:case.id=c01"))
    three = conversation(tmp_path, *p.argv("conv-z"))
    none = conversation(tmp_path, "otel", _two_roots(tmp_path), *OTEL_DEFAULT, "--conversation=x", *TAIL)
    assert (one.code, one.out, one.err) == (1, "", refusal(14, n=1))
    assert (three.code, three.out, three.err) == (1, "", refusal(14, n=3))
    assert (none.code, none.out, none.err) == (1, "", refusal(14, n=0))


# ---------- CV.32 ----------


def _pair_lines(tmp_path: Path) -> dict[tuple[int, int], tuple[list[str], str]]:
    """For each pair that can hold together, a line wrong in both ways and the Prove it runs
    with."""
    p = p_otel(tmp_path / "p")
    q = p_ls(tmp_path / "q")
    pf = str(p.files[0])
    qa = next(iter(q.conversations))
    csv = str(sorted((LS / "ui").glob("*.csv"))[0])
    twice = p_refuse(tmp_path / "twice", "ls-twice")
    not_export = p_refuse(tmp_path / "not-export", "not-export")
    no_case = ["otel", pf, "--episode-from", "attr:session.id", "--outcome-from", "status", "--conversation=conv-a"]
    return {
        (1, 2): (["--readers", "otel"], "present"),
        (2, 3): (["--conversation=x", "--with-text"], "present"),
        (3, 5): (["--store", str(tmp_path / "s"), "--conversation=x", *TAIL], "present"),
        (4, 5): (["junit", pf, "--store", str(tmp_path / "s"), "--conversation=x", *TAIL], "present"),
        (5, 6): (["otel", pf, *P_OTEL_DECLARATIONS, "--store", str(tmp_path / "s"), *TAIL], "present"),
        (6, 7): (["otel", pf, *P_OTEL_DECLARATIONS, "--json"], "present"),
        (7, 8): ([*no_case, "--json"], "present"),
        (8, 9): (["langsmith", "langsmith:proj", "--outcome-from", "status", f"--conversation={qa}", *TAIL], "present"),
        (9, 10): (["langsmith", "langsmith:proj", *P_LS_DECLARATIONS, f"--conversation={qa}", *TAIL], "absent"),
        (10, 11): (["otel", "missing.jsonl", *P_OTEL_DECLARATIONS, "--conversation=conv-a", *TAIL], "absent"),
        (11, 12): (["langsmith", "missing.jsonl", csv, *P_LS_DECLARATIONS, f"--conversation={qa}", *TAIL], "present"),
        (12, 13): (["langsmith", csv, str(not_export.files[0]), *P_LS_DECLARATIONS, f"--conversation={qa}", *TAIL],
                   "present"),
        (13, 14): ([*twice.argv(conversation_id=run_absent())], "present"),
    }


def run_absent() -> str:
    from conversation_support import run_uuid

    return run_uuid(998)


@pytest.mark.parametrize("pair", [(1, 2), (2, 3), (3, 5), (4, 5), (5, 6), (6, 7), (7, 8), (8, 9), (9, 10), (10, 11),
                                  (11, 12), (12, 13), (13, 14)], ids=lambda p: f"{p[0]} and {p[1]}")
def test_cv_32_the_earlier_refusal_is_printed(tmp_path: Path, pair: tuple[int, int]) -> None:
    from conversation_support import REFUSALS

    argv, prove = _pair_lines(tmp_path)[pair]
    if prove == "present":
        ran = conversation(tmp_path, *argv)
        code, out, err = ran.code, ran.out, ran.err
    else:
        c, o, e = child(argv, cwd=tmp_path, prove=prove)
        code, out, err = c, o.decode(), e.decode()
    earlier = pair[0]
    assert (code, out) == (REFUSALS[earlier].code, ""), err
    words = {1: refusal(1), 2: refusal(2), 3: refusal(3), 4: refusal(4, reader="junit"), 5: refusal(5),
             6: refusal(6), 7: refusal(7), 9: refusal(9), 11: refusal(11, name="missing.jsonl"), 12: refusal(12),
             13: refusal(13, reader="langsmith")}
    if earlier in words:
        assert err == words[earlier]
    elif earlier == 8:
        assert "the following arguments are required: --case-from" in err, err
    else:
        assert err.startswith("error: ") and "poisson-prove" in err.splitlines()[0], err


# ---------- CV.33 ----------


@pytest.mark.parametrize("maker,select", [(p_otel, "attr:case.id=c01"), (p_ls, "metadata:ls_example_case=c01")],
                         ids=["P-otel", "P-ls"])
def test_cv_33_an_id_select_leaves_out_is_no_such_conversation(tmp_path: Path, maker: Any, select: str) -> None:
    p = maker(tmp_path)
    ids = list(p.conversations)
    kept = [cid for cid in ids if p.conversations[cid].case == "c01"]
    left = [cid for cid in ids if cid not in kept]
    assert len(kept) == 1 and left
    for cid in left:
        ran = conversation(tmp_path, *p.argv(cid, "--select", select))
        assert (ran.code, ran.out, ran.err) == (1, "", refusal(14, n=1))
    absent = conversation(tmp_path, *p.argv("never-held"))
    assert (absent.code, absent.out, absent.err) == (1, "", refusal(14, n=3))
    assert document(conversation(tmp_path, *p.argv(kept[0], "--select", select)))["id"] == kept[0]


# ---------- CV.34 ----------


@pytest.mark.parametrize("case", ["not-export", "ls-twice", "no-key", "empty", "empty-folder", "prove-folder",
                                  "select keeps none"])
def test_cv_34_the_reader_s_refusals_and_import_s(tmp_path: Path, case: str) -> None:
    if case == "select keeps none":
        p = p_otel(tmp_path / "p")
        argv = p.argv("conv-a", "--select", "attr:case.id=c99")
        reader, files, decl = "otel", p.files, [*p.declarations, "--select", "attr:case.id=c99"]
    else:
        r = p_refuse(tmp_path / case, case)
        argv, reader, files, decl = r.argv(), r.reader, r.files, r.declarations
    ran = conversation(tmp_path, *argv)
    assert (ran.code, ran.out, ran.err) == (1, "", refusal(13, reader=reader))
    imp = import_in(tmp_path, reader, *[str(f) for f in files], "--store", str(tmp_path / "imp-store"), "--run", "x",
                    "--started", "2026-11-30T15:00:00Z", *decl)
    assert imp.code == 1, imp.err


# ---------- CV.52 ----------


def _ls_no_status(folder: Path) -> Path:
    """P-ls with no status and no error on any run, and every run ended."""
    p = p_ls(folder, "no-status.jsonl")
    rows = [json.loads(line) for line in p.files[0].read_text(encoding="utf-8").splitlines()]
    for r in rows:
        r["status"] = ""
        r.pop("error", None)
        if r["end_time"] is None:
            r["end_time"] = r["start_time"] or "2026-11-09T20:00:00.000000Z"
        if r["start_time"] is None:
            r["start_time"] = "2026-11-09T20:00:00.000000Z"
    p.files[0].write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    return p.files[0]


def _import_refuses(work: Path, reader: str, files: list[str], decl: list[str]) -> None:
    ran = import_in(work, reader, *files, "--store", str(work / "pre-store"), "--run", "x", "--started",
                    "2026-11-30T15:00:00Z", *decl)
    assert ran.code == 1, f"the import does not refuse these files: {ran.err}"


CV52 = ("a verdicts file not there", "an outcome key no span carries", "an evaluation no span carries",
        "a score that is no number", "two service versions", "case from input on content off",
        "outcome from status with no status", "case from example on the command's export")


@pytest.mark.parametrize("name", CV52)
def test_cv_52_import_s_later_refusals_are_not_made(tmp_path: Path, name: str) -> None:
    p = p_otel(tmp_path / "p")
    pf = str(p.files[0])
    d = P_OTEL_DECLARATIONS
    held: list[tuple[str, str | None]] = [("conv-a", "c01")]
    if name == "a verdicts file not there":
        reader, files, decl = "otel", [pf], [*d[:4], "--outcome-from", "verdicts", "--verdicts", "no-such.csv"]
        # a conversation that never ended is left out of an import read by verdicts: still found, with no case
        held.append(("conv-b", None))
    elif name == "an outcome key no span carries":
        reader, files, decl = "otel", [pf], [*d[:4], "--outcome-from", "attr:no.such.key", "--failed", "x"]
    elif name == "an evaluation no span carries":
        reader, files, decl = "otel", [pf], [*d[:4], "--outcome-from", "evaluation:nothing", "--failed", "fail"]
    elif name in ("a score that is no number", "two service versions"):
        r = p_refuse(tmp_path / "r", "cut-not-number" if name.startswith("a score") else "two-versions")
        reader, files, decl = "otel", [str(f) for f in r.files], r.declarations
    elif name == "case from input on content off":
        capture = R_OFF[0]
        reader, files = "otel", [str(f) for f in capture.files]
        decl = [*OTEL_DEFAULT[:2], "--case-from", "input", "--outcome-from", "status"]
        held = [(conversations_of(capture)[0].id, None)]
    elif name == "outcome from status with no status":
        reader, files, decl = "langsmith", [str(_ls_no_status(tmp_path / "q"))], list(P_LS_DECLARATIONS)
        held = [(next(iter(p_ls(tmp_path / "ids").conversations)), "c01")]
    else:
        q = p_ls(tmp_path / "q")
        reader, files, decl = "langsmith", [str(q.files[0])], ["--case-from", "example", "--outcome-from", "status"]
        held = [(next(iter(q.conversations)), None)]
    _import_refuses(tmp_path, reader, files, decl)
    for cid, case in held:
        doc = document(conversation(tmp_path, reader, *files, *decl, f"--conversation={cid}", *TAIL))
        assert (doc["id"], doc["case"]) == (cid, case)
    absent = conversation(tmp_path, reader, *files, *decl, "--conversation=not-held", *TAIL)
    assert absent.code == 1 and absent.out == ""
    assert absent.err.startswith("error: the files hold no conversation with that id; conversations read: ")

