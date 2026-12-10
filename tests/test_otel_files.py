"""OR-1 to OR-9: the files the OpenTelemetry reader takes in.

- OR-1: one capture written as OTLP JSON Lines, as one JSON document, under gzip, and as a
  ``.json``-named JSON Lines file gives equal rows, equal stored traces and equal summary JSON
  but for the files block (the Collector's JSON Lines; the same spans re-wrapped here).
- OR-2: ids in lower-case hex, upper-case hex and base64; times as numbers and as strings;
  status codes as numbers and as names; lowerCamelCase and snake_case keys; the legacy
  ``instrumentationLibrarySpans``: all give the same rows, and every stored id is its own
  lower-case hex.
- OR-3: with the ``otel`` extra, the Collector's protobuf stream and a single protobuf body give
  the rows the JSON of the same capture gives.
- OR-4: with the extra, the Collector's Zstandard files, a batch at a time and as one stream,
  give the same rows.
- OR-5: without the extra (its modules hidden from the import), a protobuf or ``.zst`` file is
  refused in one line naming the extra and the Collector setting that avoids it, exit 1, nothing
  written; the import's help and the reader's still exit 0.
- OR-6: a folder of the Collector's rotated files is one run, and the order of the files and of
  their lines changes no row; a trace whose spans are split across two files is one
  conversation.
- OR-7: lines of logs or metrics are skipped and counted; a logs file given beside trace files
  changes no row read by status; files with no span at all are refused.
- OR-8: a file that is empty, not UTF-8, not JSON, with a line that is not JSON or not an object,
  or with no ``resourceSpans``, is refused naming the file and why; so is an extension the
  reader does not read. Each exit 1, nothing written.
- OR-9: one document, line or message over 256 MB is refused, nothing written: a pretty-printed
  document from its length before it is parsed; a file with no line end in its first 256 MB and
  a ``.gz`` file holding more than 256 MB on one line at the 256 MB mark.
"""

from __future__ import annotations

import gzip
import json
import random
from pathlib import Path
from typing import Any

import pytest

from otel_support import (
    MOST, OTEL, RUN, STARTED, batch, canonical, conversation, gzipped, hidden, imported, jsonl, logs_request,
    metrics_request, nothing_written, otel_argv, protobuf_body, protobuf_stream, refused, request, respell,
    rows, sparse, stored_trace, write, write_json, write_jsonl, EXTRA_MODULES,
)
from signals_support import run_import

COLLECTOR = OTEL / "collector"
OLD = ("--select", "attr:service.version=1.0.0")


def _import(files: Any, root: Path, *extra: Any) -> dict[str, Any]:
    return imported([*otel_argv(files, root, RUN, *extra), "--started", STARTED])


def _held(root: Path) -> bytes:
    """Every record and stored trace of the run, by case and repeat: what two imports that read
    the same spans must agree on."""
    out = []
    for row in rows(root, RUN):
        out.append(canonical([row["meta"]["trace_signals"], stored_trace(row), row["outcome"], row["config"], row["t"]]))
    return b"\n".join(out)


def _summary(data: dict[str, Any], root: Path) -> dict[str, Any]:
    """The summary but for the files block, with the store's path written ``<STORE>``."""
    held = {k: v for k, v in data.items() if k != "files"}
    held["counts"] = {k: v for k, v in held["counts"].items() if k != "log and metric batches skipped"}
    return json.loads(json.dumps(held).replace(str(root), "<STORE>"))


def _one_document(path: Path) -> dict[str, Any]:
    """Every line of a JSON Lines capture's spans, as one ``ExportTraceServiceRequest``."""
    out: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        doc = json.loads(line)
        out += doc.get("resourceSpans") or []
    return {"resourceSpans": out}


def _built(n: int = 4) -> dict[str, Any]:
    spans = []
    for i in range(1, n + 1):
        spans += conversation(i, f"c0{i}", outcome="fail" if i == 2 else "pass", root_error="TimeoutError" if i == 2 else None,
                              retried=i == 3).spans
    return request(batch(spans, {"service.name": "app", "service.version": "1.0.0"}))


# ---------- OR-1 ----------


def test_or_1_jsonl_one_document_gzip_and_a_json_named_jsonl_read_alike(tmp_path: Path) -> None:
    source = COLLECTOR / "traces.jsonl"
    text = source.read_bytes()
    forms = {
        "jsonl": write(tmp_path / "in" / "traces.jsonl", text),
        "document": write_json(tmp_path / "in" / "traces-doc.json", _one_document(source)),
        "compact": write_json(tmp_path / "in" / "traces-compact.json", _one_document(source), indent=None),
        "gzip": write(tmp_path / "in" / "traces.jsonl.gz", gzipped(text)),
        "named json": write(tmp_path / "in" / "traces-lines.json", text),
    }
    held, said = {}, {}
    for name, path in forms.items():
        root = tmp_path / name.replace(" ", "-")
        said[name] = _summary(_import(path, root, *OLD), root)
        held[name] = _held(root)
    first = next(iter(forms))
    for name in forms:
        assert held[name] == held[first], name
        assert said[name] == said[first], name


def test_or_1_the_built_spans_read_alike_in_every_wrapping(tmp_path: Path) -> None:
    payload = _built()
    forms = {
        "jsonl": write_jsonl(tmp_path / "in" / "a.jsonl", payload),
        "document": write_json(tmp_path / "in" / "b.json", payload),
        "gzip": write(tmp_path / "in" / "c.jsonl.gz", gzipped(jsonl(payload))),
        "gzip document": write(tmp_path / "in" / "d.json.gz", gzipped(json.dumps(payload, indent=2).encode())),
    }
    held = {name: (_import(path, tmp_path / str(i)), _held(tmp_path / str(i))) for i, (name, path) in enumerate(forms.items())}
    first = held["jsonl"]
    for name, (data, got) in held.items():
        assert got == first[1], name
        assert data["rows"] == 4 and data["outcomes"] == first[0]["outcomes"], name


# ---------- OR-2 ----------


SPELLINGS = {
    "upper-case ids": {"ids": "upper"},
    "base64 ids": {"ids": "base64"},
    "times as numbers": {"times": "number"},
    "status names": {"status": "name"},
    "snake_case keys": {"keys": "snake"},
    "legacy envelope": {"legacy": True},
    "all at once": {"ids": "base64", "times": "number", "status": "name", "keys": "snake"},
}


@pytest.mark.parametrize("spelling", list(SPELLINGS))
def test_or_2_every_spelling_gives_the_same_rows(tmp_path: Path, spelling: str) -> None:
    payload = _built()
    _import(write_jsonl(tmp_path / "in" / "plain.jsonl", payload), tmp_path / "plain")
    _import(write_jsonl(tmp_path / "in" / "spelled.jsonl", respell(payload, **SPELLINGS[spelling])), tmp_path / "spelled")
    assert _held(tmp_path / "spelled") == _held(tmp_path / "plain")


def test_or_2_every_stored_id_is_its_own_lower_case_hex(tmp_path: Path) -> None:
    payload = _built()
    _import(write_jsonl(tmp_path / "in" / "b64.jsonl", respell(payload, ids="base64")), tmp_path / "s")
    # keyed by span id alone: the built file has no span id in two traces (a span id two traces
    # of a conversation share is test_rf_24's, in test_reader_follow_up_import.py)
    built = {s["spanId"]: s["traceId"] for rs in payload["resourceSpans"] for ss in rs["scopeSpans"] for s in ss["spans"]}
    seen = set()
    for row in rows(tmp_path / "s", RUN):
        for span in stored_trace(row)["spans"]:
            assert span["span_id"] in built, span["span_id"]
            assert span["parent_id"] is None or span["parent_id"] in built
            assert span["attrs"]["otel.trace_id"] == built[span["span_id"]]
            seen.add(span["span_id"])
    assert seen == set(built)


# ---------- OR-3 ----------


def test_or_3_the_collector_s_protobuf_stream_reads_as_its_json(tmp_path: Path) -> None:
    _import(COLLECTOR / "traces.jsonl", tmp_path / "json", *OLD)
    _import(COLLECTOR / "traces.binpb", tmp_path / "proto", *OLD)
    assert _held(tmp_path / "proto") == _held(tmp_path / "json")


@pytest.mark.parametrize("suffix", [".binpb", ".pb", ".proto"])
def test_or_3_one_protobuf_body_reads_as_its_json(tmp_path: Path, suffix: str) -> None:
    payload = _built()
    _import(write_jsonl(tmp_path / "in" / "a.jsonl", payload), tmp_path / "json")
    _import(write(tmp_path / "in" / f"a{suffix}", protobuf_body(payload)), tmp_path / "proto")
    assert _held(tmp_path / "proto") == _held(tmp_path / "json")


def test_or_3_a_built_stream_of_several_messages_reads_as_its_json(tmp_path: Path) -> None:
    payload = _built()
    halves = [request(batch(payload["resourceSpans"][0]["scopeSpans"][0]["spans"][k::2], {"service.version": "1.0.0"})) for k in (0, 1)]
    _import(write_jsonl(tmp_path / "in" / "a.jsonl", *halves), tmp_path / "json")
    _import(write(tmp_path / "in" / "a.binpb", protobuf_stream(*halves)), tmp_path / "proto")
    assert _held(tmp_path / "proto") == _held(tmp_path / "json")


# ---------- OR-4 ----------


@pytest.mark.parametrize("name", ["traces.jsonl.zst", "native.jsonl.zst"])
def test_or_4_the_collector_s_zstandard_files_read_as_its_json(tmp_path: Path, name: str) -> None:
    _import(COLLECTOR / "traces.jsonl", tmp_path / "json", *OLD)
    _import(COLLECTOR / name, tmp_path / "zst", *OLD)
    assert _held(tmp_path / "zst") == _held(tmp_path / "json")


# ---------- OR-5 ----------


@pytest.mark.parametrize(("name", "words"), [
    ("traces.binpb", ("protobuf", "poisson-trace[otel]", "format: json")),
    ("traces.jsonl.zst", ("Zstandard", "poisson-trace[otel]", "compression")),
])
def test_or_5_without_the_extra_a_protobuf_or_zstandard_file_is_refused(tmp_path: Path, name: str, words: tuple[str, ...]) -> None:
    root = tmp_path / "s"
    with hidden(*EXTRA_MODULES):
        line = refused(run_import(otel_argv(COLLECTOR / name, root, RUN, *OLD)))
    assert str(COLLECTOR / name) in line or name in line, line
    for word in words:
        assert word in line, (word, line)
    assert nothing_written(root)


def test_or_5_without_the_extra_a_built_body_is_refused_and_the_helps_run(tmp_path: Path) -> None:
    from conftest import run_cli

    body = write(tmp_path / "in" / "a.pb", protobuf_body(_built()))
    with hidden(*EXTRA_MODULES):
        line = refused(run_import(otel_argv(body, tmp_path / "s", RUN)))
        assert "poisson-trace[otel]" in line, line
        assert run_import(["otel", "--help"]).code == 0
        assert run_import(["--help"]).code == 0
        with pytest.raises(SystemExit) as stopped:
            run_cli(["import", "otel", "--help"])
        assert stopped.value.code == 0
    assert nothing_written(tmp_path / "s")


# ---------- OR-6 ----------


def test_or_6_a_folder_of_rotated_files_is_one_run_in_any_order(tmp_path: Path) -> None:
    folder = COLLECTOR / "rotated"
    files = sorted(folder.iterdir())
    data = _import(folder, tmp_path / "folder")
    assert data["counts"]["conversations"] == 144 and data["rows"] == 144
    _import(list(reversed(files)), tmp_path / "files")
    assert _held(tmp_path / "files") == _held(tmp_path / "folder")
    shuffled = tmp_path / "shuffled"
    shuffled.mkdir()
    for k, path in enumerate(files):
        lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
        random.Random(k).shuffle(lines)
        (shuffled / f"{9 - k}-{path.name}").write_text("".join(lines), encoding="utf-8")
    _import(shuffled, tmp_path / "lines")
    assert _held(tmp_path / "lines") == _held(tmp_path / "folder")


def test_or_6_a_trace_split_across_two_files_is_one_conversation(tmp_path: Path) -> None:
    built = conversation(1, "c01")
    whole = write_jsonl(tmp_path / "whole" / "a.jsonl", request(batch(built.spans)))
    split = tmp_path / "split"
    write_jsonl(split / "a.jsonl", request(batch(built.spans[:2])))
    write_jsonl(split / "b.jsonl", request(batch(built.spans[2:])))
    data = _import(split, tmp_path / "s-split")
    _import(whole, tmp_path / "s-whole")
    assert data["rows"] == 1 and data["counts"]["conversations"] == 1 and data["counts"]["orphan spans"] == 0
    assert _held(tmp_path / "s-split") == _held(tmp_path / "s-whole")


# ---------- OR-7 ----------


def test_or_7_the_collector_s_mixed_file_skips_and_counts_its_logs(tmp_path: Path) -> None:
    source = COLLECTOR / "traces.jsonl"
    lines = [json.loads(line) for line in source.read_text(encoding="utf-8").splitlines() if line.strip()]
    no_span = sum(1 for doc in lines if not doc.get("resourceSpans"))
    assert no_span > 0
    data = _import(source, tmp_path / "s", *OLD)
    assert data["counts"]["log and metric batches skipped"] == no_span


def test_or_7_a_logs_file_beside_the_traces_changes_no_row_read_by_status(tmp_path: Path) -> None:
    traces, logs = OTEL / "datadog" / "old.jsonl", OTEL / "datadog" / "old-logs.jsonl"
    without = _import(traces, tmp_path / "a")
    beside = _import([traces, logs], tmp_path / "b")
    assert _held(tmp_path / "b") == _held(tmp_path / "a")
    assert without["counts"]["log and metric batches skipped"] == 0
    assert beside["counts"]["log and metric batches skipped"] == len(logs.read_text(encoding="utf-8").splitlines())
    assert beside["counts"]["evaluation results read"] == 0


def test_or_7_a_metrics_line_is_skipped_and_counted(tmp_path: Path) -> None:
    payload = _built(2)
    data = _import(write_jsonl(tmp_path / "in" / "a.jsonl", metrics_request(), payload, logs_request([])), tmp_path / "s")
    assert data["counts"]["log and metric batches skipped"] == 2 and data["rows"] == 2


@pytest.mark.parametrize("which", ["logs", "metrics", "both", "empty spans"])
def test_or_7_files_with_no_span_are_refused(tmp_path: Path, which: str) -> None:
    lines = {"logs": [logs_request([])], "metrics": [metrics_request()], "both": [logs_request([]), metrics_request()],
             "empty spans": [{"resourceSpans": []}]}[which]
    path = write_jsonl(tmp_path / "in" / "logs.jsonl", *lines)
    root = tmp_path / "s"
    line = refused(run_import(otel_argv(path, root, RUN)))
    assert "logs.jsonl" in line and "no span" in line, line
    assert nothing_written(root)


def test_or_7_a_capture_s_logs_file_alone_is_refused(tmp_path: Path) -> None:
    root = tmp_path / "s"
    line = refused(run_import(otel_argv(OTEL / "agent-framework" / "old-logs.jsonl", root, RUN)))
    assert "old-logs.jsonl" in line and "no span" in line, line
    assert nothing_written(root)


# ---------- OR-8 ----------

NOT_OTLP: dict[str, tuple[bytes, str]] = {
    "empty": (b"", "it is empty"),
    "not UTF-8": (b"\xff\xfe\x00{", "it is not UTF-8 text"),
    "not JSON": (b"<html>not a trace</html>\n", "it is not JSON"),
    "a line not JSON": (b'{"resourceSpans": []}\n{"resourceSpans": []}\n{"resourceSpans": []}\n{"resourceSpans": [\n', "line 4 is not JSON"),
    "a line not an object": (b'{"resourceSpans": []}\n{"resourceSpans": []}\n{"resourceSpans": []}\n[1, 2]\n', "line 4 is not a JSON object"),
    "no resourceSpans": (b'{"spans": [{"traceId": "ab"}]}\n', "it holds no resourceSpans"),
}


@pytest.mark.parametrize("case", list(NOT_OTLP))
def test_or_8_a_file_that_is_not_otlp_is_refused_saying_why(tmp_path: Path, case: str) -> None:
    data, reason = NOT_OTLP[case]
    path = write(tmp_path / "traces" / "run.json", data)
    root = tmp_path / "s"
    line = refused(run_import(otel_argv(path, root, RUN)))
    assert "run.json" in line and reason in line, line
    assert nothing_written(root)


@pytest.mark.parametrize("name", ["run.txt", "run.csv", "run.xml", "run.jsonl.bz2"])
def test_or_8_an_extension_the_reader_does_not_read_is_refused(tmp_path: Path, name: str) -> None:
    path = write(tmp_path / "traces" / name, jsonl(_built(1)))
    root = tmp_path / "s"
    line = refused(run_import(otel_argv(path, root, RUN)))
    assert name in line and ".jsonl" in line and ".binpb" in line, line
    assert nothing_written(root)


# ---------- OR-9 ----------


def test_or_9_a_document_over_256_mb_is_refused_from_its_length(tmp_path: Path) -> None:
    head = b'{\n  "resourceSpans": [\n    {\n      "resource": {},\n'
    path = sparse(tmp_path / "traces" / "all.json", head, MOST + 1024, b"\n  ]\n}\n")
    root = tmp_path / "s"
    line = refused(run_import(otel_argv(path, root, RUN)))
    assert "all.json" in line and "256 MB" in line and "JSON Lines" in line, line
    assert nothing_written(root)


def test_or_9_a_line_with_no_end_in_its_first_256_mb_is_refused(tmp_path: Path) -> None:
    head = jsonl(_built(1)) + b'{"resourceSpans": [{"resource": {}, "scopeSpans": [{"spans": ['
    path = sparse(tmp_path / "traces" / "long.jsonl", head, MOST + 8192)
    root = tmp_path / "s"
    line = refused(run_import(otel_argv(path, root, RUN)))
    assert "long.jsonl" in line and "256 MB" in line, line
    assert nothing_written(root)


def test_or_9_a_gzip_file_holding_more_than_256_mb_on_one_line_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "traces" / "big.jsonl.gz"
    path.parent.mkdir(parents=True)
    with gzip.open(path, "wb", compresslevel=1) as f:
        f.write(jsonl(_built(1)))
        f.write(b'{"resourceSpans": [{"resource": {"attributes": [{"key": "pad", "value": {"stringValue": "')
        block = b" " * (16 * 1024 * 1024)
        for _ in range(17):
            f.write(block)
        f.write(b'"}}]}}]}\n')
    assert path.stat().st_size < 4 * 1024 * 1024
    root = tmp_path / "s"
    line = refused(run_import(otel_argv(path, root, RUN)))
    assert "big.jsonl.gz" in line and "256 MB" in line, line
    assert nothing_written(root)

