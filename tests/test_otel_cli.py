"""OR-46, OR-47, OR-49 and OR-52: the reader in the command, its refusals, its summary, its API.

- OR-46: ``otel`` is in the install, in ``READERS`` after ``weave`` and before ``lemma``, in the
  import's help, in ``doctor``'s readers line and in the refusal of an unknown tool; ``doctor
  --setup`` gives the shared import line for an ``[[import]]`` entry of it; ``init`` finds each
  capture's file and prints an import line carrying ``--episode-from trace`` where no span
  carries a conversation id (``EPISODE`` where one does), and gives a logs file no line of its
  own; the reader's detector claims every capture file, in the words that say which form it is,
  and no other reader's fixture; no other reader's detector claims a capture file.
- OR-47: each wrong command line exits 2 before any file is opened, and each refusal exits 1
  with nothing written, the facts named and the ``next:`` lines; a key that holds content cannot
  name a conversation, a case, an outcome or a selection, while a team's own ``metadata.*`` can.
- OR-49: the summary's "A try counts as failed when" line, its caveats and its counts, in order,
  zeros kept; its JSON is ``poisson-trace.import/1`` with ``declared`` holding what was declared
  and what the files said of themselves; the printed next import line, run on the other
  version's file, exits 0.
- OR-52: ``api.import_run(store, "otel", ...)`` gives the same output and the same refusals as the
  command line.
"""

from __future__ import annotations

import json
import re
import shlex
import shutil
from pathlib import Path
from typing import Any

import pytest

from otel_support import (
    COUNTS, CASE_KEY, DECLARED_FILES, DECLARED_SAID, OTEL, OUTCOME_KEY, RUN, STARTED, TOOLS, batch, beside, by_answer,
    conversation, data_files, imported, nothing_written, otel_argv, otlp, primary, refused, request, rows, summary,
    write, write_jsonl, wrong_line,
)
from signals_support import INGEST, run_import

DETECTED = {
    ".jsonl": "OpenTelemetry traces (OTLP JSON Lines)",
    ".binpb": "OpenTelemetry traces (OTLP protobuf)",
}
LOGS = "OpenTelemetry logs, read beside the traces"
PHOENIX = "OpenTelemetry traces (Phoenix's span export)"
CONVERSATION_IDS = ("gen_ai.conversation.id", "session.id", "gen_ai.session.id", "traceloop.association.properties.session_id")


def _reader(tool: str) -> Any:
    from importlib import import_module

    from poisson_trace.ingest.cli import module_name

    return import_module(module_name(tool))


# ---------- OR-46 ----------


def test_or_46_otel_is_installed_and_listed_in_its_place() -> None:
    from conftest import run_cli
    from poisson_trace.ingest.cli import READERS, present

    assert "otel" in present() and READERS.index("weave") < READERS.index("otel") < READERS.index("lemma")
    help_ = run_import(["--help"])
    assert help_.code == 0 and re.search(r"^    otel {2,}\S", help_.out, re.M), help_.out
    assert "  poisson-trace import otel " in help_.out
    reader = _reader("otel")
    for attr in ("add_arguments", "read", "usage", "looks_like", "DESCRIPTION", "EXAMPLE"):
        assert hasattr(reader, attr), attr
    assert reader.EXAMPLE == ("poisson-trace import otel traces/old.jsonl --store trace-store --run old --episode-from trace "
                              "--case-from attr:case.id --outcome-from status")
    assert "OpenInference" in reader.DESCRIPTION and "GenAI" in reader.DESCRIPTION
    doctor = run_cli(["doctor"])
    assert re.search(r"^  readers   .*\bweave, otel$", doctor.out, re.M), doctor.out
    unknown = run_import(["lemma", "x.jsonl", "--store", "s", "--run", "r"])
    assert unknown.code == 1 and unknown.err.splitlines()[0].endswith(", weave, otel"), unknown.err


def test_or_46_the_reader_s_help_names_its_flags() -> None:
    ran = run_import(["otel", "--help"])
    assert ran.code == 0
    for flag in ("--episode-from", "--case-from", "--outcome-from", "--failed", "--cut", "--below", "--above", "--never-ended",
                 "--select", "--store", "--run", "--started", "--verdicts", "--json"):
        assert flag in ran.out, flag
    for word in ("trace", "attr:KEY", "input", "none", "status", "evaluation:NAME", "verdicts", "no-outcome", "failed"):
        assert word in ran.out, word


def test_or_46_the_reader_imports_nothing_from_prove_or_the_extra_at_its_top() -> None:
    import ast

    from poisson_trace.ingest import otel

    tree = ast.parse(Path(otel.__file__).read_text(encoding="utf-8"))
    top = set()
    for node in tree.body:
        if isinstance(node, ast.Import):
            top.update(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            top.add(node.module)
    assert not any(name.split(".")[0] in ("poisson_prove", "opentelemetry", "google", "zstandard") for name in top), top


def test_or_46_the_extra_holds_the_protobuf_and_zstandard_packages() -> None:
    import tomllib

    from junit_table_support import REPO

    project = tomllib.loads((REPO / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    extras = project["optional-dependencies"]
    assert any(re.match(r"opentelemetry-proto>=1\.45\b", d) for d in extras["otel"]), extras.get("otel")
    assert any(re.match(r"zstandard>=0\.22\b", d) for d in extras["otel"]), extras.get("otel")
    assert any(re.match(r"opentelemetry-proto\b", d) for d in extras["dev"]), extras["dev"]
    assert not any(re.match(r"opentelemetry-proto|protobuf", d) for d in project["dependencies"]), project["dependencies"]


@pytest.mark.parametrize("path", data_files(), ids=lambda p: p.relative_to(OTEL).as_posix())
def test_or_46_the_detector_claims_every_capture_file_and_no_other_reader_does(path: Path) -> None:
    from poisson_trace.ingest.cli import present

    said = _reader("otel").looks_like(path)
    if "-logs" in path.name:
        assert said == LOGS, said
    elif path.parent.name == "phoenix" and path.name.startswith("otlpv1-"):
        assert said == PHOENIX, said
    elif path.suffix == ".json":
        assert said in ("OpenTelemetry traces (OTLP JSON)", DETECTED[".jsonl"]), said
    elif path.suffix == ".zst":
        assert said is not None and said.startswith("OpenTelemetry traces ("), said
    else:
        assert said == DETECTED[path.suffix], (path.name, said)
    for tool in present():
        if tool != "otel":
            assert _reader(tool).looks_like(path) is None, (tool, path.name)


def test_or_46_the_detector_claims_no_other_reader_s_fixture() -> None:
    other = [p for p in INGEST.rglob("*") if p.is_file() and OTEL not in p.parents and p.suffix not in (".py", ".md", ".txt")]
    assert len(other) > 50
    claimed = [p for p in other if _reader("otel").looks_like(p) is not None]
    assert claimed == []


def test_or_46_init_finds_each_capture_and_prints_its_import_line(tmp_path: Path) -> None:
    from setup_support import here, numbered, work

    folder = work(tmp_path)
    results = folder / "results"
    results.mkdir()
    picked = {
        "datadog-old.jsonl": primary("datadog", "old"), "datadog-old-logs.jsonl": beside("datadog", "old-logs.jsonl"),
        "logfire-new.jsonl": primary("logfire", "new"), "phoenix-otlpv1-old.json": beside("phoenix", "otlpv1-old.json"),
        "session.jsonl": beside("strands", "session.jsonl"), "traces.binpb": beside("collector", "traces.binpb"),
    }
    for name, source in picked.items():
        shutil.copy(source, results / name)
    ran = here(folder, ["init", "--yes", "--no-import"])
    assert ran.code == 0, ran.out + ran.err
    listed = {line.split()[0]: line for line in numbered(ran.err).values()}
    for name in picked:
        assert f"results/{name}" in listed, (name, ran.err)
    lines = [shlex.split(line.strip()) for line in ran.out.splitlines() if line.strip().startswith("poisson-trace import otel ")]
    by_file = {words[3]: words for words in lines}
    assert "results/datadog-old-logs.jsonl" not in by_file, "a logs file has no import line of its own"
    for name, source in picked.items():
        if "-logs" in name:
            continue
        words = by_file[f"results/{name}"]
        assert words[4:6] == ["--store", "trace-store"] and words[6] == "--run" and words[7], words
        carries = source.suffix != ".binpb" and any(any(k in s.attrs for k in CONVERSATION_IDS) for s in otlp(source))
        assert words[words.index("--episode-from") + 1] == ("EPISODE" if carries else "trace"), (name, words)
        assert words[words.index("--case-from") + 1] == "CASE" and words[words.index("--outcome-from") + 1] == "OUTCOME", words
    assert not (folder / "trace-store").exists()


def test_or_46_doctor_setup_reads_a_pending_entry(tmp_path: Path) -> None:
    from setup_agent_support import config_text, import_entry, setup_check, write_toml
    from setup_support import work

    folder = work(tmp_path)
    (folder / "traces").mkdir()
    shutil.copy(primary("datadog", "old"), folder / "traces" / "old.jsonl")
    entry = import_entry("traces/old.jsonl", "otel", "old", episode_from="trace", case_from=f"attr:{CASE_KEY}", outcome_from="status")
    write_toml(folder, config_text(entry, store=None, events=("missed",)))
    checked = setup_check(folder)
    assert "  import    traces/old.jsonl: otel, 16 rows, not imported yet" in checked.out, checked.text
    as_json = setup_check(folder, "--json")
    lines = [c["line"] for c in as_json.json()["checks"] if c["name"] == "import"]
    assert lines == ["traces/old.jsonl: otel, 16 rows, not imported yet"], lines
    write_toml(folder, config_text(import_entry("traces/old.jsonl", "otel", "old", episode_from="trace", case_from="attr:case.id",
                                                outcome_from="status", never_ended="failed", select=["attr:service.version=9"]),
                                   store=None, events=("missed",)))
    refused_check = setup_check(folder)
    assert refused_check.code != 0 and "poisson-trace import otel --help" in refused_check.text, refused_check.text


# ---------- OR-47 ----------

FILE = "traces/missing.jsonl"
WRONG: dict[str, tuple[list[str], tuple[str, ...]]] = {
    "U-1 episode": (["--episode-from", "span", "--case-from", "none", "--outcome-from", "status"], ("--episode-from",)),
    "U-2 case": (["--episode-from", "trace", "--case-from", "example", "--outcome-from", "status"], ("--case-from",)),
    "U-3 outcome": (["--episode-from", "trace", "--case-from", "none", "--outcome-from", "score:exact"], ("--outcome-from",)),
    "U-4 status with a cut": (["--episode-from", "trace", "--case-from", "none", "--outcome-from", "status", "--cut", "0.5", "--below"],
                              ("status", "--cut", "--failed")),
    "U-4 status with failed": (["--episode-from", "trace", "--case-from", "none", "--outcome-from", "status", "--failed", "x"],
                               ("status", "--failed")),
    "U-4 verdicts with failed": (["--episode-from", "trace", "--case-from", "none", "--outcome-from", "verdicts", "--verdicts", "v.csv",
                                  "--failed", "x"], ("verdicts", "--failed")),
    "U-5 attr with neither": (["--episode-from", "trace", "--case-from", "none", "--outcome-from", "attr:eval.outcome"],
                              ("attr:KEY", "--failed", "--cut")),
    "U-5 attr with both": (["--episode-from", "trace", "--case-from", "none", "--outcome-from", "attr:eval.score", "--failed", "x", "--cut",
                            "0.5", "--below"], ("attr:KEY", "--failed", "--cut")),
    "U-6 evaluation with neither": (["--episode-from", "trace", "--case-from", "none", "--outcome-from", "evaluation:exact"],
                                    ("evaluation:NAME", "--cut", "--failed")),
    "U-6 evaluation with both": (["--episode-from", "trace", "--case-from", "none", "--outcome-from", "evaluation:exact", "--failed", "x",
                                  "--cut", "0.5", "--above"], ("evaluation:NAME",)),
    "U-7 verdicts without the file": (["--episode-from", "trace", "--case-from", "none", "--outcome-from", "verdicts"], ("--verdicts",)),
    "U-8 a cut with no side": (["--episode-from", "trace", "--case-from", "none", "--outcome-from", "attr:eval.score", "--cut", "0.5"],
                               ("--cut", "--below", "--above")),
    "U-8 a side with no cut": (["--episode-from", "trace", "--case-from", "none", "--outcome-from", "attr:eval.score", "--failed", "x",
                                "--below"], ("--below", "--cut")),
    "U-8 a cut not a number": (["--episode-from", "trace", "--case-from", "none", "--outcome-from", "attr:eval.score", "--cut", "high",
                                "--below"], ("--cut", "high")),
    "U-9 select with no attr": (["--episode-from", "trace", "--case-from", "none", "--outcome-from", "status", "--select",
                                 "service.version=1"], ("--select", "attr:KEY=VALUE")),
    "U-9 select with no value": (["--episode-from", "trace", "--case-from", "none", "--outcome-from", "status", "--select",
                                  "attr:service.version"], ("--select", "attr:KEY=VALUE")),
    "U-10 never-ended": (["--episode-from", "trace", "--case-from", "none", "--outcome-from", "status", "--never-ended", "maybe"],
                         ("--never-ended",)),
    "U-11 never-ended failed with verdicts": (["--episode-from", "trace", "--case-from", "none", "--outcome-from", "verdicts",
                                               "--verdicts", "v.csv", "--never-ended", "failed"], ("--never-ended failed", "verdicts")),
    "a required flag missing": (["--case-from", "none", "--outcome-from", "status"], ("--episode-from",)),
}


@pytest.mark.parametrize("label", list(WRONG))
def test_or_47_each_wrong_command_line_exits_2_before_any_file_is_opened(tmp_path: Path, label: str) -> None:
    flags, words = WRONG[label]
    result = run_import(["otel", str(tmp_path / FILE), "--store", str(tmp_path / "s"), "--run", RUN, *flags])
    line = wrong_line(result)
    for word in words:
        assert word in result.err, (word, line)
    assert "missing.jsonl" not in result.err, "the command line is checked before the file"
    assert nothing_written(tmp_path / "s")


CONTENT_NAMED: dict[str, tuple[tuple[str, ...], dict[str, str], str]] = {
    "episode": ((), {"episode": "attr:input.value"}, "input.value"),
    "case": ((), {"case": "attr:gen_ai.input.messages"}, "gen_ai.input.messages"),
    "outcome": (("--failed", "x"), {"outcome": "attr:traceloop.entity.input"}, "traceloop.entity.input"),
    "select": (("--select", "attr:input.value=x"), {}, "input.value"),
}


@pytest.mark.parametrize("where", list(CONTENT_NAMED))
def test_or_47_a_key_that_holds_content_names_nothing(tmp_path: Path, where: str) -> None:
    extra, kw, key = CONTENT_NAMED[where]
    line = refused(run_import(otel_argv(primary("phoenix", "old"), tmp_path / "s", RUN, *extra, **kw)))
    assert key in line and "--case-from input" in line, line
    assert nothing_written(tmp_path / "s")


def test_or_47_a_team_s_own_metadata_key_names_the_case(tmp_path: Path) -> None:
    a = conversation(1, "c01", root_attrs={"metadata.case": "k1", "tag.tags": "t"})
    b = conversation(2, "c02", root_attrs={"metadata.case": "k2", "tag.tags": "t"})
    path = write_jsonl(tmp_path / "in" / "a.jsonl", request(batch([*a.spans, *b.spans], {"service.name": "app"})))
    data = imported(otel_argv(path, tmp_path / "s", RUN, case="attr:metadata.case"))
    assert sorted(r["config"]["case"] for r in rows(tmp_path / "s", RUN)) == ["k1", "k2"] and data["rows"] == 2


def test_or_47_an_episode_key_no_span_carries_is_refused(tmp_path: Path) -> None:
    line = refused(run_import(otel_argv(primary("datadog", "old"), tmp_path / "s", RUN, episode="attr:session.id")))
    assert "session.id" in line and "--episode-from attr:session.id" in line, line
    assert nothing_written(tmp_path / "s")


def test_or_47_the_core_s_refusals_stand(tmp_path: Path) -> None:
    imported(otel_argv(primary("datadog", "old"), tmp_path / "s", RUN))
    line = refused(run_import(otel_argv(primary("datadog", "new"), tmp_path / "s", RUN)))
    assert RUN in line, line
    no_outcome = conversation(1, "c01", outcome=None)
    path = write_jsonl(tmp_path / "in" / "a.jsonl", request(batch(no_outcome.spans, {"service.name": "app"})),
                       request(batch(conversation(2, "c02").spans, {"service.name": "app"})))
    line = refused(run_import(otel_argv(path, tmp_path / "t", RUN, "--select", "attr:case.id=c01", "--failed", "fail",
                                        outcome=f"attr:{OUTCOME_KEY}")))
    assert "1" in line, line
    assert nothing_written(tmp_path / "t")


# ---------- OR-49 ----------

FAILED_WHEN = {
    "status": ((), {"outcome": "status"}, "its root span ended in error"),
    "attr failed": (("--failed", "fail"), {"outcome": f"attr:{OUTCOME_KEY}"}, f'its {OUTCOME_KEY} attribute reads "fail"'),
    "attr cut": (("--cut", "0.5", "--below"), {"outcome": "attr:eval.score"}, "its eval.score attribute is below 0.5"),
}


@pytest.mark.parametrize("how", list(FAILED_WHEN))
def test_or_49_the_failed_when_line_says_the_source(tmp_path: Path, how: str) -> None:
    extra, kw, words = FAILED_WHEN[how]
    _, text = summary([*otel_argv(primary("datadog", "old"), tmp_path / "s", RUN, *extra, **kw), "--started", STARTED])
    assert f"A try counts as failed when {words}" in text, text


def test_or_49_the_evaluation_and_verdicts_lines(tmp_path: Path) -> None:
    files = [primary("datadog", "old"), beside("datadog", "old-logs.jsonl")]
    _, text = summary([*otel_argv(files, tmp_path / "a", RUN, "--cut", "0.5", "--below", outcome="evaluation:exact"), "--started", STARTED])
    assert "A try counts as failed when its exact evaluation scores below 0.5" in text, text
    _, text = summary([*otel_argv(files, tmp_path / "b", RUN, "--failed", "fail", outcome="evaluation:exact"), "--started", STARTED])
    assert 'A try counts as failed when its exact evaluation\'s label reads "fail"' in text, text
    verdicts = write(tmp_path / "v.csv", "case,outcome\n" + "".join(f"c0{n},pass\n" for n in range(1, 9)))
    _, text = summary([*otel_argv(files[0], tmp_path / "c", RUN, "--verdicts", verdicts, outcome="verdicts"), "--started", STARTED])
    assert "A try counts as failed when the verdicts file says it failed" in text, text
    _, text = summary([*otel_argv(OTEL / "crash" / "crash.jsonl", tmp_path / "d", RUN, "--never-ended", "failed"), "--started", STARTED])
    assert "its root span ended in error; a conversation that never ended counts as failed" in text, text


@pytest.mark.parametrize("tool", TOOLS)
def test_or_49_the_counts_every_one_in_order_and_the_json(tmp_path: Path, tool: str) -> None:
    argv = [*by_answer(primary(tool, "old"), tmp_path / "s", RUN), "--started", STARTED]
    _, text = summary(argv)
    at = [text.index(f"- {label}: ") for label in COUNTS]
    assert at == sorted(at), "the counts are printed in their order"
    data = imported([*by_answer(primary(tool, "old"), tmp_path / "t", RUN), "--started", STARTED])
    assert data["schema"] == "poisson-trace.import/1" and data["tool"] == "otel"
    assert list(data["counts"]) == list(COUNTS) and all(isinstance(v, int) and v >= 0 for v in data["counts"].values())
    declared = data["declared"]
    said = [k for k in declared if k in (*DECLARED_SAID, "failed", "cut", "side", "select")]
    assert said == ["episode_from", "case_from", "outcome_from", "failed", "never_ended"], list(declared)
    assert list(declared)[-3:] == list(DECLARED_FILES)
    assert declared["episode_from"] == "trace" and declared["case_from"] == f"attr:{CASE_KEY}" and declared["never_ended"] == "no-outcome"
    spans = otlp(primary(tool, "old"))
    assert data["counts"]["spans"] == len({(s.trace_id, s.span_id) for s in spans}) and data["counts"]["traces"] == 16


def test_or_49_the_next_import_line_runs_on_the_other_version_s_file(tmp_path: Path) -> None:
    store = tmp_path / "store"
    _, text = summary([*otel_argv(primary("strands", "old"), store, "old", "--never-ended", "failed", "--select", "attr:service.version=1.0.0"),
                       "--started", STARTED])
    found = re.search(r"`(poisson-trace import otel [^`]+)`", text)
    assert found, text
    words = shlex.split(found.group(1))
    assert "--episode-from" in words and "--never-ended" in words and "--select" in words, words
    other = [w for w in words if w.startswith("OTHER")]
    assert len(other) == 2, words
    filled = [str(primary("strands", "new")) if w.startswith("OTHER.") else ("new" if w == "OTHER" else w) for w in words[2:]]
    filled[filled.index("attr:service.version=1.0.0")] = "attr:service.version=1.1.0"
    assert run_import(filled).code == 0


# ---------- OR-52 ----------


def test_or_52_import_run_is_the_import(tmp_path: Path) -> None:
    from api_support import attempt

    from poisson_trace import api

    argv = [*by_answer(primary("logfire", "new"), tmp_path / "cli", RUN, "--never-ended", "failed"), "--started", STARTED]
    as_json = run_import([*argv, "--json"])
    plain = run_import([*by_answer(primary("logfire", "new"), tmp_path / "plain", RUN, "--never-ended", "failed"), "--started", STARTED])
    got = attempt(lambda: api.import_run(str(tmp_path / "api"), "otel", [str(primary("logfire", "new"))], run=RUN, started=STARTED,
                                         episode_from="trace", case_from="attr:case.id", outcome_from="attr:eval.outcome",
                                         failed=["fail"], never_ended="failed"))
    assert got.refusal is None, got.refusal
    assert json.loads(got.result.to_json().replace(str(tmp_path / "api"), "<S>")) == json.loads(as_json.out.replace(str(tmp_path / "cli"), "<S>"))
    assert got.result.to_markdown().replace(str(tmp_path / "api"), "<S>") == plain.out.replace(str(tmp_path / "plain"), "<S>")


def test_or_52_import_run_refuses_as_the_command_does(tmp_path: Path) -> None:
    from api_support import attempt, error_of

    from poisson_trace import api

    both = OTEL / "collector" / "traces.jsonl"
    ran = run_import(otel_argv(both, tmp_path / "cli", RUN))
    assert ran.code == 1
    got = attempt(lambda: api.import_run(str(tmp_path / "api"), "otel", [str(both)], run=RUN, episode_from="trace",
                                         case_from="attr:case.id", outcome_from="status"))
    assert got.refusal is not None and got.refusal.exit_code == 1
    message, nexts = error_of(ran.err)
    assert got.refusal.message == message
    assert tuple(n.replace(str(tmp_path / "api"), "<S>") for n in got.refusal.next) == tuple(n.replace(str(tmp_path / "cli"), "<S>") for n in nexts)
    assert nothing_written(tmp_path / "api")

