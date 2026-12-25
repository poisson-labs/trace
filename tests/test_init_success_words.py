"""``init`` leaves the outcomes ``completed`` and ``right`` out of the failures it proposes.

``completed`` is how a run of Prove's own example ends when nothing went wrong, so the first three
commands on that example have to name ``timeout`` and ``violated`` alone and find the difference
between its two runs.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from conftest import FIXTURES
from look_support import trace
from setup_support import config, copy_tree, init_yes, outcome_runs, work

EXAMPLE = FIXTURES / "prove-stores" / "prove-0.7.4"


@pytest.mark.parametrize("word", ["completed", "right"])
def test_a_word_for_success_is_not_proposed_as_a_failure(tmp_path: Path, word: str) -> None:
    folder = work(tmp_path)
    outcome_runs(folder / "prove-runs", [[word, "wrong", word, "wrong"]])
    assert init_yes(folder).code == 0
    assert config(folder)["events"]["failed"] == ["wrong"]


def test_the_first_three_commands_on_proves_example_find_the_difference(tmp_path: Path) -> None:
    from look_support import chdir

    folder = work(tmp_path)
    copy_tree(EXAMPLE, folder / "prove-runs")
    assert init_yes(folder).code == 0
    assert sorted(config(folder)["events"]["failed"]) == ["timeout", "violated"]
    with chdir(folder):
        found = trace(["fix-check", "agent before", "agent after", "--inputs", "all", "--max-mde", "0.2"])
    assert found.code == 0, found.out + found.err
    assert found.out.startswith("different  the new version failed less often")
    assert "The new version failed 41 of 160 tries and the old 72 of 160" in found.out
