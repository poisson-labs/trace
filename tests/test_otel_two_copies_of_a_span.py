"""Two copies of one span that differ give one run, whatever order the files are read in; an error's
type that is blank names none; and a refusal does not repeat a long value."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from poisson_prove.store import Store

from braintrust_support import bt_argv
from braintrust_support import export as braintrust_export
from langsmith_support import export as langsmith_export
from langsmith_support import ls_argv
from look_support import chdir, trace
from otel_support import EPOCH, exception, sid, span, tid
from service_fields_support import group, request
from signals_support import run_import

AGENT = {"service.name": "agent"}
OK: dict[str, Any] = {"gen_ai.operation.name": "invoke_agent"}


def _write(path: Path, spans: list[dict[str, Any]], resource: dict[str, Any]) -> None:
    path.write_text(json.dumps(request(group(spans, resource))) + "\n", encoding="utf-8")


def _root(attrs: dict[str, Any], status: str = "ok", **more: Any) -> dict[str, Any]:
    return span(tid(1), sid(1, 1), "root", EPOCH, EPOCH + 10**8, attrs=attrs, status=status, **more)


def _import(folder: Path, files: list[str], store: str, *flags: str) -> Any:
    with chdir(folder):
        return trace(["import", "otel", *files, "--store", store, "--run", "r", "--episode-from", "trace", *flags])


def _row(folder: Path, store: str) -> dict[str, Any]:
    (meta,) = Store(folder / store).read("r")["meta"]
    held = json.loads(meta) if isinstance(meta, str) else meta
    signals = held["trace_signals"]
    assert isinstance(signals, dict)
    return signals


FAILED = [exception(EPOCH, "TimeoutError")], [exception(EPOCH, "ValueError")]
STATUS = ["--case-from", "none", "--outcome-from", "status"]
COPIES: dict[str, tuple[Any, ...]] = {
    "the case": ((_root(OK), {**AGENT, "case.id": "A"}), (_root(OK), {**AGENT, "case.id": "B"}),
                 ["--case-from", "attr:case.id", "--outcome-from", "status"], "case"),
    "the input's length": ((_root({**OK, "input.value": "hello"}), AGENT), (_root(OK), AGENT), STATUS, "input_chars"),
    "the error's type": ((_root(OK, "error", events=FAILED[0]), AGENT), (_root(OK, "error", events=FAILED[1]), AGENT), STATUS, "error_type"),
    "the cost": ((_root({**OK, "gen_ai.usage.cost": 0.5}), AGENT), (_root({**OK, "gen_ai.usage.cost": 0.25}), AGENT), STATUS, "cost_usd"),
}


@pytest.mark.parametrize("what", list(COPIES))
def test_the_order_of_the_files_does_not_choose_the_copy(tmp_path: Path, what: str) -> None:
    one, two, flags, _ = COPIES[what]
    for name, (held, resource) in (("a", one), ("b", two)):
        _write(tmp_path / f"{name}.jsonl", [held], resource)
    for store, files in (("ab", ["a.jsonl", "b.jsonl"]), ("ba", ["b.jsonl", "a.jsonl"])):
        ran = _import(tmp_path, files, store, *flags)
        assert ran.code == 0 and "- duplicate spans: 1\n" in ran.out, ran.text
    assert _row(tmp_path, "ab") == _row(tmp_path, "ba")


@pytest.mark.parametrize("what", list(COPIES))
def test_the_two_copies_do_differ_in_what_the_row_holds(tmp_path: Path, what: str) -> None:
    one, two, flags, key = COPIES[what]
    seen = []
    for name, (held, resource) in (("a", one), ("b", two)):
        _write(tmp_path / f"{name}.jsonl", [held], resource)
        assert _import(tmp_path, [f"{name}.jsonl"], name, *flags).code == 0
        seen.append(_row(tmp_path, name)[key])
    assert seen[0] != seen[1], (what, seen)


# ---------- an error's type that names none ----------


@pytest.mark.parametrize("blank", ["", "  "])
@pytest.mark.parametrize(("attrs", "calls", "name"), [
    ({"gen_ai.operation.name": "search_memory"}, "memory_calls", "a memory call"),
    ({"gen_ai.operation.name": "execute_tool", "gen_ai.tool.name": "get_price"}, "tool_calls", "a tool call")],
    ids=["memory", "tool"])
def test_a_blank_type_does_not_hide_the_exception_s(
        tmp_path: Path, blank: str, attrs: dict[str, Any], calls: str, name: str) -> None:
    for store, events, said in (("with", [exception(EPOCH + 5, "TimeoutError")], "TimeoutError"), ("without", [], None)):
        failed = span(tid(1), sid(1, 2), "child", EPOCH + 1, EPOCH + 10**7, parent=sid(1, 1), attrs={**attrs, "error.type": blank},
                      status="error", events=events)
        _write(tmp_path / f"{store}.jsonl", [_root({**OK, "error.type": blank}, "error"), failed], AGENT)
        assert _import(tmp_path, [f"{store}.jsonl"], store, *STATUS).code == 0
        row = _row(tmp_path, store)
        assert row["error_type"] == said and [c["error_type"] for c in row[calls]] == [said], (name, row)


def test_a_type_that_is_written_is_kept_before_the_exception_s(tmp_path: Path) -> None:
    _write(tmp_path / "a.jsonl", [_root({**OK, "error.type": "rate_limited"}, "error", events=FAILED[0])], AGENT)
    assert _import(tmp_path, ["a.jsonl"], "st", *STATUS).code == 0
    assert _row(tmp_path, "st")["error_type"] == "rate_limited"


# ---------- a value that is no score ----------


def test_a_refusal_does_not_repeat_a_long_value(tmp_path: Path) -> None:
    planted = "long " + "x" * 300
    _write(tmp_path / "a.jsonl", [_root(OK)], {**AGENT, "note": planted})
    ran = _import(tmp_path, ["a.jsonl"], "st", "--case-from", "none", "--outcome-from", "attr:note", "--cut", "0.5", "--below")
    assert ran.code == 1 and "xxx" not in ran.text
    assert ran.err == "error: --cut reads attr:note as a score, and a value a span holds there is not a number\n"


@pytest.mark.parametrize(("argv", "holder"), [
    (lambda root: bt_argv(braintrust_export("baseline", "fetch"), root, "r", outcome="metadata:version"), "a root span"),
    (lambda root: ls_argv(langsmith_export("baseline", "v2"), root, "r", outcome="metadata:ls_example_case"), "a root run")])
def test_a_refusal_of_the_other_trace_exports_does_not_either(tmp_path: Path, argv: Any, holder: str) -> None:
    ran = run_import(argv(tmp_path / "st"))
    assert ran.code == 1, ran.out
    words = argv(tmp_path / "st")
    read = words[words.index("--outcome-from") + 1]
    assert ran.err == f"error: --cut reads {read} as a score, and a value {holder} holds there is not a number\n"
