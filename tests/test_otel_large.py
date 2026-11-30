"""The OpenTelemetry reader on a very large file: one million spans, imported and measured.

- A JSON Lines file of one million spans imports as one run: a capture's lines written over
  and over, each copy with trace and span ids of its own, read a line at a time. Every
  conversation of every copy is a row, with the outcomes the capture's answer key gives, and
  no planted text reaches the store. The import's time and its peak memory are printed for the
  integration page, which states what was measured and on what machine; they are held to no
  figure, since a figure is measured and not promised.

The file is about 1.6 GB and the import holds several gigabytes: this is the slow lane's.
"""

from __future__ import annotations

import json
import os
import platform
import resource
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import pytest

from otel_support import CASES, PLANTED, REPEATS, otlp, primary, traces_of

SPANS = 1_000_000


def _copy(doc: Any, tag: str) -> Any:
    """A document with every trace, span and parent id opened by ``tag``: ids of its own."""
    if isinstance(doc, list):
        return [_copy(item, tag) for item in doc]
    if isinstance(doc, dict):
        return {key: tag + value[8:] if key in ("traceId", "spanId", "parentSpanId") and value else _copy(value, tag)
                for key, value in doc.items()}
    return doc


def _write(path: Path, source: Path, spans: int) -> tuple[int, int]:
    """Write ``source``'s lines to ``path`` until it holds at least ``spans`` spans; the spans
    and the copies written."""
    lines = [json.loads(line) for line in source.read_text(encoding="utf-8").splitlines() if line.strip()]
    each = len(otlp(source))
    copies = -(-spans // each)
    with path.open("w", encoding="utf-8") as f:
        for k in range(copies):
            tag = f"{k:08x}"
            for doc in lines:
                f.write(json.dumps(_copy(doc, tag), separators=(",", ":")) + "\n")
    return each * copies, copies


@pytest.mark.slow
def test_a_million_spans_import_as_one_run(tmp_path: Path) -> None:
    source = primary("datadog", "old")
    conversations = len(traces_of(otlp(source)))
    assert conversations == len(CASES) * REPEATS
    big = tmp_path / "traces" / "big.jsonl"
    big.parent.mkdir()
    spans, copies = _write(big, source, SPANS)
    assert spans >= SPANS and PLANTED.search(big.read_bytes()[:4_000_000])
    store = tmp_path / "store"
    env = {k: v for k, v in os.environ.items() if k != "CI"}
    began = time.monotonic()
    ran = subprocess.run(
        [sys.executable, "-m", "poisson_trace.ingest.cli", "otel", str(big), "--store", str(store), "--run", "big", "--episode-from", "trace",
         "--case-from", "attr:case.id", "--outcome-from", "status", "--json"],
        capture_output=True, text=True, env=env, check=False)
    seconds = time.monotonic() - began
    assert ran.returncode == 0, ran.stderr[-2000:]
    peak = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
    peak_mb = peak / (1024 * 1024) if sys.platform == "darwin" else peak / 1024
    data = json.loads(ran.stdout)
    assert data["counts"]["spans"] == spans and data["counts"]["traces"] == copies * conversations
    assert data["rows"] == copies * conversations and data["cases"] == len(CASES)
    assert data["repeats"] == {"min": copies * REPEATS, "max": copies * REPEATS}
    assert data["outcomes"] == {"met": copies * 10, "missed": copies * 6}
    for path in store.rglob("*"):
        if path.is_file():
            assert not PLANTED.search(path.read_bytes()), path
    print(f"\nmeasured: {spans:,} spans in {copies * conversations:,} conversations, a JSON Lines file of "
          f"{big.stat().st_size / 1024**3:.2f} GB, imported in {seconds:.0f} s with a peak of {peak_mb / 1024:.1f} GB of memory, "
          f"on {platform.machine()} {platform.system()} {platform.release()}, Python {platform.python_version()}")
