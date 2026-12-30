"""TF21-64 and TF21-65: what TF21 leaves as it is.

For every committed import, everything a Trace verb reads of the stored run (the outcome,
error, config and config_hash columns, seed and replicate, the trace envelope, the tally, and the
manifest apart from the taxonomy digest TF21 adds) and the import's own ``--json`` output are
byte for byte what the pinned main wrote, so no verb prints anything different on an imported
run. Green on main by construction; a deliberate change moves its digest here, as the
manifest's Prove version (0.1.2 to 0.1.3) moved the verb views' digests and nothing else."""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest
from signals_support import IMPORTS, do_import, json_without_store, verb_view

# (verb view, import --json) per import, as the pinned main wrote them; the verb views pinned at
# 0.8.0: the version the import records is their one change
MAIN = {
    "deepeval-a": ("5cdc0609fbc41e00753707f030831a3df45d1696a49c64b78e1f4618a6edaeaa",
                   "6be6a1b07a7ef172808e2f6336abf5e7d8586799dd90955c3590021b70cb34c4"),
    "deepeval-b": ("2ca0a5004ab43178441fd16d2a23dc8df6df2b2c164e35fdbe390d0e544466b5",
                   "54333567690813ee0aed8f0cb52be6421322bff25af2f59e94cdc591259d27f8"),
    "junit-a": ("16083394dc9ef11b993c5f0c4ef88b6f9d6ef31bdf39be1a90763f1b2caf56ec",
                "1b5a845c8f2951fe04c7c6ad520e97bda431c231da90a140e04641161f5b1fbe"),
    "junit-b": ("4c226f00130271c8d9d817b7d7d125d1393ab9615ce14c639b5617a8c35b3cbc",
                "4ddb2f827575e1ccda857e07c7be8018e9263fd23a2e46827334c337667938c1"),
    "junit-suite": ("86b1fe96dc4b9720676fc2c99adc65526c45f2e19a601d2c1d7628f601db8bab",
                    "8b9dc4c1acb02984465b2656076d11a04dc9455cc031211a999fefa2a9142daa"),
    "ragas-base": ("d5217e1b76a0a9b3d8cebcb7223b3071a3b3cbb10fb1ffe552222a1b6b554158",
                   "90301d338d112fa1fcf31c6f127dd0d9ea4bcb49822a551df6291ec205aae4e5"),
    "ragas-raft": ("674365b27bf6e0d8e0af668effcae3676a507763c531531c21bc06ab5c4acaa0",
                   "bd52ead150045c610dce8f62713ebd048bfbe677e78f882404d7678a3245cb0e"),
    "ragas-causal": ("77791d92c9415908308d81a94f3a281728c5baf93faf3613d9b2bf421b102a7f",
                     "07e919dd58c664f23b653013a86d9c5e5b9e0e67f87640793ae1f93affa3b805"),
    "ragas-strong": ("3be09de4c3f4fe2f88b2ee66b5317ff333fee75ee96975af8a5249c06a328993",
                     "f55598496888bf67921fc903fba57fc7ad23d79e0c2c20b651d0756cdaab4f2e"),
    "table-a": ("a39c98cf433e035bfcce28c3a55ebc48d5689c12e07e1f23aa2054e4990bd64a",
                "ace3b96ac51458591fc266c3632ed0bd696947f3187204bf3196b1396837b180"),
    "table-b": ("0ab6d137ac1ff83aa771e4b74a17426e7e856b70a2834b16658d03c95e0b4a3a",
                "b918293b05b0464b75b22984c35abb34cb30fe1471d3151158c53f8b0cb1798a"),
}


def test_tf21_64_every_committed_import_is_pinned() -> None:
    assert set(MAIN) == set(IMPORTS)


@pytest.mark.parametrize("key", sorted(MAIN))
def test_tf21_64_what_a_verb_reads_is_unchanged(tmp_path: Path, key: str) -> None:
    root = tmp_path / "store"
    result = do_import(key, root)
    from pin_support import as_pinned
    from signals_support import canonical

    # Prove's version, where Trace prints it, is written as the pins hold it (pin_support.as_pinned)
    assert hashlib.sha256(as_pinned(canonical(verb_view(root, key)).decode("utf-8")).encode("utf-8")).hexdigest() == MAIN[key][0]
    out = as_pinned(json_without_store(result, root))
    assert hashlib.sha256(out.encode("utf-8")).hexdigest() == MAIN[key][1]


def test_tf21_65_the_frozen_import_tests_still_read_rows_by_position() -> None:
    # tests/ingest builds rows as Row(case, outcome, error, score): TF21 keeps that working
    from poisson_trace.ingest.rows import Row

    row = Row("c1", "missed", None, 0.1)
    assert (row.case, row.outcome, row.error, row.score) == ("c1", "missed", None, 0.1)
