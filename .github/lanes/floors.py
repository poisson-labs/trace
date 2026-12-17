"""Install and check every floor pyproject.toml declares: `python .github/lanes/floors.py ...`.

Trace declares each requirement at a floor (`name>=version`), the package's own and each
extra's. The floors job installs every one of them at exactly that floor and runs the lanes, so
the job says so when Trace stops working at a floor it declares.

- `write FOLDER [--runtime]` writes `FOLDER/floors.txt`, one `name==floor` line for each
  requirement declared, and `FOLDER/others.txt`, the lanes' constraints for Python 3.11
  (`.github/release/lanes-3.11.txt`) with the line of each of those packages left out, so every
  package without a floor of its own is installed as the lanes were last green with.
- `check [--runtime] [--summary FILE]` says whether every package with a floor is installed at
  exactly that floor and imports, and exits 1 naming each one that is not.

`--runtime` takes only what a user installs: the package's own requirements and the extras other
than `dev`, which holds the tests' tools. Run `check` with the Python of the environment it
checks. Standard library only.
"""

from __future__ import annotations

import argparse
import importlib
import importlib.metadata
import re
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LANES = ROOT / ".github" / "release" / "lanes-3.11.txt"
#: The extra that holds the tests' tools, which a user does not install.
DEV = "dev"
#: Where a distribution keeps its record and data, which are not modules to import.
SKIPPED = (".dist-info", ".egg-info", ".data")
FLOOR = re.compile(r"([A-Za-z0-9][A-Za-z0-9._-]*)>=(\d+(?:\.\d+)*)")


def canonical(name: str) -> str:
    """A package's name as the package index compares names."""
    return re.sub(r"[-_.]+", "-", name).lower()


def floors(pyproject: Path = ROOT / "pyproject.toml", *, runtime: bool = False) -> dict[str, str]:
    """Every requirement pyproject.toml declares, by package name, with its floor. A requirement
    that is not a plain floor, or a package declared at two floors, is refused."""
    project = tomllib.loads(pyproject.read_text(encoding="utf-8"))["project"]
    declared = list(project.get("dependencies", []))
    for extra, requirements in project.get("optional-dependencies", {}).items():
        if not (runtime and extra == DEV):
            declared += requirements
    found: dict[str, str] = {}
    for requirement in declared:
        match = FLOOR.fullmatch(requirement.replace(" ", ""))
        if not match:
            raise SystemExit(f"floors: {requirement!r} is not declared as name>=version")
        name, floor = canonical(match.group(1)), match.group(2)
        if found.setdefault(name, floor) != floor:
            raise SystemExit(f"floors: {name} is declared at {found[name]} and at {floor}")
    return found


def others(held: dict[str, str], lanes: Path = LANES) -> str:
    """The lanes' constraints with the line of each package in ``held`` left out."""
    kept = []
    for line in lanes.read_text(encoding="utf-8").splitlines(keepends=True):
        pinned = re.match(r"([A-Za-z0-9][A-Za-z0-9._-]*)==", line)
        if not (pinned and canonical(pinned.group(1)) in held):
            kept.append(line)
    return "".join(kept)


def release(version: str) -> tuple[int, ...] | None:
    """A version of numbers alone as a tuple without its trailing zeros (``0.22`` and ``0.22.0``
    are the same release), or None for any other version."""
    if not re.fullmatch(r"\d+(?:\.\d+)*", version):
        return None
    parts = [int(part) for part in version.split(".")]
    while len(parts) > 1 and parts[-1] == 0:
        parts.pop()
    return tuple(parts)


def at_floor(installed: str, floor: str) -> bool:
    return release(installed) is not None and release(installed) == release(floor)


def modules(name: str) -> list[str]:
    """The packages and modules a distribution installs at its top, by its record of files:
    for a namespace (no ``__init__.py`` at the top), the first level that has one."""
    files = importlib.metadata.distribution(name).files or []
    paths = {tuple(file.parts) for file in files if file.suffix == ".py" and ".." not in file.parts}
    found: set[str] = set()
    for parts in paths:
        if any(part.endswith(SKIPPED) or part == "__pycache__" for part in parts):
            continue
        if len(parts) == 1:
            if parts[0] != "__init__.py" and not parts[0].startswith("__editable__"):
                found.add(parts[0][: -len(".py")])
            continue
        for depth in range(1, len(parts)):
            if parts[:depth] + ("__init__.py",) in paths:
                found.add(".".join(parts[:depth]))
                break
    return sorted(found)


def check(held: dict[str, str]) -> list[str]:
    """What is wrong with this environment: each package not at its floor, or that fails to
    import. Empty when every package is at its floor and imports."""
    wrong = []
    for name, floor in sorted(held.items()):
        try:
            installed = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            wrong.append(f"{name} is not installed; its floor is {floor}")
            continue
        if not at_floor(installed, floor):
            wrong.append(f"{name} {installed} is installed; its floor is {floor}")
            continue
        named = modules(name)
        if not named:
            wrong.append(f"{name} {installed} installs nothing to import")
        for module in named:
            try:
                importlib.import_module(module)
            except Exception as e:  # noqa: BLE001 - any failure to import is the finding
                wrong.append(f"{name} {installed}: import {module} fails: {type(e).__name__}: {e}")
    return wrong


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="floors.py")
    commands = parser.add_subparsers(dest="command", required=True)
    write = commands.add_parser("write")
    write.add_argument("folder", type=Path)
    write.add_argument("--runtime", action="store_true")
    checked = commands.add_parser("check")
    checked.add_argument("--runtime", action="store_true")
    checked.add_argument("--summary", type=Path)
    ns = parser.parse_args(argv)
    held = floors(runtime=ns.runtime)
    if ns.command == "write":
        ns.folder.mkdir(parents=True, exist_ok=True)
        listed = "".join(f"{n}=={v}\n" for n, v in held.items())
        (ns.folder / "floors.txt").write_text(listed, encoding="utf-8")
        (ns.folder / "others.txt").write_text(others(held), encoding="utf-8")
        print(" ".join(f"{n}=={v}" for n, v in held.items()))
        return 0
    wrong = check(held)
    said = wrong or [f"{n} {v}, the floor Trace declares" for n, v in sorted(held.items())]
    print("\n".join(said))
    if ns.summary:
        with ns.summary.open("a", encoding="utf-8") as out:
            out.write("".join(f"- {line}\n" for line in said))
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
