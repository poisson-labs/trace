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
        "1df30caab166c8946b51e0f349a3111eda62507c34fb36a33ddb4ea2334e08e0",
    "import junit-a --json":
        "54adce235d61568db281e7f1fef0c2c34d549fe57ff67ff7d685101c5b88935e",
    "import junit-b":
        "af58ad81dfa26b6f11601e3e57753dffd636e07938087c3374dae2ff544a3f36",
    "import junit-b --json":
        "18122a0be76b75ed6ea3a655c0e318f72d5da3d0d1a4b62c9db61b0760e001fe",
    "import ragas-base":
        "580b997608f40f411aa663c25ba12229e219c2ab4848dc4462b51314f7218931",
    "import ragas-base --json":
        "9e422379d9b22b1d0d3397f55b170caae2f9cd316134451eab37184fff3e5697",
    "import ragas-raft":
        "23d04efe9c8b36b0e03dddf4227357143e360f139ee324c569ba2ccc3535f64e",
    "import ragas-raft --json":
        "44b6464b4dbfbd4a0117e39b91061e8dd2dcb360f71578733c353f26d7a354a5",
    "import promptfoo-old":
        "3f818d8f8f9df8e15eeb4be8209e07bbfa0e6c6b2766e597c815ae4a4340f5e9",
    "import promptfoo-old --json":
        "d7394dc3ec36b3f80d66164b4773484a9cffe10b1ed88ae41296ae8b75df0dcd",
    "import promptfoo-new":
        "af0bdba6005ae618eeaabe1be91aea54ebb726b96b9201f3c9e23fb6d116fe99",
    "import promptfoo-new --json":
        "ced348fa3cb8e6d723820953c6d812a75729a891bae9e2541bfa86f99cb1be3b",
    "import openai-evals-old":
        "18ee427e9e465a3a4ef6842defb78d8890f56bf0162b1c24c797989880ecee07",
    "import openai-evals-old --json":
        "56cf8c1ff33f3eb9757329cc17c87983ca43e931e25c7a8516608cde35c0c642",
    "import openai-evals-new":
        "3a6b7bb4bdaafd828f08676cd28753d9f472efbaee5c3b50c9300951d84032fe",
    "import openai-evals-new --json":
        "7bc1afdb4da486948e9d306b285216cb2b054abc8d00e7782153d99ce76d84ae",
    "import inspect-eval":
        "a4ec7ee7d97bcfe1ac3c09bfd3b264c1dc126ed1a919890834c0f88965af8a94",
    "import inspect-eval --json":
        "ae074789d594ada8805c0e573eb6c72e5cf8c87f896240cf62ad9b9a6e6c444e",
    "import inspect-json":
        "efb0a7af23c4c39f5cdd3817247b2f06694f776753fb43b839a03d90cb6a3be6",
    "import inspect-json --json":
        "0265d87ff80d044e43262b3de211f0df1f5d777aa93c1bb98cfb90872d51c392",
    "runs":
        "e453788d920d12428994ac51a8d7e12aed93d2b8cd981afa43eb946790dc988d",
    "runs --json":
        "db21291e52158ef445280196b912c76b8c1c2965e339428b76ea38b75f012909",
    "name --list":
        "0a863737c0d3a332eb329ecb83bef0509b2b7b269a9b2075383e44a02c5fc3f0",
    "name --list --json":
        "db3edfea70a5a2b8c0917a63babb1ad965e7ce2e38a63c65f0ef12ca91d58281",
    "where junit-a --event missed":
        "6450f75be4bcd700de37f27bcb0897818dd027947f9f78264b2aae6c5499bb74",
    "where junit-a --event missed --json":
        "f7617dd44977ee72a90b7d496721855511b45c35b8b21baabecbbc24b6ef9ea5",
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
        "da6001a84aa57eef6409b4195eed3f1f2196d14743e9a37041ac642217276c24",
    "import deepeval-a --json":
        "6278a1ee26109298c88f323e21d37695c0142563981bdcf4d3b6f580dc79ca32",
    "import deepeval-b":
        "306982943b00bdc8f5e2ba99fa16b29954eacb7f687a2a75552dae1f31a85d30",
    "import deepeval-b --json":
        "d322bfda3c352a87dd162f16b5d3e040e1a79160676203a3894e2a0129efd266",
    "import table-a":
        "d554f00b4960a84cb6cf7075469ad6b87bd5911e570501fbec7afb3f83945cc1",
    "import table-a --json":
        "5a66d27a549df2cf89b4d0b044cf0eb38316e8b86e3aaa4c67580c6a9ebc1a30",
    "import table-b":
        "fed005e93e79448cd955c69ab2c7c6466a449049c8d6742e611d8041626c8c45",
    "import table-b --json":
        "5afab67e64767a1dc6f6ecfe8d340f59fee716fba019ad0382825972dd87c6b0",
    "runs":
        "28b700f1578990503978af5a5b916030acd2cf8a955d2e58a481123769b1c46e",
    "runs --json":
        "5c54631389a9490b069830566b0bd38ff58ef3159a28f6daea48b114a1b0760b",
    "name --list":
        "0a863737c0d3a332eb329ecb83bef0509b2b7b269a9b2075383e44a02c5fc3f0",
    "name --list --json":
        "db3edfea70a5a2b8c0917a63babb1ad965e7ce2e38a63c65f0ef12ca91d58281",
    "where deepeval-a --event missed":
        "44ca5d204813ccf078a6adbb2d45c3f077ef4e7e36a61b20c2d0adc25078644f",
    "where deepeval-a --event missed --json":
        "1051796304266cf8d0fdbcec1bb1bc40acb89c4e9378d074334abad93c2acfe8",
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
