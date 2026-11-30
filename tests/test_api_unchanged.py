"""TF13-32: the deliveries' output stays byte for byte as the pinned main prints it, through
the command line now calling the API.

TF13-32: each invocation's exit code, stdout and stderr, pinned as digests with the workspace's
own path written ``<WORK>``: the deliveries (``--save``, ``--out``, ``--svg``, and the files they
write), their refusals, the three forms of ``name``, and ``handover --check`` on what is not a
bundle. These are the twelve cases whose steps no later list runs.

The other commands (the counting verbs on each kind of store with each option, ``runs``, the
import of every reader, the refusals, and the helps) are not pinned here:
``test_label_kinds_unchanged.py`` (PL-51) runs each of those commands whole and holds it at its pinned
bytes.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest
from api_support import (
    EV, VERBS_ARGV, cli, cli_import, workspace,
)


def _cases() -> dict[str, tuple[str, list[list[str]]]]:
    out: dict[str, tuple[str, list[list[str]]]] = {}
    for verb, argv in (("where", VERBS_ARGV["where"]), ("compare", VERBS_ARGV["compare"]),
                       ("fix-check", VERBS_ARGV["fix-check measures"]), ("changes", VERBS_ARGV["changes verdicts"])):
        out[f"save: {verb}"] = ("trace", [[*argv, "--save"], [*argv, "--save", "--json"]])
        out[f"out: {verb}"] = ("trace", [[*argv, "--out", "bundle"], ["handover", "--check", "bundle"],
                                         [*argv, "--out", "bundle", "--json"], [*argv, "--out", "bundle", "--force", "--json"]])
    out["svg: where"] = ("trace", [[*VERBS_ARGV["where"], "--svg", "curve.svg"],
                                   [*VERBS_ARGV["where"], "--svg", "curve.svg", "--force", "--out", "bundle", "--save"]])
    out["refusal: svg and out"] = ("trace", [[*VERBS_ARGV["where"], "--svg", "no-such-dir/c.svg"], [*VERBS_ARGV["where"], "--svg", "grades.csv"],
                                             [*VERBS_ARGV["where"], "--svg", "conf"], [*VERBS_ARGV["where"], "--out", "conf"],
                                             [*VERBS_ARGV["where untraced"], "--svg", "c.svg"],
                                             [*VERBS_ARGV["where"], "--force"], [*VERBS_ARGV["fix-check"], "--force"]])
    out["names"] = ("trace", [["name", "agent after", "shipped", "--store", "store"], ["name", "shipped", "shipped", "--store", "store"],
                              ["name", "--list", "--store", "store"], ["where", "shipped", "--store", "store", *EV],
                              ["runs", "--store", "store", "--json"], ["name", "shipped", "--forget", "--store", "store"],
                              ["name", "--list", "--store", "store"], ["name", "agent after", "latest", "--store", "store"],
                              ["name", "agent after", "--store", "store"], ["name", "--list", "agent after", "--store", "store"]])
    out["handover: not a bundle"] = ("trace", [["handover", "--check", "conf"], ["handover", "--check", "no-such"],
                                               ["handover", "--check", "grades.csv"], ["handover"]])
    return out


CASES = _cases()

# Each case's steps on the pinned main: (exit code, stdout's digest, stderr's digest), the
# workspace's path as <WORK>.
# TF18: the four out cases' handover --check step prints main's line, a blank line
# and next: poisson-trace report bundle; compare's bundle lists its four chart files besides
# That step's line now says result.json has every key of the table, where it said every
# promised key: every public key is promised, and the check holds only the table's keys.
# The --json steps of where and compare carry the steps key before cannot_say.
PINNED: dict[str, list[tuple[int, str, str]]] = {
    'save: where': [
        (0, 'b282a6ac66368f3a3a4ba79f3520b4cdaf8a718e0ee7d127591e7e0b98e6c548',
         'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855'),
        (0, 'd831005b445d655cbbfc24210269db64ec4f2fc207801cc1de2ddd50222fdd45',
         'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855'),
    ],
    'out: where': [
        (0, 'b9c92732ea2d1fd543a3acbd8814fc403091a89f36bcf4987f4250a190003b6e',
         'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855'),
        (0, 'e962e719d052b016b34d78afc91e87a0a63b60481f5486d2e45054176c76ba04',
         'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855'),
        (1, 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855',
         '1fd1bbcea4819052b7284b02d43c5669d429b48456cd10317f88583704f48738'),
        (0, 'd831005b445d655cbbfc24210269db64ec4f2fc207801cc1de2ddd50222fdd45',
         'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855'),
    ],
    'save: compare': [
        (0, 'adf6427e0aed1faf76b087a624fcaf2db75b4b13f8826de550ac008f08f09b7c',
         'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855'),
        (0, '39ac6bc484299e3dcc82ef84bfae35861546d761f1e0ebff4012109ffa4c3e80',
         'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855'),
    ],
    'out: compare': [
        (0, 'e220955c884ce9d24a294c437b43a4d64e8832582eb1e1bd027e7c323cece385',
         'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855'),
        (0, 'f2924ba070efba7ffeeccecac086b38ba977146cb6dcb1c9ff274f15be711ffb',
         'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855'),
        (1, 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855',
         '1fd1bbcea4819052b7284b02d43c5669d429b48456cd10317f88583704f48738'),
        (0, '39ac6bc484299e3dcc82ef84bfae35861546d761f1e0ebff4012109ffa4c3e80',
         'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855'),
    ],
    'save: fix-check': [
        (0, 'de6a69ad4af34a8048a8261ca090833d9200ba6fc4d3884e5d19281b3c0da1b7',
         'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855'),
        (0, 'f1bb4dcfe6c0f2e9a9c8278da826dd3d2ed7d11d303190d8a8e05230829ccbc5',
         'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855'),
    ],
    'out: fix-check': [
        (0, 'c364e1b5bf5cd14c79a0e2b243f819e2ccdf93c8808c2be7a46b22a78f4d5fc6',
         'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855'),
        (0, '60f309f4e20212d733f385eefc9edf470c55d803bf8b2252c570bceda72b4640',
         'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855'),
        (1, 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855',
         '1fd1bbcea4819052b7284b02d43c5669d429b48456cd10317f88583704f48738'),
        (0, 'f1bb4dcfe6c0f2e9a9c8278da826dd3d2ed7d11d303190d8a8e05230829ccbc5',
         'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855'),
    ],
    'save: changes': [
        (0, 'b7ee220157f44f59aadb536b316f65a10e93e6aac9cca3c95ec2797d10ff5aa8',
         'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855'),
        (0, '7451daa9b8dd48c0555d6760eb202615451da7a042b8ec3cb3b717c97108ae21',
         'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855'),
    ],
    'out: changes': [
        (0, '65219fbf9f88de470db1868c95c596b13143ce00ba2309bdf4a6e1013ce3f54b',
         'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855'),
        (0, 'f739889069a2de07c86f77a284bc73fae93bcb335478045b8300df49100dbdfa',
         'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855'),
        (1, 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855',
         '1fd1bbcea4819052b7284b02d43c5669d429b48456cd10317f88583704f48738'),
        (0, '7451daa9b8dd48c0555d6760eb202615451da7a042b8ec3cb3b717c97108ae21',
         'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855'),
    ],
    'svg: where': [
        (0, 'bd755603397ce97237f8956c6fd59a4dd806f6a4292b191c848e109c901deac6',
         'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855'),
        (0, 'bfaa721d525c8954fb76c38ba13cb8533ef66059ee8c0863a4e9238386eb527c',
         'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855'),
    ],
    'refusal: svg and out': [
        (1, 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855',
         '79a35197ff704adc44ddd3a052882c223bc96e235f8ee23c94783e79e46d3fd8'),
        (1, 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855',
         '15fe5243eb314ba57ea3f3b4799c204c2c1ef0ea1a8148769b22a9756e74cd15'),
        (1, 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855',
         '7a10e4c3adf8bc897bb9b357f48f576e2226bd9eff9b547cdb47f53a4cb82387'),
        (1, 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855',
         '726e51222603567f1b92ab7438e106131dfad7b97cb4141692f09c7fb43ffc8c'),
        (1, 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855',
         'adb6c8bb5f9ead385e2c46f2ab59127188cc7545744518b1e057f1699135c103'),
        (1, 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855',
         '034754157f742f3f4e6db99d28b4204c8e7e49af46c3f9911a7af7f8d1a7a941'),
        (1, 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855',
         '113b7b9989319382279d589083313972c894701bda5e3070522d697925903d71'),
    ],
    'names': [
        (0, '8723e6dc93cc54e42a70783d2781a26d57e2f37b1f8e038f0c15a3445fde8f74',
         'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855'),
        (0, '723fccece18f9de44907d4e7f0452dbb0c0b286d73c7b9ca378263572276b947',
         'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855'),
        (0, '9b78f0b461f69fe8f65e289006f39965422fef96ea91ca63e36a9d942cdaeb0d',
         'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855'),
        (0, '575a538e8e171c654865119d3c2309eb362c38827ef4a44759960d93b6e63ee7',
         'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855'),
        (0, '02a4c80fb5a1d2a78e7512deb01d71a7f0969bb3709423d44d18d79efacef214',
         '0c9e5d610cdc67b8f54d29e4ab7657b87638708569752abab82aeb024cb34dcb'),
        (0, 'f4343498709ab5296f7858cd4c021dbf22be262a44a411fa571027f9260e0b46',
         'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855'),
        (0, '697da8dff00248229eec0a02d41046bf21d616339e3dd2108ab4ab3c465810a8',
         'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855'),
        (1, 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855',
         'dc4cb03b01c9b40331933e33ec6024b6ea5d8d7a14f930e151a40a40e397836e'),
        (2, 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855',
         '1571f3f6c53408beb9f717ccfc4f11ac209086e65aa0525029f8d6ed5cf9e17b'),
        (2, 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855',
         '1ed4bbf239fb62b511a4072c6626f99ee6656ba1fc986abf66691b8e4a345859'),
    ],
    'handover: not a bundle': [
        (1, 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855',
         '2851b332c646f06f4c4dc632cd776d1a06a6f09f9ccd78a7f8744c384c1771aa'),
        (1, 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855',
         '84d45478d565ef982af371b7eb1d30f98c9721ac7345f79d0f23fa25b6769aea'),
        (1, 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855',
         'de7826cde40f60b5d7c5573d8f151a8b5404f7b040af784b58c5f0fff418ea1a'),
        (2, 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855',
         '44cd3627b53167017c6d04b280ccbeda9b51e19811a52d727a710ec68331c557'),
    ],
}


def _digest(text: str, work: Path) -> str:
    from pin_support import as_pinned

    # Prove's version, where Trace prints it, is written as the pins hold it (pin_support.as_pinned)
    return hashlib.sha256(as_pinned(text.replace(str(work), "<WORK>")).encode("utf-8")).hexdigest()


def run_case(tmp: Path, label: str) -> tuple[list[tuple[int, str, str]], Path]:
    kind, steps = CASES[label]
    work = workspace(tmp)
    got = []
    for step in steps:
        ran = (cli if kind == "trace" else cli_import)(work, step)
        got.append((ran.code, _digest(ran.out, work), _digest(ran.err, work)))
    return got, work


# ---------- TF13-32 ----------


@pytest.mark.parametrize("label", list(CASES))
def test_tf13_32_every_output_is_as_main_prints_it(tmp_path: Path, label: str) -> None:
    got, _work = run_case(tmp_path, label)
    assert [tuple(g) for g in got] == [tuple(p) for p in PINNED[label]], label


def test_tf13_32_a_every_case_is_pinned() -> None:
    assert set(PINNED) == set(CASES), sorted(set(PINNED) ^ set(CASES))
