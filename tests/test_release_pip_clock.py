"""The release's wait for pip ends by the clock. A try that runs long uses up the wait, one that never
ends is stopped, and each job's time limit holds every wait at its longest."""

from __future__ import annotations

import re
import subprocess
from typing import Any

import pytest

from test_release_pip_waits import JOBS, _Clock, _job, check  # noqa: F401


def _slow(module: Any, monkeypatch: pytest.MonkeyPatch, seconds: float) -> tuple[_Clock, list[float]]:
    """pip stood in for: it never finds the version, and each try takes ``seconds`` or is stopped."""
    clock, limits = _Clock(), list[float]()

    def run(command: list[str], *, timeout: float, **_: Any) -> subprocess.CompletedProcess[str]:
        limits.append(timeout)
        clock.now += min(seconds, timeout)
        if seconds > timeout:
            raise subprocess.TimeoutExpired(command, timeout)
        return subprocess.CompletedProcess(command, 1)

    monkeypatch.setattr(module, "time", clock)
    monkeypatch.setattr(module.subprocess, "run", run)
    return clock, limits


@pytest.mark.parametrize("seconds", [0, 20, 90, 10_000])
def test_the_wait_ends_by_the_clock_however_long_a_try_takes(
        check: Any, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], seconds: float) -> None:  # noqa: F811
    clock, limits = _slow(check, monkeypatch, seconds)
    assert check.main(["wait", "pypi", "9.9.9", "--", "pip", "install", "x"]) == 1
    assert clock.now <= check.PIP_MINUTES * 60 + check.PIP_TRY and set(limits) == {check.PIP_TRY}
    assert clock.now >= check.PIP_MINUTES * 60 - check.PIP_SECONDS
    said = capsys.readouterr().out.strip().splitlines()[-1]
    assert said == f"::error::pip did not get poisson-trace 9.9.9 from pypi: tried {len(limits)} times in 12 minutes"


def test_a_try_that_is_stopped_is_followed_by_another(check: Any, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    clock, calls = _Clock(), list[int]()

    def run(command: list[str], *, timeout: float, **_: Any) -> subprocess.CompletedProcess[str]:
        calls.append(1)
        if len(calls) == 1:
            raise subprocess.TimeoutExpired(command, timeout)
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(check, "time", clock)
    monkeypatch.setattr(check.subprocess, "run", run)
    assert check.main(["wait", "pypi", "9.9.9", "--", "pip", "install", "x"]) == 0 and len(calls) == 2


@pytest.mark.parametrize("job", list(JOBS))
def test_the_job_s_limit_holds_the_waits_at_their_longest(check: Any, job: str) -> None:  # noqa: F811
    limit = re.search(r"^    timeout-minutes: (\d+)$", _job(job), re.M)
    assert limit and int(limit.group(1)) == 60
    assert 60 >= 2 * 40 * 15 / 60 + check.PIP_MINUTES + check.PIP_TRY / 60 + 10
