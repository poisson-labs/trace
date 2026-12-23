"""DH.19 to DH.22 and DH.37: the Pythons Trace declares, and the one Tasks its tests use.

Trace declares Python 3.11 or later with no upper bound, and classifies exactly the Pythons its
full matrix and its release's lanes run. A newer Python the full matrix runs as a trial cell
is in none of those lists until it passes. The development extra takes Tasks from the first
release that keeps the model calls a Tasks run allows beside its task lines, with no extra;
the recipe, its lanes and the clean install pin one Tasks.

- **DH.19** ``requires-python`` is exactly ``">=3.11"``. The classifiers' Pythons equal the
  ``python:`` list of ``ci.yml``'s full matrix and of ``release.yml``'s ``lanes`` and
  ``lane-j``; 3.11, 3.12 and 3.13 are among them; each has its
  ``.github/release/lanes-<python>.txt``. A Python the full matrix runs as a trial cell is in
  none of the lists and has no classifier. Lane: NP.
- **DH.20** The README says Trace installs on Python 3.11 or later, and names as tested exactly
  the classifiers' Pythons. It does not say Trace needs 3.11, 3.12 or 3.13, nor "3.11 to
  3.13" as what Trace needs. Lane: NP.
- **DH.21** ``[dev]``'s Tasks entry is exactly ``poisson-tasks>=0.5.0``. TF20-36 imports
  ``MAX_MODEL_CALLS`` from ``poisson_tasks.task_lines``. No ``.py`` file under ``tests/`` or
  ``examples/`` imports ``poisson_tasks.taskset`` or ``poisson_tasks.export_verifiers``, read as
  imports and not as strings. Lane: PR.
- **DH.22** ``generate`` on the lanes' Tasks, or on a newer one where a lane installs it, writes
  the recipe's committed task files byte for byte. A trial Python has no classifier and no lanes
  file, so there it skips. Lane: PR.
- **DH.37** The recipe's page, its ``PROVENANCE.md`` and ``ci.yml``'s clean-install job each
  name Tasks 0.5.0 and no other Tasks version. Each lanes file holds ``poisson-tasks==0.5.0``.
  The newest-Tasks job installs ``poisson-tasks`` with no version. No file under ``.github/``
  holds ``poisson-tasks[verifiers]`` or ``verifiers==``. Lane: NP.
"""

from __future__ import annotations

import ast
import os
import re
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

from docs_support import REPO, jobs

PYPROJECT = tomllib.loads((REPO / "pyproject.toml").read_text(encoding="utf-8"))
PROJECT = PYPROJECT["project"]
GITHUB = REPO / ".github"
RELEASE = GITHUB / "workflows" / "release.yml"
LANES = GITHUB / "release"
PAGE = REPO / "docs" / "recipes" / "with-tasks-and-prove.md"
EXAMPLE = REPO / "examples" / "three-tools"
TASKS = "0.5.0"
TASKS_DEV = "poisson-tasks>=0.5.0"
OLD_MODULES = ("poisson_tasks.taskset", "poisson_tasks.export_verifiers")


def _matrix(job: str) -> tuple[list[str], list[str]]:
    """A job's ``python:`` list, and the Pythons its ``include:`` adds as trial cells."""
    listed = re.search(r"^\s+python: \[([^\]]*)\]", job, re.M)
    assert listed, job
    trials = re.findall(r'^\s+python: "([^"]+)"\n\s+trial: true\s*$', job, re.M)
    return re.findall(r'"([^"]+)"', listed.group(1)), trials


def _classified() -> list[str]:
    found = (re.fullmatch(r"Programming Language :: Python :: (3\.\d+)", c) for c in PROJECT["classifiers"])
    return sorted(m.group(1) for m in found if m)


def _key(version: str) -> tuple[int, ...]:
    return tuple(int(n) for n in version.split("."))


def _flat(text: str) -> str:
    return re.sub(r"\s+", " ", text)


# ---------- DH.19 ----------


def test_dh_19_requires_python_has_no_upper_bound() -> None:
    assert PROJECT["requires-python"] == ">=3.11", PROJECT["requires-python"]


def test_dh_19_the_classifiers_are_the_pythons_ci_and_the_release_run() -> None:
    classified = _classified()
    assert {"3.11", "3.12", "3.13"} <= set(classified), classified
    release = jobs(RELEASE.read_text(encoding="utf-8"))
    lists = {"ci.yml full": _matrix(jobs()["full"])[0], "release.yml lanes": _matrix(release["lanes"])[0],
             "release.yml lane-j": _matrix(release["lane-j"])[0]}
    for where, pythons in lists.items():
        assert sorted(pythons) == classified, (where, pythons, classified)
    for python in classified:
        assert (LANES / f"lanes-{python}.txt").is_file(), python


def test_dh_19_a_trial_python_is_in_no_list_and_has_no_classifier() -> None:
    _, trials = _matrix(jobs()["full"])
    release = jobs(RELEASE.read_text(encoding="utf-8"))
    for trial in trials:
        assert trial not in _classified(), trial
        assert trial not in _matrix(jobs()["full"])[0], trial
        for name in ("lanes", "lane-j"):
            assert trial not in _matrix(release[name])[0], (name, trial)
        assert _key(trial) > _key(max(_classified(), key=_key)), "a trial Python is newer than the ones tested"


# ---------- DH.20 ----------


def test_dh_20_the_readme_says_3_11_or_later_and_names_the_tested_pythons() -> None:
    text = _flat((REPO / "README.md").read_text(encoding="utf-8"))
    assert "installs on Python 3.11 or later" in text
    tested = re.search(r"tested on Python ((?:3\.\d+, )*3\.\d+(?:,)? and 3\.\d+)", text)
    assert tested, "the README names the Pythons Trace is tested on"
    assert sorted(re.findall(r"3\.\d+", tested.group(1)), key=_key) == sorted(_classified(), key=_key), tested.group(0)


def test_dh_20_the_readme_does_not_say_trace_needs_one_of_the_tested_pythons() -> None:
    text = _flat((REPO / "README.md").read_text(encoding="utf-8"))
    assert not re.search(r"needs Python (?:3\.\d+, )*3\.\d+,? or 3\.\d+", text), "says Trace needs one Python of a list"
    assert "3.11 to 3.13" not in text


# ---------- DH.21 ----------


def test_dh_21_the_dev_extra_takes_tasks_from_0_5_0_with_no_extra() -> None:
    tasks = [d for d in PROJECT["optional-dependencies"]["dev"] if re.match(r"poisson-tasks\b", d.replace(" ", ""))]
    assert [d.replace(" ", "") for d in tasks] == [TASKS_DEV], tasks


def _imports(tree: ast.AST) -> list[str]:
    """The modules a tree imports, and each ``from M import N`` as ``M.N`` too."""
    found: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            found.append(node.module)
            found.extend(f"{node.module}.{alias.name}" for alias in node.names)
    return found


def test_dh_21_the_horizon_test_reads_the_model_calls_from_task_lines() -> None:
    tree = ast.parse((REPO / "tests" / "test_recipe_fixtures.py").read_text(encoding="utf-8"))
    (test,) = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name.startswith("test_tf20_36_")]
    assert "poisson_tasks.task_lines.MAX_MODEL_CALLS" in _imports(test), ast.dump(test)[:400]


def test_dh_21_no_test_or_example_imports_what_the_verifiers_extra_brought() -> None:
    wrong = []
    for root in (REPO / "tests", REPO / "examples"):
        for path in sorted(root.rglob("*.py")):
            if "__pycache__" in path.parts:
                continue
            for name in _imports(ast.parse(path.read_text(encoding="utf-8"), str(path))):
                if any(name == m or name.startswith(m + ".") for m in OLD_MODULES):
                    wrong.append(f"{path.relative_to(REPO)}: {name}")
    assert wrong == [], wrong


# ---------- DH.22 ----------


def test_dh_22_generate_on_the_lanes_tasks_writes_the_committed_task_files(tmp_path: Path) -> None:
    import importlib.metadata

    running = f"{sys.version_info.major}.{sys.version_info.minor}"
    if running not in _classified():
        pytest.skip(f"Python {running} is a trial Python, with no lanes file")
    lanes = LANES / f"lanes-{running}.txt"
    pinned = re.search(r"^poisson-tasks==(\S+)$", lanes.read_text(encoding="utf-8"), re.M)
    assert pinned, lanes
    installed = importlib.metadata.version("poisson-tasks")
    # the newest-Tasks job puts a later Tasks over the lanes' one; none runs with an older one
    assert _key(installed) >= _key(pinned.group(1)), f"Tasks {installed} is older than the lanes' {pinned.group(1)}"
    command = shutil.which("poisson-tasks", path=str(Path(sys.executable).parent))
    assert command, "poisson-tasks is installed in this environment"
    work, home = tmp_path / "work", tmp_path / "home"
    work.mkdir()
    home.mkdir()
    env = {k: v for k, v in os.environ.items() if k not in ("CI", "VIRTUAL_ENV", "POISSON_TASKS_CONFIG")}
    env["HOME"] = str(home)
    argv = ["generate", "--knob", "depth", "--levels", "1,3", "--tasks-per-level", "10", "--out", "tasks/"]
    done = subprocess.run([command, *argv], cwd=work, env=env, capture_output=True, text=True, timeout=300, stdin=subprocess.DEVNULL)
    assert done.returncode == 0, done.stdout + done.stderr
    committed = sorted(p.name for p in (EXAMPLE / "tasks").iterdir() if p.is_file())
    assert sorted(p.name for p in (work / "tasks").iterdir()) == committed == ["depth-d1.jsonl", "depth-d3.jsonl"]
    for name in committed:
        assert (work / "tasks" / name).read_bytes() == (EXAMPLE / "tasks" / name).read_bytes(), name


# ---------- DH.37 ----------

_VERSION = re.compile(r"(?:poisson-tasks|Poisson Tasks|Tasks)(?:\[[^\]]*\])?\s*(?:==|>=|<=|~=|!=|\s)\s*(\d+\.\d+\.\d+\S*?)(?=[\s\"'`),;]|$)")


def test_dh_37_the_page_the_provenance_and_the_clean_install_name_tasks_0_5_0() -> None:
    texts = {"the recipe's page": PAGE.read_text(encoding="utf-8"), "PROVENANCE.md": (EXAMPLE / "PROVENANCE.md").read_text(encoding="utf-8"),
             "clean-install": jobs()["clean-install"]}
    for where, text in texts.items():
        versions = _VERSION.findall(_flat(text))
        assert versions and set(versions) == {TASKS}, (where, versions)


def test_dh_37_each_lanes_file_holds_tasks_0_5_0() -> None:
    files = sorted(LANES.glob("lanes-*.txt"))
    assert [path.name for path in files] == [f"lanes-{python}.txt" for python in _classified()], files
    for path in files:
        held = re.findall(r"^poisson-tasks\S*", path.read_text(encoding="utf-8"), re.M)
        assert held == [f"poisson-tasks=={TASKS}"], (path.name, held)


def test_dh_37_the_newest_tasks_job_installs_tasks_with_no_version() -> None:
    job = jobs()["newest-tasks"]
    installs = [line for line in job.splitlines() if "pip install" in line and "poisson-tasks" in line]
    assert installs, job
    for line in installs:
        assert re.search(r"[\"' ]poisson-tasks[\"' ]|[\"' ]poisson-tasks$", line), line
        assert not re.search(r"poisson-tasks(?:\[[^\]]*\])?\s*[=<>~!]", line), line


def test_dh_37_nothing_under_github_asks_for_the_verifiers_extra() -> None:
    wrong = []
    for path in sorted(GITHUB.rglob("*")):
        if not path.is_file() or "__pycache__" in path.parts:
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        for needle in ("poisson-tasks[verifiers]", "verifiers=="):
            if needle in text:
                wrong.append(f"{path.relative_to(REPO)}: {needle}")
    assert wrong == [], wrong
