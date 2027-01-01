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
                   "abf540111ed9b79e50f32bc1b63718452e0258d1d1a2736e7ddd252f439d72ff"),
    "deepeval-b": ("2ca0a5004ab43178441fd16d2a23dc8df6df2b2c164e35fdbe390d0e544466b5",
                   "68f4b984bcae337064cd627108a96b35547a471bbd53e844df28815f0c32f032"),
    "junit-a": ("16083394dc9ef11b993c5f0c4ef88b6f9d6ef31bdf39be1a90763f1b2caf56ec",
                "92779ac3ad767c6e85038f7ca2be935b0e8ceaab403dfa7a8493a39b9e9a70d5"),
    "junit-b": ("4c226f00130271c8d9d817b7d7d125d1393ab9615ce14c639b5617a8c35b3cbc",
                "91a4886d04990453985072f67300f34c9151452725a1e2712993f7d833a2e53f"),
    "junit-suite": ("86b1fe96dc4b9720676fc2c99adc65526c45f2e19a601d2c1d7628f601db8bab",
                    "dd4470a3efea956c568adbb7d27d3c571bf15e53db8e538e9c9a793d3a895814"),
    "ragas-base": ("d5217e1b76a0a9b3d8cebcb7223b3071a3b3cbb10fb1ffe552222a1b6b554158",
                   "7bb103885bbe4ca0b14fbb3161f325d4477162913437182c0afd4af100b92b64"),
    "ragas-raft": ("674365b27bf6e0d8e0af668effcae3676a507763c531531c21bc06ab5c4acaa0",
                   "76b4694b6b918d3be4f00278db586f1921668e75c3a04b2710352e9bd04bf095"),
    "ragas-causal": ("77791d92c9415908308d81a94f3a281728c5baf93faf3613d9b2bf421b102a7f",
                     "b4079e3c8c009616af410a5421ad7197689facce2866f48f50c967655bf52357"),
    "ragas-strong": ("3be09de4c3f4fe2f88b2ee66b5317ff333fee75ee96975af8a5249c06a328993",
                     "4b75418d1cb57404d8f2637fd994311dac5ac4e237db9306789baac646f25312"),
    "table-a": ("a39c98cf433e035bfcce28c3a55ebc48d5689c12e07e1f23aa2054e4990bd64a",
                "a1f4f3f946ab26956750d2f45f8b1084db4b83e08d1f7bab02690a973dabb167"),
    "table-b": ("0ab6d137ac1ff83aa771e4b74a17426e7e856b70a2834b16658d03c95e0b4a3a",
                "4c655f77b1d47d19e8ffbff9c68d831ac26b51f3e71a4b5b605cbfee5bdcbe36"),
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
