"""Shared helpers for the tests of ``--scenario`` on ``where`` and ``compare``
(``test_scenario_filter.py`` and ``test_scenario_filter_promise.py``) and the maker of their
pins of main. Not a test module and not collected.

- The stores read: the suite's workspace (``api_support.workspace``) with the scenario filter
  fixture copied in as ``sf`` (``tests/fixtures/scenario-filter``, see its ``make.py``), its
  ``verdicts.jsonl`` beside it, a folder ``lab`` holding a ``trace.toml`` that names the failure
  ``unresolved`` and the hazard-ratio ceiling 2 (the lab reads its runs from a folder with its own config), and the ``cs`` and
  ``tau2`` stores when named. One copy is built in each process for the commands that only read
  (``read_only``); a test that writes takes a copy of its own (``fresh``).
- ``normalised``: a reading with what tells one run from another written as placeholders, and
  what the filter itself adds taken out, so a filtered reading of a run and the reading of a run
  holding only those rows can be compared whole.
"""

from __future__ import annotations

import atexit
import hashlib
import json
import re
import shutil
import tempfile
from collections.abc import Mapping, Sequence
from functools import cache
from pathlib import Path
from typing import Any

from api_support import cli, workspace
from conftest import CS, FIXTURES, TAU2
from look_support import Ran
from pin_support import as_pinned

FIXTURE = FIXTURES / "scenario-filter"
STORE = FIXTURE / "store"
VERDICTS = FIXTURE / "verdicts.jsonl"
LAB_CONFIG = 'version = 1\n\n[events]\nfailed = ["unresolved"]\n\n[check]\nmax_mde_hr = 2\n'

COMPLAINT, FLOW1, FLOW2, FLOW3 = ("on_time_complaint", "flow1_seat_change", "flow2_cancel",
                                  "flow3_disrupted_trip")
#: M's four scenarios in code-point order.
M_NAMES = (FLOW1, FLOW2, FLOW3, COMPLAINT)
#: The runs of the fixture, by name: (run id, target).
RUNS: dict[str, tuple[str, str]] = {
    "M": ("20261206T100000Z-5f01", "sf-m"),
    "M-flow1": ("20261206T100000Z-5f02", "sf-m-flow1"),
    "M-flow2": ("20261206T100000Z-5f03", "sf-m-flow2"),
    "M-flow3": ("20261206T100000Z-5f04", "sf-m-flow3"),
    "M-complaint": ("20261206T100000Z-5f05", "sf-m-complaint"),
    "M2": ("20261206T110000Z-5f06", "sf-m2"),
    "M2-complaint": ("20261206T110000Z-5f07", "sf-m2-complaint"),
    "R": ("20261206T140000Z-5f08", "sf-r"),
    "N": ("20261206T140100Z-5f09", "sf-n"),
    "Q": ("20261206T140200Z-5f0a", "sf-q"),
    "P": ("20261206T140300Z-5f0b", "sf-p"),
    "P2": ("20261206T140400Z-5f0c", "sf-p2"),
    "L": ("20261206T140500Z-5f0d", "sf-l"),
    "L2": ("20261206T140600Z-5f0e", "sf-l2"),
}
#: Each traced scenario of M, its twin (M's rows of it alone) and the outcome its deaths carry.
TWINS: dict[str, tuple[str, str]] = {
    COMPLAINT: ("M-complaint", "unresolved"),
    FLOW1: ("M-flow1", "unresolved"),
    FLOW3: ("M-flow3", "gave_up"),
}
EIGHTY = "l" * 80
EIGHTY_ONE = "m" * 81

SF = ["--store", "sf"]


def where_argv(run: str, *extra: str, event: str = "unresolved") -> list[str]:
    return ["where", run, *SF, "--event", event, *extra]


def compare_argv(a: str, b: str, *extra: str, event: str = "unresolved") -> list[str]:
    return ["compare", a, b, *SF, "--event", event, "--max-mde-hr", "2", *extra]


# ---------- the stores, copied ----------


def _furnish(work: Path, stores: Sequence[str] = ()) -> None:
    shutil.copytree(STORE, work / "sf")
    shutil.copy2(VERDICTS, work / "verdicts.jsonl")
    (work / "lab").mkdir()
    (work / "lab" / "trace.toml").write_text(LAB_CONFIG, encoding="utf-8")
    for name in stores:
        shutil.copytree({"cs": CS, "tau2": TAU2}[name], work / name)


_READ_ONLY: Path | None = None


def read_only() -> Path:
    """The workspace with the fixture, ``cs`` and ``tau2`` beside it, built once in each
    process: for commands that write nothing."""
    global _READ_ONLY
    if _READ_ONLY is None:
        root = Path(tempfile.mkdtemp(prefix="scenario-filter-"))
        atexit.register(shutil.rmtree, root, ignore_errors=True)
        work = workspace(root)
        _furnish(work, ("cs", "tau2"))
        _READ_ONLY = work
    return _READ_ONLY


def fresh(tmp: Path, *stores: str) -> Path:
    """A workspace with the fixture beside it, and ``cs`` or ``tau2`` when named, the test's
    own to write into."""
    work = workspace(tmp)
    _furnish(work, stores)
    return work


@cache
def _ran(argv: tuple[str, ...]) -> Ran:
    return cli(read_only(), argv)


def ran(argv: Sequence[str]) -> Ran:
    """A command that writes nothing, run once in each process in the read-only workspace."""
    return _ran(tuple(argv))


def doc(argv: Sequence[str]) -> Any:
    """The ``--json`` document of a command that writes nothing; exit 0 is required."""
    out = ran([*argv, "--json"])
    assert out.code == 0, out.text
    return json.loads(out.out)


def bundled(work: Path, argv: Sequence[str], folder: str = "bundle") -> Path:
    """The bundle ``--out`` writes for the command, in ``work``; exit 0 is required."""
    out = cli(work, [*argv, "--out", folder])
    assert out.code == 0, out.text
    return work / folder


def result_of(bundle: Path) -> Any:
    return json.loads((bundle / "result.json").read_text(encoding="utf-8"))


def details(text: str) -> list[str]:
    """The detail lines under the verdict line of a text report, as written."""
    out = []
    for line in text.splitlines()[1:]:
        if not line.strip():
            break
        out.append(line)
    return out


def tally(run: str) -> dict[str, int]:
    """Prove's own count of a fixture run, ``Store.tally``."""
    from poisson_prove.store import Store

    return dict(Store(STORE).tally(RUNS[run][0]).to_dict())


def stored_rows(run: str) -> list[dict[str, Any]]:
    """A fixture run's rows as Prove reads them, in the store's order: config, config_hash,
    replicate_index, outcome and error."""
    from poisson_prove.store import Store

    frame = Store(STORE).read(RUNS[run][0], meta=False)
    return [
        {"config": c, "config_hash": h, "replicate_index": int(r), "outcome": o, "error": e}
        for c, h, r, o, e in zip(frame["config"], frame["config_hash"], frame["replicate_index"],
                                 frame["outcome"], frame["error"], strict=True)
    ]


def pair_of(run: str, config: Mapping[str, Any], replicate: int) -> str:
    """``HASH:REPLICATE`` of a stored conversation."""
    (row,) = [r for r in stored_rows(run) if r["config"] == dict(config) and r["replicate_index"] == replicate]
    return f"{row['config_hash']}:{replicate}"


# ---------- one reading against another ----------


def _words(name: str) -> str:
    """A run's or a target's name as a whole word: not a piece of a longer name."""
    return rf"(?<![\w/-]){re.escape(name)}(?![\w/-])"


def _placeholders(text: str, runs: Sequence[tuple[str, str]]) -> str:
    """``text`` with each named run's id, name and target written as ``<RUN n>``,
    ``<NAME n>`` and ``<TARGET n>``, and a saved verdict's id, whole or cut to 12, as ``<ID>``:
    the id is a digest of the runs and the settings, so two readings of other runs never share
    it."""
    for n, run in runs:
        run_id, target = RUNS[run]
        text = text.replace(run_id, f"<RUN {n}>")
        text = re.sub(_words(target), f"<TARGET {n}>", text)
        text = re.sub(_words(run), f"<NAME {n}>", text)
    return re.sub(r"(?<![0-9a-f.])(?=[0-9]*[a-f])(?:[0-9a-f]{16}|[0-9a-f]{12})(?![0-9a-f])", "<ID>", text)


def scenario_line(name: str, rows: int, run_rows: int) -> str:
    return f"reads the scenario {name} only: {rows} of the run's {run_rows} rows"


def _drop_scenario_words(text: str, scenario: str | None) -> str:
    if scenario is None:
        return text
    from poisson_trace import look

    word = re.escape(look.option("--scenario", scenario))
    text = re.sub(rf" {word}(?=[\s`\"',;)]|$)", "", text, flags=re.M)
    text = text.replace(f" · scenario {scenario}\n", "\n")
    text = re.sub(r"^- scenario( \([AB]\))?: .*\n", "", text, flags=re.M)
    text = re.sub(r"^ *reads the scenario .* only: .*\n", "", text, flags=re.M)
    return text.replace("the scenario's tally", "Prove's tally")


def normalised_text(text: str, runs: Sequence[tuple[str, str]], scenario: str | None = None) -> str:
    """A text report (or ``report.md``) with the runs written as placeholders and, for a
    filtered reading, the filter's own words taken out."""
    return _placeholders(_drop_scenario_words(text, scenario), runs)


def _walk(value: Any, scenario: str) -> Any:
    if isinstance(value, str):
        return _drop_scenario_words(value + "\n", scenario)[:-1]
    if isinstance(value, list):
        return [_walk(v, scenario) for v in value]
    if isinstance(value, dict):
        return {k: _walk(v, scenario) for k, v in value.items()}
    return value


def normalised_json(document: Any, runs: Sequence[tuple[str, str]], scenario: str | None = None) -> Any:
    """A ``--json`` document or ``result.json`` with the runs written as placeholders and, for
    a filtered reading, the ``scenario`` key, the scenario line of ``note`` and every
    ``--scenario NAME`` of its commands taken out."""
    held = json.loads(json.dumps(document))
    if scenario is not None:
        held.pop("scenario", None)
        if isinstance(held.get("note"), list):
            line = f"reads the scenario {_word(scenario)} only: "
            held["note"] = [n for n in held["note"] if not n.startswith(line)]
        held = _walk(held, scenario)
    return json.loads(_placeholders(json.dumps(held, ensure_ascii=False), runs))


def _word(name: str) -> str:
    from poisson_trace import look

    return look.word(name)


# ---------- what main prints and saves, pinned ----------

#: The lab's two unfiltered calls, from the folder ``lab``.
LAB = {
    "where": ["where", RUNS["M"][0], "--json", "--by", "step", "--store", "../sf"],
    "compare": ["compare", RUNS["M"][0], RUNS["M2"][0], "--json", "--by", "step", "--store", "../sf"],
}


def _saving() -> tuple[str, ...]:
    from test_api_unchanged import CASES

    return tuple(label for label in CASES if label.startswith(("save: ", "out: ", "svg: ")))


#: The cases of ``test_api_unchanged.py`` that save or write a bundle.
SAVING = _saving()
#: The unfiltered charts, each the command that draws it and the file, from the workspace.
CHARTS = {
    "where M --svg": (where_argv("M", "--svg", "curve.svg"), "curve.svg"),
    "where M saved": (where_argv("M", "--save"), "sf/.poisson/artifacts/where/<ID>/charts/curve.svg"),
    "compare M M2 saved curves": (compare_argv("M", "M2", "--save"), "sf/.poisson/artifacts/compare/<ID>/charts/curves.svg"),
    "compare M M2 saved hazard ratio": (compare_argv("M", "M2", "--save"),
                                        "sf/.poisson/artifacts/compare/<ID>/charts/hazard-ratio.svg"),
}


def digest(text: str, work: Path) -> str:
    """The SHA-256 of a command's output, the workspace's path written ``<WORK>`` and the
    installed Prove's version written as the pins' (``pin_support.as_pinned``)."""
    return hashlib.sha256(as_pinned(text.replace(str(work), "<WORK>")).encode("utf-8")).hexdigest()


def chart_digest(path: Path) -> str:
    """The SHA-256 of a chart Trace drew, the installed Prove's version written as the pins'."""
    return hashlib.sha256(as_pinned(path.read_text(encoding="utf-8")).encode("utf-8")).hexdigest()


def artifact_settings(work: Path) -> dict[str, object]:
    """The settings of each of Trace's ``artifact.json`` under ``work``, by its path with the id
    as ``<ID>``; Prove's own saved comparisons, in the committed store, are not Trace's."""
    found = {}
    for path in sorted(work.rglob("artifact.json")):
        if "/comparison/" in str(path):
            continue
        name = re.sub(r"/[0-9a-f]{16}/", "/<ID>/", str(path.relative_to(work)))
        found[name] = json.loads(path.read_text(encoding="utf-8"))["settings"]
    return found


def chart_path(work: Path, written: str) -> Path:
    """A chart's file in ``work``, ``<ID>`` read as the one saved verdict's id."""
    if "<ID>" not in written:
        return work / written
    (path,) = work.glob(written.replace("<ID>", "*"))
    return path
