"""A step of the CI workflow that pipes a command's output fails when the command fails.

GitHub runs a ``run:`` step that names no shell as ``bash -e``, without ``pipefail``: the status
of ``check | tee -a "$GITHUB_STEP_SUMMARY"`` is ``tee``'s, so a command before the pipe that
fails prints its problem and the job goes on. The release workflow's steps are held to this by
``test_release_steps_fail.py``; these are the CI workflow's. Every step that pipes sets
``pipefail`` before its first pipe, and each one, run as GitHub runs it with the command before
its pipe failing, fails."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
WORKFLOW = REPO / ".github" / "workflows" / "ci.yml"
#: A pipe between two commands, not ``||``.
PIPE = re.compile(r"(?<!\|)\|(?!\|)")
#: What a stand-in prints when it fails: a line the step's own filter lets through.
PROBLEM = "numpy==0.0 a problem the command found"
#: Each step that pipes: its job, words of its script, and the command before the pipe, as the
#: stand-in that fails is called (the program's name and its arguments).
PIPED = {
    "pull-request strace": ("pull-request", "strace -V | head", "strace -V"),
    "math environment": ("math", "pip freeze | grep", "python -m pip freeze"),
    "full strace": ("full", "strace -V | head", "strace -V"),
    "floors version line": ("floors", ".venv/bin/python .github/lanes/floors.py check", "poisson-trace --version"),
    "newest Prove version line": ("newest-prove", "--upgrade poisson-prove", "poisson-trace --version"),
    "newest Tasks version line": ("newest-tasks", "--upgrade \"poisson-tasks\"", "poisson-tasks --version"),
    "newest Tasks strace": ("newest-tasks", "strace -V | head", "strace -V"),
    "build source tree": ("build", "git archive", "git archive --format=tar HEAD"),
    "build file check": ("build", "release_check.py dist", "python .github/release/release_check.py dist dist"),
    "clean-install source tree": ("clean-install", "git archive", "git archive --format=tar HEAD"),
    "clean-install version line": ("clean-install", "\"$RUNNER_TEMP/clean/bin/poisson-trace\" --version", "poisson-trace --version"),
    "clean-install Collector files agree": ("clean-install", "python - <<'EOF'", "python -"),
}
#: The programs a step calls that are stood in for; the rest (the shell, mkdir, tee, head,
#: grep, ls) are the system's own.
STOOD_IN = ("sudo", "strace", "git", "tar", "python", "twine")
VENV = (".venv/bin/python", ".venv/bin/poisson-trace", ".venv/bin/poisson-tasks")
CLEAN = ("clean/bin/python", "clean/bin/poisson-trace", "clean/bin/poisson-tasks")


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


def _stand_in(path: Path) -> None:
    """A program that prints ``PROBLEM`` (on both streams: a pipe may swallow the first) and
    fails when called as ``$FAILS``, and otherwise
    prints a line the step's filters let through and succeeds. It reads its input to the end
    first, as ``tar -x`` does on the right of a pipe, so that the program on the left is never
    stopped by a closed pipe."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "#!/bin/sh\n"
        "cat > /dev/null\n"
        'if [ "$(basename "$0") $*" = "$FAILS" ]; then echo "' + PROBLEM + '"; echo "' + PROBLEM + '" >&2; exit 1; fi\n'
        'echo "numpy==0.0 ok"\n',
        encoding="utf-8",
    )
    path.chmod(0o755)


def _run(tmp: Path, job: str, words: str, fails: str) -> tuple[subprocess.CompletedProcess[str], Path]:
    """The step's own script, run as GitHub runs it, every program it calls stood in for and
    the one called as ``fails`` failing."""
    bash = shutil.which("bash")
    if bash is None:
        pytest.skip("no bash here")
    work, temp, home = tmp / "work", tmp / "runner", tmp / "home"
    script = _step(job, words)
    # what earlier steps of the job made, where this step does not make it itself
    made = [temp / "dist"] + ([] if 'mkdir "$RUNNER_TEMP/empty"' in script else [temp / "empty"])
    for folder in (work, home, *made):
        folder.mkdir(parents=True)
    for name in STOOD_IN:
        _stand_in(tmp / "bin" / name)
    for name in VENV:
        _stand_in(work / name)
    for name in CLEAN:
        _stand_in(temp / name)
    step = tmp / "step.sh"
    step.write_text(script + "\n", encoding="utf-8")
    summary = tmp / "summary.md"
    summary.touch()
    env = {**os.environ, "PATH": f"{tmp / 'bin'}{os.pathsep}{os.environ['PATH']}", "FAILS": fails,
           "GITHUB_STEP_SUMMARY": str(summary), "GITHUB_WORKSPACE": str(work), "RUNNER_TEMP": str(temp),
           "HOME": str(home)}
    env.pop("PROVE_FLOOR", None)
    done = subprocess.run([bash, "-e", str(step)], cwd=work, env=env, stdin=subprocess.DEVNULL, capture_output=True,
                          text=True, check=False)
    return done, summary


def test_the_workflow_s_steps_are_found() -> None:
    steps = _steps()
    assert len(steps) >= 40, len(steps)
    assert {job for job, _, _ in steps} >= {"pull-request", "math", "full", "floors", "newest-prove", "newest-tasks",
                                             "clean-install"}
    piped = [(job, script) for job, script, _ in steps if PIPE.search(script)]
    assert len(piped) == len(PIPED), piped
    for job, words, _ in PIPED.values():
        assert PIPE.search(_step(job, words)), (job, words)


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


@pytest.mark.parametrize("step", list(PIPED))
def test_the_step_fails_when_the_command_before_its_pipe_fails(tmp_path: Path, step: str) -> None:
    job, words, fails = PIPED[step]
    done, summary = _run(tmp_path, job, words, fails)
    assert PROBLEM in done.stdout + done.stderr + summary.read_text(encoding="utf-8"), done.stdout + done.stderr
    assert done.returncode != 0, "the step passed though the command before its pipe failed"


@pytest.mark.parametrize("step", list(PIPED))
def test_the_step_passes_when_its_commands_pass(tmp_path: Path, step: str) -> None:
    job, words, _ = PIPED[step]
    done, _ = _run(tmp_path, job, words, "nothing fails")
    assert done.returncode == 0, done.stdout + done.stderr
