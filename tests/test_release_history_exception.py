"""The one commit the release's history check excepts, ``.github/release/history.py``.

Main's merge of pull request 10 was made on GitHub's site, so it is committed as GitHub, and it
cannot be replaced because main refuses force-pushes. The check lets that commit through by its
full hash and nothing else:

- that exact hash passes, under the identities it was made with;
- a different commit under the same identities still fails, and its line names both roles;
- a hash that shares the merge's short form but not its full hash still fails;
- the check still fails a history that holds the excepted commit beside a faulty one, and names
  only the faulty one;
- the exception does not cover a message that names an assistant.

A commit with a chosen hash cannot be made, so these read the check's ``problems`` directly,
with the commits given as ``git log`` reads them.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
CHECK = REPO / ".github" / "release" / "history.py"

MERGE = "148990c4f35c4fe13857eff1c13ee899e51f25fd"
WORK = ("TaylorKolasinski", "taylor@poissonlabs.ai")
SITE_AUTHOR = ("taylor kolasinski", "taylor@poissonlabs.ai")
GITHUB = ("GitHub", "noreply@github.com")
SITE_LINE = "author taylor kolasinski <taylor@poissonlabs.ai>; committer GitHub <noreply@github.com>"


def _check():
    spec = importlib.util.spec_from_file_location("release_history", CHECK)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _commit(sha: str, author=SITE_AUTHOR, committer=GITHUB, message="Merge pull request #10"):
    return (sha, *author, *committer, message)


def test_the_check_holds_the_merge_by_its_full_hash() -> None:
    assert _check().EXCEPTED == MERGE


def test_the_merge_passes() -> None:
    assert _check().problems([_commit(MERGE)]) == []


def test_another_commit_under_the_same_identities_fails() -> None:
    other = "0123456789abcdef0123456789abcdef01234567"
    assert _check().problems([_commit(other)]) == [f"{other[:12]}: {SITE_LINE}"]


def test_a_hash_that_shares_only_the_short_form_fails() -> None:
    near = MERGE[:12] + "0" * 28
    assert near != MERGE
    assert _check().problems([_commit(near)]) == [f"{near[:12]}: {SITE_LINE}"]


def test_the_merge_beside_a_faulty_commit_fails_on_that_commit_alone() -> None:
    faulty = "fedcba9876543210fedcba9876543210fedcba98"
    found = _check().problems([_commit(faulty, author=WORK, committer=GITHUB, message="a change"),
                               _commit(MERGE),
                               _commit("a" * 40, author=WORK, committer=WORK, message="clean")])
    assert found == [f"{faulty[:12]}: committer GitHub <noreply@github.com>"]


def test_a_message_naming_an_assistant_is_not_excepted_on_another_commit() -> None:
    other = "b" * 40
    message = "a change\n\nCo-Authored-By: Claude <noreply@anthropic.com>"
    found = _check().problems([_commit(other, author=WORK, committer=WORK, message=message)])
    assert found == [f"{other[:12]}: an assistant named in the message"]
