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
# 0.5.2: the version the import records is their one change
MAIN = {
    "deepeval-a": ("ede57715558a422b878d73045163f298217848d3ab610f6e7fe933e079fcaeba",
                   "6be6a1b07a7ef172808e2f6336abf5e7d8586799dd90955c3590021b70cb34c4"),
    "deepeval-b": ("1d471bd577d21eb7a2d4a0dfd180c00dc566faaa633918abfe342e17b51d267c",
                   "54333567690813ee0aed8f0cb52be6421322bff25af2f59e94cdc591259d27f8"),
    "junit-a": ("8f0d8c74f74a18cb252463ce9ee778a1ab7b9a500385183387b1a86a106718ae",
                "1b5a845c8f2951fe04c7c6ad520e97bda431c231da90a140e04641161f5b1fbe"),
    "junit-b": ("85c2c2a518dc29831896f7685f4dd46e9c7390aea5d18c2885e04baf2b0195b4",
                "4ddb2f827575e1ccda857e07c7be8018e9263fd23a2e46827334c337667938c1"),
    "junit-suite": ("2ad7b12941423ed7317c276dcd710757f3dfff03d3478b42295350a5050a8e75",
                    "8b9dc4c1acb02984465b2656076d11a04dc9455cc031211a999fefa2a9142daa"),
    "ragas-base": ("b9aa70e85c2117a96e6d49f4d4929c98ecd517b78a38671d5fda20bac5a35892",
                   "90301d338d112fa1fcf31c6f127dd0d9ea4bcb49822a551df6291ec205aae4e5"),
    "ragas-raft": ("e3c038408073c066846605b8f273632963a67f673ad8c15a62ece94255c29b8c",
                   "bd52ead150045c610dce8f62713ebd048bfbe677e78f882404d7678a3245cb0e"),
    "ragas-causal": ("a8bc67ff08a5d5b45236b0f9b94baeb963477e61d37dcdc82138145175fcae53",
                     "07e919dd58c664f23b653013a86d9c5e5b9e0e67f87640793ae1f93affa3b805"),
    "ragas-strong": ("e158318544fa7a0859fc20e5cc93be6f55df62789650f948a4258293bb99d2a2",
                     "f55598496888bf67921fc903fba57fc7ad23d79e0c2c20b651d0756cdaab4f2e"),
    "table-a": ("6584ce1c858e6ee3ce2c2551544ffa9df7dee7fdc1ad685e763dbaeb0ad7b595",
                "ace3b96ac51458591fc266c3632ed0bd696947f3187204bf3196b1396837b180"),
    "table-b": ("38e2f29a708dc55fdcefb3403a261c22870a9ba3b22c332e24f5336002745d08",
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
