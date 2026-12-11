"""DH.16 to DH.18 and DH.34 to DH.36: ``doctor --setup`` exits 4 when the setup is not ready.

Not ready is exit 4, as plain ``doctor``'s not ready is; ready stays 0, and a ``trace.toml`` the
config's rules refuse stays 2. What the check prints is unchanged but for the code. The setup
skill's "The check" stays the shared text of setup-file format 1, byte for byte, and one line
under Trace's own rules says the check exits 4 where the shared text says 1.

- **DH.16** ``doctor --setup`` not ready exits 4. Plain: stdout empty, the ``error:`` line
  naming the first failing check's fact and one ``next:`` line per failing check that has one.
  ``--json``: the ``doctor/1`` document with verdict ``not ready``, stderr empty. Lane: PR.
- **DH.17** ``doctor --setup`` ready exits 0. A setting wrong under the config's rules exits 2,
  and with ``--json`` stdout is empty. Plain ``doctor`` not ready exits 4 with its report on
  stdout. Lane: PR.
- **DH.18** Each of these says 4 for the setup check's not ready, and none says 1: the
  ``doctor`` parser's description and its ``--setup`` help; ``docs/commands.md``'s ``doctor``
  section; ``docs/setup-with-your-agent.md``'s "The check"; the docstrings of ``doctor.py``,
  ``commands.DoctorResult`` and ``commands.doctor``. ``SKILL.md``'s "The check" equals the
  shared text of format 1 byte for byte, and "Trace's own rules" holds the added line.
  Lane: NP.
- **DH.34** ``init --agent`` writes, into both skill folders, a ``SKILL.md`` that holds the
  line. Over a ``SKILL.md`` without the line, ``init --agent`` is refused as for any file
  already there, and ``init --agent --force`` replaces it. Lane: PR.
- **DH.35** ``commands.doctor(setup=True)`` on a repository that is not ready returns, without
  raising, a result whose ``exit_code`` is 4, whose verdict is ``not ready``, and whose
  ``refusal`` holds the sentence and the ``next`` commands with ``exit_code`` 4. On a wrong
  setting it raises ``api.Refusal`` with ``exit_code`` 2. Lane: PR.
- **DH.36** With the running Python reported as 3.15.0, ``doctor``'s Python check is ``ok``,
  adds no note, and the verdict is what it is on the real Python. Lane: PR.
"""

from __future__ import annotations

import os
import re
import shutil
import sys
from contextlib import chdir
from pathlib import Path

import pytest

from names_support import shell_words, tau2_copy
from setup_support import config_of, doctor, scratch_home, work, write_config  # noqa: F401
from setup_agent_support import (
    COMMAND, FOUR, OWN_RULES, SETUP_READY, SETUP_SCHEMA, TEMPLATE, agent, config_text, fresh_skill,
    ragas_pair, ragas_entry, refusal, sample_repo, section, setup_check, shared_text,
    snapshot, split_frontmatter, usage, write_toml,
)

REPO = Path(__file__).resolve().parent.parent
#: The line under "Trace's own rules" that says what the shared text's exit 1 is for Trace.
LINE = ("- `poisson-trace doctor --setup` exits 4, not 1, when the setup is not ready. Read it as "
        "the check's item for exit 1: do what the `error:` line names, using the `next:` lines, "
        "and run the check again.")
SKILLS = tuple(f for f in FOUR if f.endswith("SKILL.md"))


def _not_ready(tmp_path: Path) -> Path:
    repo = sample_repo(tmp_path, with_expected=True)
    (repo / "evals" / "results" / "rag-raft.jsonl").unlink()
    return repo


def _wrong_setting(tmp_path: Path) -> Path:
    repo = sample_repo(tmp_path)
    write_toml(repo, 'version = 1\n[events]\nfaild = ["x"]\n')
    return repo


# ---------- DH.16 ----------


def test_dh_16_not_ready_exits_4_with_the_error_and_next_lines(tmp_path: Path) -> None:
    repo = _not_ready(tmp_path)
    line, nexts = refusal(setup_check(repo), 4)
    assert "evals/results/rag-raft.jsonl" in line, line
    assert nexts, line


def test_dh_16_two_failing_checks_exit_4_with_the_first_fact_and_two_nexts(tmp_path: Path) -> None:
    repo = sample_repo(tmp_path, with_expected=True)
    shutil.rmtree(repo / "store")
    (repo / "reports" / "junit-new.xml").unlink()
    line, nexts = refusal(setup_check(repo), 4)
    assert "store" in line and len(nexts) >= 2, (line, nexts)


def test_dh_16_no_config_exits_4_and_names_init(tmp_path: Path) -> None:
    line, nexts = refusal(setup_check(sample_repo(tmp_path)), 4)
    assert "trace.toml" in line, line
    assert any(shell_words(n) == [COMMAND, "init"] for n in nexts), nexts


def test_dh_16_json_not_ready_is_the_doctor_document_at_exit_4(tmp_path: Path) -> None:
    repo = _not_ready(tmp_path)
    r = setup_check(repo, "--json")
    assert r.code == 4 and r.err == "", r.text
    doc = r.json()
    assert doc["schema"] == SETUP_SCHEMA and doc["verdict"] == "not ready", doc
    plain = refusal(setup_check(repo), 4)[0]
    assert plain == f"error: {doc['sentence']}", (plain, doc["sentence"])


# ---------- DH.17 ----------


def test_dh_17_ready_exits_0(tmp_path: Path) -> None:
    repo = sample_repo(tmp_path, with_expected=True)
    r = setup_check(repo)
    assert r.code == 0 and r.err == "" and r.out.splitlines()[0] == SETUP_READY, r.text
    j = setup_check(repo, "--json")
    assert j.code == 0 and j.err == "" and j.json()["verdict"] == "ok", j.text


def test_dh_17_a_wrong_setting_exits_2_and_json_prints_nothing(tmp_path: Path) -> None:
    repo = _wrong_setting(tmp_path)
    line = usage(setup_check(repo))
    assert line.startswith("error: trace.toml line ") and "faild" in line, line
    j = setup_check(repo, "--json")
    assert j.code == 2 and j.out == "", j.text
    assert [x for x in j.lines() if x.startswith("error: ")] == [line], j.err


def test_dh_17_plain_doctor_not_ready_exits_4_with_its_report(tmp_path: Path) -> None:
    folder = work(tmp_path)
    base, raft = ragas_pair(folder)
    write_toml(folder, config_text(ragas_entry(base, "old"), ragas_entry(raft, "new"), store=None, events=("missed",)))
    r = doctor(folder)
    assert r.code == 4, r.text
    assert r.out.splitlines()[0].startswith("not ready") and "names no store yet" in r.out, r.out


# ---------- DH.18 ----------


def _exit_words(text: str) -> list[str]:
    """The codes a text gives for not ready: "not ready 4", "not ready is exit 4", "4 not ready"."""
    flat = re.sub(r"\s+", " ", text)
    after = re.findall(r"not ready (?:is )?(?:exits? )?(\d)\b", flat, re.I)
    before = re.findall(r"\b(\d) not ready", flat, re.I)
    return after + before


def _md_section(path: Path, heading: str) -> str:
    lines = path.read_text(encoding="utf-8").splitlines()
    at = lines.index(heading)
    level = len(heading) - len(heading.lstrip("#"))
    end = next((i for i in range(at + 1, len(lines)) if re.match(rf"^#{{1,{level}}} ", lines[i])), len(lines))
    return "\n".join(lines[at:end])


def _words() -> dict[str, str]:
    from api_support import cli_parsers
    from poisson_trace import commands
    from poisson_trace import doctor as doctor_module

    _, verbs = cli_parsers()
    parser = verbs["doctor"]
    (setup,) = [a for a in parser._actions if "--setup" in a.option_strings]
    return {
        "the parser's description": parser.description or "",
        "--setup's help": setup.help or "",
        "docs/commands.md's doctor": _md_section(REPO / "docs" / "commands.md", "## `poisson-trace doctor`"),
        "docs/setup-with-your-agent.md's The check": _md_section(REPO / "docs" / "setup-with-your-agent.md", "## The check"),
        "doctor.py": doctor_module.__doc__ or "",
        "commands.DoctorResult": commands.DoctorResult.__doc__ or "",
        "commands.doctor": commands.doctor.__doc__ or "",
    }


@pytest.mark.parametrize("where", ["the parser's description", "--setup's help", "docs/commands.md's doctor",
                                   "docs/setup-with-your-agent.md's The check", "doctor.py", "commands.DoctorResult", "commands.doctor"])
def test_dh_18_each_text_says_4_for_not_ready_and_none_says_1(where: str) -> None:
    said = _exit_words(_words()[where])
    assert said and set(said) == {"4"}, (where, said)


def test_dh_18_the_skills_check_is_the_shared_text_and_its_own_rules_hold_the_line() -> None:
    _, body = split_frontmatter(TEMPLATE.read_text(encoding="utf-8"))
    assert section(body, "## The check").rstrip("\n") == shared_text()["check"]
    own = section(body, OWN_RULES).splitlines()
    assert own.count(LINE) == 1, own
    assert "If it exits 1" in shared_text()["check"], "the shared text keeps its exit 1"


# ---------- DH.34 ----------


def test_dh_34_init_agent_writes_the_line_into_both_skills(tmp_path: Path) -> None:
    repo = work(tmp_path)
    r = agent(repo)
    assert r.code == 0, r.text
    for name in SKILLS:
        _, body = split_frontmatter((repo / name).read_text(encoding="utf-8"))
        assert section(body, OWN_RULES).splitlines().count(LINE) == 1, name


def test_dh_34_an_older_skill_is_refused_and_force_replaces_it(tmp_path: Path) -> None:
    written = fresh_skill(tmp_path)
    older = "\n".join(line for line in written.split("\n") if line != LINE)
    assert older != written, "the skill this Trace writes holds the line"
    repo = sample_repo(tmp_path)
    home = Path(os.environ["HOME"])
    for name in SKILLS:
        (repo / name).parent.mkdir(parents=True, exist_ok=True)
        (repo / name).write_text(older, encoding="utf-8")
    before = snapshot(repo, home)
    line, nexts = refusal(agent(repo))
    assert all(name in line for name in SKILLS), line
    assert any(sorted(shell_words(n)) == sorted([COMMAND, "init", "--agent", "--force"]) for n in nexts), nexts
    assert snapshot(repo, home) == before
    r = agent(repo, "--force")
    assert r.code == 0, r.text
    for name in SKILLS:
        assert (repo / name).read_text(encoding="utf-8") == written, name


# ---------- DH.35 ----------


def test_dh_35_the_python_setup_check_returns_4_without_raising(tmp_path: Path) -> None:
    from poisson_trace import commands

    repo = _not_ready(tmp_path)
    with chdir(repo):
        result = commands.doctor(setup=True)
    assert result.exit_code == 4 and result.verdict == "not ready", (result.exit_code, result.verdict)
    assert result.refusal is not None and result.refusal.exit_code == 4, result.refusal
    assert str(result.refusal) == result.sentence or result.sentence in str(result.refusal), (str(result.refusal), result.sentence)
    nexts = [c["next"] for c in result.report["checks"] if not c["ok"] and c["next"] is not None]
    assert nexts and list(result.refusal.next) == nexts, (result.refusal.next, nexts)


def test_dh_35_a_wrong_setting_raises_a_refusal_with_exit_2(tmp_path: Path) -> None:
    from poisson_trace import api, commands

    repo = _wrong_setting(tmp_path)
    with chdir(repo), pytest.raises(api.Refusal) as caught:
        commands.doctor(setup=True)
    assert caught.value.exit_code == 2 and "faild" in str(caught.value), caught.value


# ---------- DH.36 ----------


class _Version(tuple):  # type: ignore[type-arg]
    major, minor, micro = 3, 15, 0


def test_dh_36_a_newer_python_is_ok_with_no_note(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from poisson_trace import doctor as checks

    folder = work(tmp_path)
    tau2_copy(folder, "proofload-runs")
    write_config(folder, config_of("proofload-runs"))
    running = ".".join(map(str, sys.version_info[:3]))
    with chdir(folder):
        real = checks.check(None)
        monkeypatch.setattr(sys, "version_info", _Version((3, 15, 0, "final", 0)))
        newer = checks.check(None)
    (python,) = [c for c in newer["checks"] if c["name"] == "python"]
    (was,) = [c for c in real["checks"] if c["name"] == "python"]
    assert python["ok"] is True and python["next"] is None, python
    assert was["line"] == f"{sys.executable} ({running})", was
    assert python["line"] == f"{sys.executable} (3.15.0)", python
    assert "note" not in python["line"], python
    assert newer["verdict"] == real["verdict"], (newer["verdict"], real["verdict"])
    assert [c for c in newer["checks"] if c["name"] != "python"] == [c for c in real["checks"] if c["name"] != "python"]
