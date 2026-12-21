"""The audit runner of the conversation command's privacy tests, run as a script in a child
Python. Not a test module and not collected.

It installs ``sys.addaudithook`` before ``poisson_trace`` is imported, then calls the command's
own entry (``poisson_trace.cli.main``) with the words after the script's name, and writes every
audit event it watches to the pipe the test gave it, one JSON line an event. The test decides
what fails (``conversation_support.audit_failures``).

What it is told comes in the environment variable ``CONVERSATION_AUDIT``, a JSON object:

- ``fd``: the pipe's writing end.
- ``patch``: with ``poisson_prove.store.Store.__init__``, ``socket.socket.__init__``,
  ``subprocess.Popen.__init__`` and ``os.system`` each made to raise.
- ``fail_on``, ``fail_with``: the path of a trace file and ``error`` or ``interrupt``: the first
  time it is opened for reading, the open raises ``PlantedReadFailure`` (its message ``marker``)
  or ``KeyboardInterrupt``.
- ``prove``: ``absent`` makes ``poisson_prove`` unimportable; a version puts a stand-in
  ``poisson_prove`` of that version first.
"""

from __future__ import annotations

import json
import os
import sys

WATCHED = ("open", "os.", "shutil.", "tempfile.", "sqlite3.", "socket.", "subprocess.", "pty.", "ctypes.",
           "urllib.", "http.client.", "ftplib.", "smtplib.", "webbrowser.", "mmap.", "fcntl.", "syslog.")


def _plain(value: object) -> object:
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    if isinstance(value, bytes):
        return value.decode("utf-8", "surrogateescape")
    if isinstance(value, os.PathLike):
        return os.fspath(value)  # type: ignore[arg-type]
    return type(value).__name__


class _PatchStore:
    """A finder that lets ``poisson_prove.store`` load as it would, then makes ``Store.__init__``
    raise."""

    def __init__(self, refuse: object) -> None:
        self.refuse = refuse

    def find_spec(self, name: str, path: object = None, target: object = None) -> object:
        if name != "poisson_prove.store":
            return None
        import importlib.machinery

        sys.meta_path.remove(self)
        try:
            spec = importlib.machinery.PathFinder.find_spec(name, path)  # type: ignore[arg-type]
        finally:
            sys.meta_path.insert(0, self)
        if spec is None or spec.loader is None:
            return spec
        loader, refuse = spec.loader, self.refuse
        run = loader.exec_module

        def exec_module(module: object) -> None:
            run(module)  # type: ignore[arg-type]
            module.Store.__init__ = refuse  # type: ignore[attr-defined]

        loader.exec_module = exec_module  # type: ignore[method-assign]
        return spec


def main() -> None:
    told = json.loads(os.environ["CONVERSATION_AUDIT"])
    pipe = os.fdopen(int(told["fd"]), "w", buffering=1, encoding="utf-8")
    fail_on = told.get("fail_on")
    fail_with = told.get("fail_with")
    planted = None
    if fail_on:
        from conversation_planted_error import PlantedReadFailure

        planted = PlantedReadFailure
        fail_on = os.path.realpath(fail_on)
    pipe.write(json.dumps({"event": "start", "path": list(sys.path),
                           "prefixes": sorted({sys.prefix, sys.base_prefix, sys.exec_prefix,
                                               sys.base_exec_prefix})}) + "\n")
    state = {"busy": False, "failed": False}

    def hook(event: str, args: tuple[object, ...]) -> None:
        if state["busy"] or not event.startswith(WATCHED):
            return
        state["busy"] = True
        try:
            line = {"event": event, "args": [_plain(a) for a in args[:3]], "cwd": os.getcwd()}
            pipe.write(json.dumps(line) + "\n")
        except (ValueError, OSError):
            # the pipe closed while the interpreter shuts down: the test has what came before
            pass
        finally:
            state["busy"] = False
        if (event == "open" and fail_on and not state["failed"] and isinstance(args[0], (str, bytes, os.PathLike))
                and os.path.realpath(os.fsdecode(args[0])) == fail_on):
            state["failed"] = True
            if fail_with == "interrupt":
                raise KeyboardInterrupt
            assert planted is not None
            raise planted(told.get("marker", "planted"))

    sys.addaudithook(hook)
    prove = told.get("prove") or "present"
    if prove == "absent":
        sys.modules["poisson_prove"] = None  # type: ignore[assignment]
    elif prove != "present":
        import types

        fake = types.ModuleType("poisson_prove")
        fake.__version__ = prove  # type: ignore[attr-defined]
        sys.modules["poisson_prove"] = fake
    if told.get("patch"):
        import socket
        import subprocess

        def refuse(*_a: object, **_k: object) -> None:
            raise RuntimeError("refused by the test")

        socket.socket.__init__ = refuse  # type: ignore[method-assign]
        subprocess.Popen.__init__ = refuse  # type: ignore[method-assign]
        os.system = refuse  # type: ignore[assignment]
        if prove == "present":
            # Prove's store module is patched as it is imported, if the command imports it: importing
            # it here would raise the events of its own imports (NumPy, pandas) in every run
            sys.meta_path.insert(0, _PatchStore(refuse))
    from poisson_trace.cli import main as trace_main

    try:
        code = trace_main(sys.argv[1:])
    except SystemExit as e:
        code = e.code if isinstance(e.code, int) else 1
    sys.stdout.flush()
    sys.stderr.flush()
    pipe.flush()
    sys.exit(int(code))


if __name__ == "__main__":
    main()
