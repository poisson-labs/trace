"""What a release must agree with, checked by the release workflow (.github/workflows/release.yml).

    python .github/release/release_check.py tag TAG
    python .github/release/release_check.py dist DIR
    python .github/release/release_check.py index INDEX DIR VERSION
    python .github/release/release_check.py wait INDEX VERSION -- COMMAND...

``tag``: the tag ``vVERSION`` (a final ``X.Y.Z`` or a pre-release such as ``0.1.0a1``) names the
version ``pyproject.toml`` and ``poisson_trace.__version__`` carry, and ``CHANGELOG.md`` has an
entry headed ``## VERSION — `` and a date or ``pre-release``.

``dist``: DIR holds one wheel and one sdist of that version, built from this tree. Their
metadata agree; every requirement is one an index can serve (no direct reference, no URL);
Prove is required as ``pyproject.toml`` declares it, which is a floor and nothing more (the
oldest version Trace reads, with no cap); the wheel holds the package and its
metadata only (no test, no fixture, no ``.env``); and neither file holds an absolute home or
temporary path or anything shaped like an API key.

``index``: the files INDEX (``pypi`` or ``testpypi``) serves for VERSION are DIR's files, byte
for byte (sha256), no more and no fewer; it waits up to ten minutes for the index's JSON to list
them, then up to ten more for its simple index, which ``pip`` reads and the index updates apart
from the JSON, to list the version and the same files.

``wait``: COMMAND, a ``pip`` that asks INDEX for VERSION, run until it succeeds: every 30 seconds
for up to twelve minutes. pip can be answered with a page cached before the upload, which lasts up
to ten, after both pages above list the files; it is run with ``--no-cache-dir``, so that it does
not keep that page itself.

Prints each problem; exits 1 if there is any.
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
import tarfile
import time
import tomllib
import urllib.error
import urllib.request
import zipfile
from email.parser import Parser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
NAME, MODULE = "poisson-trace", "poisson_trace"
VERSION = re.compile(r"\d+\.\d+\.\d+(?:(?:a|b|rc)\d+)?")
INDEXES = {"pypi": "https://pypi.org", "testpypi": "https://test.pypi.org"}
# how long pip is asked again for a version the index already lists, by the clock, how long after
# a try the next one starts, and the longest one try may run, in seconds
PIP_MINUTES, PIP_SECONDS, PIP_TRY = 12, 30, 300
# An absolute path on a machine, and the shapes API keys take. Each pattern is joined from parts
# so that this file, which ships in the sdist, does not match itself.
SLASH = rb"/"
PATHS = re.compile(
    SLASH + rb"Users" + SLASH + rb"(?!user\b|Shared/trace-fixture/)[A-Za-z]"
    + rb"|" + SLASH + rb"home" + SLASH + rb"(?:runner|[a-z]+" + SLASH + rb"code)" + SLASH
    + rb"|" + SLASH + rb"private" + SLASH + rb"(?:var" + SLASH + rb"folders|tmp)" + SLASH
)
# The captures' identifiers were replaced with /Users/user/... (scrub_identifiers.py), and the JUnit
# fixtures were made under /Users/Shared/trace-fixture/...: neither is anyone's machine.
KEYS = re.compile(
    rb"s[k]-(?:proj-|ant-)?[A-Za-z0-9_-]{24,}|lsv2_(?:pt|sk)_[A-Za-z0-9_]{20,}|AKIA[0-9A-Z]{16}"
    rb"|gh[pousr]_[A-Za-z0-9]{30,}|pyp[i]-[A-Za-z0-9_-]{50,}"
    rb"|(?:OPENAI|LANGSMITH|LANGCHAIN|BRAINTRUST|WANDB)_API_KE[Y]\s*=\s*['\"]?[A-Za-z0-9_-]{8,}"
)
# The tests' fake keys say so in their own text; a match holding one of these is not a key. The
# readers' tests plant a key to show it never reaches a file ("...PlantedKey00", "..._planted00"),
# and set another to show it is not the one read ("..._another_key_entirely_0000").
FAKES = (b"placeholder", b"sk-not-", b"sk-tf1", b"sk-ant-tf1", b"PlantedKey00", b"_planted00",
         b"another_key_entirely_", b"another-key-entirely-")


def pyproject() -> dict:
    return tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))


def check_tag(tag: str) -> list[str]:
    found = re.fullmatch(r"v(.+)", tag)
    if not found or not VERSION.fullmatch(found.group(1)):
        return [f"the tag {tag} is not vX.Y.Z or vX.Y.Z followed by aN, bN or rcN"]
    version, out = found.group(1), []
    declared = pyproject()["project"]["version"]
    if declared != version:
        out.append(f"pyproject.toml says {declared}, the tag {tag}")
    init = (ROOT / "src" / MODULE / "__init__.py").read_text(encoding="utf-8")
    said = re.search(r'^__version__ = "([^"]+)"', init, re.MULTILINE)
    if not said or said.group(1) != version:
        out.append(f"__version__ is {said.group(1) if said else 'missing'}, the tag {tag}")
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    entry = re.search(rf"^## {re.escape(version)} — (\S+)$", changelog, re.MULTILINE)
    if not entry:
        out.append(f"CHANGELOG.md has no entry headed '## {version} — '")
    elif entry.group(1) != "pre-release" and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", entry.group(1)):
        out.append(f"the CHANGELOG entry for {version} is headed {entry.group(1)}, "
                   "not a date or pre-release")
    return out


def requirement_name(line: str) -> str:
    return re.split(r"[\s;\[<>=!~@(]", line.strip(), maxsplit=1)[0].lower().replace("_", "-")


def check_dist(folder: Path) -> list[str]:
    version = pyproject()["project"]["version"]
    stem = f"{MODULE}-{version}"
    wheels, sdists = sorted(folder.glob("*.whl")), sorted(folder.glob("*.tar.gz"))
    others = [p.name for p in folder.iterdir() if p not in (*wheels, *sdists)]
    out = []
    named = ([p.name for p in wheels], [p.name for p in sdists])
    if named != ([f"{stem}-py3-none-any.whl"], [f"{stem}.tar.gz"]) or others:
        held = sorted(p.name for p in folder.iterdir())
        return [f"{folder} holds {held}, not one wheel and one sdist of {version}"]
    wheel, sdist = wheels[0], sdists[0]
    with zipfile.ZipFile(wheel) as zf:
        members = {n: zf.read(n) for n in zf.namelist()}
    with tarfile.open(sdist) as tf:
        sd = {m.name: tf.extractfile(m).read() for m in tf.getmembers() if m.isfile()}  # type: ignore[union-attr]
    metas = {"wheel": Parser().parsestr(members[f"{stem}.dist-info/METADATA"].decode("utf-8")),
             "sdist": Parser().parsestr(sd[f"{stem}/PKG-INFO"].decode("utf-8"))}
    declared = pyproject()["project"]["dependencies"]
    floor = [r for r in declared if requirement_name(r) == "poisson-prove"]
    # the oldest Prove Trace reads and nothing more: no cap, no excluded version, no marker
    shape = r"poisson-prove>=\d+\.\d+\.\d+"
    if len(floor) != 1 or not re.fullmatch(shape, floor[0].replace(" ", "")):
        out.append("pyproject.toml does not declare poisson-prove as a floor with no cap "
                   f"(poisson-prove>=X.Y.Z): {floor}")
    for kind, meta in metas.items():
        if meta["Name"] != NAME or meta["Version"] != version:
            out.append(f"the {kind} says {meta['Name']} {meta['Version']}")
        requires = meta.get_all("Requires-Dist") or []
        for line in requires:
            if "@" in line.split(";")[0] or "://" in line or line.lower().startswith("git+"):
                out.append(f"the {kind} requires {line!r}, which no index can serve")
        prove = [r.split(";")[0].replace(" ", "") for r in requires
                 if requirement_name(r) == "poisson-prove"]
        if prove != [p.replace(" ", "") for p in floor]:
            out.append(f"the {kind} requires Prove as {prove}, pyproject.toml as {floor}")
    requires_of = {kind: meta.get_all("Requires-Dist") or [] for kind, meta in metas.items()}
    if requires_of["wheel"] != requires_of["sdist"]:
        out.append("the wheel and the sdist do not require the same packages")
    stray = [n for n in members
             if not (n.startswith(f"{MODULE}/") or n.startswith(f"{stem}.dist-info/"))]
    if stray:
        out.append(f"the wheel holds files outside the package: {stray[:10]}")
    for n in members:
        low = n.lower()
        if "/tests/" in f"/{low}" or "fixture" in low or low.endswith(".env") or "/.env" in low:
            out.append(f"the wheel holds {n}")
    for n in sd:
        if n.endswith("/.env") or "/.env." in n:
            out.append(f"the sdist holds {n}")
    for kind, files in (("wheel", members), ("sdist", sd)):
        for n, data in files.items():
            if PATHS.search(data):
                out.append(f"the {kind}'s {n} holds an absolute path")
            if any(not any(f in m.group(0) for f in FAKES) for m in KEYS.finditer(data)):
                out.append(f"the {kind}'s {n} holds something shaped like an API key")
    if not out:
        print(f"{wheel.name} and {sdist.name}: {NAME} {version}, "
              f"requires {', '.join(requires_of['wheel'])}")
        print(f"the wheel holds {len(members)} files, the sdist {len(sd)}; "
              f"Prove required as {floor[0]}")
    return out


def check_index(index: str, folder: Path, version: str) -> list[str]:
    url = f"{INDEXES[index]}/pypi/{NAME}/{version}/json"
    want = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(folder.iterdir())}
    got: dict[str, str] = {}
    for _ in range(40):
        try:
            with urllib.request.urlopen(url, timeout=30) as r:
                got = {f["filename"]: f["digests"]["sha256"] for f in json.load(r)["urls"]}
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError):
            got = {}
        if set(got) >= set(want):
            break
        time.sleep(15)
    if got != want:
        return [f"{url} lists {got}, the files are {want}"]
    # pip reads the simple index, which the index updates apart from the JSON above
    simple = f"{INDEXES[index]}/simple/{NAME}/"
    ask = urllib.request.Request(simple, headers={"Accept": "application/vnd.pypi.simple.v1+json"})
    listed: dict[str, str] = {}
    versions: list[str] = []
    for _ in range(40):
        try:
            with urllib.request.urlopen(ask, timeout=30) as r:
                page = json.load(r)
            files = [f for f in page["files"] if f["filename"] in want]
            listed = {f["filename"]: f["hashes"].get("sha256", "") for f in files}
            versions = page.get("versions", [version])
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, KeyError, TypeError):
            listed, versions = {}, []
        if listed == want and version in versions:
            break
        time.sleep(15)
    if listed != want or version not in versions:
        return [f"{simple} lists {listed} for {version}, the files are {want}"]
    for name, digest in want.items():
        print(f"{index}: {name} sha256 {digest}")
    return []


def wait_for_pip(index: str, version: str, command: list[str]) -> list[str]:
    wanted, tried = f"{NAME} {version} from {index}", 0
    until = time.monotonic() + PIP_MINUTES * 60
    while True:
        tried += 1
        try:
            if subprocess.run(command, check=False, timeout=PIP_TRY).returncode == 0:
                return []
        except subprocess.TimeoutExpired:
            print(f"try {tried}: pip was stopped after {PIP_TRY} seconds", flush=True)
        if time.monotonic() + PIP_SECONDS > until:
            times = "once" if tried == 1 else f"{tried} times"
            return [f"::error::pip did not get {wanted}: tried {times} in {PIP_MINUTES} minutes"]
        print(f"try {tried}: pip did not get {wanted}; trying again in {PIP_SECONDS} seconds",
              flush=True)
        time.sleep(PIP_SECONDS)


def main(argv: list[str]) -> int:
    if argv[:1] == ["tag"] and len(argv) == 2:
        wrong = check_tag(argv[1])
        ok = f"{argv[1]}: the version and the CHANGELOG entry agree"
    elif argv[:1] == ["dist"] and len(argv) == 2:
        wrong, ok = check_dist(Path(argv[1])), "the files are ready for an index"
    elif argv[:1] == ["index"] and len(argv) == 4 and argv[1] in INDEXES:
        wrong, ok = check_index(argv[1], Path(argv[2]), argv[3]), f"{argv[1]} serves these files"
    elif argv[:1] == ["wait"] and argv[3:4] == ["--"] and argv[4:] and argv[1] in INDEXES:
        wrong, ok = wait_for_pip(argv[1], argv[2], argv[4:]), f"pip got {argv[2]} from {argv[1]}"
    else:
        print(__doc__, file=sys.stderr)
        return 2
    print("\n".join(wrong) if wrong else ok)
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
