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
# 0.6.0: the version the import records is their one change
MAIN = {
    "deepeval-a": ("eab8665796126ed3b00bc91959200b77ff8b4184442e990f2e4b1e9a6139574b",
                   "6be6a1b07a7ef172808e2f6336abf5e7d8586799dd90955c3590021b70cb34c4"),
    "deepeval-b": ("841446bb7476c072e86da4a805cc3ec8cebbd75d643c5108a49e7e82d8a42afd",
                   "54333567690813ee0aed8f0cb52be6421322bff25af2f59e94cdc591259d27f8"),
    "junit-a": ("3b79f5a235fd8a96fbaef4142af2172dd30a4c0172a8816fcd6371c2ab7ad05c",
                "1b5a845c8f2951fe04c7c6ad520e97bda431c231da90a140e04641161f5b1fbe"),
    "junit-b": ("db30151cbf5669865635b2a92808042c844decf50527364dc27a7b8a3f24fe67",
                "4ddb2f827575e1ccda857e07c7be8018e9263fd23a2e46827334c337667938c1"),
    "junit-suite": ("f3888eca2ecfbeeb0199ac4301ffc521da59ee1bfff33aa79f7ea13067d866e6",
                    "8b9dc4c1acb02984465b2656076d11a04dc9455cc031211a999fefa2a9142daa"),
    "ragas-base": ("2b251bbbb26d343c4938f1430a3ad0dc556443b3bba521f703bb2ed1f62ac08d",
                   "90301d338d112fa1fcf31c6f127dd0d9ea4bcb49822a551df6291ec205aae4e5"),
    "ragas-raft": ("56c616df40da902537ebaef982323195ab60b8f19302e6ad49ce7ca2834dd1de",
                   "bd52ead150045c610dce8f62713ebd048bfbe677e78f882404d7678a3245cb0e"),
    "ragas-causal": ("b3682e8f0e05d25cf1d2ee065ebc463a8bcfa5053f5cdf5f4998f22e5dc00552",
                     "07e919dd58c664f23b653013a86d9c5e5b9e0e67f87640793ae1f93affa3b805"),
    "ragas-strong": ("f1d2c18e0830b0061b42f9195b1ac199ea71fec23af0e0d00a31b9b0ee7208bf",
                     "f55598496888bf67921fc903fba57fc7ad23d79e0c2c20b651d0756cdaab4f2e"),
    "table-a": ("1a160397851bd7f0dfa81c4adfcd87efbe6a195e5b92783c7ad35d3a67fd30fc",
                "ace3b96ac51458591fc266c3632ed0bd696947f3187204bf3196b1396837b180"),
    "table-b": ("1ab68a2995bf62c371c2d46d4369413ebdf2d9ad554e545299bd1c5033ec2b75",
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
