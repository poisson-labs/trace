"""The Prove that Trace reads, as the tests know it: written here once, so no test holds another.

Trace declares a floor, ``poisson-prove>=0.7.4`` with no upper cap, and reads any Prove at or
above it. The floor is moved later only on purpose. Before the floor Trace named one exact
Prove, last 0.1.3, the Prove that made the store ``prove-0.1.3`` and the Prove every pin of
what main prints was taken with until the floor. Moving the floor moves this file, the one
place Trace writes it, and the digests that hold them.
"""

from __future__ import annotations

import importlib.metadata
import re

#: The oldest Prove that Trace reads: the floor ``pyproject.toml`` declares.
RECORDED = "0.7.4"
REQUIREMENT = f"poisson-prove>={RECORDED}"
# the one command that installs a Prove Trace reads, from PyPI; quoted, since a shell reads ``>``
INSTALL = f'pip install "{REQUIREMENT}"'
#: How a sentence names the Proves Trace reads.
OR_LATER = f"{RECORDED} or later"

#: The Prove that made ``tests/fixtures/prove-stores/prove-0.1.3``, the store kept as the frozen
#: fixture of the stored format's 1.0, and the Prove every pin of what main prints was
#: taken with before the floor.
FORMAT_1_0 = "0.1.3"
#: The Prove that made ``tests/fixtures/prove-stores/prove-0.4.0``, the store kept as the fixture of
#: the stored format's 1.2: the floor until the floor moved past it. The floor writes the same 1.2, so
#: the store stands for one an older Prove wrote that Trace goes on reading.
FORMAT_1_2 = "0.4.0"

# Commits of the archived Prove repository that Trace once named (its pin comment, the fixture
# recipes). Written in halves so this file never holds one whole and the scan for them
# (PF-16) reads every file, this one included.
OLD_PROVE_COMMITS = ("98dc" + "6af", "fa31" + "d79", "ff87" + "782")


def installed() -> str:
    """The version of the Prove this suite runs against, as its package states it."""
    return importlib.metadata.version("poisson-prove")


def trace_installed() -> str:
    """The version of the Trace under test, as its installed distribution states it."""
    return importlib.metadata.version("poisson-trace")


def release(version: str) -> tuple[int, ...]:
    """The numbers a version opens with, for telling one at or above the floor from one below."""
    found = re.match(r"\d+(?:\.\d+)*", version)
    assert found, version
    return tuple(int(n) for n in found.group(0).split("."))


def at_or_above_the_floor(version: str) -> bool:
    """Whether ``version`` is the floor or a later Prove, as pip orders versions: a pre-release
    of the floor itself (``0.7.4rc1``, ``0.7.4.dev1``) is below it."""
    mine, floor = release(version), release(RECORDED)
    width = max(len(mine), len(floor))
    mine, floor = mine + (0,) * (width - len(mine)), floor + (0,) * (width - len(floor))
    if mine != floor:
        return mine > floor
    return re.match(r"\d+(?:\.\d+)*(?:a|b|rc|\.?dev)\d*", version) is None


def as_pinned(text: str, found: str | None = None) -> str:
    """``text``, something Trace printed, with the version of the installed Prove written as the
    Prove the pins of main were taken with (``FORMAT_1_0``), in each place Trace prints it and
    nowhere else, so a pin of what main printed holds on any Prove at or above the floor:

    - the ``"version"`` of a ``"prove": {...}`` object: in a verb's ``--json``, in a saved
      ``result.json`` and in ``init --json``;
    - ``"prove": ...`` among a saved result's ``versions``;
    - ``doctor``'s line, which under the floor reads ``poisson-prove X (Trace reads version
      0.7.4 or later)`` and on main read ``poisson-prove 0.1.3 (the version Trace reads)``;
    - the version line, ``(poisson-prove X, Python``;
    - ``"poisson_prove_version": ...``, the stamp Prove writes in a run's manifest;
    - a page's line of what made it, ``poisson-trace V · poisson-prove X``;
    - a figure's footer, ``Poisson Trace · Prove X ·``.

    The ``"trace": {"version": V}`` member of a ``where`` or ``compare`` document, which names
    the Trace that answered, is taken out whole (its key, its object, the comma and the space or
    line break after it) when ``V`` is the installed Trace's version, so no pin moves with
    Trace's own version; a ``trace`` member that holds anything else is left in, and shows. A
    saved result's ``versions`` holds Trace's version as a string, not this member, and stays.

    The size a next command asks about, ``--max-mde-hr 1.5`` at the end of a ``compare`` and
    ``--max-mde 0.2`` after ``--inputs all`` at the end of a ``fix-check``, is taken out of a
    ``next:`` line and of a document's ``"next"``: main printed those commands without it. A
    command given any other size, or anywhere else, keeps it, and shows.

    Every other byte is left as it is. ``found`` is the installed Prove when not given."""
    for verb, size in (("compare", " --max-mde-hr 1.5"), ("fix-check", " --max-mde 0.2")):
        words = rf"poisson-trace {verb} [^\n]*?" + (" --inputs all" if verb == "fix-check" else "")
        text = re.sub(rf"(?m)^((?:\x1b\[2m)?next:(?:\x1b\[0m)? {words}){re.escape(size)}$", r"\g<1>", text)
        text = re.sub(rf'("next": "{words}){re.escape(size)}(")', r"\g<1>\g<2>", text)
    text = re.sub(rf'"trace":\s*\{{\s*"version":\s*"{re.escape(trace_installed())}"\s*\}},\s*', "", text)
    now = re.escape(installed() if found is None else found)
    text = re.sub(rf'("prove":\s*\{{[^{{}}]*?"version":\s*"){now}(")', rf"\g<1>{FORMAT_1_0}\g<2>", text)
    text = re.sub(rf'("prove":\s*"){now}(")', rf"\g<1>{FORMAT_1_0}\g<2>", text)
    text = re.sub(rf'("poisson_prove_version":\s*"){now}(")', rf"\g<1>{FORMAT_1_0}\g<2>", text)
    text = re.sub(rf"poisson-prove {now} \(Trace reads version {re.escape(OR_LATER)}\)",
                  f"poisson-prove {FORMAT_1_0} (the version Trace reads)", text)
    text = re.sub(rf"\(poisson-prove {now}, Python ", f"(poisson-prove {FORMAT_1_0}, Python ", text)
    text = re.sub(rf'(poisson-trace [^\s<]+ (?:<span class="dim">\u00b7</span>|\u00b7) poisson-prove ){now}(?![\w.])', rf"\g<1>{FORMAT_1_0}", text)
    return re.sub(rf"(Poisson Trace \u00b7 Prove ){now}( \u00b7)", rf"\g<1>{FORMAT_1_0}\g<2>", text)
