"""In a folder with no results, every step leads to getting some.

``init`` writes a ``trace.toml`` with no store there. A command run after it used to end on
``init --force``, which writes the same file again; it ends on what ``init`` itself ends on, and
so does ``doctor``. Once the folder holds results, ``init --force`` is the step again."""

from __future__ import annotations

import re
import shlex
from pathlib import Path

import pytest

from declared_support import run_of, store_of
from setup_support import doctor, doctor_doc, here, init_yes, scratch_home, work  # noqa: F401

ROOT = Path(__file__).resolve().parents[1]
GET = "poisson-prove sweep … (see https://github.com/poisson-labs/prove) · or · poisson-trace import --help"
VERBS = [["fix-check", "previous", "latest", "--inputs", "all", "--max-mde", "0.2"], ["compare", "previous", "latest"],
         ["changes", "previous", "latest"], ["where", "latest"], ["runs"]]
IDS = [v[0] for v in VERBS]


def _next(text: str) -> str:
    return text.rstrip("\n").splitlines()[-1].strip().removeprefix("next: ")


@pytest.mark.parametrize("argv", VERBS, ids=IDS)
def test_the_refusal_ends_where_init_ends(tmp_path: Path, argv: list[str]) -> None:
    folder = work(tmp_path)
    assert _next(init_yes(folder).out) == GET
    ran = here(folder, argv)
    assert (ran.code, ran.out) == (2, ""), ran.text
    assert "and there are no results in this folder yet" in ran.err and _next(ran.err) == GET
    assert _next(init_yes(folder, "--force").out) == GET == _next(here(folder, argv).err)


def test_doctor_ends_there_too(tmp_path: Path) -> None:
    folder = work(tmp_path)
    init_yes(folder)
    assert _next(doctor(folder).out) == GET
    code, doc = doctor_doc(folder)
    assert (code, doc["verdict"], doc["next"]) == (4, "not ready", GET)


@pytest.mark.parametrize("argv", VERBS, ids=IDS)
def test_with_results_in_the_folder_it_is_init_again(tmp_path: Path, argv: list[str]) -> None:
    folder = work(tmp_path)
    init_yes(folder)
    store_of(folder / "runs", [run_of(n, {"unpaid": 4, "ok": 11}, failures=["unpaid"]) for n in ("a", "b")])
    ran = here(folder, argv)
    assert ran.code == 2 and "no results" not in ran.err, ran.text
    assert _next(ran.err) == "poisson-trace init --force" == doctor_doc(folder)[1]["next"]
    assert init_yes(folder, "--force").code == 0 and here(folder, ["where", "latest"]).code == 0


def test_the_home_folder_is_not_called_empty(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """``init`` never searches it, so nothing is said of what it holds."""
    folder = work(tmp_path)
    init_yes(folder)
    monkeypatch.setenv("HOME", str(folder))
    ran = here(folder, ["runs"])
    assert ran.code == 2 and "no results" not in ran.err and _next(ran.err) == GET


def test_readme_s_first_block_pasted_in_an_empty_folder_ends_on_a_line_that_helps(tmp_path: Path) -> None:
    text = (ROOT / "README.md").read_text(encoding="utf-8").split("\n---\n")[0]
    lines = [m.strip() for m in re.findall(r"(?m)^    (poisson-trace .+)$", text)]
    assert lines[0] == "poisson-trace init" and len(lines) == 2, lines
    folder = work(tmp_path)
    for line in lines:
        words = shlex.split(line)[1:]
        ran = here(folder, [*words, "--yes"] if words == ["init"] else words)
    assert _next(ran.err) == GET, ran.text
