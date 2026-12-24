"""The README's first run, for a reader whose machine or folder is not ready for it.

- The Python the package needs is said before each ``pip install poisson-trace`` it shows: on an
  older Python the package index gives pip the empty 0.0.1, which installs with no command.
- The opening's third command compares two runs, so the opening says, after the commands, where a
  folder with no results gets them: an import or a Prove sweep, and not the verb's ``--help``.
"""

from __future__ import annotations

import re
import tomllib

from docs_support import README, REPO, read

TEXT = read(README)
FIRST = TEXT.split("\n---\n")[0]
INSTALL = "pip install poisson-trace\n"


def test_the_python_it_needs_is_said_before_the_install_line() -> None:
    project = tomllib.loads((REPO / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    needs = f"Python {project['requires-python'].removeprefix('>=')} or later"
    install = TEXT[TEXT.index("\n## Install\n"):TEXT.index("\n## What a first run looks like\n")]
    for part in (FIRST, install):
        assert needs in part[:part.index(INSTALL)], part[:400]


def test_a_folder_with_no_results_is_pointed_at_getting_them() -> None:
    after = FIRST[FIRST.index("poisson-trace fix-check previous latest"):]
    (said,) = [" ".join(p.split()) for p in re.split(r"\n\s*\n", after) if "no results" in " ".join(p.split())]
    assert "`poisson-trace import`" in said and "Prove" in said and "sweep" in said, said
    assert "--help" not in said, said
