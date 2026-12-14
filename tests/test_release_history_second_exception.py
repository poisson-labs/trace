"""The second commit the release's history check excepts, ``.github/release/history.py``.

Main's merge of pull request 35 was made on GitHub's site, so, like the merge of pull request
10, it is committed as GitHub and authored under another spelling of the name, and it cannot be
replaced because main refuses force-pushes. The check lets it through by its full hash and
nothing else:

- the check holds that hash as ``EXCEPTED_TOO``, beside ``EXCEPTED``, the merge of pull request 10;
- that exact hash passes, under the identities it was made with, and so do both merges together;
- a different commit under the same identities still fails;
- a hash that shares the merge's short form but not its full hash still fails;
- a faulty commit beside both merges is still named, alone.

A commit with a chosen hash cannot be made, so these read the check's ``problems`` directly,
with the commits given as ``git log`` reads them.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
CHECK = REPO / ".github" / "release" / "history.py"

MERGE_10 = "148990c4f35c4fe13857eff1c13ee899e51f25fd"
MERGE_35 = "833bde88da0000ddbbe2184bc88d2d866899d117"
WORK = ("TaylorKolasinski", "taylor@poissonlabs.ai")
SITE_AUTHOR = ("taylor kolasinski", "taylor@poissonlabs.ai")
GITHUB = ("GitHub", "noreply@github.com")
SITE_LINE = "author taylor kolasinski <taylor@poissonlabs.ai>; committer GitHub <noreply@github.com>"
MESSAGE = "Merge pull request #35 from poisson-labs/manifest-written-once"


def _check():
    spec = importlib.util.spec_from_file_location("release_history", CHECK)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _commit(sha: str, author=SITE_AUTHOR, committer=GITHUB, message=MESSAGE):
    return (sha, *author, *committer, message)


def test_the_check_holds_the_merge_by_its_full_hash_beside_the_first() -> None:
    check = _check()
    assert check.EXCEPTED_TOO == MERGE_35
    assert check.EXCEPTED == MERGE_10


def test_the_merge_passes() -> None:
    assert _check().problems([_commit(MERGE_35)]) == []


def test_both_merges_pass_together() -> None:
    assert _check().problems([_commit(MERGE_35), _commit(MERGE_10, message="Merge pull request #10")]) == []


def test_another_commit_under_the_same_identities_fails() -> None:
    other = "0123456789abcdef0123456789abcdef01234567"
    assert _check().problems([_commit(other)]) == [f"{other[:12]}: {SITE_LINE}"]


def test_a_hash_that_shares_only_the_short_form_fails() -> None:
    near = MERGE_35[:12] + "f" * 28
    assert near != MERGE_35
    assert _check().problems([_commit(near)]) == [f"{near[:12]}: {SITE_LINE}"]


def test_both_merges_beside_a_faulty_commit_fail_on_that_commit_alone() -> None:
    faulty = "fedcba9876543210fedcba9876543210fedcba98"
    found = _check().problems([_commit(MERGE_35),
                               _commit(faulty, author=WORK, committer=GITHUB, message="a change"),
                               _commit(MERGE_10, message="Merge pull request #10"),
                               _commit("a" * 40, author=WORK, committer=WORK, message="clean")])
    assert found == [f"{faulty[:12]}: committer GitHub <noreply@github.com>"]
