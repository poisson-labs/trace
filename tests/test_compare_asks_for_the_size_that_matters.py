"""``compare`` without ``--max-mde-hr`` is refused in the words its help page has for the option.

The option is the smallest change that would matter to the person, not a limit of detection they
accept: the refusal says so, on the command line and from Python.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from declared_support import config_text, run_of, store_of
from setup_support import here, scratch_home, work  # noqa: F401

REFUSED = (
    "--max-mde-hr is required: the smallest change in the per-step failure rate that would matter to "
    "you, as a ratio above 1, such as 1.5; it has no default"
)


def _folder(tmp: Path) -> Path:
    folder = work(tmp)
    runs = [run_of(name, {"ok": 10, "failed": 5}, failures=("failed",)) for name in ("v1", "v2")]
    store_of(folder / "runs", runs, traced=True)
    (folder / "trace.toml").write_text(config_text(["failed"]), encoding="utf-8")
    return folder


def test_the_refusal_says_what_the_size_is(tmp_path: Path) -> None:
    refused = here(_folder(tmp_path), ["compare", "v1", "v2"])
    assert refused.code == 1 and refused.err.splitlines()[0] == f"error: {REFUSED}", refused.text


def test_the_refusal_has_the_help_page_s_words(tmp_path: Path) -> None:
    page = " ".join(here(_folder(tmp_path), ["compare", "--help"]).out.split())
    said = REFUSED.removeprefix("--max-mde-hr is required: the ").split(", such as")[0]
    assert said in page


def test_python_says_the_same(tmp_path: Path) -> None:
    from poisson_trace import api

    with pytest.raises(api.Refusal) as refused:
        api.compare(str(_folder(tmp_path) / "runs"), "v1", "v2", event=["failed"])
    assert str(refused.value) == REFUSED
