"""Three refusals of a file that could not be read say why, in the system's own words, as every
reader's does: the verdicts file, a pull's record, and a file the record lists."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest

from poisson_trace.ingest import folder, verdicts
from poisson_trace.ingest.rows import Refusal


def _denied(monkeypatch: pytest.MonkeyPatch, name: str) -> None:
    """Reading ``name`` is refused as the system refuses it, whoever runs the test."""
    real = Path.read_bytes

    def read(self: Path) -> Any:
        if self.name == name:
            raise PermissionError(13, "Permission denied")
        return real(self)

    monkeypatch.setattr(Path, "read_bytes", read)


def _pull(root: Path) -> Path:
    root.mkdir()
    (root / "runs.json").write_text("[]", encoding="utf-8")
    listed = [{"path": "runs.json", "sha256": hashlib.sha256(b"[]").hexdigest()}]
    (root / "pull.json").write_text(json.dumps({"schema": folder.PULL_SCHEMA, "tool": "langsmith", "files": listed}), encoding="utf-8")
    return root


def test_the_verdicts_file(tmp_path: Path) -> None:
    with pytest.raises(Refusal) as said:
        verdicts._text(tmp_path / "no.csv")
    assert str(said.value) == f"the verdicts file {tmp_path / 'no.csv'} could not be read (No such file or directory); nothing was written"


def test_a_pull_s_record(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = _pull(tmp_path / "p")
    _denied(monkeypatch, "pull.json")
    with pytest.raises(Refusal, match=r"p/pull\.json could not be read \(Permission denied\)$"):
        folder.resolve(root)


def test_a_file_the_record_lists(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = _pull(tmp_path / "p")
    _denied(monkeypatch, "runs.json")
    with pytest.raises(Refusal, match=r"lists runs\.json, which could not be read \(Permission denied\)$"):
        folder.resolve(root)


def test_what_is_not_there_and_what_is_not_json_read_as_before(tmp_path: Path) -> None:
    root = _pull(tmp_path / "p")
    (root / "runs.json").unlink()
    with pytest.raises(Refusal, match=r"lists runs\.json, which is not in the folder$"):
        folder.resolve(root)
    (root / "pull.json").write_text("{", encoding="utf-8")
    with pytest.raises(Refusal, match=r"is not a pull record: it cannot be read as JSON$"):
        folder.resolve(root)
