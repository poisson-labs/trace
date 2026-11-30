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
# 0.2.0: the version the import records is their one change
MAIN = {
    "deepeval-a": ("edfb48598c025637d82f7fe4408b7116a974b4b5dc522b6304be3f61ba0e4df8",
                   "6be6a1b07a7ef172808e2f6336abf5e7d8586799dd90955c3590021b70cb34c4"),
    "deepeval-b": ("392c0d8446033fd4acfd12a0d5ade486fda7da072e404584215e97c2ab1426fe",
                   "54333567690813ee0aed8f0cb52be6421322bff25af2f59e94cdc591259d27f8"),
    "junit-a": ("6e64511c7a2ac4e4d1359daefcb629ae7db7e179e5f41d6b77c06608402ddccf",
                "1b5a845c8f2951fe04c7c6ad520e97bda431c231da90a140e04641161f5b1fbe"),
    "junit-b": ("661af6c38e70f0d650e989cbc5a409c7913a275dd97991a669ccd0b518945988",
                "4ddb2f827575e1ccda857e07c7be8018e9263fd23a2e46827334c337667938c1"),
    "junit-suite": ("6dbfe30c473da1fda9bac86c0c57062e3c7224a2fa4699c5dcaf273cb4d26800",
                    "8b9dc4c1acb02984465b2656076d11a04dc9455cc031211a999fefa2a9142daa"),
    "ragas-base": ("942c65104a5af6f8c37295e41eea50bd2e3339b7a1ae960a0a8582845fd46d43",
                   "90301d338d112fa1fcf31c6f127dd0d9ea4bcb49822a551df6291ec205aae4e5"),
    "ragas-raft": ("128b16b2d3aeeec850d5cfcd239954f4826c18d20c72d8e5ae39e7e9e122f2af",
                   "bd52ead150045c610dce8f62713ebd048bfbe677e78f882404d7678a3245cb0e"),
    "ragas-causal": ("2f448a8d743ff9786bbbef96ec30fdb8b73cca88150e9ae0e362a345d691fde7",
                     "07e919dd58c664f23b653013a86d9c5e5b9e0e67f87640793ae1f93affa3b805"),
    "ragas-strong": ("1bf17768eeaac611d223e2734de0b1ecc867ffd426b16f3993a769c14a9c3305",
                     "f55598496888bf67921fc903fba57fc7ad23d79e0c2c20b651d0756cdaab4f2e"),
    "table-a": ("38103f01e791c9e1327301185e469c73e18406f365ea9940f1e6a4d3679803aa",
                "ace3b96ac51458591fc266c3632ed0bd696947f3187204bf3196b1396837b180"),
    "table-b": ("42800b26f48d37826c62c2f61cc25eb98e2c234bcfe7b7dbb43a78eb5e2c6fce",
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
