"""No two ids of a file are written alike.

Two conversations could be stored under one id, and two cases under one input. Each is told apart. An
id that a run stored before still finds its conversation, and one that could mean two gives neither."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from conversation_support import conversation, document, imported_records, ls_run, p_otel_ids
from otel_support import batch, otel_argv, refused, request, write_json
from otel_support import conversation as built
from poisson_trace.ingest import rows, verdicts
from poisson_trace.ingest.prove import read_rows
from signals_support import run_import
from three_tools_support import oe_argv, write_oe

LONG = "x" * 81
SPACED = "line\nbreak"


def _digest(text: str) -> str:
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


#: Three ids to tell apart.
CHAIN = [LONG, _digest(LONG), _digest(_digest(LONG))]
WRITTEN = [_digest(text) for text in CHAIN]
#: Texts that are written as they stand.
NEAR = ["sha256:", "sha256:" + "a" * 15, "sha256:" + "a" * 17, "sha256:" + "A" * 16, "sha256:" + "g" * 16, "SHA256:" + "a" * 16,
        "sha256:" + "a" * 64, "x" + _digest("a"), _digest("a") + " ", "input:" + "a" * 12]


# ---------- the rule ----------


@pytest.mark.parametrize("rule", ["source_id", "case_id", "source_name"])
def test_each_text_has_a_form_of_its_own(rule: str) -> None:
    write: Callable[[str], str] = getattr(rows, rule)
    texts = [*CHAIN, SPACED, _digest(SPACED), "plain"]
    assert [write(text) for text in texts] == [*WRITTEN, _digest(SPACED), _digest(_digest(SPACED)), "plain"]
    assert len({write(text) for text in texts}) == len(texts)


@pytest.mark.parametrize("text", NEAR)
def test_any_other_text_is_written_as_it_stands(text: str) -> None:
    assert rows.source_id(text) == rows.case_id(text) == text


def test_a_name_already_stored_is_not_written_a_second_time() -> None:
    assert [rows.written_name(text) for text in WRITTEN] == WRITTEN
    assert rows.tool_name({"kind": "tool", "name": WRITTEN[0]}) == WRITTEN[0]


# ---------- two conversations ----------


def _otel(folder: Path, ids: list[str]) -> tuple[str, Path, list[str]]:
    path, flags = p_otel_ids(folder, ids)
    return "otel", path, flags


def _langsmith(folder: Path, ids: list[str]) -> tuple[str, Path, list[str]]:
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "runs.jsonl"
    path.write_text("".join(json.dumps(ls_run(
        id_, id_, None, "chat", "chain", n, n + 1, status="success",
        inputs={"messages": [{"role": "user", "content": f"turn {n}"}]})) + "\n" for n, id_ in enumerate(ids)), encoding="utf-8")
    return "langsmith", path, ["--case-from", "none", "--outcome-from", "status"]


FILES = {"otel": _otel, "langsmith": _langsmith}
ASK = ["--with-text", "--json"]
AMBIGUOUS = "error: the files hold 2 conversations that id could mean, so none was printed; conversations read: {n}\n"


@pytest.mark.parametrize("reader", list(FILES))
def test_an_import_stores_an_id_for_each(tmp_path: Path, reader: str) -> None:
    tool, path, flags = FILES[reader](tmp_path / "in", CHAIN)
    assert sorted(r["source_id"] for r in imported_records(tmp_path, tool, [path], flags)) == sorted(WRITTEN)


@pytest.mark.parametrize("reader", list(FILES))
def test_a_stored_id_gives_its_own_conversation(tmp_path: Path, reader: str) -> None:
    tool, path, flags = FILES[reader](tmp_path / "in", ["before", *CHAIN])
    turns = {asked: document(conversation(tmp_path, tool, path, *flags, "--conversation", asked, *ASK))["turns"]
             for asked in ("before", WRITTEN[-1])}
    (first,), (last,) = turns["before"], turns[WRITTEN[-1]]
    assert "0" in first and "3" in last and first != last


@pytest.mark.parametrize("asked", WRITTEN[:2])
@pytest.mark.parametrize("reader", list(FILES))
def test_an_id_that_could_mean_two_conversations_gives_neither(tmp_path: Path, reader: str, asked: str) -> None:
    tool, path, flags = FILES[reader](tmp_path / "in", [*CHAIN, "plain"])
    ran = conversation(tmp_path, tool, path, *flags, "--conversation", asked, *ASK)
    assert (ran.code, ran.out, ran.err) == (1, "", AMBIGUOUS.format(n=4))


@pytest.mark.parametrize("reader", list(FILES))
def test_an_id_stored_as_it_stood_still_finds_its_conversation(tmp_path: Path, reader: str) -> None:
    tool, path, flags = FILES[reader](tmp_path / "in", [CHAIN[1], "plain"])
    old = document(conversation(tmp_path, tool, path, *flags, "--conversation", CHAIN[1], *ASK))
    new = document(conversation(tmp_path, tool, path, *flags, "--conversation", WRITTEN[1], *ASK))
    assert old["id"] == CHAIN[1] and new["id"] == WRITTEN[1]
    assert old["turns"] and {**old, "id": ""} == {**new, "id": ""}


@pytest.mark.parametrize("reader", list(FILES))
def test_a_long_id_is_not_found_by_its_own_text(tmp_path: Path, reader: str) -> None:
    tool, path, flags = FILES[reader](tmp_path / "in", [LONG])
    ran = conversation(tmp_path, tool, path, *flags, "--conversation", LONG, *ASK)
    assert ran.code == 1 and "no conversation with that id" in ran.err, ran.text


def test_a_run_read_from_the_store_keeps_the_id_it_holds(tmp_path: Path) -> None:
    tool, path, flags = _otel(tmp_path / "in", CHAIN)
    imported_records(tmp_path, tool, [path], flags)
    assert sorted(str(row.source_id) for row in read_rows(tmp_path / "store-r", "r", ("missed",))) == sorted(WRITTEN)


# ---------- two cases, and two versions of a service ----------


def _table(folder: Path) -> list[Any]:
    path = folder / "t.csv"
    path.write_text("id,result\n" + "".join(f"{c},{r}\n" for c, r in zip(CHAIN, ["fail", "pass", "pass"], strict=True)), encoding="utf-8")
    return ["table", path, "--store", folder / "s", "--run", "r", "--case-column", "id", "--outcome-column", "result", "--failed", "fail"]


def _junit(folder: Path) -> list[Any]:
    path = folder / "j.xml"
    path.write_text('<testsuite name="s" timestamp="2026-12-01T00:00:00Z">' + "".join(f'<testcase name="{c}"/>' for c in CHAIN)
                    + "</testsuite>", encoding="utf-8")
    return ["junit", path, "--store", folder / "s", "--run", "r"]


def _evals(folder: Path) -> list[Any]:
    def edit(lines: list[dict[str, Any]]) -> None:
        for line, case in zip([ln for ln in lines if ln.get("type") == "match"], CHAIN, strict=False):
            line["sample_id"] = case

    return oe_argv(write_oe(folder / "e.jsonl", edit), folder / "s", "r")


def _spans(folder: Path) -> list[Any]:
    path = write_json(folder / "o.json", request(batch([s for n, c in enumerate(CHAIN) for s in built(n + 1, c).spans])))
    return otel_argv(path, folder / "s", "r", outcome="status")


@pytest.mark.parametrize("made", [_table, _junit, _evals, _spans], ids=["table", "junit", "openai-evals", "otel"])
def test_two_cases_are_two_inputs(tmp_path: Path, made: Callable[[Path], list[Any]]) -> None:
    got = run_import(made(tmp_path))
    assert got.code == 0, got.err
    assert " 3 rows, 3 cases, 1 repeat each" in got.out.splitlines()[0], got.out
    assert {row.case for row in read_rows(tmp_path / "s", "r", ("missed",))} == set(WRITTEN)


def test_two_versions_of_a_service_are_two(tmp_path: Path) -> None:
    spans = [s for n, v in enumerate(CHAIN[:2]) for s in built(n + 1, "c01", root_attrs={"service.version": v}).spans]
    path = write_json(tmp_path / "o.json", request(batch(spans)))
    said = refused(run_import(otel_argv(path, tmp_path / "s", "r", outcome="status")))
    assert "conversations of 2 versions of the service" in said
    assert all(written in said for written in WRITTEN[:2])


@pytest.mark.parametrize("key", ["service.name", "service.namespace", "deployment.environment.name"])
def test_two_names_of_a_service_are_two(tmp_path: Path, key: str) -> None:
    ids = [f"chat-{n}" for n in range(len(CHAIN))]
    spans = [s for n, (i, v) in enumerate(zip(ids, CHAIN, strict=True)) for s in built(n + 1, i, root_attrs={key: v}).spans]
    path = write_json(tmp_path / "o.json", request(batch(spans)))
    held = imported_records(tmp_path, "otel", [path], ["--episode-from", "trace", "--case-from", "attr:case.id", "--outcome-from", "status"])
    column = {"deployment.environment.name": "deployment_environment"}.get(key, key.replace(".", "_"))
    assert sorted(r[column] for r in held) == sorted(WRITTEN)


# ---------- the verdicts file ----------


def _verdict(folder: Path, *cases: str) -> Path:
    path = folder / "v.jsonl"
    path.write_text("".join(json.dumps({"case": case, "outcome": "fail"}) + "\n" for case in cases), encoding="utf-8")
    return path


def _row(text: str) -> rows.Row:
    return rows.Row(rows.case_id(text), None, None, None, None, {})


@pytest.mark.parametrize("named", [CHAIN[1], WRITTEN[1]], ids=["as the source has it", "as the run has it"])
def test_a_verdict_names_such_a_case_either_way(tmp_path: Path, named: str) -> None:
    joined = verdicts.join([_row(CHAIN[1]), _row("plain")], _verdict(tmp_path, named))
    assert (joined.by_case, joined.by_input, joined.unmatched) == (1, 0, 0)
    assert [row.result for row in joined.rows] == ["fail", None]


def test_a_verdict_that_could_mean_two_cases_joins_neither(tmp_path: Path) -> None:
    path = _verdict(tmp_path, CHAIN[1])
    with pytest.raises(rows.Refusal) as raised:
        verdicts.join([_row(text) for text in CHAIN[:2]], path)
    assert str(raised.value) == (
        f"line 1 of the verdicts file {path} matches 2 cases by its case ({', '.join(sorted(WRITTEN[:2]))}); a verdict joins one case, "
        "so nothing was written")
