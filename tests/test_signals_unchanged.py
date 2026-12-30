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
# 0.7.1: the version the import records is their one change
MAIN = {
    "deepeval-a": ("fcc7226188d2a95cfebc6462f00f5765ab68807ecbc8a5f63dc13f97077c5aac",
                   "6be6a1b07a7ef172808e2f6336abf5e7d8586799dd90955c3590021b70cb34c4"),
    "deepeval-b": ("d7c8e5ccc7a4135b9a2b60f352b34910bcf854306b3f919171f2d60719724b43",
                   "54333567690813ee0aed8f0cb52be6421322bff25af2f59e94cdc591259d27f8"),
    "junit-a": ("a0cf6e203dd53e906943b3c0a1bc70e377a6cca61afe63651f415379e74c3bc1",
                "1b5a845c8f2951fe04c7c6ad520e97bda431c231da90a140e04641161f5b1fbe"),
    "junit-b": ("9659bbf3fa2c4217c411e5d6469ee15b038e4d47be4868e1589e9c2582efa765",
                "4ddb2f827575e1ccda857e07c7be8018e9263fd23a2e46827334c337667938c1"),
    "junit-suite": ("cdfbf4b26c538bf61c4d4e9c3a9ff3fbc1e9e1913e36028cc9ac9a36c3ecc8c1",
                    "8b9dc4c1acb02984465b2656076d11a04dc9455cc031211a999fefa2a9142daa"),
    "ragas-base": ("4a8e9cf1ffe9799281096f1c9197bfc774edd41145569498b04981def3553b0b",
                   "90301d338d112fa1fcf31c6f127dd0d9ea4bcb49822a551df6291ec205aae4e5"),
    "ragas-raft": ("722346baa3b55dc769b843c3913c8ea335d60d3388f77275f10c19be02578d25",
                   "bd52ead150045c610dce8f62713ebd048bfbe677e78f882404d7678a3245cb0e"),
    "ragas-causal": ("8e9f08578acfd454718023b20bc85b8cb0a0edca1f1b05578787462309dec915",
                     "07e919dd58c664f23b653013a86d9c5e5b9e0e67f87640793ae1f93affa3b805"),
    "ragas-strong": ("45df9882fe9124a47c984391d4e2330815bad0606929fffbc6591014f1ebaedb",
                     "f55598496888bf67921fc903fba57fc7ad23d79e0c2c20b651d0756cdaab4f2e"),
    "table-a": ("d025836bff299a55972568f0179175c7d1296fe096ea4bf1794e83199131a278",
                "ace3b96ac51458591fc266c3632ed0bd696947f3187204bf3196b1396837b180"),
    "table-b": ("a9a7ae22841a88dff0b2a9ef07f43bde53d526fa13a6f24d3a948aae4e7975f5",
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
