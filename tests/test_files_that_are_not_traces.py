"""A file given to ``import otel`` that is not a trace file is refused by its name.

OTLP's three signals share the numbers of their outer fields, and protobuf keeps a field it does
not know without a word, so many a message that is no trace parses as a batch with no span in it.
What a protobuf batch is, is told by what its items hold: spans with their two ids, metrics with a
name and data, log records with anything in them.

- NT-1: another protobuf message is refused as not OTLP protobuf, alone and in a folder beside
  traces, where it was passed over and counted among the log and metric batches.
- NT-2: a file of logs, of metrics or of both, with no span, is refused naming what it holds.
- NT-3: a metric whose name and description are as long as a span's two ids is a metric, and a span
  whose bytes also read as a metric's is a span.
- NT-4: a batch with no items, whose bytes are the same whichever signal it is of, is passed over
  and counted beside traces, and alone holds no span.
- NT-5: a field a later OTLP adds to a batch changes nothing of what it is, whatever its signal.
- NT-6: one body of more than 256 MB is refused as too big, not as another format; so is a
  Zstandard frame that does not say its size and holds more than is read.
- NT-7: a JSON file that holds none of the signals is told which keys are looked for.
"""

from __future__ import annotations

import struct
from pathlib import Path
from typing import Any

import pytest

from otel_support import (
    EPOCH,
    MB,
    batch,
    conversation,
    counts,
    event,
    imported,
    logs_request,
    metrics_request,
    nothing_written,
    otel_argv,
    protobuf_body,
    refused,
    request,
    span,
    sparse,
    write,
    write_json,
    write_jsonl,
)
from signals_support import run_import

RUN = "r"
NOT_OTLP = "is not an OpenTelemetry trace file: it is not OTLP protobuf"


def _traces(*numbers: int) -> dict[str, Any]:
    return request(batch([s for n in numbers for s in conversation(n, f"c{n:02d}").spans]))


def _message(signal: str, payload: dict[str, Any]) -> bytes:
    """A logs or metrics request's bytes."""
    from google.protobuf import json_format
    from opentelemetry.proto.collector.logs.v1.logs_service_pb2 import ExportLogsServiceRequest
    from opentelemetry.proto.collector.metrics.v1.metrics_service_pb2 import (
        ExportMetricsServiceRequest,
    )

    kind = {"logs": ExportLogsServiceRequest, "metrics": ExportMetricsServiceRequest}[signal]
    return bytes(json_format.ParseDict(payload, kind()).SerializeToString())


def _logs() -> dict[str, Any]:
    return {"resourceLogs": [{"scopeLogs": [{"logRecords": [
        {"timeUnixNano": str(EPOCH), "severityText": "INFO", "body": {"stringValue": "started"}}]}]}]}


def _strays() -> dict[str, bytes]:
    """Messages of protobuf's own types, each of which parses as an OTLP batch or does not."""
    from google.protobuf.descriptor_pb2 import FileDescriptorProto
    from google.protobuf.struct_pb2 import Value
    from google.protobuf.timestamp_pb2 import Timestamp
    from google.protobuf.wrappers_pb2 import Int64Value

    return {
        "a time": Timestamp(seconds=1_780_000_000, nanos=5).SerializeToString(),
        "a whole number": Int64Value(value=7).SerializeToString(),
        "a number": Value(number_value=0.5).SerializeToString(),
        "a schema": FileDescriptorProto(name="shop.proto", package="shop").SerializeToString(),
    }


STRAYS = ("a time", "a whole number", "a number", "a schema")


# ---------- NT-1 ----------


@pytest.mark.parametrize("which", STRAYS)
def test_nt_1_another_protobuf_message_alone_is_refused(tmp_path: Path, which: str) -> None:
    path = write(tmp_path / "in" / "other.pb", _strays()[which])
    line = refused(run_import(otel_argv(path, tmp_path / "s", RUN)))
    assert line == f"error: {path} {NOT_OTLP}"
    assert nothing_written(tmp_path / "s")


@pytest.mark.parametrize("which", STRAYS)
def test_nt_1_another_protobuf_message_beside_traces_is_refused(tmp_path: Path, which: str) -> None:
    write_json(tmp_path / "in" / "chain.json", _traces(1, 2))
    path = write(tmp_path / "in" / "other.pb", _strays()[which])
    line = refused(run_import(otel_argv(tmp_path / "in", tmp_path / "s", RUN)))
    assert line == f"error: {path} {NOT_OTLP}"
    assert nothing_written(tmp_path / "s")


# ---------- NT-2 ----------


@pytest.mark.parametrize(("which", "said"), [
    ("logs", "logs"), ("metrics", "metrics"), ("both", "logs and metrics")])
def test_nt_2_a_json_file_with_no_span_says_what_it_holds(tmp_path: Path, which: str, said: str) -> None:
    lines = {"logs": [logs_request([])], "metrics": [metrics_request()],
             "both": [metrics_request(), logs_request([])]}[which]
    path = write_jsonl(tmp_path / "in" / "a.jsonl", *lines)
    line = refused(run_import(otel_argv(path, tmp_path / "s", RUN)))
    assert line == f"error: {path} holds OpenTelemetry {said} and no span; this reader reads traces"


@pytest.mark.parametrize("signal", ["logs", "metrics"])
def test_nt_2_a_protobuf_file_with_no_span_says_what_it_holds(tmp_path: Path, signal: str) -> None:
    body = _message(signal, _logs() if signal == "logs" else metrics_request())
    path = write(tmp_path / "in" / "a.pb", body)
    line = refused(run_import(otel_argv(path, tmp_path / "s", RUN)))
    assert line == f"error: {path} holds OpenTelemetry {signal} and no span; this reader reads traces"
    write_json(tmp_path / "in" / "chain.json", _traces(1))
    data = imported(otel_argv(tmp_path / "in", tmp_path / "s", RUN))
    assert data["rows"] == 1 and counts(data)["log and metric batches skipped"] == 1


# ---------- NT-3 ----------


def test_nt_3_a_metric_whose_names_are_as_long_as_a_span_s_ids_is_a_metric(tmp_path: Path) -> None:
    point = {"asInt": "1", "timeUnixNano": str(EPOCH)}
    metric = {"name": "queue.depth.peak", "description": "messages", "sum": {"dataPoints": [point]}}
    assert (len(metric["name"]), len(metric["description"])) == (16, 8)
    path = write(tmp_path / "in" / "m.pb", _message("metrics", {
        "resourceMetrics": [{"scopeMetrics": [{"metrics": [metric]}]}]}))
    line = refused(run_import(otel_argv(path, tmp_path / "s", RUN)))
    assert line == f"error: {path} holds OpenTelemetry metrics and no span; this reader reads traces"
    write_json(tmp_path / "in" / "chain.json", _traces(1))
    data = imported(otel_argv(tmp_path / "in", tmp_path / "s", RUN))
    assert data["rows"] == 1 and counts(data)["log and metric batches skipped"] == 1
    assert counts(data)["spans"] == len(conversation(1).spans)


def test_nt_3_a_span_that_also_reads_as_a_metric_is_a_span(tmp_path: Path) -> None:
    from opentelemetry.proto.collector.metrics.v1.metrics_service_pb2 import (
        ExportMetricsServiceRequest,
    )

    held = span("31" * 16, "32" * 8, "", EPOCH, EPOCH + 1_000, events=[event("start", EPOCH, {})])
    body = protobuf_body(request(batch([held])))
    ((metric,),) = [[m for s in r.scope_metrics for m in s.metrics]
                    for r in ExportMetricsServiceRequest.FromString(body).resource_metrics]
    assert metric.name == "1" * 16 and metric.WhichOneof("data") == "summary"
    data = imported(otel_argv(write(tmp_path / "a.pb", body), tmp_path / "s", RUN, case="none"))
    assert data["rows"] == 1 and counts(data)["spans"] == 1


# ---------- NT-4 ----------


@pytest.mark.parametrize("signal", ["logs", "metrics", "traces"])
def test_nt_4_a_batch_with_no_items_is_passed_over(tmp_path: Path, signal: str) -> None:
    held = {"resource": {"attributes": [{"key": "service.name", "value": {"stringValue": "app"}}]}}
    body = protobuf_body({"resourceSpans": [held]}) if signal == "traces" else _message(
        signal, {f"resource{signal.title()}": [held]})
    path = write(tmp_path / "in" / "empty.pb", body)
    line = refused(run_import(otel_argv(path, tmp_path / "s", RUN)))
    assert line == f"error: {path} holds no span; this reader reads traces"
    write_json(tmp_path / "in" / "chain.json", _traces(1))
    data = imported(otel_argv(tmp_path / "in", tmp_path / "s", RUN))
    assert data["rows"] == 1 and counts(data)["log and metric batches skipped"] == 1


# ---------- NT-5 ----------


LATER = b"\xfa\x01\x03new"  # field 31 of the request, a text


def test_nt_5_a_field_otlp_does_not_have_yet_changes_no_row(tmp_path: Path) -> None:
    path = write(tmp_path / "in" / "a.pb", protobuf_body(_traces(1, 2)) + LATER)
    assert imported(otel_argv(path, tmp_path / "s", RUN))["rows"] == 2


@pytest.mark.parametrize("signal", ["logs", "metrics"])
def test_nt_5_a_field_otlp_does_not_have_yet_makes_no_stranger(tmp_path: Path, signal: str) -> None:
    write_json(tmp_path / "in" / "chain.json", _traces(1))
    write(tmp_path / "in" / "a.pb", _message(signal, _logs() if signal == "logs" else metrics_request()) + LATER)
    data = imported(otel_argv(tmp_path / "in", tmp_path / "s", RUN))
    assert data["rows"] == 1 and counts(data)["log and metric batches skipped"] == 1


# ---------- NT-6 ----------

TOO_BIG = "holds a protobuf message of more than 256 MB, which is read whole"


def test_nt_6_one_body_over_the_limit_is_said_to_be_too_big(tmp_path: Path) -> None:
    head = b"\x0a\x80\x80\x80\x96\x01"  # field 1, a message of 300 MB
    path = sparse(tmp_path / "in" / "big.pb", head, 300 * MB)
    line = refused(run_import(otel_argv(path, tmp_path / "s", RUN)))
    assert line.startswith(f"error: {path} {TOO_BIG}"), line
    assert nothing_written(tmp_path / "s")


def test_nt_6_a_long_file_that_opens_as_no_body_is_not_protobuf(tmp_path: Path) -> None:
    path = sparse(tmp_path / "in" / "big.pb", b"\x00\x00\x00\x05hello", 300 * MB)
    line = refused(run_import(otel_argv(path, tmp_path / "s", RUN)))
    assert line == f"error: {path} {NOT_OTLP}"


@pytest.mark.parametrize(("suffix", "said"), [
    (".pb.zst", TOO_BIG), (".jsonl.zst", "holds a JSON document or line of more than 256 MB")])
def test_nt_6_a_zstandard_frame_of_no_told_size_over_the_limit(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                                              suffix: str, said: str) -> None:
    import zstandard

    from poisson_trace.ingest import otel_files

    payload = _traces(1, 2, 3)
    body = protobuf_body(payload) if suffix == ".pb.zst" else write_jsonl(tmp_path / "a.jsonl", payload).read_bytes()
    frame = zstandard.ZstdCompressor(write_content_size=False).compress(body)
    assert zstandard.frame_content_size(frame) == -1 and len(frame) < 4000 < len(body)
    path = write(tmp_path / "in" / f"big{suffix}", struct.pack(">I", len(frame)) + frame)
    assert imported(otel_argv(path, tmp_path / "whole", RUN))["rows"] == 3
    monkeypatch.setattr(otel_files, "MOST", 4000)
    line = refused(run_import(otel_argv(path, tmp_path / "s", RUN)))
    assert said in line and "cannot be read" not in line, line
    assert nothing_written(tmp_path / "s")


def test_nt_6_a_damaged_zstandard_frame_still_cannot_be_read(tmp_path: Path) -> None:
    import zstandard

    frame = zstandard.ZstdCompressor(write_content_size=False).compress(protobuf_body(_traces(1)))
    cut = frame[: len(frame) // 2]
    path = write(tmp_path / "in" / "cut.pb.zst", struct.pack(">I", len(cut)) + cut)
    line = refused(run_import(otel_argv(path, tmp_path / "s", RUN)))
    assert "its compressed bytes cannot be read" in line, line


# ---------- NT-7 ----------


def test_nt_7_a_json_file_with_none_of_the_signals_is_told_what_is_looked_for(tmp_path: Path) -> None:
    path = write(tmp_path / "in" / "a.json", b'{"spans": []}')
    line = refused(run_import(otel_argv(path, tmp_path / "s", RUN)))
    assert line == (f"error: {path} is not an OpenTelemetry trace file: it holds no resourceSpans, resourceLogs or "
                    "resourceMetrics, nor the data list of spans Phoenix exports")
