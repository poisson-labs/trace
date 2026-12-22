"""One depth limit for the JSON of a LangSmith, Braintrust, Weave, Inspect, promptfoo, OpenAI Evals
or DeepEval file, the same on every Python.

A line or a document of each of the seven readers' files, and a JSON cell of a LangSmith or
Braintrust CSV, is read to 512 levels of arrays and objects, counted before the text is decoded,
as an OpenTelemetry file, a table and a verdicts file are. A deeper one is refused with the words
``nested too deeply to read``, naming the file and, in a JSON Lines file, the line. The readers
decoded with no limit of their own, so how deep they read, and whether a deeper file was refused
or ended in an unexpected failure, was the running Python's decoder's.

Nothing here depends on that decoder: 512 levels is read by every one, and past the limit the
decoder is stood in for by one that counts no levels and reads on, as 3.14's does."""

from __future__ import annotations

import csv
import gzip
import io
import json
import re
import struct
import zipfile
from collections.abc import Callable
from itertools import accumulate
from pathlib import Path
from typing import Any

import pytest
from look_support import trace_import

from poisson_trace.ingest import braintrust, deepeval, inspect, langsmith, openai_evals, promptfoo, weave

TESTS = Path(__file__).resolve().parent
INGEST = TESTS / "fixtures" / "ingest"
LIMIT = 512
#: Depths past the limit: one over, past 3.11's decoder, past 3.12's and 3.13's.
OVER = (LIMIT + 1, 1_100, 20_000)
TOO_DEEP = "nested too deeply to read"
_RUN = re.compile(r"\[{400,}\]{400,}")
_HELD = "@DEEP@"
_STRING = re.compile(r'"[^"\\]*(?:\\.[^"\\]*)*"')


@pytest.fixture
def uncounted(monkeypatch: pytest.MonkeyPatch) -> None:
    """``json.loads`` as a decoder that counts no levels: what the real one finds too deep is
    read, the arrays nested inside one another standing as one."""
    real = json.loads

    def loads(text: Any, **kwargs: Any) -> Any:
        try:
            return real(text, **kwargs)
        except RecursionError:
            return real(_RUN.sub("[]", text if isinstance(text, str) else text.decode("utf-8")), **kwargs)

    monkeypatch.setattr(json, "loads", loads)
    assert json.loads("[" * 200_000 + "]" * 200_000) is not None


def _levels(text: str) -> int:
    step = {"[": 1, "{": 1, "]": -1, "}": -1}
    return max(accumulate(step[c] for c in _STRING.sub("", text) if c in step), default=0)


def _deepened(doc: Any, holder: dict[str, Any], levels: int) -> str:
    """The JSON text of ``doc`` with one key added to ``holder``, so that the text nests
    ``levels`` deep."""
    holder["deep_extra"] = _HELD
    text = json.dumps(doc)
    del holder["deep_extra"]
    before = text[: text.index(f'"{_HELD}"')]
    opened = before.count("{") + before.count("[") - before.count("}") - before.count("]")
    text = text.replace(f'"{_HELD}"', "[" * (levels - opened) + "]" * (levels - opened))
    assert _levels(text) == levels
    return text


def _json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _lines(path: Path) -> list[Any]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _jsonl(path: Path, rows: list[Any], holder: Callable[[Any], dict[str, Any]], levels: int, at: int) -> tuple[Path, int]:
    """Every row a line, the row ``at`` (the last, or the first) nested ``levels`` deep; the file
    and that line's number."""
    at %= len(rows)
    lines = [_deepened(r, holder(r), levels) if i == at else json.dumps(r) for i, r in enumerate(rows)]
    path.write_text("".join(line + "\n" for line in lines), encoding="utf-8")
    return path, at + 1


def _document(path: Path, doc: Any, holder: dict[str, Any], levels: int) -> tuple[Path, None]:
    path.write_text(_deepened(doc, holder, levels), encoding="utf-8")
    return path, None


def _eval_member(src: Path, info: zipfile.ZipInfo) -> bytes:
    """A member of an Inspect ``.eval`` archive; its Zstandard members are read past the header."""
    if info.compress_type != 93:
        with zipfile.ZipFile(src) as z:
            return z.read(info.filename)
    import zstandard

    raw = src.read_bytes()
    n, m = struct.unpack("<HH", raw[info.header_offset + 26 : info.header_offset + 30])
    start = info.header_offset + 30 + n + m
    return bytes(zstandard.ZstdDecompressor().decompress(raw[start : start + info.compress_size], max_output_size=info.file_size))


# ---------- each reader's file, each form, nested a given depth ----------


def _langsmith_json(tmp: Path, levels: int) -> tuple[Path, int | None]:
    doc = _json(INGEST / "langsmith" / "api" / "baseline.runs-v1.json")
    return _document(tmp / "runs.json", doc, doc["runs"][0]["extra"], levels)


def _langsmith_jsonl(tmp: Path, levels: int, at: int = -1) -> tuple[Path, int | None]:
    runs = _json(INGEST / "langsmith" / "api" / "baseline.runs-v1.json")["runs"]
    return _jsonl(tmp / "runs.jsonl", runs, lambda r: r["extra"], levels, at)


def _braintrust_json(tmp: Path, levels: int) -> tuple[Path, int | None]:
    doc = _json(INGEST / "braintrust" / "api" / "old.fetch.json")
    return _document(tmp / "fetch.json", doc, doc["events"][0], levels)


def _braintrust_jsonl(tmp: Path, levels: int, at: int = -1) -> tuple[Path, int | None]:
    events = _json(INGEST / "braintrust" / "api" / "old.fetch.json")["events"]
    return _jsonl(tmp / "events.jsonl", events, lambda e: e, levels, at)


def _weave_jsonl(tmp: Path, levels: int, at: int = -1) -> tuple[Path, int | None]:
    calls = _lines(INGEST / "weave" / "api" / "trace-fixture-old.expanded.jsonl")
    return _jsonl(tmp / "calls.jsonl", calls, lambda c: c, levels, at)


def _weave_json(tmp: Path, levels: int) -> tuple[Path, int | None]:
    calls = _lines(INGEST / "weave" / "api" / "trace-fixture-old.expanded.jsonl")
    return _document(tmp / "calls.json", calls, calls[0], levels)


def _inspect_json(tmp: Path, levels: int) -> tuple[Path, int | None]:
    doc = _json(next((INGEST / "inspect").glob("*.json")))
    return _document(tmp / "log.json", doc, doc["eval"], levels)


def _inspect_eval(tmp: Path, levels: int) -> tuple[Path, int | None]:
    src = next((INGEST / "inspect").glob("*.eval"))
    path = tmp / "log.eval"
    with zipfile.ZipFile(src) as zin, zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zout:
        for info in zin.infolist():
            data = _eval_member(src, info)
            if info.filename == "header.json":
                header = json.loads(data)
                data = _deepened(header, header["eval"], levels).encode("utf-8")
            zout.writestr(info.filename, data)
    return path, None


def _promptfoo_json(tmp: Path, levels: int) -> tuple[Path, int | None]:
    doc = _json(INGEST / "promptfoo" / "results.json")
    return _document(tmp / "results.json", doc, doc["results"]["results"][0]["metadata"], levels)


def _promptfoo_jsonl(tmp: Path, levels: int, at: int = -1) -> tuple[Path, int | None]:
    return _jsonl(tmp / "results.jsonl", _lines(INGEST / "promptfoo" / "results.jsonl"), lambda r: r["metadata"], levels, at)


def _openai_evals(tmp: Path, levels: int, at: int = -1) -> tuple[Path, int | None]:
    return _jsonl(tmp / "record.jsonl", _lines(INGEST / "openai-evals" / "old.jsonl"), lambda r: r, levels, at)


def _deepeval(tmp: Path, levels: int) -> tuple[Path, int | None]:
    doc = json.loads(gzip.decompress((INGEST / "deepeval" / "humaneval-a.json.gz").read_bytes()))
    doc["testCases"] = doc["testCases"][:40]
    return _document(tmp / "test_run_deepeval.json", doc, doc["testCases"][0], levels)


_LANGSMITH = ["--case-from", "metadata:ls_example_case", "--outcome-from", "status"]
_BRAINTRUST = ["--case-from", "input", "--outcome-from", "error"]
_WEAVE = ["--case-from", "example", "--outcome-from", "status"]
_PROMPTFOO = ["--case", "var:case", "--prompt", "1"]
_DEEPEVAL = ["--metric", "Tests Passed", "--cut", "recorded", "--case", "name"]

#: Each reader and form: its command, how its file is made, and the options that import it.
FILES: dict[str, tuple[str, Callable[..., tuple[Path, int | None]], list[str]]] = {
    "langsmith .json": ("langsmith", _langsmith_json, _LANGSMITH),
    "langsmith .jsonl": ("langsmith", _langsmith_jsonl, _LANGSMITH),
    "braintrust .json": ("braintrust", _braintrust_json, _BRAINTRUST),
    "braintrust .jsonl": ("braintrust", _braintrust_jsonl, _BRAINTRUST),
    "weave .jsonl": ("weave", _weave_jsonl, _WEAVE),
    "weave .json": ("weave", _weave_json, _WEAVE),
    "inspect .json": ("inspect", _inspect_json, []),
    "inspect .eval": ("inspect", _inspect_eval, []),
    "promptfoo .json": ("promptfoo", _promptfoo_json, _PROMPTFOO),
    "promptfoo .jsonl": ("promptfoo", _promptfoo_jsonl, _PROMPTFOO),
    "openai-evals .jsonl": ("openai-evals", _openai_evals, []),
    "deepeval .json": ("deepeval", _deepeval, _DEEPEVAL),
}


def _import(tmp: Path, form: str, levels: int) -> tuple[Any, Path, int | None]:
    command, make, options = FILES[form]
    path, line = make(tmp, levels)
    return trace_import([command, path, *options, "--store", tmp / "store", "--run", "r"]), path, line


def _refused(ran: Any, path: Path, where: str) -> None:
    assert ran.code == 1, ran.text
    assert "unexpected failure" not in ran.text and "RecursionError" not in ran.text, ran.text
    refusal = ran.err.strip().splitlines()[0]
    assert str(path) in refusal and f"{where} is {TOO_DEEP}" in refusal, refusal


@pytest.mark.parametrize("form", list(FILES))
def test_a_file_nested_to_the_limit_is_read(tmp_path: Path, form: str, uncounted: None) -> None:
    ran, _, _ = _import(tmp_path, form, LIMIT)
    assert ran.code == 0, ran.text


@pytest.mark.parametrize("levels", OVER)
@pytest.mark.parametrize("form", list(FILES))
def test_a_file_nested_past_the_limit_is_refused(tmp_path: Path, form: str, levels: int, uncounted: None) -> None:
    ran, path, line = _import(tmp_path, form, levels)
    where = f"line {line}" if line is not None else ("header.json" if form == "inspect .eval" else "it")
    _refused(ran, path, where)


@pytest.mark.parametrize("form", ["langsmith .jsonl", "inspect .json", "openai-evals .jsonl"])
def test_one_over_the_limit_is_refused_by_the_running_python_s_own_decoder(tmp_path: Path, form: str) -> None:
    # 513 levels is far inside every decoder's own depth: the refusal is the reader's own count
    ran, path, line = _import(tmp_path, form, LIMIT + 1)
    _refused(ran, path, f"line {line}" if line is not None else "it")


# ---------- a JSON cell of a LangSmith or Braintrust CSV ----------


def _csv(source: Path, out: Path, column: str, levels: int) -> Path:
    with open(source, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    doc = json.loads(rows[0][column])
    holder = doc if isinstance(doc, dict) else {}
    rows[0][column] = _deepened(doc, holder, levels) if holder is doc else "[" * levels + "]" * levels
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    out.write_text(buffer.getvalue(), encoding="utf-8")
    return out


CSVS: dict[str, tuple[str, Path, str, list[str]]] = {
    "langsmith": ("langsmith", INGEST / "langsmith" / "ui" / "trace-fixture-baseline-bbb64b8e.csv", "run",
                  ["--case-from", "input", "--outcome-from", "status"]),
    "braintrust": ("braintrust", INGEST / "braintrust" / "ui" / "old.csv", "metrics", _BRAINTRUST),
}


@pytest.mark.parametrize("levels", [LIMIT, *OVER])
@pytest.mark.parametrize("reader", list(CSVS))
def test_a_csv_cell_is_read_to_the_limit_and_refused_past_it(tmp_path: Path, reader: str, levels: int, uncounted: None) -> None:
    command, source, column, options = CSVS[reader]
    path = _csv(source, tmp_path / "export.csv", column, levels)
    ran = trace_import([command, path, *options, "--store", tmp_path / "store", "--run", "r"])
    if levels <= LIMIT:
        assert ran.code == 0, ran.text
        return
    assert ran.code == 1, ran.text
    refusal = ran.err.strip().splitlines()[0]
    assert str(path) in refusal and f"line 2: the {column} cell is {TOO_DEEP}" in refusal, refusal


# ---------- telling a file's tool by its first row ----------

#: Each reader's test of whether a file is its tool's, which ``init`` and ``setup`` ask.
LOOKS: dict[str, Callable[[Path | str], str | None]] = {
    "langsmith .jsonl": langsmith.looks_like,
    "langsmith .json": langsmith.looks_like,
    "braintrust .json": braintrust.looks_like,
    "braintrust .jsonl": braintrust.looks_like,
    "weave .jsonl": weave.looks_like,
    "weave .json": weave.looks_like,
    "inspect .json": inspect.looks_like,
    "promptfoo .json": promptfoo.looks_like,
    "promptfoo .jsonl": promptfoo.looks_like,
    "openai-evals .jsonl": openai_evals.looks_like,
    "deepeval .json": deepeval.looks_like,
}


def _first_row_deep(tmp: Path, form: str, levels: int) -> Path:
    """The form's file with its first row, or its document, nested ``levels`` deep."""
    tmp.mkdir()
    make = FILES[form][1]
    path, _ = make(tmp, levels, at=0) if form.endswith(".jsonl") else make(tmp, levels)
    return path


@pytest.mark.parametrize("form", list(LOOKS))
def test_a_file_is_told_by_a_first_row_to_the_limit_and_not_past_it(tmp_path: Path, form: str, uncounted: None) -> None:
    looks_like = LOOKS[form]
    assert looks_like(_first_row_deep(tmp_path / "at", form, LIMIT))
    for levels in OVER:
        assert looks_like(_first_row_deep(tmp_path / str(levels), form, levels)) is None, levels


# ---------- JSON text inside a value: read to 64 levels, as text past them ----------

TEXT_LIMIT = 64


def _nested_in(prefix: str, suffix: str, opened: int, levels: int) -> str:
    """``prefix``, arrays enough that the text nests ``levels`` deep, then ``suffix``."""
    text = prefix + "[" * (levels - opened) + "]" * (levels - opened) + suffix
    assert _levels(text) == levels
    return text


def _feedback_types(source: str) -> list[str]:
    from types import SimpleNamespace

    root = SimpleNamespace(doc={"feedback_stats": {"judge": {"n": 1, "avg": 1.0, "sources": [source]}}})
    return list(langsmith._from_statistics(root)["judge"][1])  # type: ignore[arg-type]


@pytest.mark.parametrize("levels", [TEXT_LIMIT, TEXT_LIMIT + 1, *OVER])
def test_json_text_inside_a_value_is_read_to_64_levels_and_as_text_past_them(levels: int, uncounted: None) -> None:
    read = levels <= TEXT_LIMIT
    source = _nested_in('{"type":"model","deep":', "}", 1, levels)
    assert _feedback_types(source) == (["model"] if read else [])
    items = _nested_in('[{"id":"a","deep":', "}]", 2, levels)
    assert braintrust._classified([{"classifications": {"label": items}}]) == ({"label": "a"} if read else {})
    exception = _nested_in('{"type":"ValueError","message":"m","deep":', "}", 1, levels)
    assert weave.exception_of(exception) == (("ValueError", "m") if read else (None, exception))


# ---------- the pull's reading of a service's answer ----------


def _service(monkeypatch: pytest.MonkeyPatch, raw: bytes) -> Any:
    from poisson_trace.ingest import pulling

    service = pulling._Service("https://api.example.test", "k", name="LangSmith")
    monkeypatch.setattr(service, "_answer", lambda method, path, body, sent: (f"{method} {path}", raw))
    return service


@pytest.mark.parametrize("levels", [LIMIT, *OVER])
def test_the_pull_reads_an_answer_to_the_limit_and_fails_past_it(monkeypatch: pytest.MonkeyPatch, levels: int, uncounted: None) -> None:
    from poisson_trace import look

    deep = ("[" * levels + "]" * levels).encode("ascii")
    for ask in ("ask", "ask_lines"):
        service = _service(monkeypatch, deep + b"\n" if ask == "ask_lines" else deep)

        def call(service: Any = service, ask: str = ask) -> Any:
            return service.ask_lines("POST", "/runs/query", {}) if ask == "ask_lines" else service.ask("GET", "/runs")

        if levels <= LIMIT:
            assert call() is not None
            continue
        with pytest.raises(look.Failed) as failed:
            call()
        assert f"LangSmith's answer to {'POST /runs/query' if ask == 'ask_lines' else 'GET /runs'} is {TOO_DEEP}" in str(failed.value)
        assert str(failed.value).endswith("nothing was saved")


# ---------- the characters of a value read to the limit ----------


@pytest.mark.parametrize("levels", [LIMIT, 490, 491, 20_000])
def test_the_characters_of_a_value_are_counted_at_any_depth(levels: int) -> None:
    value: Any = ["ab", 1, None, {"k": "cde", "t": True}]
    for _ in range(levels - 2):
        value = [value]
    for count in (langsmith.chars, braintrust.chars, weave.chars):
        assert count(value) == 2 + 1 + 3 + 4  # "ab", 1, "cde", true; null is nothing


@pytest.mark.parametrize("value", ["", "abc", 0, 1.5, False, {}, [], {"a": [1, "xy", None, {"b": 2.25}]}, [[["deep"]], "x"]], ids=repr)
def test_the_characters_of_a_value_are_what_they_were(value: Any) -> None:
    def counted(v: Any) -> int:
        if v is None:
            return 0
        if isinstance(v, str):
            return len(v)
        if isinstance(v, dict):
            return sum(counted(x) for x in v.values())
        if isinstance(v, list):
            return sum(counted(x) for x in v)
        return len(json.dumps(v))

    for count in (langsmith.chars, braintrust.chars, weave.chars):
        assert count(value) == counted(value)


@pytest.mark.parametrize("cell", [("langsmith", "inputs"), ("langsmith", "outputs"), ("braintrust", "input"), ("braintrust", "output")])
def test_a_csv_s_input_or_output_cell_is_read_to_the_limit(tmp_path: Path, cell: tuple[str, str]) -> None:
    reader, column = cell
    command, source, _, options = CSVS[reader]
    path = _csv(source, tmp_path / "export.csv", column, LIMIT)
    ran = trace_import([command, path, *options, "--store", tmp_path / "store", "--run", "r"])
    assert ran.code == 0, ran.text
