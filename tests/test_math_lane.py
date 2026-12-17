"""``.github/lanes/math_lane.py``: whether a pull request runs the math lane.

- The rule's statistics code holds every module of the package the math tests import, directly
  or through another module, so a pull request that changes any of them runs the lane. A
  package's ``__init__.py`` that holds no code is not one.
- A pull request that changes none of them, no test of the math suite and nothing that declares
  or records what is installed, with the numerical packages at the versions the lanes were last
  green with, skips the lane and says why; any one of those changes runs it, and says which.
- The math job installs through the lanes' constraints for its Python, so the versions it
  resolves are the recorded ones and the rule can skip at all.
"""

from __future__ import annotations

import ast
import importlib.util
import re
from pathlib import Path
from types import ModuleType

import pytest

from docs_support import jobs

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / ".github" / "lanes" / "math_lane.py"
SRC = REPO / "src"


def _lane() -> ModuleType:
    spec = importlib.util.spec_from_file_location("math_lane_rule", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _file(module: str) -> Path | None:
    for path in (SRC / (module.replace(".", "/") + ".py"), SRC / module.replace(".", "/") / "__init__.py"):
        if path.is_file():
            return path
    return None


def _imports(path: Path, package: str) -> set[str]:
    """The modules of poisson_trace a file imports, anywhere in it."""
    found = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            found |= {alias.name for alias in node.names if alias.name.split(".")[0] == "poisson_trace"}
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if node.level:
                base = package.split(".")[: len(package.split(".")) - node.level + 1]
                module = ".".join([*base, module] if module else base)
            if module.split(".")[0] == "poisson_trace":
                found.add(module)
                found |= {f"{module}.{alias.name}" for alias in node.names if _file(f"{module}.{alias.name}")}
    return found


def _holds_code(path: Path) -> bool:
    """Whether a module holds more than its docstring and constant assignments."""
    for node in ast.parse(path.read_text(encoding="utf-8")).body:
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant):
            continue
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant):
            continue
        if isinstance(node, ast.ImportFrom) and node.module == "__future__":
            continue
        return True
    return False


def _math_tests() -> list[Path]:
    return sorted(p for p in (REPO / "tests").rglob("test_*.py") if "mark.math" in p.read_text(encoding="utf-8"))


def _reached() -> set[str]:
    """Every file of the package the math tests import, directly or through another module."""
    todo = set().union(*(_imports(test, "tests") for test in _math_tests()))
    seen: set[str] = set()
    files = set()
    while todo:
        module = todo.pop()
        if module in seen:
            continue
        seen.add(module)
        path = _file(module)
        if path is None:
            continue
        files.add(path.relative_to(REPO).as_posix())
        parts = module.split(".")
        todo |= {".".join(parts[:n]) for n in range(1, len(parts))}
        todo |= _imports(path, module if path.name == "__init__.py" else module.rsplit(".", 1)[0])
    return files


def test_the_rule_holds_every_module_the_math_tests_import() -> None:
    statistics = _lane().STATISTICS
    reached = _reached()
    assert "src/poisson_trace/survival.py" in reached and "src/poisson_trace/clock.py" in reached, sorted(reached)
    missing = sorted(f for f in reached if _holds_code(REPO / f) and not f.startswith(statistics))
    assert not missing, f"a change to these would not run the math lane: {missing}"


def _rule(monkeypatch: pytest.MonkeyPatch, changed: list[str], moved: dict[str, str] | None = None) -> list[str]:
    lane = _lane()
    green = {package: "1.0" for package in lane.PACKAGES}
    monkeypatch.setattr(lane, "changed", lambda base: list(changed))
    monkeypatch.setattr(lane, "recorded", lambda: dict(green))
    monkeypatch.setattr(lane.importlib.metadata, "version", lambda package: {**green, **(moved or {})}[package])
    why: list[str] = lane.reasons("pull_request", "base")
    return why


def test_a_pull_request_that_moves_no_statistic_skips_the_lane_and_says_why(monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
                                                                            capsys: pytest.CaptureFixture[str]) -> None:
    assert _rule(monkeypatch, ["README.md", "src/poisson_trace/cli.py", "tests/test_cli.py"]) == []
    lane = _lane()
    monkeypatch.setattr(lane, "reasons", lambda event, base: [])
    output = tmp_path / "output"
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))
    assert lane.main(["base"]) == 0
    said = capsys.readouterr().out.splitlines()
    assert said[0] == "math lane: run=false" and len(said) == 2 and said[1].startswith("  "), said
    assert "statistic" in said[1] and "lanes" in said[1], said
    assert output.read_text(encoding="utf-8") == "run=false\n"


@pytest.mark.parametrize("path", [
    "src/poisson_trace/paired.py", "src/poisson_trace/survival.py", "src/poisson_trace/clock.py",
    "src/poisson_trace/ingest/rows.py", "src/poisson_trace/stats/portable.py", "tests/test_survival.py",
    "pyproject.toml", ".github/release/lanes-3.11.txt",
])
def test_a_change_a_statistic_could_follow_runs_the_lane(monkeypatch: pytest.MonkeyPatch, path: str) -> None:
    why = _rule(monkeypatch, [path])
    assert len(why) == 1 and why[0].startswith(f"{path} "), why


def test_a_numerical_package_other_than_the_lanes_runs_the_lane(monkeypatch: pytest.MonkeyPatch) -> None:
    assert _rule(monkeypatch, [], {"pandas": "2.3.3"}) == ["pandas resolved to 2.3.3; the lanes were green with 1.0"]


def test_the_math_job_installs_through_the_lanes_constraints() -> None:
    held = jobs()
    found = [name for name, text in held.items() if "python .github/lanes/math_lane.py" in text]
    assert found == ["math"], found
    job = held["math"]
    (python,) = re.findall(r'(?m)^ +python-version: "(3\.\d+)"$', job)
    installs = re.findall(r"(?m)^ +\.venv/bin/python -m pip install .+$", job)
    assert installs and all(f"-c .github/release/lanes-{python}.txt " in line for line in installs), installs
    assert (REPO / ".github" / "release" / f"lanes-{python}.txt").is_file()
