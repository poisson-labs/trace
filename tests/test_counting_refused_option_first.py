"""A counting verb given no failures: exit 2 when its other options are accepted.

``where``, ``compare``, ``fix-check`` and ``changes``, given no ``--event`` where no config gives
the failures, exit 2 with nothing on stdout, with ``--json`` or without, when the command's other
options are accepted (the handover page, "What the command line promises", which says so in its
exit-2 bullet). An option refused for itself is refused first, exit 1, with its own ``error:``
line and nothing on stdout: a delivery option (``--svg`` naming a file that exists, ``--svg ""``,
``--out`` naming a folder that exists, ``--out ""``, ``--force`` with nothing to replace) is
looked at before the verb reads its config or any run. Nothing is written either way. With the
failures given, the same options are refused in the same words.

Lane: PR (each call reads the committed Prove 0.1.3 store's folder through Prove).
"""

from __future__ import annotations

from pathlib import Path

import re

import pytest
from api_support import cli, workspace

HANDOVER = Path(__file__).resolve().parent.parent / "docs" / "handover.md"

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


def _refused_first(ran: object, line: str) -> None:
    assert ran.code == 1 and ran.out == "", ran.text  # type: ignore[attr-defined]
    first = ran.err.splitlines()[0]  # type: ignore[attr-defined]
    if line:
        assert first == line, ran.err  # type: ignore[attr-defined]
    else:
        assert first.startswith("error: --force applies to "), ran.err  # type: ignore[attr-defined]


def test_the_page_s_exit_2_bullet_holds_when_the_other_options_are_accepted() -> None:
    text = HANDOVER.read_text(encoding="utf-8")
    bullets = [" ".join(b.split()) for b in re.split(r"\n(?=- )", text) if "Exit 2, nothing on stdout," in b]
    assert len(bullets) == 1, bullets
    said = bullets[0]
    assert "and the command's other options are accepted" in said, said
    assert "is refused first, exit 1" in said and "`--svg`" in said and "`--force`" in said, said


@pytest.mark.parametrize("as_json", [False, True], ids=["plain", "json"])
@pytest.mark.parametrize("verb", list(NO_EVENT))
def test_no_failures_with_the_other_options_accepted_exits_2(tmp_path: Path, verb: str, as_json: bool) -> None:
    work = _prepared(tmp_path)
    ran = cli(work, [*NO_EVENT[verb], "--out", "new-bundle", *(["--json"] if as_json else [])])
    assert ran.code == 2 and ran.out == "", ran.text
    assert ran.err.splitlines()[:2] == [NO_CONFIG, f"  next: poisson-trace {verb} --help"], ran.err
    assert not (work / "new-bundle").exists()
    _left_as_it_was(work)


@pytest.mark.parametrize("as_json", [False, True], ids=["plain", "json"])
@pytest.mark.parametrize(("verb", "refused"), CASES, ids=[f"{v}: {r}" for v, r in CASES])
def test_no_failures_and_an_option_refused_for_itself_is_refused_first(
    tmp_path: Path, verb: str, refused: str, as_json: bool
) -> None:
    work = _prepared(tmp_path)
    words, line = REFUSED[refused]
    ran = cli(work, [*NO_EVENT[verb], *words, *(["--json"] if as_json else [])])
    _refused_first(ran, line)
    _left_as_it_was(work)


@pytest.mark.parametrize("verb", list(NO_EVENT))
def test_a_config_naming_no_failures_and_a_refused_option_is_refused_first(tmp_path: Path, verb: str) -> None:
    work = _prepared(tmp_path)
    (work / "trace.toml").write_text('version = 1\n\n[store]\npath = "store"\n', encoding="utf-8")
    argv = [w for w in NO_EVENT[verb] if w not in ("--store", "store")]
    ran = cli(work, [*argv, "--out", "bundle", "--json"])
    _refused_first(ran, REFUSED["--out names a folder that exists"][1])
    _left_as_it_was(work)


@pytest.mark.parametrize(("verb", "refused"), CASES, ids=[f"{v}: {r}" for v, r in CASES])
def test_with_the_failures_given_an_option_is_refused_in_the_same_words(tmp_path: Path, verb: str, refused: str) -> None:
    work = _prepared(tmp_path)
    words, line = REFUSED[refused]
    ran = cli(work, [*NO_EVENT[verb], "--event", "violated", *words, "--json"])
    _refused_first(ran, line)
    _left_as_it_was(work)
