"""``.github/lanes/floors.py``: every floor ``pyproject.toml`` declares, installed and checked.

- Every requirement the package declares, its own and each extra's, is a plain floor
  (``name>=version``), and the script reads each one; ``--runtime`` leaves out what only the
  ``dev`` extra declares.
- The constraints it writes are the lanes' for Python 3.11 with exactly the floored packages
  left out, so every other package installs as the lanes were last green with.
- Its check says, by name, each package that is not installed at its floor or fails to import,
  and passes an environment where every one is at its floor and imports.
- The pandas floor is one that installs beside the NumPy floor and imports: pandas 2.0.0 to 2.1.1
  install beside NumPy 2.1.0 and fail on import, and 2.1.2 to 2.2.1 need a NumPy below 2.
"""

from __future__ import annotations

import importlib.metadata
import importlib.util
import re
import subprocess
import sys
import tomllib
from pathlib import Path
from types import ModuleType

import pytest

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / ".github" / "lanes" / "floors.py"
LANES = REPO / ".github" / "release" / "lanes-3.11.txt"
PROJECT = tomllib.loads((REPO / "pyproject.toml").read_text(encoding="utf-8"))["project"]


def _floors() -> ModuleType:
    spec = importlib.util.spec_from_file_location("floors_lane", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _name(requirement: str) -> str:
    return re.sub(r"[-_.]+", "-", re.split(r"[<>=!~;\[ ]", requirement, maxsplit=1)[0]).lower()


def _declared(*, runtime: bool) -> dict[str, str]:
    found = {}
    extras = PROJECT["optional-dependencies"]
    for requirement in [*PROJECT["dependencies"], *(r for extra, rs in extras.items() if not (runtime and extra == "dev") for r in rs)]:
        found[_name(requirement)] = requirement.replace(" ", "").split(">=", 1)[1]
    return found


@pytest.mark.parametrize("runtime", [False, True])
def test_every_declared_requirement_is_read_at_its_floor(runtime: bool) -> None:
    held = _floors().floors(runtime=runtime)
    assert held == _declared(runtime=runtime)
    assert {"numpy", "scipy", "pandas", "pyarrow", "poisson-prove", "rich", "textual", "zstandard", "opentelemetry-proto"} <= set(held)
    assert ("lifelines" in held, "poisson-tasks" in held, "pytest" in held) == (not runtime,) * 3


def test_the_pandas_floor_imports_beside_the_numpy_floor() -> None:
    held = _floors().floors()
    release = _floors().release
    assert release(held["numpy"]) == (2, 1), "the NumPy floor this pandas floor was found beside"
    assert release(held["pandas"]) >= (2, 2, 2), held["pandas"]


def test_a_requirement_that_is_not_a_plain_floor_is_refused(tmp_path: Path) -> None:
    floors = _floors().floors
    for declared, said in [
        ('dependencies = ["numpy==2.1.0"]', "'numpy==2.1.0' is not declared as name>=version"),
        ('dependencies = ["numpy>=2.1.0; python_version < \'3.13\'"]', "is not declared as name>=version"),
        ('dependencies = ["numpy>=2.1.0"]\n[project.optional-dependencies]\ndev = ["NumPy>=2.2"]', "numpy is declared at 2.1.0 and at 2.2"),
    ]:
        path = tmp_path / "pyproject.toml"
        path.write_text(f'[project]\nname = "x"\n{declared}\n', encoding="utf-8")
        with pytest.raises(SystemExit) as refused:
            floors(path)
        assert said in str(refused.value), refused.value


def test_the_constraints_leave_out_exactly_the_floored_packages() -> None:
    module = _floors()
    held = module.floors()
    lines = LANES.read_text(encoding="utf-8").splitlines(keepends=True)
    pinned = {module.canonical(line.split("==")[0]): line for line in lines if "==" in line and not line.startswith("#")}
    assert set(held) <= set(pinned), f"lanes-3.11.txt holds no line for {sorted(set(held) - set(pinned))}"
    kept = module.others(held)
    assert kept == "".join(line for line in lines if line not in {pinned[name] for name in held})
    assert lines[0] in kept and not re.search(r"(?im)^(numpy|pandas|poisson-prove)==", kept)


def test_the_constraints_match_names_as_the_package_index_does(tmp_path: Path) -> None:
    """A name written with capitals, ``_`` or ``.`` is the same package as the floor names it."""
    lanes = tmp_path / "lanes-3.11.txt"
    lanes.write_text("# header\nNumPy==2.4.6\npytest_xdist==3.8.0\nopentelemetry.proto==1.45.2\nsix==1.17.0\n", encoding="utf-8")
    held = {"numpy": "2.1.0", "pytest-xdist": "3.8.0", "opentelemetry-proto": "1.45"}
    assert _floors().others(held, lanes) == "# header\nsix==1.17.0\n"


@pytest.mark.parametrize(("installed", "floor", "same"), [
    ("2.2.2", "2.2.2", True), ("0.22.0", "0.22", True), ("1.45.0", "1.45", True), ("2.0.0", "2", True),
    ("2.2.2", "2", False), ("1.45.2", "1.45", False), ("2.1.0rc1", "2.1.0", False), ("0.7.10", "0.7.1", False),
])
def test_a_version_is_at_its_floor_only_as_the_same_release(installed: str, floor: str, same: bool) -> None:
    assert _floors().at_floor(installed, floor) is same


def test_what_a_distribution_installs_to_import() -> None:
    modules = _floors().modules
    assert modules("numpy") == ["numpy"]
    assert modules("pandas") == ["pandas"]
    assert modules("opentelemetry-proto") == ["opentelemetry.proto"], "a namespace: the first level that is a package"
    assert "pytest" in modules("pytest") and "_pytest" in modules("pytest")


def test_the_check_names_each_package_not_at_its_floor() -> None:
    check = _floors().check
    numpy = importlib.metadata.version("numpy")
    assert check({"numpy": numpy}) == []
    assert check({"numpy": "0.1"}) == [f"numpy {numpy} is installed; its floor is 0.1"]
    assert check({"no-such-package-here": "1.0"}) == ["no-such-package-here is not installed; its floor is 1.0"]


def test_the_check_names_a_package_at_its_floor_that_fails_to_import(monkeypatch: pytest.MonkeyPatch) -> None:
    """As pandas 2.0.0 does beside NumPy 2.1.0: installed at its floor, and its import fails."""
    module = _floors()
    pandas = importlib.metadata.version("pandas")
    real = module.importlib.import_module

    def import_module(name: str) -> ModuleType:
        if name == "pandas":
            raise ValueError("numpy.dtype size changed, may indicate binary incompatibility")
        return real(name)  # type: ignore[no-any-return]

    monkeypatch.setattr(module.importlib, "import_module", import_module)
    assert module.check({"pandas": pandas, "numpy": importlib.metadata.version("numpy")}) == [
        f"pandas {pandas}: import pandas fails: ValueError: numpy.dtype size changed, may indicate binary incompatibility"]


def test_the_command_line_writes_both_lists_and_checks_this_environment(tmp_path: Path) -> None:
    module = _floors()
    held = module.floors()
    wrote = subprocess.run([sys.executable, str(SCRIPT), "write", str(tmp_path)], capture_output=True, text=True, timeout=120)
    assert wrote.returncode == 0, wrote.stderr
    assert (tmp_path / "floors.txt").read_text(encoding="utf-8") == "".join(f"{n}=={v}\n" for n, v in held.items())
    assert (tmp_path / "others.txt").read_text(encoding="utf-8") == module.others(held)
    summary = tmp_path / "summary.md"
    checked = subprocess.run([sys.executable, str(SCRIPT), "check", "--summary", str(summary)], capture_output=True, text=True, timeout=300)
    wrong = module.check(held)
    assert checked.returncode == (1 if wrong else 0), checked.stdout + checked.stderr
    said = checked.stdout.splitlines()
    assert said == (wrong or [f"{n} {v}, the floor Trace declares" for n, v in sorted(held.items())])
    assert summary.read_text(encoding="utf-8") == "".join(f"- {line}\n" for line in said)
