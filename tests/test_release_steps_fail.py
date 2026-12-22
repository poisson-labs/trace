"""A step of the release workflow that pipes a command's output fails when the command fails.

GitHub runs a ``run:`` step that names no shell as ``bash -e``, without ``pipefail``: the status
of ``check | tee -a "$GITHUB_STEP_SUMMARY"`` is ``tee``'s, so a check that fails prints its
problem and the job goes on. The check of the built files and the check that TestPyPI serves
them, which stands before the PyPI publish, are two such steps; every step that pipes sets
``pipefail`` before its first pipe."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
WORKFLOW = REPO / ".github" / "workflows" / "release.yml"
#: A pipe between two commands, not ``||``.
PIPE = re.compile(r"(?<!\|)\|(?!\|)")
#: The two checks whose step went on when the check failed: the job, and words of the command.
CHECKS = {
    "the built files": ("build", "release_check.py dist dist"),
    "the files TestPyPI serves, before PyPI": ("pypi-ready", "release_check.py index testpypi dist"),
}


def _steps() -> list[tuple[str, str, bool]]:
    """Each ``run:`` step of the workflow: its job, its script, and whether it names a shell."""
    found: list[tuple[str, str, bool]] = []
    job = ""
    lines = WORKFLOW.read_text(encoding="utf-8").splitlines()
    for at, line in enumerate(lines):
        named = re.match(r"^  ([A-Za-z0-9_-]+):\s*$", line)
        if named:
            job = named.group(1)
        ran = re.match(r"^(\s+)(?:- )?run: (.*)$", line)
        if not ran:
            continue
        indent, script = len(ran.group(1)), ran.group(2)
        if script.strip() in ("|", "|-", ">"):
            body = []
            for under in lines[at + 1:]:
                if under.strip() and len(under) - len(under.lstrip()) <= indent:
                    break
                body.append(under)
            script = "\n".join(body)
        # the step's other keys sit beside run:, up to the next step
        beside = []
        for near in lines[at + 1:]:
            if re.match(r"^\s+- ", near) or re.match(r"^  \S", near):
                break
            beside.append(near)
        found.append((job, script, any(re.match(r"^\s+shell:", near) for near in beside)))
    return found


def _step(job: str, words: str) -> str:
    (script,) = [script for held, script, _ in _steps() if held == job and words in script]
    return script


def test_the_workflow_s_steps_are_found() -> None:
    steps = _steps()
    assert len(steps) >= 15, len(steps)
    assert {job for job, _, _ in steps} >= {"check", "build", "lanes", "testpypi-check", "pypi-ready", "pypi-check"}
    assert sum(1 for _, script, _ in steps if PIPE.search(script)) >= 5


def test_every_step_that_pipes_sets_pipefail_before_its_first_pipe() -> None:
    wrong = []
    for job, script, shell in _steps():
        piped = PIPE.search(script)
        if piped is None or shell:
            continue
        at = script.find("set -o pipefail")
        if at < 0 or at > piped.start():
            wrong.append((job, script.strip().splitlines()[0]))
    assert not wrong, wrong


@pytest.mark.parametrize("check", list(CHECKS))
def test_the_step_fails_when_its_check_fails(tmp_path: Path, check: str) -> None:
    """The step's own script, run as GitHub runs it, with a ``python`` that fails as the check
    does when it finds a problem."""
    bash = shutil.which("bash")
    if bash is None:
        pytest.skip("no bash here")
    job, words = CHECKS[check]
    script = tmp_path / "step.sh"
    script.write_text(_step(job, words) + "\n", encoding="utf-8")
    stub = tmp_path / "bin" / "python"
    stub.parent.mkdir()
    stub.write_text("#!/bin/sh\necho 'a problem the check found'\nexit 1\n", encoding="utf-8")
    stub.chmod(0o755)
    summary = tmp_path / "summary.md"
    env = {**os.environ, "PATH": f"{stub.parent}{os.pathsep}{os.environ['PATH']}",
           "GITHUB_STEP_SUMMARY": str(summary), "GITHUB_REF_NAME": "v0.0.0"}
    done = subprocess.run([bash, "-e", str(script)], cwd=tmp_path, env=env, capture_output=True, text=True, check=False)
    assert "a problem the check found" in summary.read_text(encoding="utf-8"), done.stderr
    assert done.returncode != 0, "the step passed though its check failed"


@pytest.mark.parametrize("check", list(CHECKS))
def test_the_step_passes_when_its_check_passes(tmp_path: Path, check: str) -> None:
    bash = shutil.which("bash")
    if bash is None:
        pytest.skip("no bash here")
    job, words = CHECKS[check]
    script = tmp_path / "step.sh"
    script.write_text(_step(job, words) + "\n", encoding="utf-8")
    stub = tmp_path / "bin" / "python"
    stub.parent.mkdir()
    stub.write_text("#!/bin/sh\necho ok\nexit 0\n", encoding="utf-8")
    stub.chmod(0o755)
    env = {**os.environ, "PATH": f"{stub.parent}{os.pathsep}{os.environ['PATH']}",
           "GITHUB_STEP_SUMMARY": str(tmp_path / "summary.md"), "GITHUB_REF_NAME": "v0.0.0"}
    done = subprocess.run([bash, "-e", str(script)], cwd=tmp_path, env=env, capture_output=True, text=True, check=False)
    assert done.returncode == 0, done.stderr
