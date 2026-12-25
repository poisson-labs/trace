"""``import inspect`` reads an unpacked log whose folder holds a file name that is not UTF-8.

Linux takes any bytes as a file name. Python reads the ones that are not UTF-8 as lone surrogates,
which have no UTF-8 bytes, and the digest of the folder's listing ended in an unexpected failure.
They are digested as the bytes the surrogates would be written as, as a conversation's id is
(``rows.source_id``); every other log keeps the digest it had. A file system that refuses such a
name (macOS's does) is stood in for by a listing that holds one."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any

import pytest

from look_support import trace
from poisson_trace.ingest import inspect as reader

LOG = next((Path(__file__).parent / "fixtures" / "ingest" / "inspect").glob("*.json"))
#: ``café.json`` as Latin-1 writes it.
RAW = b"caf\xe9.json"


def _unpacked(folder: Path) -> Path:
    log = json.loads(LOG.read_text(encoding="utf-8"))
    samples = log.pop("samples")
    (folder / "samples").mkdir(parents=True)
    (folder / "header.json").write_text(json.dumps(log), encoding="utf-8")
    for i, sample in enumerate(samples):
        (folder / "samples" / f"s{i}.json").write_text(json.dumps(sample), encoding="utf-8")
    return folder


def _digest(folder: Path, names: dict[str, str]) -> str:
    """The digest the reader documents: of the files' ``sha256  path`` lines, by path."""
    held = {names.get(p.name, p.name): p.read_bytes() for p in (folder / "samples").iterdir()}
    lines = [f"{hashlib.sha256((folder / 'header.json').read_bytes()).hexdigest()}  header.json\n"]
    lines += [f"{hashlib.sha256(held[name]).hexdigest()}  samples/{name}\n" for name in sorted(held)]
    return hashlib.sha256("".join(lines).encode("utf-8", "surrogatepass")).hexdigest()


def test_a_log_with_plain_names_keeps_its_digest(tmp_path: Path) -> None:
    folder = _unpacked(tmp_path / "log")
    assert reader._load(folder).sha256 == _digest(folder, {})


def test_a_file_name_that_is_not_utf_8_is_digested(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    folder = _unpacked(tmp_path / "log")
    odd = os.fsdecode(RAW)

    class Named(type(folder)):  # type: ignore[misc]
        """A sample's path whose listing holds the name the file system would not take."""

        def relative_to(self, *other: Any) -> Any:
            return Path(str(super().relative_to(*other)).replace("s0.json", odd))

    listed = type(folder).iterdir
    monkeypatch.setattr(type(folder), "iterdir", lambda self: (Named(p) for p in listed(self)))
    log = reader._load(folder)
    monkeypatch.undo()
    assert log.sha256 == hashlib.sha256("".join(
        f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {name}\n"
        for p, name in [(folder / "header.json", "header.json"),
                        *((p, f"samples/{odd if p.name == 's0.json' else p.name}") for p in sorted((folder / "samples").iterdir()))]
    ).encode("utf-8", "surrogatepass")).hexdigest()


def test_the_import_reads_such_a_log(tmp_path: Path) -> None:
    folder = _unpacked(tmp_path / "log")
    odd = os.fsencode(folder / "samples") + b"/" + RAW
    try:
        os.rename(os.fsencode(folder / "samples" / "s0.json"), odd)
    except OSError:
        pytest.skip("this file system takes no name that is not UTF-8")
    ran = trace(["import", "inspect", str(folder), "--store", str(tmp_path / "st"), "--run", "old", "--json"])
    assert ran.code == 0, ran.text
    (file,) = ran.json()["files"]
    assert file["sha256"] == _digest(folder, {})
