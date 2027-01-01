"""The log of an import holds each of its events once, wherever Ctrl-C lands at its end.

An import stopped just after a line had reached ``events.jsonl``, and before the import had noted
that it had, wrote the line again as it stopped: two ``finished``, or two closing progress lines."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from run_record_support import events, manifest_json
from signals_support import run_import

from poisson_trace.ingest import writer

TABLE = "case,outcome\na,pass\nb,fail\nc,\n"
WHOLE = ["planned", "started", "progress", "progress", "finished"]


def _argv(tmp: Path) -> list[Any]:
    (tmp / "t.csv").write_text(TABLE, encoding="utf-8")
    return ["table", tmp / "t.csv", "--store", tmp / "s", "--run", "r", "--case-column", "case",
            "--outcome-column", "outcome", "--failed", "fail"]


def _stop_once(monkeypatch: pytest.MonkeyPatch, name: str, kind: str, nth: int) -> list[str]:
    """Ctrl-C once, right after ``_Log.<name>`` has done its work and the log's last line is the
    ``nth`` of its kind."""
    real: Callable[..., None] = getattr(writer._Log, name)
    hit: list[str] = []

    def stopped(self: writer._Log, *args: Any, **kwargs: Any) -> None:
        real(self, *args, **kwargs)
        if hit or not self.path.is_file():
            return
        said = [line for line in self.path.read_text(encoding="utf-8").splitlines() if f'"kind": "{kind}"' in line]
        if len(said) == nth and self.path.read_text(encoding="utf-8").endswith(f"{said[-1]}\n"):
            hit.append(kind)
            raise KeyboardInterrupt

    monkeypatch.setattr(writer._Log, name, stopped)
    return hit


@pytest.mark.parametrize("name", ["emit", "flush"])
@pytest.mark.parametrize(("kind", "nth"), [("finished", 1), ("progress", 2)], ids=["the last line", "the closing count"])
def test_a_line_that_was_written_is_not_written_again(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str, kind: str, nth: int) -> None:
    hit = _stop_once(monkeypatch, name, kind, nth)
    ran = run_import(_argv(tmp_path))
    assert hit == [kind] and ran.code == 130, ran.out + ran.err
    assert f"the run r was written whole to {tmp_path / 's'}" in ran.out, ran.out
    assert manifest_json(tmp_path / "s", "r")["status"] == "complete"
    log = events(tmp_path / "s", "r")
    assert [e["kind"] for e in log] == WHOLE
    assert log[-1]["detail"] == {"status": "complete", "kept": 2}


def test_a_line_on_disk_before_the_log_has_noted_it_is_not_written_again(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The stop lands inside the write itself: the bytes are in the file, and the call never returned."""
    real = Path.open
    hit: list[int] = []

    class Stopped:
        def __init__(self, held: Any) -> None:
            self.held = held

        def __enter__(self) -> Any:
            return self.held.__enter__()

        def __exit__(self, *args: Any) -> None:
            self.held.__exit__(*args)
            hit.append(1)
            raise KeyboardInterrupt

    def opened(self: Path, mode: str = "r", *args: Any, **kwargs: Any) -> Any:
        held = real(self, mode, *args, **kwargs)
        log = self.name == writer.EVENTS and "a" in mode and not hit
        return Stopped(held) if log and '"progress"' in self.read_text(encoding="utf-8") else held

    monkeypatch.setattr(Path, "open", opened)
    assert run_import(_argv(tmp_path)).code == 130 and hit == [1]
    assert [e["kind"] for e in events(tmp_path / "s", "r")] == WHOLE
