"""The files the OpenTelemetry reader takes in, read as OTLP documents.

A document is one ``ExportTraceServiceRequest`` as OTLP's JSON encoding writes it: a mapping
holding ``resourceSpans`` (or ``resourceLogs`` or ``resourceMetrics``), in lowerCamelCase or
snake_case. ``documents(path)`` yields a file's documents one at a time, whatever form the file
is in:

- OTLP JSON Lines, a document a line (the Collector's file exporter, the SDK's JSON file
  exporter), and one JSON document, compact or pretty-printed. The form is told by the content,
  not the name: a file whose first line that is not blank is a whole document is JSON Lines;
  any other is one document. Phoenix's span export (``{"data": [spans], ...}``) is a document.
- OTLP protobuf (``.pb``, ``.binpb``, ``.proto``): the Collector's stream, each message after
  its 4-byte big-endian length, or one body. Read with ``opentelemetry-proto``, which the
  ``otel`` extra brings, and handed on in the JSON encoding's shape.
- each of those under gzip (``.gz``), or under Zstandard (``.zst``, with ``zstandard``, also the
  extra's): one stream, or the Collector's default of a length-prefixed frame a batch.

JSON Lines, protobuf streams and framed Zstandard files are read a record at a time. One
document, line, body or message is read whole, and the most read whole is 256 MB: a plain file
that is one document is refused from its length before it is parsed, anything else at the
256 MB mark as it is read.

Standard library only, but for the two packages of the extra, which are imported where such a
file is read and nowhere else.
"""

from __future__ import annotations

import gzip
import hashlib
import io
import json
import re
import struct
import zlib
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from itertools import accumulate
from pathlib import Path
from typing import Any, BinaryIO

from poisson_trace.ingest.rows import Refusal
from poisson_trace.look import why

#: The most one document, line, body or framed message may hold, in bytes.
MOST = 256 * 1024 * 1024
TEXT: tuple[str, ...] = (".jsonl", ".json")
BINARY: tuple[str, ...] = (".binpb", ".proto", ".pb")
PACKED: tuple[str, ...] = (".gz", ".zst")

#: The keys a document holds its signals under, in OTLP's two spellings.
SPANS: tuple[str, ...] = ("resourceSpans", "resource_spans")
LOGS: tuple[str, ...] = ("resourceLogs", "resource_logs")
METRICS: tuple[str, ...] = ("resourceMetrics", "resource_metrics")

_ZSTD_MAGIC = b"\x28\xb5\x2f\xfd"
#: The first byte of an OTLP protobuf body, whatever its signal: its field 1, a message.
_FIRST_FIELD = b"\x0a"
_READS = "it reads .json, .jsonl, .pb, .binpb and .proto, each also as .gz or .zst"
_JSON_LINES = (
    "write the traces as JSON Lines, which are read a line at a time (the Collector's file "
    "exporter writes them)"
)
_NOT_PROTOBUF = "it is not OTLP protobuf"
_SMALLER = "have the exporter send smaller batches, which are read a message at a time"


@dataclass(frozen=True)
class Form:
    """What a file's name says of it: ``text`` or ``binary``, and how it is packed (``gz``,
    ``zst`` or None)."""

    kind: str
    packing: str | None
    extension: str


def form(path: Path) -> Form | None:
    """The form the file's name tells, or None for a name the reader does not read."""
    name = path.name.lower()
    packing = None
    for packed in PACKED:
        if name.endswith(packed):
            packing, name = packed[1:], name[: -len(packed)]
            break
    for extension in TEXT:
        if name.endswith(extension):
            return Form("text", packing, extension)
    for extension in BINARY:
        if name.endswith(extension):
            return Form("binary", packing, extension)
    return None


def sha256(path: Path) -> str:
    """The digest of the file's bytes as they are on disk."""
    digest = hashlib.sha256()
    try:
        with open(path, "rb") as f:
            for block in iter(lambda: f.read(1024 * 1024), b""):
                digest.update(block)
    except OSError as e:
        raise Refusal(f"{path} could not be read: {why(e)}") from e
    return digest.hexdigest()


def spelt(size: int) -> str:
    """A size in the unit a person reads it in."""
    if size >= 1024**3:
        return f"{size / 1024**3:.1f} GB"
    return f"{max(1, round(size / (1024 * 1024)))} MB"


def marked(doc: Any) -> bool:
    """Whether a JSON value is an OTLP document: a mapping holding one of the signals' keys, or
    Phoenix's span export."""
    if not isinstance(doc, Mapping):
        return False
    if any(key in doc for key in (*SPANS, *LOGS, *METRICS)):
        return True
    return phoenix(doc)


def phoenix(doc: Mapping[str, Any]) -> bool:
    """Whether a document is Phoenix's span export: a ``data`` list of spans."""
    held = doc.get("data")
    if not isinstance(held, list):
        return False
    return not held or (isinstance(held[0], Mapping) and "span_id" in held[0])


# ---------- refusals ----------


def _not_otlp(path: Path, reason: str) -> Refusal:
    return Refusal(f"{path} is not an OpenTelemetry trace file: {reason}")


def _too_long(path: Path) -> Refusal:
    return Refusal(
        f"{path} holds a JSON document or line of more than 256 MB, which is read whole, and "
        f"the most read whole is 256 MB: {_JSON_LINES}"
    )


def _too_big_a_message(path: Path) -> Refusal:
    return Refusal(
        f"{path} holds a protobuf message of more than 256 MB, which is read whole, and the "
        f"most read whole is 256 MB: {_SMALLER}"
    )


def not_read(path: Path) -> Refusal:
    return Refusal(f"{path} is not a file the OpenTelemetry reader reads: {_READS}")


def _no_protobuf(path: Path) -> Refusal:
    return Refusal(
        f"{path} is OTLP protobuf, which this install reads only with the otel extra: pip "
        "install 'poisson-trace[otel]', or have the Collector's file exporter write format: json"
    )


def _no_zstandard(path: Path) -> Refusal:
    return Refusal(
        f"{path} is Zstandard-compressed, which this install reads only with the otel extra: "
        "pip install 'poisson-trace[otel]', or leave out the file exporter's compression"
    )


# ---------- the read ----------


def documents(path: Path) -> Iterator[Mapping[str, Any]]:
    """Each OTLP document of the file, in the file's order. A refusal names the file and says
    why; nothing of a refused file has been handed on that the caller may keep."""
    told = form(path)
    if told is None:
        raise not_read(path)
    try:
        yield from _documents(path, told)
    except OSError as e:
        raise Refusal(f"{path} could not be read: {why(e)}") from e
    except (EOFError, zlib.error) as e:
        raise _not_otlp(path, f"its compressed bytes cannot be read ({why(e)})") from e


def _documents(path: Path, told: Form) -> Iterator[Mapping[str, Any]]:
    if told.packing == "zst":
        yield from _zstandard_documents(path, told)
        return
    with open(path, "rb") as raw:
        if told.packing == "gz":
            with gzip.open(raw, "rb") as unpacked:
                yield from _stream_documents(path, told, unpacked, None)  # type: ignore[arg-type]
        else:
            yield from _stream_documents(path, told, raw, path.stat().st_size)


def _stream_documents(
    path: Path, told: Form, stream: BinaryIO, size: int | None
) -> Iterator[Mapping[str, Any]]:
    """The documents of an unpacked stream; ``size`` is the stream's length where it is a plain
    file's, which says a document is too long before it is read."""
    if told.kind == "text":
        yield from _text_documents(path, stream, size)
    else:
        yield from _binary_documents(path, stream, size)


# ---------- how deep JSON is read ----------

#: The most levels of arrays and objects a line or a document of a file is decoded to, and a row
#: of a table or a line of a verdicts file. It is below every decoder's own depth: Python's stops
#: at about 1,000 levels on 3.11 and about 10,000 on 3.12 and 3.13, and on 3.14 it counts no
#: levels and reads until the C stack runs out, which is another depth on every platform. An
#: attribute value 64 levels deep, the reader's limit for one, sits about 200 levels into its
#: document. JSON text inside an attribute is read to that lower limit (``loads``'s ``levels``).
LEVELS = 512
_STRING = re.compile(r'"[^"\\]*+(?:\\.[^"\\]*+)*+"', re.DOTALL)
_STEP = {ord("["): 1, ord("{"): 1, ord("]"): -1, ord("}"): -1}
_NO_BRACKET = bytes(set(range(256)) - set(_STEP))


def _levels(text: str) -> int:
    """How deep the arrays and objects of a JSON text nest; a bracket inside a string is text."""
    brackets = _STRING.sub("", text).encode("utf-8", "surrogatepass").translate(None, _NO_BRACKET)
    return max(accumulate(map(_STEP.__getitem__, brackets)), default=0)


def _no_constant(word: str) -> Any:
    raise ValueError(f"{word} is not a JSON number")


def loads(text: str, levels: int = LEVELS, *, constants: bool = True) -> Any:
    """The value a JSON text encodes. JSON nested more than ``levels`` deep raises
    ``RecursionError`` before it is decoded; ``levels`` is below every decoder's own depth, so
    what is too deep to read does not depend on how deep the running Python's decoder goes.
    With ``constants`` false, text that holds
    ``NaN`` or ``Infinity``, which JSON has no number for, is not JSON (``ValueError``)."""
    # text with no more opening brackets than that cannot nest deeper, and is not measured
    if text.count("[") + text.count("{") > levels and _levels(text) > levels:
        raise RecursionError(f"JSON nested more than {levels} levels deep")
    return json.loads(text) if constants else json.loads(text, parse_constant=_no_constant)


def json_lines(text: str) -> Iterator[tuple[int, str]]:
    """The lines of a JSON Lines text that are not blank, each with its number from 1. A line ends
    at a line feed alone: a JSON string may hold any other separator as it is (U+2028 among them),
    and the carriage return before a line feed is white space to JSON."""
    for number, line in enumerate(text.split("\n"), start=1):
        if line.strip():
            yield number, line


# ---------- text: JSON Lines, or one document ----------


#: The most a line ending holds: what is read past the limit to see a line end at it.
_ENDING = len(b"\r\n")
_NO_SIGNAL = (
    "it holds no resourceSpans, resourceLogs or resourceMetrics, nor the data list of spans "
    "Phoenix exports"
)
_TOO_DEEP = "nested too deeply to read"


def _content(text: bytes) -> int:
    """The length of a line, or of a document, not counting one line ending at its end."""
    if text.endswith(b"\r\n"):
        return len(text) - 2
    if text.endswith(b"\n"):
        return len(text) - 1
    return len(text)


def _line(path: Path, stream: BinaryIO) -> bytes | None:
    """The next line, or None at the end; a line whose content, not counting its line ending,
    is more than 256 MB is refused once that much of it is read."""
    line = stream.readline(MOST + _ENDING)
    if not line:
        return None
    if _content(line) > MOST:
        raise _too_long(path)
    return line


def _decoded(path: Path, raw: bytes, *, first: bool = False) -> str:
    try:
        return raw.decode("utf-8-sig" if first else "utf-8")
    except UnicodeDecodeError:
        raise _not_otlp(path, "it is not UTF-8 text") from None


def _text_documents(path: Path, stream: BinaryIO, size: int | None) -> Iterator[Mapping[str, Any]]:
    number = 0
    while True:
        line = _line(path, stream)
        if line is None:
            raise _not_otlp(path, "it is empty")
        number += 1
        if line.strip():
            break
    deep = False
    try:
        doc = loads(_decoded(path, line, first=True))
    except ValueError:
        doc = None
    except RecursionError:
        # nested past what is decoded: a line of JSON Lines, or a document on one line
        doc, deep = None, True
    if marked(doc):
        assert isinstance(doc, Mapping)
        yield doc
        while True:
            line = _line(path, stream)
            if line is None:
                return
            number += 1
            if not line.strip():
                continue
            try:
                doc = loads(_decoded(path, line))
            except ValueError:
                raise _not_otlp(path, f"line {number} is not JSON") from None
            except RecursionError:
                raise _not_otlp(path, f"line {number} is {_TOO_DEEP}") from None
            if not isinstance(doc, Mapping):
                raise _not_otlp(path, f"line {number} is not a JSON object")
            yield doc
    # one document, read whole: refused from its length where the length is known
    if size is not None and size > MOST + _ENDING:
        raise Refusal(
            f"{path} is one JSON document of {spelt(size)}, which is read whole, and the most "
            f"read whole is 256 MB: {_JSON_LINES}"
        )
    rest = stream.read(MOST + _ENDING + 1 - len(line))
    if deep and rest.strip():
        # more follows the line: it is a line of JSON Lines, and is named as one
        raise _not_otlp(path, f"line {number} is {_TOO_DEEP}")
    whole = line + rest if rest else line
    if _content(whole) > MOST:
        raise _too_long(path)
    try:
        doc = loads(_decoded(path, whole, first=True))
    except ValueError:
        raise _not_otlp(path, "it is not JSON") from None
    except RecursionError:
        raise _not_otlp(path, f"it is {_TOO_DEEP}") from None
    if not marked(doc):
        raise _not_otlp(path, _NO_SIGNAL)
    assert isinstance(doc, Mapping)
    yield doc


def _batch_documents(path: Path, raw: bytes, where: str) -> Iterator[Mapping[str, Any]]:
    """The documents of one unpacked batch of JSON text: a document a line, each line held to
    the limit a line of a file is."""
    for line in raw.splitlines():
        if len(line) > MOST:
            raise _too_long(path)
        if not line.strip():
            continue
        try:
            doc = loads(_decoded(path, line, first=True))
        except ValueError:
            raise _not_otlp(path, f"{where} is not JSON") from None
        except RecursionError:
            raise _not_otlp(path, f"{where} is {_TOO_DEEP}") from None
        if not isinstance(doc, Mapping):
            raise _not_otlp(path, f"{where} is not a JSON object")
        yield doc


# ---------- protobuf ----------


def _exactly(stream: BinaryIO, n: int) -> bytes:
    """``n`` bytes of the stream, fewer only at its end."""
    parts = []
    left = n
    while left:
        block = stream.read(left)
        if not block:
            break
        parts.append(block)
        left -= len(block)
    return b"".join(parts)


def _tiles(data: bytes) -> list[tuple[int, int]] | None:
    """Where each message of a stream of length-prefixed messages starts and ends, when the
    bytes are exactly such a stream; else None, and they are one body."""
    out = []
    at = 0
    while at < len(data):
        if at + 4 > len(data):
            return None
        (n,) = struct.unpack(">I", data[at : at + 4])
        if n == 0 or at + 4 + n > len(data):
            return None
        out.append((at + 4, at + 4 + n))
        at += 4 + n
    return out or None


def _binary_documents(
    path: Path, stream: BinaryIO, size: int | None
) -> Iterator[Mapping[str, Any]]:
    decode = _decoder(path)
    if size is None or size <= MOST:
        data = _exactly(stream, MOST + 1)
        if len(data) <= MOST:
            if not data:
                raise _not_otlp(path, "it is empty")
            tiles = _tiles(data)
            if tiles is None:
                yield decode(data)
            else:
                for start, end in tiles:
                    yield decode(data[start:end])
            return
        # longer than is read whole: the Collector's stream, a message at a time
        stream = _Rest(data, stream)  # type: ignore[assignment]
    first = True
    while True:
        head = _exactly(stream, 4)
        if not head:
            return
        if len(head) < 4:
            raise _not_otlp(path, _NOT_PROTOBUF)
        (n,) = struct.unpack(">I", head)
        if n > MOST:
            raise _too_big_a_message(path)
        body = _exactly(stream, n)
        try:
            if len(body) < n:
                raise _not_otlp(path, _NOT_PROTOBUF)
            doc = decode(body)
        except Refusal:
            if first and head[:1] == _FIRST_FIELD:
                # no stream of messages, but one body: its first bytes are no length
                raise _too_big_a_message(path) from None
            raise
        first = False
        yield doc


class _Rest(io.RawIOBase):
    """Bytes already read, then the rest of the stream they were read from."""

    def __init__(self, head: bytes, rest: BinaryIO) -> None:
        self._head, self._rest = head, rest

    def read(self, n: int = -1) -> bytes:
        if self._head:
            out, self._head = self._head[:n], self._head[n:]
            return out
        return self._rest.read(n)


def _strange(message: Any, unknown: Any) -> bool:
    """Whether a batch with no items, or one of its resources and scopes, carries a field OTLP has
    none of there: the bytes are another protobuf message's."""
    if len(unknown(message)):
        return True
    for _, resources in message.ListFields():
        for resource in resources:
            if len(unknown(resource)):
                return True
            for field, scopes in resource.ListFields():
                if field.name.startswith("scope_") and any(len(unknown(s)) for s in scopes):
                    return True
    return False


def _decoder(path: Path) -> Any:
    """What turns one binary message into a document, or the refusal that names the extra. The
    packages are imported here, each time, and held nowhere else."""
    try:
        from google.protobuf import json_format
        from google.protobuf.message import DecodeError
        from google.protobuf.unknown_fields import UnknownFieldSet
        from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import (
            ExportTraceServiceRequest,
        )
    except ImportError:
        raise _no_protobuf(path) from None
    try:
        from opentelemetry.proto.collector.logs.v1.logs_service_pb2 import ExportLogsServiceRequest
        from opentelemetry.proto.collector.metrics.v1.metrics_service_pb2 import (
            ExportMetricsServiceRequest,
        )
    except ImportError:
        raise _no_protobuf(path) from None

    def parsed(kind: Any, body: bytes) -> Any:
        message = kind()
        try:
            message.ParseFromString(body)
        except DecodeError:
            return None
        return message

    def decode(body: bytes) -> Mapping[str, Any]:
        # the three signals share the numbers of their outer fields, and protobuf keeps a field
        # it does not know without a word: what a batch is, is told by what its items hold
        traces = parsed(ExportTraceServiceRequest, body)
        spans = [
            span
            for resource in (traces.resource_spans if traces is not None else ())
            for scope in resource.scope_spans
            for span in scope.spans
        ]
        identified = [s for s in spans if len(s.trace_id) == 16 and len(s.span_id) == 8]
        metrics = parsed(ExportMetricsServiceRequest, body)
        measured = [
            metric
            for resource in (metrics.resource_metrics if metrics is not None else ())
            for scope in resource.scope_metrics
            for metric in scope.metrics
            if metric.name
        ]
        # a metric whose name and description are as long as a span's two ids reads as a span
        # that has them and never started
        started = any(s.start_time_unix_nano for s in identified)
        if identified and (started or not any(m.WhichOneof("data") for m in measured)):
            doc: dict[str, Any] = json_format.MessageToDict(traces)
            return doc
        if traces is not None and not spans and not _strange(traces, UnknownFieldSet):
            # an empty batch, whose bytes are the same whichever signal it is of
            return {SPANS[0]: []}
        if measured:
            return {METRICS[0]: []}
        logs = parsed(ExportLogsServiceRequest, body)
        if logs is not None and any(
            record.ListFields()
            for resource in logs.resource_logs
            for scope in resource.scope_logs
            for record in scope.log_records
        ):
            held: dict[str, Any] = json_format.MessageToDict(logs)
            return held
        raise _not_otlp(path, _NOT_PROTOBUF)

    return decode


# ---------- Zstandard ----------


def _zstandard_documents(path: Path, told: Form) -> Iterator[Mapping[str, Any]]:
    try:
        import zstandard
    except ImportError:
        raise _no_zstandard(path) from None
    with open(path, "rb") as raw:
        head = raw.read(4)
        raw.seek(0)
        if not head:
            raise _not_otlp(path, "it is empty")
        try:
            if head == _ZSTD_MAGIC:
                # one stream over what the exporter would have written plain
                unpacked = zstandard.ZstdDecompressor().stream_reader(raw, read_across_frames=True)
                with io.BufferedReader(unpacked) as stream:
                    yield from _stream_documents(path, told, stream, None)
                return
            # the Collector's default: each batch compressed alone, after its 4-byte length
            decode = _decoder(path) if told.kind == "binary" else None
            number = 0
            while True:
                prefix = _exactly(raw, 4)
                if not prefix:
                    return
                number += 1
                (n,) = struct.unpack(">I", prefix) if len(prefix) == 4 else (0,)
                frame = _exactly(raw, n) if 0 < n <= MOST else b""
                if not frame or len(frame) < n:
                    raise _not_otlp(path, "it is neither a Zstandard stream nor framed batches")
                # a batch of text is unpacked with room for the ending of a line at the limit,
                # and its lines are then measured; a protobuf message is measured whole
                room = MOST + _ENDING if decode is None else MOST
                declared = zstandard.frame_content_size(frame)
                if declared > room:
                    raise _too_long(path) if decode is None else _too_big_a_message(path)
                try:
                    batch = zstandard.ZstdDecompressor().decompress(
                        frame, max_output_size=room + 1
                    )
                except zstandard.ZstdError:
                    # a frame that does not say its size fails here when it holds more than the
                    # room, as a damaged one does: which, is told by unpacking up to the room
                    with zstandard.ZstdDecompressor().stream_reader(frame) as unpacked:
                        batch = _exactly(unpacked, room + 1)
                    if len(batch) <= room:
                        raise
                if len(batch) > room:
                    raise _too_long(path) if decode is None else _too_big_a_message(path)
                if decode is None:
                    yield from _batch_documents(path, batch, f"batch {number}")
                else:
                    yield decode(batch)
        except zstandard.ZstdError as e:
            raise _not_otlp(path, f"its compressed bytes cannot be read ({why(e)})") from e


# ---------- the head, for the detector ----------

HEAD = 64 * 1024


def head(path: Path) -> bytes | None:
    """The first 64 KB of a text file, after gzip where it is gzipped; None for any other
    form, and for a file that cannot be read."""
    told = form(path)
    if told is None or told.kind != "text" or told.packing == "zst":
        return None
    try:
        if told.packing == "gz":
            with gzip.open(path, "rb") as unpacked:
                return unpacked.read(HEAD)
        with open(path, "rb") as raw:
            return raw.read(HEAD)
    except (OSError, EOFError, zlib.error):
        return None
