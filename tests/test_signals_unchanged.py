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
# 0.8.1: the version the import records is their one change
MAIN = {
    "deepeval-a": ("7cce5404f136981ff618d3e7c91fb944bfc90238583a0f6e019b4ca99fdddb99",
                   "abf540111ed9b79e50f32bc1b63718452e0258d1d1a2736e7ddd252f439d72ff"),
    "deepeval-b": ("f9d4075fe27de6969199a955edc4e80c0e93a878af44872583f8a6134086efa5",
                   "68f4b984bcae337064cd627108a96b35547a471bbd53e844df28815f0c32f032"),
    "junit-a": ("fb57abda432774ec8e74f97d5ac2b1dddbd0453d86a51f06a19994c33d3295e7",
                "92779ac3ad767c6e85038f7ca2be935b0e8ceaab403dfa7a8493a39b9e9a70d5"),
    "junit-b": ("7bb2d8c3c8fce31268e5c58ea93211f4c5b3145b280637810a07a2cfd14e62a9",
                "91a4886d04990453985072f67300f34c9151452725a1e2712993f7d833a2e53f"),
    "junit-suite": ("1087c91979241395f0f4253da97cb98543f989421af0f2c2d1fee765b70f71c1",
                    "dd4470a3efea956c568adbb7d27d3c571bf15e53db8e538e9c9a793d3a895814"),
    "ragas-base": ("b80d0afe9062679865763ec7c0d721f42b47045569f670b6743357df48e4966a",
                   "7bb103885bbe4ca0b14fbb3161f325d4477162913437182c0afd4af100b92b64"),
    "ragas-raft": ("dfbe03d70c2f4b6b1b4c9f963db70546b2fd8e93be48f15c0eb06fa62d2d0be7",
                   "76b4694b6b918d3be4f00278db586f1921668e75c3a04b2710352e9bd04bf095"),
    "ragas-causal": ("522c6097aa4d138cb01194243822f7695e37ebdfe785113d066e6bf92a25cf2c",
                     "b4079e3c8c009616af410a5421ad7197689facce2866f48f50c967655bf52357"),
    "ragas-strong": ("9af3492aa22dc5ab61a4c0d41c489087b0133d15453bd02a8e5026f7035eb842",
                     "4b75418d1cb57404d8f2637fd994311dac5ac4e237db9306789baac646f25312"),
    "table-a": ("0b3663f4ce7cc560e580d45033be73934f95b5d1e3b89ce1280eaebb99f24c83",
                "a1f4f3f946ab26956750d2f45f8b1084db4b83e08d1f7bab02690a973dabb167"),
    "table-b": ("f6264f576a818bafcd74969ccfc8d71688b9ec65d987a7da51350a00c715d7cb",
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
