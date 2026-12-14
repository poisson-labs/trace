"""A counting verb given no failures is a wrong command line before its deliveries are refused.

``where``, ``compare``, ``fix-check`` and ``changes``, given no ``--event`` where no config gives
the failures, exit 2 with nothing on stdout, with ``--json`` or without (the handover page, "What
the command line promises"). That holds whatever else the command line asks: a delivery option
the verb would refuse (``--svg`` naming a file that exists, ``--svg ""``, ``--out`` naming a
folder that exists, ``--out ""``, ``--force`` with nothing to replace) does not turn the missing
failures into a refusal, exit 1. Nothing is written: a file or folder a delivery names is left as
it was.

Once the failures are given, the same delivery options are refused as before, exit 1, with the
same ``error:`` line, before any run is read.

Lane: PR (each call reads the committed Prove 0.1.3 store's folder through Prove).
"""

from __future__ import annotations

from pathlib import Path

import pytest
from api_support import cli, workspace

#: Each counting verb's words with no ``--event``, as the promise page's exit-2 test gives them.
NO_EVENT = {
    "where": ["where", "agent after", "--store", "store"],
    "compare": ["compare", "agent before", "agent after", "--store", "store", "--max-mde-hr", "1.5"],
    "fix-check": ["fix-check", "agent before", "agent after", "--store", "store", "--inputs", "all", "--max-mde", "0.2"],
    "changes": ["changes", "agent before", "agent after", "--store", "store"],
}

#: Each delivery option a verb refuses, by what it is, and the ``error:`` line it is refused with.
REFUSED: dict[str, tuple[list[str], str]] = {
    "--svg names a file that exists": (["--svg", "curve.svg"], "error: curve.svg exists; add --force to replace it"),
    "--svg is empty": (["--svg", ""], "error: --svg takes the name of the file to write"),
    "--out names a folder that exists": (["--out", "bundle"], "error: bundle exists; add --force to replace it with the bundle"),
    "--out is empty": (["--out", ""], "error: --out takes the name of the folder to write"),
    "--force alone": (["--force"], ""),
}

#: The delivery options each verb takes.
TAKES = {
    "where": ("--svg names a file that exists", "--svg is empty", "--out names a folder that exists", "--out is empty", "--force alone"),
    "compare": ("--out names a folder that exists", "--out is empty", "--force alone"),
    "fix-check": ("--out names a folder that exists", "--out is empty", "--force alone"),
    "changes": ("--out names a folder that exists", "--out is empty", "--force alone"),
}

CASES = [(verb, refused) for verb, names in TAKES.items() for refused in names]

NO_CONFIG = "error: --event is required: no trace.toml here gives the failures"
CONFIG_GIVES_NONE = "error: --event is required: trace.toml gives no failures"


def _prepared(tmp: Path) -> Path:
    """The workspace, with a file and a folder for the deliveries to find already there."""
    work = workspace(tmp)
    (work / "curve.svg").write_text("<svg/>\n", encoding="utf-8")
    (work / "bundle").mkdir()
    (work / "bundle" / "kept.txt").write_text("kept\n", encoding="utf-8")
    return work


def _left_as_it_was(work: Path) -> None:
    assert (work / "curve.svg").read_text(encoding="utf-8") == "<svg/>\n"
    assert sorted(p.name for p in (work / "bundle").iterdir()) == ["kept.txt"]


def _is_wrong_command_line(ran: object, first: str, verb: str) -> None:
    assert ran.code == 2 and ran.out == "", ran.text  # type: ignore[attr-defined]
    assert ran.err.splitlines()[:2] == [first, f"  next: poisson-trace {verb} --help"], ran.err  # type: ignore[attr-defined]


@pytest.mark.parametrize("as_json", [False, True], ids=["plain", "json"])
@pytest.mark.parametrize(("verb", "refused"), CASES, ids=[f"{v}: {r}" for v, r in CASES])
def test_no_failures_and_no_config_exits_2_before_a_delivery_is_refused(
    tmp_path: Path, verb: str, refused: str, as_json: bool
) -> None:
    work = _prepared(tmp_path)
    words, _line = REFUSED[refused]
    ran = cli(work, [*NO_EVENT[verb], *words, *(["--json"] if as_json else [])])
    _is_wrong_command_line(ran, NO_CONFIG, verb)
    _left_as_it_was(work)


@pytest.mark.parametrize("as_json", [False, True], ids=["plain", "json"])
@pytest.mark.parametrize("verb", list(NO_EVENT))
def test_a_config_naming_no_failures_exits_2_before_a_delivery_is_refused(
    tmp_path: Path, verb: str, as_json: bool
) -> None:
    work = _prepared(tmp_path)
    (work / "trace.toml").write_text('version = 1\n\n[store]\npath = "store"\n', encoding="utf-8")
    argv = [w for w in NO_EVENT[verb] if w not in ("--store", "store")]
    ran = cli(work, [*argv, "--out", "bundle", *(["--json"] if as_json else [])])
    _is_wrong_command_line(ran, CONFIG_GIVES_NONE, verb)
    _left_as_it_was(work)


@pytest.mark.parametrize("verb", list(NO_EVENT))
def test_a_config_file_named_with_no_failures_exits_2_before_a_delivery_is_refused(tmp_path: Path, verb: str) -> None:
    work = _prepared(tmp_path)
    (work / "conf" / "none.toml").write_text('version = 1\n\n[store]\npath = "../store"\n', encoding="utf-8")
    argv = [w for w in NO_EVENT[verb] if w not in ("--store", "store")]
    ran = cli(work, [*argv, "--config", "conf/none.toml", "--out", "bundle", "--json"])
    assert ran.code == 2 and ran.out == "", ran.text
    assert ran.err.startswith("error: --event is required: ") and "gives no failures" in ran.err.splitlines()[0], ran.err
    _left_as_it_was(work)


@pytest.mark.parametrize(("verb", "refused"), CASES, ids=[f"{v}: {r}" for v, r in CASES])
def test_with_the_failures_given_a_delivery_is_refused_as_before(tmp_path: Path, verb: str, refused: str) -> None:
    work = _prepared(tmp_path)
    words, line = REFUSED[refused]
    ran = cli(work, [*NO_EVENT[verb], "--event", "violated", *words, "--json"])
    assert ran.code == 1 and ran.out == "", ran.text
    first = ran.err.splitlines()[0]
    if line:
        assert first == line, ran.err
    else:
        assert first.startswith("error: --force applies to "), ran.err
    _left_as_it_was(work)
