"""RUNREC-40 to RUNREC-42: what the run record leaves as it is (invariant 5).

No verb's plain or ``--json`` output changes on imported runs, and the import's own plain and
``--json`` output keeps the shape TF21 holds: the import is run, then ``runs``, ``where``,
``fix-check``, ``changes``, ``compare`` and ``name --list`` over what it wrote, and every exit
code and both streams are byte for byte what the pinned main printed, the store's and the
fixtures' folders written as placeholders. Green on main by construction; a deliberate change moves
its digest here. TF21-64 already pins the import's ``--json`` and the stored columns a verb
reads, and TF6-1 every verb's output on the committed Prove stores."""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from pathlib import Path

import pytest
from conftest import FIXTURES
from run_record_support import READERS
from look_support import Ran, trace
from signals_support import IMPORTS, STARTED, run_import


def _tf21(key: str) -> Callable[[Path, str], list[str]]:
    return lambda root, run: [*IMPORTS[key], "--store", str(root), "--run", run, "--started", STARTED]


ARGV: dict[str, Callable[[Path, str], list[str]]] = {
    **{k: argv for k, (_, argv) in READERS.items()},
    "junit-b": _tf21("junit-b"), "ragas-raft": _tf21("ragas-raft"),
    "deepeval-b": _tf21("deepeval-b"), "table-b": _tf21("table-b"),
}
FAST_PAIRS = [("junit-a", "junit-b"), ("ragas-base", "ragas-raft"),
              ("promptfoo-old", "promptfoo-new"), ("openai-evals-old", "openai-evals-new"),
              ("inspect-eval", "inspect-json")]
SLOW_PAIRS = [("deepeval-a", "deepeval-b"), ("table-a", "table-b")]
EVENT = ["--event", "missed"]


def _digest(ran: Ran, places: dict[str, str]) -> str:
    text = f"{ran.code}\n{ran.out}\n{ran.err}"
    for path, word in places.items():
        text = text.replace(path, word)
    from pin_support import as_pinned

    # Prove's version, where Trace prints it, is written as the pins hold it (pin_support.as_pinned)
    return hashlib.sha256(as_pinned(text).encode("utf-8")).hexdigest()


def outputs(tmp: Path, pairs: list[tuple[str, str]]) -> dict[str, str]:
    """Every import of ``pairs`` (plain into one store, ``--json`` into another under the same
    names) and every reading verb over the plain store, plain and ``--json``, by a label."""
    plain, as_json = tmp / "store", tmp / "store-json"
    places = {str(plain): "<store>", str(as_json): "<store>", str(FIXTURES): "<fixtures>",
              str(tmp): "<tmp>"}
    got: dict[str, str] = {}
    keys = [k for pair in pairs for k in pair]
    for key in keys:
        ran = run_import(ARGV[key](plain, key))
        got[f"import {key}"] = _digest(Ran(ran.code, ran.out, ran.err), places)
        ran = run_import([*ARGV[key](as_json, key), "--json"])
        got[f"import {key} --json"] = _digest(Ran(ran.code, ran.out, ran.err), places)
    verbs: list[list[str]] = [["runs"], ["name", "--list"], ["where", keys[0], *EVENT]]
    for a, b in pairs:
        verbs += [["fix-check", a, b, *EVENT, "--inputs", "all", "--max-mde", "0.5"],
                  ["changes", a, b, *EVENT]]
    verbs.append(["compare", pairs[0][0], pairs[0][1], *EVENT, "--max-mde-hr", "1.5"])
    for argv in verbs:
        for extra in ([], ["--json"]):
            read = trace([*argv, "--store", str(plain), *extra])
            got[" ".join([*argv, *extra])] = _digest(read, places)
    return got


# as the pinned main printed them, but for the four fix-check and changes readings of the
# Ragas pair, whose section says how many tries had no outcome
MAIN_FAST: dict[str, str] = {
    "import junit-a":
        "991d33a73c8bebd27ad0b9698d321b5318cb65f17362ef0385f6a3fcd438697e",
    "import junit-a --json":
        "d9beff6b683e25ffb3afeb218c74b40d6d50e34851aa63d346976eba29ea089a",
    "import junit-b":
        "53f27bc4ff2b5e0be9f294278e47f35609ba79333f0d6f5ecf7f17ad013158a3",
    "import junit-b --json":
        "fa97375b68ba75c09ab02738c55c7fa4b7e7224e8ecec7277a7332c5c03beaba",
    "import ragas-base":
        "98ea91370794f4ffcccdeafd7e1b684f0ea1422581a37d30cfd0074d5eb6345e",
    "import ragas-base --json":
        "00ee38d2f1e7632cc15764450238e444229383e3bb8bf7d74a390b8f95db26b1",
    "import ragas-raft":
        "d2e6f161cad9d50745aea5171a7603c82d2fc4a443947151f7885b4a5c51c7f1",
    "import ragas-raft --json":
        "84cc503667d77a158a81a1de1782c243604a6417fc23235ed173e0c393ba009f",
    "import promptfoo-old":
        "85192864a8f3a4ba520d832e48096a95521485adea0e3e827a9dea9bf3b84014",
    "import promptfoo-old --json":
        "87b886035b7824d77d8d183bda3d7719629e670890efbc9ceee9f6e7c0a38e20",
    "import promptfoo-new":
        "b16babd9c6fc8c1aa74bf5f42523f65542fc2cf0718340284a174fe8c360a8a8",
    "import promptfoo-new --json":
        "be92d1dbb75e4a7013c9116aca1020b36858427c20ebadb0dd5d6dde7f88265f",
    "import openai-evals-old":
        "086c0784cf053cba430d2d36941b37626b0837637cc8ce054c0bb75b814139c2",
    "import openai-evals-old --json":
        "a73b3ec219e84ea69eb576745780c93b48595b9b561c31346e5e795b2298ad2b",
    "import openai-evals-new":
        "e291ef45be6b787c8b27aada9d950b205a9421db00fa891f98c8145341f6bd29",
    "import openai-evals-new --json":
        "4b41c73ca48e7ebb21be28619a2d1e2907555c0db8aec73478c5d37c521dd828",
    "import inspect-eval":
        "96c058e29961a48cb62af02a4d8e64c9ae85592844ec719c74cfd914f11f31e5",
    "import inspect-eval --json":
        "015de7c1d33d413f63f7144b55f85119a3a66fd35c087bb0dbe9f90b8a61ae99",
    "import inspect-json":
        "80992d44e5576d940f62fc6525a44541a0b993135720c487a2aea1524ccff5b6",
    "import inspect-json --json":
        "0265d87ff80d044e43262b3de211f0df1f5d777aa93c1bb98cfb90872d51c392",
    "runs":
        "d75ba12734b9c20e9eb2a07d9ad296f4e7ddcfaf87483420d3b0b1bec0fad33f",
    "runs --json":
        "1405424018cc4700c3b9f77b13c719c075da0f919cffe7820e2fbfb9ab32de30",
    "name --list":
        "0a863737c0d3a332eb329ecb83bef0509b2b7b269a9b2075383e44a02c5fc3f0",
    "name --list --json":
        "db3edfea70a5a2b8c0917a63babb1ad965e7ce2e38a63c65f0ef12ca91d58281",
    "where junit-a --event missed":
        "8696a8d86e8be1048bc2a413f7704abb81f8679c9ee460300b27960779254793",
    "where junit-a --event missed --json":
        "d030d2e8e7b6b343f0f58420467df30ac96970d81bad6025ca0cadd1768b2d3e",
    "fix-check junit-a junit-b --event missed --inputs all --max-mde 0.5":
        "bf2cb6a5feecadb0275cb4fb66af07a6284b581c3e74e44c0dfbbba96e3ea036",
    "fix-check junit-a junit-b --event missed --inputs all --max-mde 0.5 --json":
        "39dd84404372e0e5b24c6f7921e045f74e346caad97cb0a58982c27696c29c9a",
    "changes junit-a junit-b --event missed":
        "ecd3f49bf1f64a99cb081cf55f5f24ab3abfc76a0af3bfba8c38aed3a11a61b5",
    "changes junit-a junit-b --event missed --json":
        "03c0f38052e3902ec3aaf8aef9aee03e5cb15c748c6c5a1ae234c138f0f22f1c",
    "fix-check ragas-base ragas-raft --event missed --inputs all --max-mde 0.5":
        "b69fc5643f5fd79b701713a7d9f5e4eaae32722c64d16e2aad4b50de2b482110",
    "fix-check ragas-base ragas-raft --event missed --inputs all --max-mde 0.5 --json":
        "f816623626c0262037a2e67b8a26b345801037f249547847c2000b869c0dc854",
    "changes ragas-base ragas-raft --event missed":
        "889e237d0c4b89c858e9653b30baee118859fdf51c1f1e7580c32436dba703e4",
    "changes ragas-base ragas-raft --event missed --json":
        "e8ceac3f4ef36b671fa96b5a8b7dbcf8de917f45eb9ec229c74b4191b792dfb7",
    "fix-check promptfoo-old promptfoo-new --event missed --inputs all --max-mde 0.5":
        "ac1249688fef078d704acdc3e799901520bbbb3825789fd194643c0fe0cca9c2",
    "fix-check promptfoo-old promptfoo-new --event missed --inputs all --max-mde 0.5 --json":
        "c4ee1b3eabc02525f555f92900c4b9b6a78118e7b68164331135270be767e329",
    "changes promptfoo-old promptfoo-new --event missed":
        "914d1f6df99309f73625e5854ea3c2a91ad8308d31890bb5bcd8d2667c24297c",
    "changes promptfoo-old promptfoo-new --event missed --json":
        "39f3c401f87d714a170f976294b23a52bf2d9e1322d073e9f1f8980938ce8477",
    "fix-check openai-evals-old openai-evals-new --event missed --inputs all --max-mde 0.5":
        "f156268e99561ee25d55cb6af249b482f87c530ba215b0478fae6599ca0701d9",
    "fix-check openai-evals-old openai-evals-new --event missed --inputs all --max-mde 0.5 --json":
        "4928086b96b47676d7f06cab704399e9242ed744ca93254168bf586676783f22",
    "changes openai-evals-old openai-evals-new --event missed":
        "18c6a10a2656ca4116baaddf6d492e2ca11f0d9c9c9e060718462835a1d45d59",
    "changes openai-evals-old openai-evals-new --event missed --json":
        "f5eba29eaf6d32a90899a83ba1808a7d7e694c60860bb137c017677f7ede99d1",
    "fix-check inspect-eval inspect-json --event missed --inputs all --max-mde 0.5":
        "c2730c75972a1775f82a2763570d1495dddd82776a12406ad8aae91de920fb69",
    "fix-check inspect-eval inspect-json --event missed --inputs all --max-mde 0.5 --json":
        "6f8df4e386ee40c78e381afea14684c4e0992c69bf72db1ebfb7c88a9afd9e6e",
    "changes inspect-eval inspect-json --event missed":
        "eaf0b241c82478553e8581dee956a44cdc40d6925e5f1d58e849af3778be4d82",
    "changes inspect-eval inspect-json --event missed --json":
        "f32eb6c45c2601efa9946b7f3df39265263b98047d21c233ee9545a8a48808fe",
    "compare junit-a junit-b --event missed --max-mde-hr 1.5":
        "4dc033049cbcbca467979cd788935ef6aad3f2a2dbd5e662dd959821a15549e2",
    "compare junit-a junit-b --event missed --max-mde-hr 1.5 --json":
        "4dc033049cbcbca467979cd788935ef6aad3f2a2dbd5e662dd959821a15549e2",
}
MAIN_SLOW: dict[str, str] = {
    "import deepeval-a":
        "67a95c53eb08d4f70080687c73eeaff3610d5a6b23c1f2fac181ddd86cd36a0d",
    "import deepeval-a --json":
        "70452f30955b9fd0e9bcd817776622a0baa458f14072da4e1ab772671be87564",
    "import deepeval-b":
        "156c86ce94a07e9949bc18aeff29efd252054c8f33cdba7b929bb80584c8acea",
    "import deepeval-b --json":
        "923d21053129caa2623066e0c70a90a6520f64afdbb06d1d14254df0594a568b",
    "import table-a":
        "ff3127e2a1f6f89deba65a9614f9b4bb671726869d746004c5e0fc5c25c19d0e",
    "import table-a --json":
        "68809e9ec527ab3fdcf474cdfd54cc36c04af07d4f1ec209999f1d95541dffbe",
    "import table-b":
        "8029806f3ead67dc04a59639d50485f276e41bd421c78dbc6532e68760aa68e9",
    "import table-b --json":
        "e9006d77ca1c3aad6bee4e4bef5aa8f5ba9a895747d41ffd9fcea19339b0daba",
    "runs":
        "a1f30ae81618933baa80bf7d6e7720427a1eaa7cb54ccfc3058bfc8dc6060396",
    "runs --json":
        "99eee6110a8a10c38d928be18e4682663f4cbf02fa8e41e86a8b25e98f429ab3",
    "name --list":
        "0a863737c0d3a332eb329ecb83bef0509b2b7b269a9b2075383e44a02c5fc3f0",
    "name --list --json":
        "db3edfea70a5a2b8c0917a63babb1ad965e7ce2e38a63c65f0ef12ca91d58281",
    "where deepeval-a --event missed":
        "cf42d4bcf6fc2a08f11ed3a51785d10706a472aff48265fa5f542c9a29019cbc",
    "where deepeval-a --event missed --json":
        "8d93f5ee8bf361c8fc9c7ed5bd0438e324cc2cb0e5704f3430772030ae7a183f",
    "fix-check deepeval-a deepeval-b --event missed --inputs all --max-mde 0.5":
        "e96439641638b8d386fc448003ee7fb2d788fdd2811a4e658465b2b553467d9a",
    "fix-check deepeval-a deepeval-b --event missed --inputs all --max-mde 0.5 --json":
        "639dbb9461cafa5d803ed7455c4e176c987e95d1131d6117fdeb7c352d4c58c8",
    "changes deepeval-a deepeval-b --event missed":
        "4b76ab4c6a3dede77c4f787165ffb088bc16ae8205e92b22c6e8df9035be70b6",
    "changes deepeval-a deepeval-b --event missed --json":
        "89385a6cbbfced41cd06682495e5d0f9523d17ff78cc38b4c46d941b9dc080ef",
    "fix-check table-a table-b --event missed --inputs all --max-mde 0.5":
        "a0361038ba9f18a7285f941dd73bc77cbe2783d8a8742dce91758899d6f91062",
    "fix-check table-a table-b --event missed --inputs all --max-mde 0.5 --json":
        "50d2150da7d7f1a29a935091dfac5b85bd99509439eadbecff2660470a7fa9b8",
    "changes table-a table-b --event missed":
        "9e37b4321d91de183cdfec96a29c83d173d1ff7510c72be20ff7c5ed3fc9a635",
    "changes table-a table-b --event missed --json":
        "cb492fff50c94f1936288fb4d27c179268117837c3a42387092c2936ad469529",
    "compare deepeval-a deepeval-b --event missed --max-mde-hr 1.5":
        "d4d24a3ef836fa4a2764f4eabcfd78ea2a28535470739a4fed26d9e56046099d",
    "compare deepeval-a deepeval-b --event missed --max-mde-hr 1.5 --json":
        "d4d24a3ef836fa4a2764f4eabcfd78ea2a28535470739a4fed26d9e56046099d",
}


def test_runrec_40_every_reading_verb_and_the_import_print_as_on_main(tmp_path: Path) -> None:
    got = outputs(tmp_path, FAST_PAIRS)
    assert set(got) == set(MAIN_FAST)
    assert {k: v for k, v in got.items() if MAIN_FAST[k] != v} == {}


@pytest.mark.slow
def test_runrec_40_slow_the_large_imports_print_as_on_main(tmp_path: Path) -> None:
    got = outputs(tmp_path, SLOW_PAIRS)
    assert set(got) == set(MAIN_SLOW)
    assert {k: v for k, v in got.items() if MAIN_SLOW[k] != v} == {}


def test_runrec_41_the_import_json_keeps_its_keys(tmp_path: Path) -> None:
    import json

    out = run_import([*ARGV["junit-a"](tmp_path / "s", "r"), "--json"])
    assert out.code == 0, out.out + out.err
    assert list(json.loads(out.out)) == [
        "schema", "verdict", "sentence", "run", "store", "tool", "files", "declared", "started",
        "rows", "cases", "repeats", "outcomes", "no_outcome", "counts", "next"]


def test_runrec_42_the_runs_listing_never_shows_the_stores_own_folder(tmp_path: Path) -> None:
    root = tmp_path / "store"
    out = run_import(ARGV["junit-a"](root, "r"))
    assert out.code == 0, out.out + out.err
    listing = trace(["runs", "--store", str(root), "--json"])
    assert listing.code == 0, listing.out + listing.err
    assert ".poisson" not in listing.out
    import json

    assert [r["run_id"] for r in json.loads(listing.out)["runs"]] == ["r"]
