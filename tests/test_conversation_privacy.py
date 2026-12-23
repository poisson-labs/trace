"""What ``poisson-trace conversation`` prints of a conversation's text, and what it never prints,
writes, opens or starts.

- CV.23: standard output holds the asked conversation's turn and tool markers and no other
  marker: no system instruction, reply, reasoning, tool-role message, retrieved document,
  explanation, status or exception message, stack trace, resource or scope attribute, id, user id,
  unnamed attribute, header value, other conversation's text, simulated customer's prompt, or
  simulated customer's tool call.
- CV.24: on success standard error is empty; on every refusal standard output is empty and
  standard error is the refusal's own words; no line holds a marker or the conversation's id.
- CV.25: without ``--with-text`` on the line it refuses before any file is opened, the config
  included, whatever the environment or the config says.
- CV.26: check 1, the disk is unchanged (every file's bytes, size, mode and time; every folder's
  entries and time; the homes and temporary folders pointed inside), on a full document, every
  refusal, and the unexpected-failure and Ctrl-C paths.
- CV.27: check 2, every folder and file read-only gives the same exit code and bytes, and nothing
  is tried.
- CV.28: check 3, the audit hook: no open for writing, no read of a file not given, no event of
  the denied families; and with Prove's store, sockets, child processes and ``os.system`` made to
  raise, the same bytes.
- CV.29, CV.30: an unexpected failure prints the class alone and writes nothing; ``--debug`` is
  not an option; Ctrl-C prints the stop document.
- CV.47: a folder makes no Prove store; a folder holding a Prove run is refused.
- CV.48: a reader's refusal that would name the run id is the command's own line; two versions
  and a score that is no number are no refusal here.
- CV.50: check 4, the system calls under ``strace -f`` on Linux.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from conversation_support import (
    EXTRA_FORMS,
    HOMES,
    LS,
    LS_DEFAULT,
    OTEL_DEFAULT,
    R_COLLECTOR,
    STOPPED,
    UNEXPECTED,
    assert_refused,
    Capture,
    Planted,
    RefusalCase,
    argv_of,
    audit_failures,
    audited,
    clean_env,
    conversation,
    conversations_of,
    document,
    markers_in,
    mk,
    opened,
    p_ls,
    p_otel,
    p_refuse,
    printed,
    read_only,
    refusal,
    refusal_cases,
    run_case,
    snapshot,
    strace_failures,
)

MAKERS = {"P-otel": p_otel, "P-ls": p_ls}


# ---------- CV.23 ----------


@pytest.mark.parametrize("which", list(MAKERS))
def test_cv_23_only_the_asked_conversation_s_text_is_printed(tmp_path: Path, which: str) -> None:
    p: Planted = MAKERS[which](tmp_path)
    for cid, planted in p.conversations.items():
        ran = conversation(tmp_path, *p.argv(cid))
        document(ran)
        for marker in planted.shown:
            assert marker in ran.out, (cid, marker)
        others = p.markers - planted.shown
        leaked = sorted(m for m in others if m in ran.out)
        assert leaked == [], (cid, leaked)
        for other in p.conversations:
            if other != cid:
                assert other not in ran.out, (cid, other)
        assert markers_in(ran.out) <= planted.shown, sorted(markers_in(ran.out) - planted.shown)


def test_cv_23_the_simulated_customer_s_prompt_and_tool_call_are_not_printed(tmp_path: Path) -> None:
    p = p_otel(tmp_path)
    ran = conversation(tmp_path, *p.argv("conv-a"))
    document(ran)
    for marker in (mk("a", "simprompt"), mk("a", "simarg"), mk("a", "simres"), mk("a", "status"),
                   mk("a", "guard")):
        assert marker not in ran.out, marker
    c = conversation(tmp_path, *p.argv("conv-c"))
    assert mk("c", "simprompt") not in c.out


# ---------- CV.24 ----------


@pytest.mark.parametrize("which", list(MAKERS))
def test_cv_24_success_writes_nothing_on_standard_error(tmp_path: Path, which: str) -> None:
    p = MAKERS[which](tmp_path)
    for cid in p.conversations:
        assert conversation(tmp_path, *p.argv(cid)).err == ""


CASE_ROWS = [(n, r) for n, r in (
    ("readers with a reader", 1), ("no json", 2), ("no reader", 3), ("a reader of results", 4), ("store", 5),
    ("conversation with no word after it", 6), ("no with-text", 7), ("a declaration missing", 8),
    ("an option it does not have", 8), ("config not read", 8), ("an address", 9), ("prove absent", 10),
    ("a file not there", 11), ("the page's csv", 12), ("reader: ls-twice", 13), ("reader: not-export", 13),
    ("no such conversation", 14))]


def _case(tmp_path: Path, name: str) -> RefusalCase:
    return {c.name: c for c in refusal_cases(tmp_path)}[name]


@pytest.mark.parametrize("name,row", CASE_ROWS, ids=[n for n, _r in CASE_ROWS])
def test_cv_24_a_refusal_says_its_own_words_and_nothing_from_the_files(tmp_path: Path, name: str, row: int) -> None:
    case = _case(tmp_path, name)
    code, out, err = run_case(case)
    assert_refused(case, code, out, err)
    leaked = sorted(s for s in case.secrets if s in err)
    assert leaked == [], leaked


# ---------- CV.25 ----------


@pytest.mark.parametrize("which", list(MAKERS))
@pytest.mark.parametrize("asked", ["line", "environment", "config"])
def test_cv_25_with_text_is_read_from_the_line_alone(tmp_path: Path, which: str, asked: str) -> None:
    p = MAKERS[which](tmp_path / "files")
    here = tmp_path / "here"
    here.mkdir()
    toml = here / "trace.toml"
    toml.write_text('[signals]\nwith_text = true\n' if asked == "config" else "[signals]\n", encoding="utf-8")
    env = clean_env(POISSON_TRACE_WITH_TEXT="1") if asked == "environment" else clean_env()
    cid = next(iter(p.conversations))
    argv = [w for w in p.argv(cid) if w != "--with-text"]
    run = audited(argv, cwd=here, env=env)
    assert (run.code, run.out, run.err.decode()) == (1, b"", refusal(7))
    for f in p.files:
        assert not opened(run, f), f
    assert not opened(run, toml)


# ---------- check 1, 2 and 3 on one parent folder ----------


def _parent(tmp_path: Path) -> tuple[Path, dict[str, str]]:
    parent = tmp_path / "parent"
    parent.mkdir()
    env = clean_env()
    for name in HOMES:
        folder = parent / name.lower()
        folder.mkdir()
        env[name] = str(folder)
    return parent, env


def _full_documents(parent: Path) -> list[tuple[list[str], list[Path]]]:
    out = []
    for maker in (p_otel, p_ls):
        p = maker(parent / maker.__name__)
        for cid in p.conversations:
            out.append((p.argv(cid), list(p.files)))
    return out


def _extra_documents(parent: Path) -> list[tuple[list[str], list[Path]]]:
    out = []
    for form in EXTRA_FORMS:
        target = parent / R_COLLECTOR[form].name
        shutil.copy2(R_COLLECTOR[form], target)
        capture = Capture(form, "otel", (target,), (*OTEL_DEFAULT, "--select", "attr:service.version=1.1.0"))
        out.append((argv_of(capture, conversations_of(capture)[0].id), [target]))
    return out


def _cwd(parent: Path) -> Path:
    cwd = parent / "cwd"
    cwd.mkdir(exist_ok=True)
    return cwd


@pytest.mark.parametrize("extra", [False, True], ids=["documents", "zstandard and protobuf"])
def test_cv_26_the_disk_is_unchanged_by_a_full_document(tmp_path: Path, extra: bool) -> None:
    parent, env = _parent(tmp_path)
    runs = _extra_documents(parent) if extra else _full_documents(parent)
    cwd = _cwd(parent)
    before = snapshot(parent)
    for argv, _files in runs:
        run = audited(argv, cwd=cwd, env=env)
        assert run.code == 0, run.err
    assert snapshot(parent) == before


REFUSAL_NAMES = [n for n, _r in CASE_ROWS] + ["readers with a file", "run", "conversation left out",
                                              "a folder with other files", "prove too old", "reader: empty-folder",
                                              "reader: prove-folder", "reader: select keeps none", "reader: no-key"]


@pytest.mark.parametrize("name", REFUSAL_NAMES)
def test_cv_26_the_disk_is_unchanged_by_a_refusal(tmp_path: Path, name: str) -> None:
    parent, env = _parent(tmp_path)
    case = _case(parent / "traces", name)
    before = snapshot(parent)
    run = audited(case.argv, cwd=case.cwd, env=env, prove=case.prove)
    assert_refused(case, run.code, run.out.decode(), run.err.decode())
    assert snapshot(parent) == before


@pytest.mark.parametrize("fail_with,code", [("error", 3), ("interrupt", 130)])
def test_cv_26_the_disk_is_unchanged_by_a_failure_or_ctrl_c(tmp_path: Path, fail_with: str, code: int) -> None:
    parent, env = _parent(tmp_path)
    p = p_otel(parent / "p")
    cwd = _cwd(parent)
    before = snapshot(parent)
    run = audited(p.argv("conv-a"), cwd=cwd, env=env, fail_on=p.files[0], fail_with=fail_with,
                  marker=mk("planted", "failure"))
    assert run.code == code, run.err
    assert snapshot(parent) == before


@pytest.mark.parametrize("which", list(MAKERS))
def test_cv_27_read_only_gives_the_same_bytes_and_nothing_is_tried(tmp_path: Path, which: str) -> None:
    parent, env = _parent(tmp_path)
    p = MAKERS[which](parent / "files")
    cwd = _cwd(parent)
    for cid in p.conversations:
        free = audited(p.argv(cid), cwd=cwd, env=env)
        with read_only(parent):
            locked = audited(p.argv(cid), cwd=cwd, env=env)
        assert (locked.code, locked.out) == (free.code, free.out), locked.err
        assert free.code == 0, free.err
        assert audit_failures(locked, given=p.files) == []


def _check_3(argv: list[str], cwd: Path, env: dict[str, str], given: list[Path], prove: str = "present",
             config: Path | None = None, code: int | None = 0) -> None:
    plain = audited(argv, cwd=cwd, env=env, prove=prove)
    if code is not None:
        assert plain.code == code, plain.err
    assert audit_failures(plain, given=given, config=config) == []
    patched = audited(argv, cwd=cwd, env=env, prove=prove, patch=True)
    assert (patched.code, patched.out) == (plain.code, plain.out), patched.err
    assert audit_failures(patched, given=given, config=config) == []


@pytest.mark.parametrize("extra", [False, True], ids=["documents", "zstandard and protobuf"])
def test_cv_28_nothing_is_tried_on_a_full_document(tmp_path: Path, extra: bool) -> None:
    parent, env = _parent(tmp_path)
    runs = _extra_documents(parent) if extra else _full_documents(parent)
    for argv, files in runs:
        _check_3(argv, _cwd(parent), env, files)
        run = audited(argv, cwd=_cwd(parent), env=env)
        assert run.code == 0, run.err


@pytest.mark.parametrize("name", REFUSAL_NAMES)
def test_cv_28_nothing_is_tried_on_a_refusal(tmp_path: Path, name: str) -> None:
    parent, env = _parent(tmp_path)
    case = _case(parent / "traces", name)
    _check_3(case.argv, case.cwd, env, case.given, prove=case.prove, config=case.config, code=None)
    run = audited(case.argv, cwd=case.cwd, env=env, prove=case.prove)
    assert_refused(case, run.code, run.out.decode(), run.err.decode())


@pytest.mark.parametrize("fail_with", ["error", "interrupt"])
def test_cv_28_nothing_is_tried_on_a_failure_or_ctrl_c(tmp_path: Path, fail_with: str) -> None:
    parent, env = _parent(tmp_path)
    p = p_otel(parent / "p")
    run = audited(p.argv("conv-a"), cwd=_cwd(parent), env=env, fail_on=p.files[0], fail_with=fail_with)
    assert run.code == (3 if fail_with == "error" else 130), run.err
    assert audit_failures(run, given=p.files) == []


FOLDERS = {"collector/rotated": ("otel", R_COLLECTOR["rotated"], OTEL_DEFAULT),
           "cli/baseline-traces": ("langsmith", LS / "cli" / "baseline-traces", LS_DEFAULT)}


@pytest.mark.parametrize("name", list(FOLDERS))
def test_cv_28_nothing_is_tried_on_a_folder(tmp_path: Path, name: str) -> None:
    parent, env = _parent(tmp_path)
    reader, folder, decl = FOLDERS[name]
    target = parent / folder.name
    shutil.copytree(folder, target)
    capture = Capture(name, reader, (target,), decl)
    argv = argv_of(capture, conversations_of(capture)[0].id)
    _check_3(argv, _cwd(parent), env, [target])


def test_cv_28_the_failing_conditions_fail() -> None:
    """The three conditions, each on events as the runner writes them."""
    from conversation_support import Audited

    start = {"event": "start", "path": [], "prefixes": [sys.prefix]}
    write = Audited(0, b"", b"", [start, {"event": "open", "args": ["/tmp/x", "w", 0], "cwd": "/"}])
    flag = Audited(0, b"", b"", [start, {"event": "open", "args": ["/tmp/x", None, os.O_WRONLY | os.O_CREAT],
                                         "cwd": "/"}])
    read = Audited(0, b"", b"", [start, {"event": "open", "args": ["/etc/hosts", "r", 0], "cwd": "/"}])
    lookup = Audited(0, b"", b"", [start, {"event": "socket.getaddrinfo", "args": ["example.com"], "cwd": "/"}])
    child = Audited(0, b"", b"", [start, {"event": "os.posix_spawn", "args": ["/bin/sh"], "cwd": "/"}])
    for run in (write, flag, read, lookup, child):
        assert audit_failures(run) != []
    assert audit_failures(read, given=[Path("/etc/hosts")]) == []


# ---------- CV.29, CV.30 ----------


def test_cv_29_an_unexpected_failure_prints_its_class_alone(tmp_path: Path) -> None:
    parent, env = _parent(tmp_path)
    p = p_otel(parent / "p")
    marker = mk("planted", "failure")
    run = audited(p.argv("conv-a"), cwd=_cwd(parent), env=env, fail_on=p.files[0], fail_with="error", marker=marker)
    assert run.code == 3
    assert run.out == b""
    assert run.err.decode() == UNEXPECTED.format(cls="PlantedReadFailure") + "\n"
    assert marker.encode() not in run.out + run.err
    for home in ("xdg_cache_home", "home"):
        assert not [q for q in (parent / home).rglob("*") if q.is_file()], home


def test_cv_29_debug_is_not_an_option(tmp_path: Path) -> None:
    p = p_otel(tmp_path)
    ran = conversation(tmp_path, *p.argv("conv-a", "--debug"))
    assert ran.code == 2 and ran.out == ""
    assert "unrecognized arguments: --debug" in ran.err


def test_cv_30_ctrl_c_prints_the_stop_document(tmp_path: Path) -> None:
    parent, env = _parent(tmp_path)
    p = p_otel(parent / "p")
    run = audited(p.argv("conv-a"), cwd=_cwd(parent), env=env, fail_on=p.files[0], fail_with="interrupt")
    assert run.code == 130
    assert run.out.decode() == printed(STOPPED)
    assert not markers_in(run.out.decode() + run.err.decode())


# ---------- CV.47 ----------


def _folder_capture(name: str) -> Capture:
    reader, folder, decl = FOLDERS[name]
    return Capture(name, reader, (folder,), decl)


@pytest.mark.parametrize("name", list(FOLDERS))
def test_cv_47_a_folder_makes_no_prove_store(tmp_path: Path, name: str, monkeypatch: Any) -> None:
    capture = _folder_capture(name)
    argv = argv_of(capture, conversations_of(capture)[0].id)
    plain = conversation(tmp_path, *argv)
    assert plain.code == 0, plain.err
    from poisson_prove import store

    def refuse(*_a: Any, **_k: Any) -> None:
        raise RuntimeError("a Store was made")

    monkeypatch.setattr(store.Store, "__init__", refuse)
    assert conversation(tmp_path, *argv).out == plain.out


@pytest.mark.parametrize("case", ["empty-folder", "prove-folder"])
def test_cv_47_planted_folders_are_refused_without_a_store(tmp_path: Path, case: str, monkeypatch: Any) -> None:
    r = p_refuse(tmp_path / case, case)
    plain = conversation(tmp_path, *r.argv())
    from poisson_prove import store

    def refuse(*_a: Any, **_k: Any) -> None:
        raise RuntimeError("a Store was made")

    monkeypatch.setattr(store.Store, "__init__", refuse)
    patched = conversation(tmp_path, *r.argv())
    assert (plain.code, plain.out, plain.err) == (1, "", refusal(13, reader="otel"))
    assert (patched.code, patched.out, patched.err) == (plain.code, plain.out, plain.err)


# ---------- CV.48 ----------


def test_cv_48_the_run_given_twice_is_the_command_s_own_line(tmp_path: Path) -> None:
    r = p_refuse(tmp_path, "ls-twice")
    ran = conversation(tmp_path, *r.argv())
    assert (ran.code, ran.out, ran.err) == (1, "", refusal(13, reader="langsmith"))
    assert r.id not in ran.err


@pytest.mark.parametrize("case", ["two-versions", "cut-not-number"])
def test_cv_48_two_versions_and_a_score_that_is_no_number_are_no_refusal(tmp_path: Path, case: str) -> None:
    r = p_refuse(tmp_path, case)
    ran = conversation(tmp_path, *r.argv())
    assert ran.code == 0 and ran.err == ""
    assert not markers_in(ran.err)
    assert document(ran)["turns"] == r.turns


# ---------- CV.50 ----------


def _strace() -> str:
    found = shutil.which("strace")
    if found is None:
        if sys.platform.startswith("linux") and os.environ.get("GITHUB_ACTIONS") == "true":
            pytest.fail("strace is not installed on GitHub's Linux lane, which must run the system-call check")
        pytest.skip("strace is not installed here (the system-call check runs on GitHub's Linux lane)")
    return found


def _traced(strace: str, argv: list[str], cwd: Path, tmp_path: Path) -> tuple[int, bytes, str]:
    log = tmp_path / "strace.log"
    body = "import sys\nfrom poisson_trace.cli import main\nsys.exit(main(sys.argv[1:]))\n"
    proc = subprocess.run([strace, "-f", "-qq", "-o", str(log), "-e",
                           "trace=file,network,process,ftruncate,fchmod,fchown", sys.executable, "-c", body,
                           "conversation", *argv], cwd=cwd, env=clean_env(), capture_output=True, timeout=600)
    return proc.returncode, proc.stdout, log.read_text(encoding="utf-8", errors="replace")


@pytest.mark.parametrize("which", list(MAKERS))
def test_cv_50_the_system_calls_hold_no_write_socket_or_child(tmp_path: Path, which: str) -> None:
    strace = _strace()
    p = MAKERS[which](tmp_path / "files")
    for cid in p.conversations:
        code, out, log = _traced(strace, p.argv(cid), tmp_path, tmp_path)
        assert code == 0
        assert strace_failures(log) == []


def test_cv_50_the_zstandard_and_protobuf_forms(tmp_path: Path) -> None:
    strace = _strace()
    for argv, _files in _extra_documents(tmp_path):
        code, _out, log = _traced(strace, argv, tmp_path, tmp_path)
        assert code == 0
        assert strace_failures(log) == []


def test_cv_50_the_failing_conditions_fail() -> None:
    log = "\n".join([
        '100 execve("/usr/bin/python3", ["python3"], 0x0) = 0',
        '100 openat(AT_FDCWD, "/tmp/x", O_WRONLY|O_CREAT|O_TRUNC, 0644) = 3',
        '100 mkdir("/tmp/d", 0777) = 0',
        '100 socket(AF_INET, SOCK_STREAM, IPPROTO_TCP) = 4',
        '100 execve("/bin/sh", ["sh"], 0x0) = 0',
        '100 clone(child_stack=NULL, flags=CLONE_CHILD_CLEARTID|SIGCHLD) = 101',
        '100 openat(AT_FDCWD, "/tmp/y", O_RDONLY|O_CLOEXEC) = 5',
        '100 clone3({flags=CLONE_VM|CLONE_THREAD|CLONE_SIGHAND}, 88) = 102',
    ])
    found = strace_failures(log)
    assert len(found) == 5, found
