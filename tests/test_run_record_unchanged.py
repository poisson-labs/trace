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
        "ffb960a31088dbe46bebef993fd416fd40a851c2962d352d4035b0d855168eff",
    "runs --json":
        "7c1e8a0083415af98d01f402bf334ece308e380f88eb98656afd0d4f0c4b29ad",
    "name --list":
        "0a863737c0d3a332eb329ecb83bef0509b2b7b269a9b2075383e44a02c5fc3f0",
    "name --list --json":
        "db3edfea70a5a2b8c0917a63babb1ad965e7ce2e38a63c65f0ef12ca91d58281",
    "where junit-a --event missed":
        "500647b2fee2fee44a243eac66166291869444d85f63106a06ebb55945b1808c",
    "where junit-a --event missed --json":
        "e7f298f97de0068c840bee57956e5a0002ff70053817ee834b617d8b99783242",
    "fix-check junit-a junit-b --event missed --inputs all --max-mde 0.5":
        "85cca369364ceb0dcf954207fdb5da751ec750a3c692b047596c314f99ebaed1",
    "fix-check junit-a junit-b --event missed --inputs all --max-mde 0.5 --json":
        "5534be5c24cd264b7260e5f29da53ff13cb53a9879ede99d7bdb53b495d7f22a",
    "changes junit-a junit-b --event missed":
        "1b636ff545245e084dc4b6409ffc20fc5421b66c58244ae73db49e935a34fd9f",
    "changes junit-a junit-b --event missed --json":
        "03c0f38052e3902ec3aaf8aef9aee03e5cb15c748c6c5a1ae234c138f0f22f1c",
    "fix-check ragas-base ragas-raft --event missed --inputs all --max-mde 0.5":
        "fb10942bcc0aa7691f8a213eaa52ff4a729fc38d507babe8077b8819bedd604c",
    "fix-check ragas-base ragas-raft --event missed --inputs all --max-mde 0.5 --json":
        "a317283495ce1b1780a3f17315733766f4b753aa57dfeefe442243d0138100ea",
    "changes ragas-base ragas-raft --event missed":
        "229ea5a32bde6ffa4e4af371cfd9c12d51663794f8f264e6e409a08c5db4eaad",
    "changes ragas-base ragas-raft --event missed --json":
        "e8ceac3f4ef36b671fa96b5a8b7dbcf8de917f45eb9ec229c74b4191b792dfb7",
    "fix-check promptfoo-old promptfoo-new --event missed --inputs all --max-mde 0.5":
        "5748ca85494735e9b39d469b83270c95e60c58b6541424e5cb6f78d3197a4ea1",
    "fix-check promptfoo-old promptfoo-new --event missed --inputs all --max-mde 0.5 --json":
        "0cc063044f54d863096076c1ba03ba18abd61239652a8c5f15467af6799ad0ea",
    "changes promptfoo-old promptfoo-new --event missed":
        "e02ece1b25b16ff828d6dae25eef1227d3f2b0a1d4fb8e2e83aaba070f207142",
    "changes promptfoo-old promptfoo-new --event missed --json":
        "39f3c401f87d714a170f976294b23a52bf2d9e1322d073e9f1f8980938ce8477",
    "fix-check openai-evals-old openai-evals-new --event missed --inputs all --max-mde 0.5":
        "ded988a65e0cc53d3c05e79d635014947e74113ab6f47f9742a6f1090bdf96ca",
    "fix-check openai-evals-old openai-evals-new --event missed --inputs all --max-mde 0.5 --json":
        "f93a6d9261f95b6ffb8f98c1b7d269a25b5ba252c3c38c778117a792ed51ef1b",
    "changes openai-evals-old openai-evals-new --event missed":
        "cbb486af1adee7f3bb7f47bd628c4cfd684bbe17140814c120c2275b3bd79b44",
    "changes openai-evals-old openai-evals-new --event missed --json":
        "f5eba29eaf6d32a90899a83ba1808a7d7e694c60860bb137c017677f7ede99d1",
    "fix-check inspect-eval inspect-json --event missed --inputs all --max-mde 0.5":
        "675068e5aebb1aa45f74e4c050f24b1fd8f728576da9f8b2c16f7aa194e5dfca",
    "fix-check inspect-eval inspect-json --event missed --inputs all --max-mde 0.5 --json":
        "e63b337f9178de193f8f0903527950151b9378f594c971841a95dbaaf33bd25c",
    "changes inspect-eval inspect-json --event missed":
        "2b767bb1cc9465b7a4a495bc7849096ad424f9062aefec6d47d5c0a06a8da10c",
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
        "6f0abd4d4f623c353fb36b00c1904037545c5943955176a880b4dcd40905ec15",
    "runs --json":
        "e4a265a13f79d979593fc4d6c16324649baa92cbe053e4c8615408fa3efe5e0e",
    "name --list":
        "0a863737c0d3a332eb329ecb83bef0509b2b7b269a9b2075383e44a02c5fc3f0",
    "name --list --json":
        "db3edfea70a5a2b8c0917a63babb1ad965e7ce2e38a63c65f0ef12ca91d58281",
    "where deepeval-a --event missed":
        "758b758e4c716258c544b691344f76c4167e1366b1b3df5440b3f946667b7f16",
    "where deepeval-a --event missed --json":
        "a787ab64037c828b2421fd8ee5474f3cba53094e7db6d6d84c246ca1872a2529",
    "fix-check deepeval-a deepeval-b --event missed --inputs all --max-mde 0.5":
        "8ba3d3beceeaff5fd68e36350410545236d4f8570648a79042054c56a4d255e6",
    "fix-check deepeval-a deepeval-b --event missed --inputs all --max-mde 0.5 --json":
        "fb181fed21bfb53b74ead21f782177547b539722d38386e7fbb79c20ae7aa841",
    "changes deepeval-a deepeval-b --event missed":
        "0cee3e2aa7f6068d6769966cb8c112f376604741718d50f72462db612dfc690a",
    "changes deepeval-a deepeval-b --event missed --json":
        "89385a6cbbfced41cd06682495e5d0f9523d17ff78cc38b4c46d941b9dc080ef",
    "fix-check table-a table-b --event missed --inputs all --max-mde 0.5":
        "a6f2ad77b856c0cd303ddc78476a6bc7c1cfae641796e4003291b621ba1ea11c",
    "fix-check table-a table-b --event missed --inputs all --max-mde 0.5 --json":
        "72eef137bbded9fea84e4edc30f9d9d028a63f6be98ea05ff4bdaa34643ff272",
    "changes table-a table-b --event missed":
        "060671b46ec083190970ad0e30637d25abace0481fda3d7024a04585438128da",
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
