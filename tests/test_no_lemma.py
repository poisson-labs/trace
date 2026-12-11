"""DH.23: ``lemma`` is neither a reader nor a puller.

``lemma`` was listed as a reader and as a puller that no install carries, so the tests had one
to name. Neither list names it: ``otel`` is the last reader, an address that begins ``lemma:``
is a file name like any other, and the refusals of a reader or puller the install lacks are
held with a stand-in name added to the list.

- **DH.23 (a)** ``"lemma"`` is in neither ``READERS`` nor ``PULLERS``, and ``READERS`` ends with
  ``"otel"``. Lane: NP.
- **DH.23 (b)** ``import lemma x.json --store s2 --run x`` exits 1 with today's line, the one
  any tool the install does not read gets. Lane: PR.
- **DH.23 (c)** With ``[[import]] file = "lemma:x"``, ``doctor --setup`` and ``where …
  --config`` end with the exit code, stdout and stderr they give with ``file = "lemma_x"``, the
  name apart, and nothing they print says "puller". Lane: PR.
- **DH.23 (d)** With a stand-in name added to ``PULLERS``, an address of that name is refused
  with the absent-puller sentence. With a stand-in name added to ``READERS`` and no module for
  it, ``import <stand-in> …`` is "unknown tool …" and ``present()`` does not hold it. Lane: NP.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from look_support import Ran
from names_support import tau2_copy
from setup_agent_support import config_text, import_entry, trace_in, write_toml
from setup_support import scratch_home, work  # noqa: F401

STAND_IN = "standin"
RUN = "20260915T210140Z-4847"


# ---------- DH.23 (a) ----------


def test_dh_23_lemma_is_in_neither_list_and_otel_is_the_last_reader() -> None:
    from poisson_trace.config import PULLERS
    from poisson_trace.ingest import importing
    from poisson_trace.ingest.cli import READERS

    assert "lemma" not in READERS and "lemma" not in importing.READERS, READERS
    assert "lemma" not in PULLERS, PULLERS
    assert READERS[-1] == "otel" and importing.READERS[-1] == "otel", READERS


# ---------- DH.23 (b) ----------


def _unknown_tool(folder: Path, tool: str) -> Ran:
    return trace_in(folder, ["import", tool, "x.json", "--store", "s2", "--run", "x"])


def test_dh_23_import_lemma_is_refused_as_any_tool_the_install_does_not_read(tmp_path: Path) -> None:
    from poisson_trace.ingest.cli import present

    folder = work(tmp_path)
    ran = _unknown_tool(folder, "lemma")
    assert ran.code == 1 and ran.out == "", ran.text
    assert ran.lines() == [
        f"error: unknown tool lemma; this install reads: {', '.join(present())}",
        "  next: poisson-trace import --help",
    ], ran.err
    other = _unknown_tool(folder, "nosuchtool")
    assert (other.code, other.out, other.err.replace("nosuchtool", "lemma")) == (ran.code, ran.out, ran.err)
    assert not (folder / "s2").exists()


# ---------- DH.23 (c) ----------


def _with_file(tmp_path: Path, name: str, file: str) -> Path:
    folder = work(tmp_path, name)
    tau2_copy(folder, "proofload-runs")
    entry = import_entry(file, "table", "pulled", case_column="c", outcome_column="o", failed=["x"])
    write_toml(folder, config_text(entry, store="proofload-runs", events=("unsolved",)))
    return folder


@pytest.mark.parametrize("argv", [["doctor", "--setup"], ["doctor", "--setup", "--json"],
                                  ["where", RUN, "--config", "trace.toml"], ["where", RUN, "--config", "trace.toml", "--json"]],
                         ids=["doctor --setup", "doctor --setup --json", "where --config", "where --config --json"])
def test_dh_23_an_address_that_begins_lemma_is_a_file_name(tmp_path: Path, argv: list[str]) -> None:
    colon = trace_in(_with_file(tmp_path, "colon", "lemma:x"), argv)
    plain = trace_in(_with_file(tmp_path, "plain", "lemma_x"), argv)
    assert "Traceback" not in colon.text and "unexpected failure" not in colon.text, colon.text
    assert "puller" not in colon.text, colon.text
    assert colon.code == plain.code, (colon.text, plain.text)
    assert colon.out == plain.out.replace("lemma_x", "lemma:x"), (colon.out, plain.out)
    assert colon.err == plain.err.replace("lemma_x", "lemma:x"), (colon.err, plain.err)


# ---------- DH.23 (d) ----------


def test_dh_23_a_puller_the_install_lacks_is_refused_as_absent(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from poisson_trace import config

    monkeypatch.setattr(config, "PULLERS", (*config.PULLERS, STAND_IN))
    folder = work(tmp_path)
    text = config_text(import_entry(f"{STAND_IN}:tr_1", "table", "pulled", case_column="c", outcome_column="o", failed=["x"]), store="s")
    with pytest.raises(config.ConfigError) as caught:
        config.parse(text, folder / "trace.toml", "trace.toml", given=False)
    said = str(caught.value)
    assert (f'file "{STAND_IN}:tr_1" is an address to pull from, and the {STAND_IN} puller is not in this '
            "install; save the export as a file and name that file") in said, said


def test_dh_23_a_reader_the_install_lacks_is_an_unknown_tool(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from poisson_trace.ingest import cli as ingest_cli
    from poisson_trace.ingest import importing

    monkeypatch.setattr(importing, "READERS", (*importing.READERS, STAND_IN))
    monkeypatch.setattr(ingest_cli, "READERS", (*ingest_cli.READERS, STAND_IN))
    assert STAND_IN not in ingest_cli.present() and STAND_IN not in importing.present()
    ran = _unknown_tool(work(tmp_path), STAND_IN)
    assert ran.code == 1 and ran.out == "", ran.text
    assert ran.lines()[0] == f"error: unknown tool {STAND_IN}; this install reads: {', '.join(ingest_cli.present())}", ran.err
