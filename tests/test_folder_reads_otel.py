"""A verb given a folder of OpenTelemetry files reads it as ``import otel`` does.

``where``, ``compare``, ``fix-check`` and ``changes`` take a folder of a tool's files in place of a
run, read with the flags ``poisson-trace import`` takes (``docs/commands.md``). So ``--verdicts``
says the outcomes where ``--outcome-from verdicts`` asks for them, ``[signals]`` stands in for a flag
left out (``docs/config.md``), a required flag nothing gives is named, and a command printed under a
refusal runs as it stands once the words in capitals are filled in. The command line and the Python
API give the same.
"""

from __future__ import annotations

import json
import os
import shlex
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pytest

from conftest import run_cli
from folders_support import FLAGS, JUNIT, TABLE, chdir, junit_shards, names, plain_refusal, table_parts, trace, trace_import, tree
from otel_support import MS, batch, jsonl, request, sid, span, tid, write
from poisson_trace import api
from setup_support import config_of

T0 = 1_780_000_000_000 * MS
OTEL = ("--episode-from", "trace", "--case-from", "attr:case.id")
STATUS = (*OTEL, "--outcome-from", "status")
VERDICTS = (*OTEL, "--outcome-from", "verdicts", "--verdicts", "v.csv")
SIGNALS = '\n[signals]\ncase_field = "case.id"\noutcome_field = "status"\n'
#: Each verb's command on the runs ``old`` and ``new``, and the same call through the API.
PAIRED: dict[str, tuple[list[str], str, dict[str, Any]]] = {
    "fix-check": (["fix-check", "old", "new", "--inputs", "all", "--max-mde", "0.9"], "fix_check", {"inputs": "all", "max_mde": 0.9}),
    "compare": (["compare", "old", "new", "--max-mde-hr", "2"], "compare", {"max_mde_hr": 2.0}),
    "changes": (["changes", "old", "new"], "changes", {}),
}
VERBS: dict[str, tuple[list[str], str, dict[str, Any]]] = {
    **PAIRED,
    "where": (["where", "old"], "where", {}),
}
REQUIRED = "the following arguments are required: "


def _folder(root: Path, name: str, failed: Sequence[int], versions: Sequence[str] = ("1.0",)) -> None:
    """Eight one-span conversations, those in ``failed`` ended in error, in turn of each version."""
    payloads = []
    for n in range(8):
        spans = [span(tid(n + 1), sid(n + 1, 1), "agent", T0 + n * MS, T0 + n * MS + 5,
                      attrs={"openinference.span.kind": "AGENT", "case.id": f"c{n}"}, status="error" if n in failed else "ok")]
        payloads.append(request(batch(spans, resource={"service.version": versions[n % len(versions)]})))
    write(root / name / "traces.jsonl", jsonl(*payloads))


@pytest.fixture
def here(tmp_path: Path) -> Any:
    """A folder with ``old`` and ``new``, whose spans all ended well or not, and a verdicts file that
    says otherwise; the current folder for the test."""
    _folder(tmp_path, "old", (0, 1, 2, 3, 4))
    _folder(tmp_path, "new", (0, 1))
    write(tmp_path / "v.csv", "case,outcome\n" + "".join(f"c{n},{'fail' if n % 2 else 'pass'}\n" for n in range(8)))
    with chdir(tmp_path):
        yield tmp_path


def _call(verb: str, runs: Sequence[Any], **flags: Any) -> Any:
    _, function, own = VERBS[verb]
    return getattr(api, function)(None, *runs, event=["missed"], **own, **flags)


def _runs(verb: str) -> list[str]:
    return ["old"] if verb == "where" else ["old", "new"]


# ---------- --verdicts ----------


def _counts(doc: dict[str, Any]) -> dict[str, Any]:
    """What a verb counted: its JSON but for how its runs were read and reached."""
    return {k: doc[k] for k in ("verdict", "sentence", "rows", "comparison", "per_cause", "steps", "causes", "test", "difference", "changed", "inputs") if k in doc}


@pytest.mark.parametrize("verb", list(PAIRED))
def test_verdicts_say_the_outcomes_of_folders_as_of_their_imports(here: Path, verb: str) -> None:
    command = PAIRED[verb][0]
    read = run_cli([*command, "--event", "missed", *VERDICTS, "--json"])
    assert read.code in (0, 4), read.text
    for name in ("old", "new"):
        made = trace_import("otel", name, "--store", "st", *VERDICTS)
        assert made.code == 0, made.text
    imported = run_cli([*command, "--store", "st", "--event", "missed", "--json"])
    assert read.code == imported.code
    assert _counts(read.json()) == _counts(imported.json())
    # the verdicts, not the spans' status
    status = run_cli([*command, "--event", "missed", *STATUS, "--json"])
    assert _counts(status.json()) != _counts(read.json())


@pytest.mark.parametrize("verb", list(PAIRED))
def test_the_command_printed_next_carries_the_verdicts_file(here: Path, verb: str) -> None:
    ran = run_cli([*PAIRED[verb][0], "--event", "missed", *VERDICTS, "--json"])
    said = ran.json()["next"]
    if not said.startswith("poisson-trace "):
        assert verb == "fix-check" and "poisson-trace fix-check on the two new runs" in said
        return
    # the smallest drop that matters is the one flag a command leaves to its user
    own = ["--max-mde", "0.9"] if said.startswith("poisson-trace fix-check ") else []
    again = trace(*shlex.split(said)[1:], *own)
    assert again.code in (0, 4), (said, again.text)


@pytest.mark.parametrize("verb", list(PAIRED))
def test_the_api_takes_the_verdicts_too(here: Path, verb: str) -> None:
    command, function, own = PAIRED[verb]
    result = getattr(api, function)(None, "old", "new", event=["missed"], **own, episode_from="trace",
                                    case_from="attr:case.id", outcome_from="verdicts", verdicts="v.csv")
    printed = run_cli([*command, "--event", "missed", *VERDICTS, "--json"])
    assert result.to_json() == printed.out


@pytest.mark.parametrize("verb", list(PAIRED))
def test_with_no_verdicts_file_the_refusal_is_the_same(here: Path, verb: str) -> None:
    ran = run_cli([*PAIRED[verb][0], "--event", "missed", *OTEL, "--outcome-from", "verdicts"])
    assert ran.code == 2, ran.text
    assert "--outcome-from verdicts needs --verdicts FILE" in ran.err


# ---------- [signals] and the required flags ----------


@pytest.mark.parametrize("verb", list(VERBS))
def test_signals_stand_in_for_the_flags_left_out(here: Path, verb: str) -> None:
    write(here / "trace.toml", config_of("st", ("missed",), SIGNALS))
    command = VERBS[verb][0]
    given = run_cli([*command, *STATUS, "--json"])
    assert given.code in (0, 4), given.text
    filled = run_cli([*command, "--episode-from", "trace", "--json"])
    assert filled.code == given.code, filled.text
    assert _counts(filled.json()) == _counts(given.json())
    result = _call(verb, _runs(verb), config=api.load_config("trace.toml"), episode_from="trace")
    assert _counts(json.loads(result.to_json())) == _counts(given.json())


def test_a_flag_given_wins_over_signals(here: Path) -> None:
    write(here / "trace.toml", config_of("st", ("missed",), SIGNALS.replace('"status"', '"nothing.here"')))
    ran = run_cli(["where", "old", "--episode-from", "trace", "--outcome-from", "status", "--json"])
    assert ran.code == 0, ran.text


def test_a_command_printed_next_runs_with_the_config_it_was_read_with(here: Path) -> None:
    write(here / "conf" / "my.toml", config_of("../st", ("missed",), SIGNALS))
    ran = trace("where", "old", "--config", "conf/my.toml", "--episode-from", "trace", "--plain")
    assert ran.code == 0, ran.text
    command = shlex.split(ran.out.strip().splitlines()[-1].removeprefix("next: "))
    assert command[0] == "poisson-trace"
    again = trace(*[word if word != "NEW" else "new" for word in command[1:]])
    assert REQUIRED not in again.err, again.text


@pytest.mark.parametrize(("given", "missing"), [
    ((), "--episode-from, --case-from, --outcome-from"),
    (("--episode-from", "trace"), "--case-from, --outcome-from"),
    (("--case-from", "none", "--outcome-from", "status"), "--episode-from"),
])
@pytest.mark.parametrize("verb", list(VERBS))
def test_a_required_flag_nothing_gives_is_named(here: Path, verb: str, given: tuple[str, ...], missing: str) -> None:
    ran = run_cli([*VERBS[verb][0], "--event", "missed", *given])
    assert ran.code == 2, ran.text
    assert ran.err.splitlines() == [f"error: {REQUIRED}{missing}", f"  next: poisson-trace {verb} --help"]
    flags = {given[i].removeprefix("--").replace("-", "_"): given[i + 1] for i in range(0, len(given), 2)}
    with pytest.raises(api.Refusal) as refused:
        _call(verb, _runs(verb), **flags)
    assert refused.value.exit_code == 2
    assert refused.value.message == f"{REQUIRED}{missing}"
    assert list(refused.value.next) == [f"poisson-trace {verb} --help"]


def test_signals_fill_what_they_can_and_the_rest_is_named(here: Path) -> None:
    write(here / "trace.toml", config_of("st", ("missed",), SIGNALS))
    ran = run_cli(["where", "old"])
    assert ran.code == 2, ran.text
    assert ran.err.splitlines()[0] == f"error: {REQUIRED}--episode-from"


def test_a_tables_stand_ins_are_filled_on_a_folder(tmp_path: Path) -> None:
    flags = dict(zip(FLAGS["table"][::2], FLAGS["table"][1::2], strict=True))
    failed = FLAGS["table"][4:]
    assert failed[::2] == ["--failed", "--failed"]
    for name, source in (("old", "humaneval-a.csv"), ("new", "humaneval-b.csv")):
        table_parts(tmp_path / name, TABLE / source)
    signals = (f'\n[signals]\ncase_field = "{flags["--case-column"]}"\n'
               f'outcome_field = "{flags["--outcome-column"]}"\n')
    write(tmp_path / "trace.toml", config_of("st", ("missed",), signals))
    with chdir(tmp_path):
        given = run_cli(["changes", "old", "new", *FLAGS["table"], "--json"])
        filled = run_cli(["changes", "old", "new", *failed, "--json"])
    assert given.code in (0, 4), given.text
    assert filled.code == given.code, filled.text
    assert _counts(filled.json()) == _counts(given.json())


def test_a_reader_with_no_required_flag_still_needs_none(tmp_path: Path) -> None:
    for name in ("humaneval-a", "humaneval-b"):
        junit_shards(tmp_path / name, JUNIT / f"{name}.xml")
    with chdir(tmp_path):
        ran = run_cli(["changes", "humaneval-a", "humaneval-b", "--event", "missed"])
    assert ran.code in (0, 4), ran.text


# ---------- two versions in one folder ----------


def _nexts(err: str) -> list[list[str]]:
    return [shlex.split(x.removeprefix("  next: ")) for x in err.splitlines() if x.startswith("  next: ")]


def _filled(words: Sequence[str], n: int, store: str | None = None) -> list[str]:
    """A printed command as its user runs it: its words in capitals filled in."""
    return [{"NAME": f"v{n}", "ROOT": store or "ROOT"}.get(w, w) for w in words[1:]]


def _runs_as_printed(err: str, store: str | None = None) -> None:
    nexts = _nexts(err)
    assert len(nexts) == 2, err
    for n, words in enumerate(nexts):
        assert "poisson-trace-" not in " ".join(words) and "None" not in words, words
        ran = trace(*_filled(words, n, store))
        assert ran.code == 0, (words, ran.text)
        assert "4 rows" in ran.out, ran.out


def test_the_commands_for_two_versions_run_from_a_folder(here: Path) -> None:
    _folder(here, "two", (0, 1, 2), ("1.0", "2.0"))
    before = tree(here)
    ran = run_cli(["where", "two", "--event", "missed", *STATUS])
    assert names(plain_refusal(ran), "1.0", "2.0")
    assert tree(here) == before
    for words in _nexts(ran.err):
        assert words[words.index("--store") + 1] == "ROOT"
    _runs_as_printed(ran.err, store="st")


def test_the_store_typed_is_the_one_the_commands_name(here: Path) -> None:
    _folder(here, "two", (0, 1, 2), ("1.0", "2.0"))
    assert trace_import("otel", "old", "--store", "mine", *STATUS).code == 0
    ran = run_cli(["where", "two", "--store", "mine", "--event", "missed", *STATUS])
    assert ran.code == 1, ran.text
    for words in _nexts(ran.err):
        assert words[words.index("--store") + 1] == "mine"
    _runs_as_printed(ran.err)


@pytest.mark.parametrize("named", [False, True])
def test_a_configs_store_is_left_to_the_config(here: Path, named: bool) -> None:
    _folder(here, "two", (0, 1, 2), ("1.0", "2.0"))
    where = "my.toml" if named else "trace.toml"
    write(here / where, config_of("st", ("missed",)))
    config = ["--config", where] if named else []
    ran = run_cli(["where", "two", *config, *STATUS])
    assert ran.code == 1, ran.text
    for words in _nexts(ran.err):
        assert "--store" not in words
        assert ("--config" in words) is named
    _runs_as_printed(ran.err)


def test_the_setup_checks_command_names_the_imports_store(here: Path) -> None:
    _folder(here, "two", (0, 1, 2), ("1.0", "2.0"))
    entry = ('\n[[import]]\nfile = "two"\ntool = "otel"\nname = "cand"\nepisode_from = "trace"\n'
             'case_from = "attr:case.id"\noutcome_from = "status"\n')
    write(here / "trace.toml", config_of("st", ("missed",), entry))
    ran = run_cli(["doctor", "--setup"])
    assert ran.code == 4, ran.text
    (command,) = [w for w in _nexts(ran.text) if w[:3] == ["poisson-trace", "import", "otel"]]
    assert command[command.index("--store") + 1] == "st"
    made = trace(*_filled(command, 0))
    assert made.code == 0, made.text


@pytest.mark.parametrize("imported", [False, True])
def test_the_commands_for_two_versions_carry_the_verdicts_file(here: Path, imported: bool) -> None:
    _folder(here, "two", (0, 1, 2), ("1.0", "2.0"))
    if imported:
        ran = run_cli(["import", "otel", "two", "--store", "st", "--run", "x", *VERDICTS])
    else:
        ran = run_cli(["changes", "two", "new", "--store", "st", "--event", "missed", *VERDICTS])
    assert ran.code == 1, ran.text
    _runs_as_printed(ran.err)


LONG = ("v" * 90, "w" * 90)


@pytest.mark.parametrize("versions", [LONG, ("1.0\nrc", "2.0\nrc")])
def test_a_version_printed_as_its_digest_is_selected_by_it(here: Path, versions: tuple[str, str]) -> None:
    _folder(here, "two", (0, 1, 2), versions)
    ran = run_cli(["import", "otel", "two", "--store", "st", "--run", "x", *STATUS])
    assert ran.code == 1, ran.text
    assert not any(v in ran.err for v in versions)
    assert all(w[w.index("--select") + 1].startswith("attr:service.version=sha256:") for w in _nexts(ran.err))
    _runs_as_printed(ran.err)
    assert not any(v.encode() in p.read_bytes() for v in versions for p in (here / "st").rglob("*") if p.is_file())


def test_a_digest_that_is_no_values_still_selects_nothing(here: Path) -> None:
    _folder(here, "two", (0, 1, 2), LONG)
    ran = run_cli(["import", "otel", "two", "--store", "st", "--run", "x", *STATUS, "--select", "attr:service.version=sha256:" + "0" * 16])
    assert ran.code == 1 and "--select keeps none of the 8 read" in ran.err, ran.text


# ---------- what is written ----------


def test_a_folder_read_removes_the_store_it_makes(here: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The page says where the store of a folder read is made, and that it is removed."""
    import tempfile

    scratch = here / "scratch"
    scratch.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(scratch))
    made: list[str] = []
    real = tempfile.mkdtemp

    def noted(*args: Any, **kw: Any) -> str:
        made.append(real(*args, **kw))
        return made[-1]

    monkeypatch.setattr(tempfile, "mkdtemp", noted)
    before = tree(here)
    _call("where", ["old"], episode_from="trace", case_from="attr:case.id", outcome_from="status")
    assert made and all(os.path.dirname(m) == str(scratch) for m in made)
    assert tree(here) == before and not list(scratch.iterdir())
    page = " ".join((Path(__file__).resolve().parent.parent / "docs" / "python.md").read_text(encoding="utf-8").split())
    assert "the system's temporary folder" in page and "Trace removes it before the call returns" in page
