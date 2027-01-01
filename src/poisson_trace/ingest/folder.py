"""The folder resolver: what a folder of results holds, read without reading a row.

``resolve(path, tool=None)`` says what the folder at ``path`` is, in this order:

1. a Prove run folder (``manifest.json`` beside ``episodes/``): the run, read where it is;
2. a folder Prove reads as a store: the one run it holds, or refused naming every run's
   folder when it holds several;
3. a saved pull folder (``pull.json``, ``poisson.raw-pull/1``): its tool's
   reader on the files it lists, in its order, each there, inside the folder and of the digest
   listed; refused when any of that is not so or the tool is not in this install;
4. an unpacked Inspect log (``header.json`` beside ``samples/``): one Inspect run, the folder
   itself the one "file" the Inspect reader reads; refused, saying so, in an
   install without that reader, and when another tool is named;
5. otherwise one tool's result files: the regular files directly in it, in the order of their
   names, each claimed by the reader whose ``looks_like`` claims it (the readers' own detectors
   are the signature table). Hidden files, names starting with ``_`` or ``README``, files
   no reader claims and subfolders are left out. Files of two tools are refused unless a
   tool is named, which reads its files alone.

Whether several files of one tool are one run or several needs their cases, so the import
decides it after reading them (``ingest/importing.py``). Resolving writes nothing, and Prove is
asked through the writer, the one module under ``ingest/`` that imports it.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any

from poisson_trace import look
from poisson_trace.ingest.rows import Refusal
from poisson_trace.look import why

#: What a folder can be: a Prove run folder, a store of one run, a saved pull, one tool's files.
KINDS: tuple[str, ...] = ("run", "store", "pull", "files")
#: The schema a saved pull's ``pull.json`` names.
PULL_SCHEMA = "poisson.raw-pull/1"
PULL = "pull.json"
# the names a folder of results holds that are never results
_LEFT_OUT = (".", "_", "README")


@dataclass(frozen=True)
class Resolved:
    """What a folder holds. ``name`` is the folder's own name, the run's name by default;
    ``tool`` and ``files`` (absolute when ``path`` is) are a pull's or a tool folder's;
    ``store`` and ``run_id`` are a Prove folder's: the store the run is read from and its id."""

    kind: str
    path: Path
    name: str
    tool: str | None = None
    files: tuple[Path, ...] = ()
    store: Path | None = None
    run_id: str | None = None


def _is_dir(path: Path) -> bool:
    """Whether ``path`` is a folder; a path the system cannot look up (a name too long for it)
    is not one."""
    try:
        return path.is_dir()
    except (OSError, ValueError):
        return False


def _is_file(path: Path) -> bool:
    try:
        return path.is_file()
    except (OSError, ValueError):
        return False


def is_folder(word: str) -> bool:
    """Whether the word a command line gave names a folder, never raising."""
    return _is_dir(Path(word))


def resolve(path: Path | str, tool: str | None = None) -> Resolved:
    """What the folder at ``path`` holds, or a ``Refusal`` naming it; ``tool`` names the tool
    whose files are wanted, as ``import TOOL DIR`` gives it."""
    folder = Path(path)
    if not _is_dir(folder):
        if _is_file(folder):
            raise Refusal(f"{folder} is a file, not a folder of results")
        raise Refusal(f"there is no folder at {folder}")
    name = folder.name or folder.resolve().name
    if _is_dir(folder / "episodes") and _is_file(folder / "manifest.json"):
        return Resolved("run", folder, name, store=folder.parent, run_id=name)
    from poisson_trace.ingest.writer import runs_in

    held = runs_in(folder)
    if len(held) == 1:
        return Resolved("store", folder, name, store=folder, run_id=held[0])
    if held:
        each = [str(folder / run_id) for run_id in held]
        raise Refusal(
            f"{folder} is a store of {len(held)} runs, not one run: give the folder of the run "
            f"you mean, one of {', '.join(each)}",
            *(f"poisson-trace runs {_store(folder)}",),
        )
    return _unstored(folder, name, tool)


def _unstored(folder: Path, name: str, tool: str | None) -> Resolved:
    """What a folder that is no folder of Prove's holds: a saved pull, an unpacked Inspect log,
    or one tool's result files."""
    if _is_file(folder / PULL):
        return _pull(folder, name, tool)
    if _is_file(folder / "header.json") and _is_dir(folder / "samples"):
        return _inspect(folder, name, tool)
    return _files(folder, name, tool)


def files_of(path: Path | str, tool: str) -> tuple[Path, ...]:
    """The files of ``tool`` the folder at ``path`` holds, as ``resolve`` finds a tool's files,
    found without asking Prove anything: for a command that reads a tool's files and makes no
    store. A folder Prove stored is then a folder like any other, and holds no file of the
    tool's. A ``Refusal`` names the folder."""
    folder = Path(path)
    if not _is_dir(folder):
        raise Refusal(f"there is no folder at {folder}")
    return _unstored(folder, folder.name or folder.resolve().name, tool).files


def _inspect(folder: Path, name: str, tool: str | None) -> Resolved:
    """An unpacked Inspect log: one run, read by the Inspect reader from the folder itself."""
    from poisson_trace.ingest.importing import present

    if "inspect" not in present():
        raise Refusal(
            f"{folder} is an unpacked Inspect log (header.json beside samples/), and this install "
            "has no Inspect reader to read it"
        )
    if tool is not None and tool != "inspect":
        raise Refusal(
            f"{folder} is an unpacked Inspect log (header.json beside samples/), not the {tool} "
            "reader's files"
        )
    return Resolved("files", folder, name, tool="inspect", files=(folder,))


def _file_word(folder: Path) -> str:
    from poisson_trace.look import file_word

    return file_word(str(folder))


def _store(folder: Path) -> str:
    from poisson_trace.look import option

    return option("--store", str(folder))


# ---------- a saved pull ----------


def _pull(folder: Path, name: str, tool: str | None) -> Resolved:
    from poisson_trace.ingest.importing import present

    said = folder / PULL
    try:
        doc = json.loads(said.read_bytes().decode("utf-8"))
    except OSError as e:
        raise Refusal(f"{said} could not be read ({why(e)})") from None
    except ValueError:
        raise Refusal(f"{said} is not a pull record: it cannot be read as JSON") from None
    if not isinstance(doc, Mapping):
        raise Refusal(f"{said} is not a pull record: it is not a JSON object")
    if doc.get("schema") != PULL_SCHEMA:
        raise Refusal(
            f"{said} names the schema {json.dumps(doc.get('schema'))}; this install reads "
            f"{PULL_SCHEMA}"
        )
    pulled = doc.get("tool")
    if not isinstance(pulled, str) or not pulled:
        raise Refusal(f"{said} names no tool")
    if pulled not in present():
        raise Refusal(
            f"{said} is a pull of {pulled}, which this install cannot read; it reads: "
            f"{', '.join(present()) or 'nothing'}"
        )
    if tool is not None and tool != pulled:
        raise Refusal(f"{said} is a pull of {pulled}, not of {tool}")
    listed = doc.get("files")
    if not isinstance(listed, Sequence) or isinstance(listed, str) or not listed:
        raise Refusal(f"{said} lists no file, so there is nothing to read")
    files: list[Path] = []
    inside = folder.resolve()
    for entry in listed:
        files.append(_listed(folder, inside, said, entry))
    if len(set(files)) != len(files):
        raise Refusal(f"{said} lists one file twice")
    return Resolved("pull", folder, name, tool=pulled, files=tuple(files))


def _listed(folder: Path, inside: Path, said: Path, entry: Any) -> Path:
    """One file ``pull.json`` lists: there, inside the folder, and of the digest listed."""
    if not isinstance(entry, Mapping):
        raise Refusal(f"{said} lists a file that is not an object with a path and a sha256")
    given, digest = entry.get("path"), entry.get("sha256")
    if not isinstance(given, str) or not given or not isinstance(digest, str):
        raise Refusal(f"{said} lists a file without a path or a sha256")
    relative = PurePosixPath(given)
    path = folder.joinpath(*relative.parts)
    try:
        within = not relative.is_absolute() and path.resolve().is_relative_to(inside)
    except (OSError, ValueError):
        within = False
    if not within:
        raise Refusal(f"{said} lists {given}, which is outside the folder")
    try:
        raw = path.read_bytes()
    except (FileNotFoundError, NotADirectoryError, ValueError):
        raise Refusal(f"{said} lists {given}, which is not in the folder") from None
    except OSError as e:
        raise Refusal(f"{said} lists {given}, which could not be read ({why(e)})") from None
    if hashlib.sha256(raw).hexdigest() != digest.lower():
        raise Refusal(
            f"{given} is not the file {said} lists: its sha256 differs, so it changed after the "
            "pull"
        )
    return path


# ---------- one tool's files ----------


def _detectors() -> dict[str, Any]:
    """Each reader in the install that has a detector, in the order the import names them."""
    from poisson_trace.ingest.importing import present, reader

    out = {}
    for tool in present():
        module = reader(tool)
        if hasattr(module, "looks_like"):
            out[tool] = module.looks_like
    return out


def claims(folder: Path) -> list[tuple[Path, str]]:
    """Each file directly in ``folder`` some reader claims, with that reader, in the order of
    the files' names (by code point); hidden, journal and README files left out."""
    try:
        entries = sorted(folder.iterdir(), key=lambda p: p.name)
    except OSError as e:
        from poisson_trace.look import why

        raise Refusal(f"the folder {folder} could not be read ({why(e)})") from e
    detectors = _detectors()
    found: list[tuple[Path, str]] = []
    for entry in entries:
        if entry.name.startswith(_LEFT_OUT) or not _is_file(entry):
            continue
        for tool, looks_like in detectors.items():
            if looks_like(entry) is not None:
                found.append((entry, tool))
                break
    return found


class SeveralTools(Refusal):
    """A folder of several tools' files, given with no tool named. What imports each depends on
    the store, which is the caller's to know: ``lines`` gives them for it."""

    def __init__(self, sentence: str, found: Sequence[tuple[Path, str]]) -> None:
        super().__init__(sentence)
        self.found = found

    def lines(self, store: str, carried: Sequence[str] = ()) -> list[str]:
        """One import line for each file, as ``init`` prints them, each with ``carried``: the
        config file, when it was named by flag."""
        from poisson_trace.setup import FoundFile, shown_lines

        return shown_lines(
            [FoundFile(str(path), str(path.parent), tool, "", 0.0) for path, tool in self.found],
            store,
            carried,
        )


#: The report ``poisson-tasks test`` writes, by the start of the ``schema`` it names.
TASKS_REPORT = "poisson-tasks.test-report/"


def _of_tasks(folder: Path) -> bool:
    try:
        doc = json.loads((folder / "report.json").read_bytes().decode("utf-8"))
    except (OSError, ValueError, RecursionError):
        return False
    return isinstance(doc, Mapping) and str(doc.get("schema")).startswith(TASKS_REPORT)


def tasks_report(path: Path) -> Refusal | None:
    """What to say of a folder ``poisson-tasks test`` wrote, or of its ``report.json``: Trace reads
    such a run from the store the export writes, and the line that writes it takes two of them.
    None for anything else."""
    folder = path.parent if path.name == "report.json" else path
    if not _of_tasks(folder):
        return None
    pair = _beside(folder)
    words = ["BEFORE", "AFTER"] if pair is None else [look.file_word(str(p)) for p in pair]
    line = look.command("poisson-tasks", "export", "--to", "prove", *words, "--store", "prove-runs")
    which = "" if pair is not None else (
        f" (below, {look.file_word(str(folder))} is BEFORE or AFTER)"
    )
    return Refusal(
        f"{folder} is a run of poisson-tasks test, which Trace reads from a store: export it with "
        f"the run of your agent's other version, the earlier one first{which}, then compare the "
        "two there",
        line,
    )


def _beside(folder: Path) -> tuple[Path, Path] | None:
    """The run and the one numbered next before it, else next after it: ``test`` numbers the runs
    of an agent in the order it makes them (``harbor-1``, ``harbor-2``)."""
    stem, _, number = folder.name.rpartition("-")
    if not stem or not number.isascii() or not number.isdigit():
        return None
    mine = int(number)
    others = {}
    try:
        for path in folder.parent.iterdir():
            head, _, n = path.name.rpartition("-")
            if head == stem and n.isascii() and n.isdigit() and int(n) != mine and _of_tasks(path):
                others[int(n)] = path
    except OSError:
        return None
    if not others:
        return None
    before = [n for n in others if n < mine]
    at = max(before) if before else min(others)
    return (others[at], folder) if at < mine else (folder, others[at])


def _files(folder: Path, name: str, tool: str | None) -> Resolved:
    found = claims(folder)
    if tool is not None:
        mine = tuple(path for path, owner in found if owner == tool)
        if not mine:
            held = f"; it holds {_held(found)}" if found else ""
            raise Refusal(f"{folder} holds no file the {tool} reader reads{held}")
        return Resolved("files", folder, name, tool=tool, files=mine)
    if not found:
        report = tasks_report(folder)
        if report is not None:
            raise report
        raise Refusal(
            f"{folder} holds no result file this install reads (hidden files, names starting "
            "with _ or README, and subfolders are left out)"
        )
    tools = list(dict.fromkeys(owner for _, owner in found))
    if len(tools) > 1:
        raise SeveralTools(
            f"{folder} holds the files of {len(tools)} tools, {_held(found)}; one import reads "
            "one tool's: import each file with its line below (a word in capitals is yours to "
            "fill in), or name the tool before the folder to read its files as one run",
            found,
        )
    return Resolved("files", folder, name, tool=tools[0], files=tuple(p for p, _ in found))


def _held(found: Sequence[tuple[Path, str]]) -> str:
    return ", ".join(f"{path.name} ({owner})" for path, owner in found)
