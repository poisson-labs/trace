"""The release's last two checks let ``pip`` ask again until the index gives it the new version.

An index can list a new version's files, in its JSON and in its simple page, and still answer pip
with a page cached before the upload: a cached page lasts up to ten minutes. ``testpypi-check``'s
download and ``pypi-check``'s install run under ``release_check.py wait``, which runs the command
again every 30 seconds, for up to 12 minutes and inside the job's time limit, and then fails with a
line that names the version and the index. pip is run without its own cache, which would give it the
same page again. No test reaches the network."""

from __future__ import annotations

import importlib.util
import re
import subprocess
from pathlib import Path
from typing import Any

import pytest

REPO = Path(__file__).resolve().parent.parent
WORKFLOW = REPO / ".github" / "workflows" / "release.yml"
JOBS = {"testpypi-check": ("testpypi", "pip download"), "pypi-check": ("pypi", "pip install")}


class _Clock:
    """Time that moves only when something sleeps."""

    def __init__(self) -> None:
        self.now, self.slept = 0.0, list[float]()

    def monotonic(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.now += seconds


@pytest.fixture
def check() -> Any:
    spec = importlib.util.spec_from_file_location("release_check_pip", REPO / ".github" / "release" / "release_check.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _pip(check: Any, monkeypatch: pytest.MonkeyPatch, found_on: int) -> tuple[_Clock, list[list[str]]]:
    """pip stood in for: it finds the version on its ``found_on``-th try, or never for 0."""
    clock, calls = _Clock(), list[list[str]]()

    def run(command: list[str], **_: Any) -> subprocess.CompletedProcess[str]:
        calls.append(list(command))
        return subprocess.CompletedProcess(command, 0 if found_on and len(calls) >= found_on else 1)

    monkeypatch.setattr(check, "time", clock)
    monkeypatch.setattr(check.subprocess, "run", run)
    return clock, calls


@pytest.mark.parametrize("found_on", [1, 3])
def test_pip_is_run_until_it_gets_the_version(check: Any, monkeypatch: pytest.MonkeyPatch, found_on: int) -> None:
    clock, calls = _pip(check, monkeypatch, found_on)
    assert check.main(["wait", "testpypi", "9.9.9", "--", "pip", "download", "x"]) == 0
    assert calls == [["pip", "download", "x"]] * found_on
    assert clock.slept == [30] * (found_on - 1)


def test_a_version_that_never_appears_fails_with_a_plain_line(
        check: Any, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    clock, calls = _pip(check, monkeypatch, 0)
    assert check.main(["wait", "pypi", "9.9.9", "--", "pip", "install", "x"]) == 1
    assert sum(clock.slept) == 12 * 60 and len(calls) == 25
    said = capsys.readouterr().out.strip().splitlines()[-1]
    assert said == "::error::pip did not get poisson-trace 9.9.9 from pypi: tried 25 times in 12 minutes"


@pytest.mark.parametrize("argv", [["wait"], ["wait", "nowhere", "9.9.9", "--", "pip"], ["wait", "pypi", "9.9.9", "--"], ["wait", "pypi", "9.9.9", "pip"]])
def test_a_wrong_call_is_refused(check: Any, argv: list[str]) -> None:
    assert check.main(argv) == 2


def _job(name: str) -> str:
    found = re.search(rf"(?ms)^  {re.escape(name)}:\n(.*?)(?=^  \S|\Z)", WORKFLOW.read_text(encoding="utf-8"))
    assert found, name
    return found.group(1).replace("\\\n", " ")


@pytest.mark.parametrize("job", list(JOBS))
def test_the_job_s_pip_waits_for_the_version_and_uses_no_cache(job: str) -> None:
    index, pip = JOBS[job]
    asks = [line.strip() for line in _job(job).splitlines() if '"poisson-trace==$version"' in line]
    assert len(asks) == 1, asks
    assert asks[0].startswith(f'python .github/release/release_check.py wait {index} "$version" -- '), asks[0]
    assert pip in asks[0] and "--no-cache-dir" in asks[0], asks[0]


@pytest.mark.parametrize("job", list(JOBS))
def test_the_job_s_time_limit_holds_every_wait(check: Any, job: str) -> None:
    """The wait for the index's two pages, 40 reads 15 seconds apart each, then pip's."""
    limit = re.search(r"^    timeout-minutes: (\d+)$", _job(job), re.M)
    assert limit and int(limit.group(1)) >= 2 * 40 * 15 / 60 + check.PIP_MINUTES + 3
