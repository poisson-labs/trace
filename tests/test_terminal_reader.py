"""How the terminal tests read a command back: the two readers they run it through,
``terminal_support.run`` and ``app_support.run_pty``, held to one rule.

**The rule.** The reader keeps its own copy of each terminal's far end (the end the child is
given) open from the start until the child has exited. While the child runs, it waits on every
stream with a short ``select`` and reads what is ready; a quiet ``select`` ends nothing. Once the
child has exited, it reads each terminal until a read would block, closes its copies of the far
ends, then reads every terminal and pipe to its end: a terminal ends at ``b""`` or at ``EIO``, a
pipe at ``b""``, and any other ``OSError`` is raised. One deadline covers the whole run. Past it
the child's whole process group is killed and the reader raises ``AssertionError`` saying
``timed out after <timeout> s``, with the command's arguments, the name of every stream that had
not ended, each terminal's screen as the emulator shows it, and what each pipe had given.

**Why.** On macOS the last close of a pseudo-terminal's far end waits about 0.6 s for output not
yet read, then throws it away, and the near end reads as ended. A reader that closes its own copy
at once leaves the child's exit as that last close, so a reader held back on a loaded machine
loses the tail of what the child wrote last. On Linux nothing is thrown away, but a terminal's
last bytes can still be on their way after the child has gone, so a reader that stops on a quiet
``select`` once the child has exited can lose them.

**How each case is made to happen.** Nothing here depends on timing luck, and no sleep decides a
pass or a failure. The child is a few lines of Python: ``run``'s ``prelude``, or a stand-in
``poisson_trace`` package put first on ``run_pty``'s ``python_path``. It and the test wait on
each other through files. Inside this process the test wraps ``os.openpty``, ``os.read``,
``os.close``, ``select.select`` and ``subprocess.Popen`` (``monkeypatch``), each acting only on
the terminals and pipes of the run under test, so the reader can be held back until the child has
exited, shown a quiet ``select``, or given an error.

**The streams' names**, as the readers name them: ``run``'s terminals ``out`` and ``err``, its
pipes ``out-pipe`` and ``err-pipe``; ``run_pty``'s terminals ``main``, ``input`` and ``errors``,
its pipes ``out-pipe`` and ``err-pipe``. A timeout's message names the streams that had not ended
as ``not ended: <name>, <name>``, those and no others, in any order.
"""

from __future__ import annotations

import dataclasses
import errno
import inspect
import os
import re
import select
import signal
import subprocess
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest

import app_support
import terminal_support

READERS = ("run", "run_pty")

#: The arguments every run is given; the child ignores them, and a timeout must show them.
ARGV = ("first-word", "second-word")

#: How long the test waits for an event the run under test must bring (the child's exit, its
#: process group gone). Reached only when the reader is broken.
PATIENCE = 60.0


def _lines(tag: str, count: int, end: str) -> str:
    """``count`` lines of 64 bytes each, the last one holding ``end``."""
    out = [f"{tag} {i:05d} ".ljust(63, ".") + "\n" for i in range(count - 1)]
    return "".join(out) + end.ljust(63, ".") + "\n"


#: 64 KiB, then a tail of 512 bytes: the tail fits in the terminal's output queue on macOS (about
#: 1,024 characters, each line feed with its carriage return), so writing it never blocks.
BODY = _lines("body", 1024, "body-end")
TAIL = _lines("tail", 8, "tail-end")
#: 4 KiB in all, read in two parts: 3.5 KiB, then a tail of 512 bytes.
SHORT_BODY = _lines("body", 56, "body-end")
FOUR_KIB = SHORT_BODY + TAIL


def _line_read(end: str) -> re.Pattern[bytes]:
    """The whole line holding ``end``, as a terminal gives it back (one or more ``\\r`` before
    its line feed)."""
    return re.compile(re.escape(end.encode()) + rb"\.*\r+\n")


# ---------- the wrappers ----------


class Watch:
    """What the wrapped calls saw during one reader's run, and what the test has them do."""

    def __init__(self) -> None:
        #: (controller, far end, the far end's device) of every terminal opened.
        self.terminals: list[tuple[int, int, int]] = []
        self.procs: list[subprocess.Popen[bytes]] = []
        #: The far end the child was given as stdout.
        self.stdout_far: int | None = None
        #: Called before a ``select`` on the run's streams; what it returns, unless None, is the
        #: answer, and the real ``select`` is not called.
        self.on_select: Callable[[], tuple[list[int], list[int], list[int]] | None] | None = None
        #: Called before a read of the run's streams (may raise), and after it with the bytes.
        self.before_read: Callable[[int], None] | None = None
        self.after_read: Callable[[int, bytes], None] | None = None
        #: Called before a far end is closed, with whether the child had exited.
        self.closes: list[tuple[int, bool]] = []
        #: A copy of stdout's far end the test holds itself, when asked to.
        self.hold_stdout = False
        self.held: int | None = None
        #: Processes the child started that the test must not leave behind.
        self.strays: list[int] = []

    @property
    def proc(self) -> subprocess.Popen[bytes]:
        assert len(self.procs) == 1, f"the reader started {len(self.procs)} processes"
        return self.procs[0]

    def controllers(self) -> set[int]:
        return {c for c, _, _ in self.terminals}

    def far_ends(self) -> set[int]:
        return {f for _, f, _ in self.terminals}

    def stdout_controller(self) -> int:
        found = [c for c, f, _ in self.terminals if f == self.stdout_far]
        assert len(found) == 1, "stdout is not on a terminal"
        return found[0]

    def pipes(self) -> set[int]:
        out = set()
        for p in self.procs:
            for stream in (p.stdout, p.stderr):
                if stream is not None and not stream.closed:
                    out.add(stream.fileno())
        return out

    def ours(self, fds: Any) -> bool:
        wanted = self.controllers() | self.pipes()
        try:
            return any((fd if isinstance(fd, int) else fd.fileno()) in wanted for fd in fds)
        except (TypeError, AttributeError, ValueError):
            return False

    def exited(self) -> bool:
        return bool(self.procs) and self.proc.poll() is not None

    def wait_exit(self) -> None:
        """Wait until the child has exited (an event, not a length of time)."""
        stop = time.monotonic() + PATIENCE
        while not self.exited():
            assert time.monotonic() < stop, "the child did not exit"
            time.sleep(0.002)

    def let_go(self) -> None:
        if self.held is not None:
            os.close(self.held)
            self.held = None


@pytest.fixture
def watch(monkeypatch: pytest.MonkeyPatch) -> Iterator[Watch]:
    w = Watch()
    real_openpty, real_select, real_read, real_close = os.openpty, select.select, os.read, os.close
    real_popen = subprocess.Popen

    def openpty() -> tuple[int, int]:
        controller, far = real_openpty()
        w.terminals.append((controller, far, os.fstat(far).st_rdev))
        return controller, far

    class Started(real_popen):  # type: ignore[valid-type,misc]
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            super().__init__(*args, **kwargs)
            w.procs.append(self)
            out = kwargs.get("stdout")
            if isinstance(out, int) and out in w.far_ends():
                w.stdout_far = out
                if w.hold_stdout:
                    w.held = os.dup(out)

    def select_(rlist: Any, wlist: Any, xlist: Any, *timeout: Any) -> Any:
        if w.on_select is not None and w.ours(rlist):
            answer = w.on_select()
            if answer is not None:
                return answer
        return real_select(rlist, wlist, xlist, *timeout)

    def read(fd: int, n: int) -> bytes:
        mine = fd in w.controllers() or fd in w.pipes()
        if mine and w.before_read is not None:
            w.before_read(fd)
        chunk = real_read(fd, n)
        if mine and w.after_read is not None:
            w.after_read(fd, chunk)
        return chunk

    closed: set[int] = set()

    def close(fd: int) -> None:
        if fd in w.far_ends() and fd not in closed:
            closed.add(fd)
            w.closes.append((fd, w.exited()))
        real_close(fd)

    monkeypatch.setattr(os, "openpty", openpty)
    monkeypatch.setattr(os, "read", read)
    monkeypatch.setattr(os, "close", close)
    monkeypatch.setattr(select, "select", select_)
    monkeypatch.setattr(subprocess, "Popen", Started)
    try:
        yield w
    finally:
        monkeypatch.undo()
        w.let_go()
        for p in w.procs:
            if p.poll() is None:
                os.killpg(p.pid, signal.SIGKILL)
                p.wait()
            for pid in w.strays:
                try:
                    if os.getpgid(pid) == p.pid:
                        os.kill(pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass


# ---------- the child, and a run through either reader ----------

CHILD = """\
import os, sys, time
def put(data, fd=1):
    data = data.encode() if isinstance(data, str) else data
    while data:
        data = data[os.write(fd, data):]
def wait_for(path):
    while not os.path.exists(path):
        time.sleep(0.002)
"""


def through(reader: str, tmp: Path, child: str, **how: Any) -> Any:
    """``child`` (Python, run after ``CHILD``; the child then exits 0) run by ``reader``."""
    home = tmp / "home"
    home.mkdir(exist_ok=True)
    source = CHILD + child + "\nos._exit(0)\n"
    if reader == "run":
        return terminal_support.run(list(ARGV), cwd=tmp, home=home, prelude=source, **how)
    package = tmp / "stand-in" / "poisson_trace"
    package.mkdir(parents=True, exist_ok=True)
    (package / "__init__.py").write_text("", encoding="utf-8")
    (package / "__main__.py").write_text(source, encoding="utf-8")
    return app_support.run_pty(list(ARGV), home=home, cwd=tmp, python_path=[package.parent], **how)


def lines(out: str) -> str:
    """What a reader returned, with any run of ``\\r`` before a line feed read as a line feed.
    On macOS, when the ``\\r`` the terminal adds before a line feed takes the last slot of its
    output queue, the kernel writes it twice; ``run`` folds that away itself and ``run_pty`` does
    not, so a long output read through ``run_pty`` carries a stray ``\\r`` now and then."""
    return re.sub(r"\r+\n", "\n", out)


def short(error: BaseException) -> str:
    """An error's message with its runs of blanks (a screen's empty cells) squeezed."""
    return re.sub(r"\s{3,}", " ", str(error))[:2000]


def differs(got: str, want: str) -> str:
    """Where ``got`` first parts from ``want``, in a few lines."""
    at = next((i for i, (a, b) in enumerate(zip(got, want, strict=False)) if a != b), min(len(got), len(want)))
    return (f"{len(got)} characters read of {len(want)} written; first difference at {at}: "
            f"read {got[at:at + 70]!r}, written {want[at:at + 70]!r}")


def chain(error: BaseException) -> Iterator[BaseException]:
    seen: set[int] = set()
    e: BaseException | None = error
    while e is not None and id(e) not in seen:
        seen.add(id(e))
        yield e
        e = e.__cause__ or e.__context__


def group_gone(pgid: int) -> bool:
    """Whether no process of the group is left, waiting for a killed one to be reaped.

    macOS can refuse the probe with ``PermissionError`` while the group's last process is being
    reaped by a parent other than this one. That says neither that the group is gone nor that it
    lives, so the probe is asked again until the group is gone or the time is up."""
    stop = time.monotonic() + 10
    while True:
        try:
            os.killpg(pgid, 0)
        except ProcessLookupError:
            return True
        except PermissionError:
            pass
        if time.monotonic() > stop:
            return False
        time.sleep(0.01)


class _Probe:
    """``os.killpg`` and the clock as ``group_gone`` sees them: each probe gives the next answer
    (an exception to raise, or ``None`` for a group that is there), and each sleep moves the
    clock on by what was asked."""

    def __init__(self, answers: list[BaseException | None]) -> None:
        self.answers, self.asked, self.now = list(answers), 0, 0.0

    def killpg(self, pgid: int, sig: int) -> None:
        assert (pgid, sig) == (4242, 0), (pgid, sig)
        answer = self.answers[min(self.asked, len(self.answers) - 1)]
        self.asked += 1
        if answer is not None:
            raise answer

    def monotonic(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now += seconds


def _probed(monkeypatch: pytest.MonkeyPatch, answers: list[BaseException | None]) -> tuple[bool, _Probe]:
    probe = _Probe(answers)
    monkeypatch.setattr(os, "killpg", probe.killpg)
    monkeypatch.setattr(time, "monotonic", probe.monotonic)
    monkeypatch.setattr(time, "sleep", probe.sleep)
    gone = group_gone(4242)
    monkeypatch.undo()
    return gone, probe


def test_group_gone_asks_again_when_the_probe_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    """A group whose probe is refused (``EPERM``, as macOS answers while the last process is
    reaped) and then is gone counts as gone, and the refusal is not raised."""
    refused = PermissionError(errno.EPERM, os.strerror(errno.EPERM))
    gone, probe = _probed(monkeypatch, [refused, refused, refused, ProcessLookupError(errno.ESRCH, os.strerror(errno.ESRCH))])
    assert gone and probe.asked == 4, probe.asked


@pytest.mark.parametrize("answer", ["there", "refused"])
def test_group_gone_never_counts_a_group_it_cannot_see_gone(monkeypatch: pytest.MonkeyPatch, answer: str) -> None:
    """A group that answers the probe for ten seconds, or whose probe is refused for ten
    seconds, is not gone: the helper says so when the time is up."""
    held: BaseException | None = None if answer == "there" else PermissionError(errno.EPERM, os.strerror(errno.EPERM))
    gone, probe = _probed(monkeypatch, [held])
    assert not gone and probe.now > 10 and probe.asked > 100, (gone, probe.now, probe.asked)


def tail_handshake(watch: Watch, tmp: Path) -> str:
    """The child's side of reading the tail while the reader is held: the body is read whole,
    then the reader is held until the child has exited, and the tail is written in between.
    Returns the child's source; the caller writes the body before it and the tail after it."""
    body_read, tail_next, holding = tmp / "body-read", tmp / "tail-next", tmp / "holding"
    got = bytearray()

    def after_read(fd: int, chunk: bytes) -> None:
        if fd == watch.stdout_controller() and not body_read.exists():
            got.extend(chunk)
            if _line_read("body-end").search(got):
                body_read.touch()

    watch.after_read = after_read
    return (f"wait_for({str(body_read)!r})\nopen({str(tail_next)!r}, 'w').close()\n"
            f"wait_for({str(holding)!r})\n")


def hold_after_tail_next(watch: Watch, tmp: Path) -> Callable[[], bool]:
    """Hold the reader's first ``select`` after the child says the tail is next: let the child
    go on, and return only once it has exited. Returns whether that has happened."""
    tail_next, holding = tmp / "tail-next", tmp / "holding"
    state = {"held": False}

    def held() -> bool:
        if not state["held"] and tail_next.exists():
            state["held"] = True
            holding.touch()
            watch.wait_exit()
        return state["held"]

    return held


# ---------- the tail written at exit is kept ----------


@pytest.mark.parametrize("reader", READERS)
def test_the_tail_written_at_exit_is_kept(watch: Watch, tmp_path: Path, reader: str) -> None:
    """The child writes 64 KiB, which is read; then, with the reader held until the child has
    exited, 512 bytes more, and exits. The held wait then says nothing is ready, as a wait that
    timed out while the reader was not scheduled does, so the reader meets the child's exit with
    the tail still to read. Everything the child wrote is read back."""
    child = f"put({BODY!r})\n" + tail_handshake(watch, tmp_path) + f"put({TAIL!r})\n"
    held = hold_after_tail_next(watch, tmp_path)
    state = {"answered": False}

    def on_select() -> tuple[list[int], list[int], list[int]] | None:
        if held() and not state["answered"]:
            state["answered"] = True
            return [], [], []
        return None

    watch.on_select = on_select
    r = through(reader, tmp_path, child)
    assert held(), "the child never wrote its tail"
    assert r.code == 0
    assert lines(r.out) == BODY + TAIL, differs(lines(r.out), BODY + TAIL)


# ---------- a quiet select never ends a stream ----------


@pytest.mark.parametrize("reader", READERS)
@pytest.mark.parametrize("where", ["pipe", "terminal"])
def test_a_quiet_select_never_ends_a_stream(watch: Watch, tmp_path: Path, reader: str, where: str) -> None:
    """The child writes 4 KiB to stdout and exits; for the first 20 times the reader waits after
    the child has exited, ``select`` says nothing is ready. Everything it wrote is read back.

    On a pipe, the reader is held from its first wait until the child has exited, so all 4 KiB
    are still to read. On a terminal, the last 512 bytes are written while the reader is held, and
    the test keeps a copy of the terminal's far end open itself until the reader has read them,
    so that macOS's discard at the last close plays no part here."""
    quiet = {"left": 20}
    if where == "pipe":
        child = f"put({FOUR_KIB!r})\n"
        how: dict[str, Any] = {"stdout": "pipe", "stderr": "pipe"}
        if reader == "run_pty":
            how["stdin"] = "null"

        def held() -> bool:
            watch.wait_exit()
            return True
    else:
        child = f"put({SHORT_BODY!r})\n" + tail_handshake(watch, tmp_path) + f"put({TAIL!r})\n"
        how = {}
        watch.hold_stdout = True
        held = hold_after_tail_next(watch, tmp_path)
        seen = bytearray()
        counting = watch.after_read

        def after_read(fd: int, chunk: bytes) -> None:
            assert counting is not None
            counting(fd, chunk)
            if fd == watch.stdout_controller():
                seen.extend(chunk)
                if _line_read("tail-end").search(seen):
                    watch.let_go()

        watch.after_read = after_read

    def on_select() -> tuple[list[int], list[int], list[int]] | None:
        if held() and watch.exited() and quiet["left"] > 0:
            quiet["left"] -= 1
            return [], [], []
        return None

    watch.on_select = on_select
    r = through(reader, tmp_path, child, **how)
    assert r.code == 0
    assert lines(r.out) == FOUR_KIB, differs(lines(r.out), FOUR_KIB)


# ---------- only the end ends a terminal ----------


@pytest.mark.parametrize("reader", READERS)
def test_an_error_other_than_eio_is_raised(watch: Watch, tmp_path: Path, reader: str) -> None:
    """A read of stdout's terminal fails once with ``EBADF``: the reader raises that error (or
    one chained from it) and gives no result."""
    injected = OSError(errno.EBADF, "a read that fails with EBADF")
    state = {"raised": False}

    def before_read(fd: int) -> None:
        if not state["raised"] and fd == watch.stdout_controller():
            state["raised"] = True
            raise injected

    watch.before_read = before_read
    with pytest.raises(OSError) as caught:
        through(reader, tmp_path, "put('before the error\\n')\n", timeout=30)
    assert state["raised"]
    assert any(e is injected for e in chain(caught.value)), f"another error was raised: {caught.value!r}"


# ---------- a timeout is loud ----------

#: Drawn through a cursor movement, so that only the terminal's screen holds the words as they
#: read here: what was written has ``XXXX`` and an escape in their place.
SCREEN = "put('partial screen XXXX\\x1b[4Dtext'{fd})\n"
SECOND = "put('second screen XXXX\\x1b[4Dtext'{fd})\n"
PIPE = "put('partial pipe text'{fd})\nos.close(1)\n"
FOREVER = "while True:\n    time.sleep(3600)\n"

#: For each reader, the streams, what the child shows on them, and the names of those that have
#: not ended while it runs (on a pipe, the child shows its text and closes the pipe, which ends).
TIMEOUT_CASES = {
    ("run", "terminals"): ({}, SCREEN.format(fd="") + SECOND.format(fd=", 2"),
                           ["partial screen text", "second screen text"], ["out", "err"]),
    ("run", "pipe"): ({"stdout": "pipe"}, PIPE.format(fd="") + SCREEN.format(fd=", 2"),
                      ["partial pipe text", "partial screen text"], ["err"]),
    ("run_pty", "terminals"): ({}, SCREEN.format(fd=""), ["partial screen text"], ["main"]),
    ("run_pty", "pipe"): ({"stdout": "pipe"}, PIPE.format(fd="") + SCREEN.format(fd=", 2"),
                          ["partial pipe text", "partial screen text"], ["input", "errors"]),
}


def loud(error: AssertionError, shown: list[str], unended: list[str]) -> list[str]:
    """What a timeout's message lacks."""
    message = str(error)
    lacks = []
    if "timed out after 3" not in message:
        lacks.append("timed out after 3")
    lacks += [f"the argument {a!r}" for a in ARGV if a not in message]
    listed = re.search(r"not ended: ([\w, -]*)", message)
    names = sorted(n.strip() for n in listed.group(1).split(",") if n.strip()) if listed else None
    if names != sorted(unended):
        lacks.append(f"'not ended: ' naming {sorted(unended)} and no other stream (it names {names})")
    lacks += [f"{s!r} as the screen or pipe shows it" for s in shown if s not in message]
    return lacks


@pytest.mark.parametrize("case", list(TIMEOUT_CASES), ids=lambda c: "-".join(c))
def test_a_timeout_is_loud_and_shows_every_screen(watch: Watch, tmp_path: Path, case: tuple[str, str]) -> None:
    """The child shows some text and then blocks, with ``timeout=3``: the reader raises
    ``AssertionError`` within 3 s plus 10 s, whose message says ``timed out after 3`` and holds
    the arguments, the names of the streams that had not ended, and the text as each terminal's
    screen (or each pipe) shows it. Afterwards no process of the child's group is left."""
    reader, _ = case
    how, child, shown, unended = TIMEOUT_CASES[case]
    started = time.monotonic()
    with pytest.raises(AssertionError) as caught:
        through(reader, tmp_path, child + FOREVER, timeout=3, **how)
    took = time.monotonic() - started
    pgid = watch.proc.pid
    assert not loud(caught.value, shown, unended), f"the message lacks {loud(caught.value, shown, unended)}: {short(caught.value)}"
    assert took < 3 + 10, f"raised after {took:.1f} s"
    assert group_gone(pgid), "a process of the child's group is still alive"


@pytest.mark.parametrize("reader", READERS)
def test_a_held_far_end_fails_loudly_and_the_group_is_killed(watch: Watch, tmp_path: Path, reader: str) -> None:
    """The child shows some text, starts a process of its own that keeps its stdout and stderr
    open, and exits, with ``timeout=3``: the reader raises the same ``AssertionError`` as on a
    timeout, and afterwards no process of the child's group is left."""
    how, shows, shown, unended = TIMEOUT_CASES[(reader, "terminals")]
    pid_file = tmp_path / "grandchild"
    child = (shows
             + "if os.fork() == 0:\n"
             + f"    open({str(pid_file) + '.part'!r}, 'w').write(str(os.getpid()))\n"
             + f"    os.rename({str(pid_file) + '.part'!r}, {str(pid_file)!r})\n"
             + "    " + FOREVER.replace("\n    ", "\n        ")
             + f"wait_for({str(pid_file)!r})\n")
    started = time.monotonic()
    try:
        with pytest.raises(AssertionError) as caught:
            through(reader, tmp_path, child, timeout=3, **how)
    finally:
        if pid_file.exists():
            watch.strays.append(int(pid_file.read_text()))
    took = time.monotonic() - started
    pgid = watch.proc.pid
    assert not loud(caught.value, shown, unended), f"the message lacks {loud(caught.value, shown, unended)}: {short(caught.value)}"
    assert took < 3 + 10, f"raised after {took:.1f} s"
    assert group_gone(pgid), "a process of the child's group is still alive"


# ---------- the far end is held while the child runs ----------


@pytest.mark.parametrize("reader", READERS)
def test_the_far_end_is_held_while_the_child_runs(watch: Watch, tmp_path: Path, reader: str) -> None:
    """While the child waits on a file, this process holds an open descriptor on each terminal's
    far end, and no far end is closed before the child has exited."""
    go = tmp_path / "go"
    held: dict[int, bool] = {}

    def on_select() -> None:
        if not go.exists():
            for _, far, device in watch.terminals:
                try:
                    held[far] = os.fstat(far).st_rdev == device
                except OSError:
                    held[far] = False
            go.touch()
        return None

    watch.on_select = on_select
    r = through(reader, tmp_path, f"wait_for({str(go)!r})\nput('done\\n')\n")
    assert r.code == 0
    assert held, "the reader never waited while the child ran"
    assert all(held.values()), f"far ends not held while the child ran: {[f for f, h in held.items() if not h]}"
    early = [fd for fd, exited in watch.closes if not exited]
    assert not early, f"far ends closed before the child exited: {early}"


# ---------- nothing else changes ----------

RUN_PARAMETERS = [
    ("argv", "POSITIONAL_OR_KEYWORD", inspect.Parameter.empty),
    ("cwd", "KEYWORD_ONLY", inspect.Parameter.empty),
    ("home", "KEYWORD_ONLY", inspect.Parameter.empty),
    ("command", "KEYWORD_ONLY", "trace"),
    ("stdout", "KEYWORD_ONLY", "pty"),
    ("stderr", "KEYWORD_ONLY", "own"),
    ("cols", "KEYWORD_ONLY", 80),
    ("rows", "KEYWORD_ONLY", 200),
    ("env", "KEYWORD_ONLY", ()),
    ("prelude", "KEYWORD_ONLY", ""),
    ("timeout", "KEYWORD_ONLY", 120),
]
RUN_PTY_PARAMETERS = [
    ("argv", "POSITIONAL_OR_KEYWORD", inspect.Parameter.empty),
    ("home", "KEYWORD_ONLY", inspect.Parameter.empty),
    ("cwd", "KEYWORD_ONLY", inspect.Parameter.empty),
    ("cols", "KEYWORD_ONLY", 120),
    ("rows", "KEYWORD_ONLY", 40),
    ("stdin", "KEYWORD_ONLY", "pty"),
    ("stdout", "KEYWORD_ONLY", "pty"),
    ("stderr", "KEYWORD_ONLY", "pty"),
    ("steps", "KEYWORD_ONLY", ()),
    ("timeout", "KEYWORD_ONLY", 60),
    ("python_path", "KEYWORD_ONLY", ()),
    ("extra", "VAR_KEYWORD", inspect.Parameter.empty),
]


def test_the_readers_parameters_and_results_are_unchanged() -> None:
    """Each reader's parameters, their defaults (a timeout of 120 s for ``run`` and 60 s for
    ``run_pty``, the width and height of their terminals) and the fields of what it returns."""
    for reader, want in ((terminal_support.run, RUN_PARAMETERS), (app_support.run_pty, RUN_PTY_PARAMETERS)):
        got = [(p.name, p.kind.name, p.default) for p in inspect.signature(reader).parameters.values()]
        assert got == want, reader.__name__
    assert [f.name for f in dataclasses.fields(terminal_support.Run)] == ["code", "out", "err", "out_screen", "err_screen"]
    assert [f.name for f in dataclasses.fields(app_support.PtyRun)] == ["code", "out", "err", "out_screen", "seen"]


@pytest.mark.parametrize("reader", READERS)
def test_line_feeds_are_read_back_as_before(tmp_path: Path, reader: str) -> None:
    """The terminal turns each line feed into ``\\r\\n``. ``run`` reads any run of ``\\r`` before a
    line feed as a line feed; ``run_pty`` reads ``\\r\\n`` as a line feed. A ``\\r`` elsewhere
    stays."""
    r = through(reader, tmp_path, "put('a\\rb\\nc\\r\\nd\\n')\n")
    assert r.code == 0
    assert r.out == ("a\rb\nc\nd\n" if reader == "run" else "a\rb\nc\r\nd\n")
