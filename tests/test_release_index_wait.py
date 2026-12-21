"""The release installs from an index only once the index's simple pages list the new files.

PyPI and TestPyPI update a version's JSON page and the simple index that ``pip`` reads apart from
each other: the JSON can list both files while ``pip install poisson-trace==VERSION`` still finds
no such version. ``release_check.py index INDEX DIR VERSION`` waits for the JSON to list DIR's
files, byte for byte, and then for the simple index (its JSON form) to list the version and the
same files, each wait bounded alike; it fails, naming the page, when either does not list them in
time. The release's ``testpypi-check`` and ``pypi-check`` jobs run it before they download or
install, in a step that fails when it fails.

The index is stood in for here: no test reaches the network.
"""

from __future__ import annotations

import hashlib
import importlib.util
import io
import json
import re
from pathlib import Path
from typing import Any

import pytest

REPO = Path(__file__).resolve().parent.parent
WORKFLOW = REPO / ".github" / "workflows" / "release.yml"
VERSION = "9.9.9"
FILES = {f"poisson_trace-{VERSION}-py3-none-any.whl": b"wheel", f"poisson_trace-{VERSION}.tar.gz": b"sdist"}


def _release_check() -> Any:
    spec = importlib.util.spec_from_file_location("release_check_wait", REPO / ".github" / "release" / "release_check.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _dist(tmp_path: Path) -> Path:
    folder = tmp_path / "dist"
    folder.mkdir()
    for name, data in FILES.items():
        (folder / name).write_bytes(data)
    return folder


def _digests() -> dict[str, str]:
    return {name: hashlib.sha256(data).hexdigest() for name, data in FILES.items()}


class _Index:
    """An index whose JSON page lists the files at once, and whose simple page lists them from
    its ``listed_from``-th read on (never, when None)."""

    def __init__(self, listed_from: int | None) -> None:
        self.listed_from = listed_from
        self.reads: list[str] = []
        self.accepts: list[str] = []

    def urlopen(self, request: Any, timeout: float = 0) -> io.BytesIO:
        url = getattr(request, "full_url", request)
        self.reads.append(url)
        if "/simple/" in url:
            self.accepts.append(request.get_header("Accept") if hasattr(request, "get_header") else "")
            shown = self.listed_from is not None and self.reads.count(url) >= self.listed_from
            files = [{"filename": n, "hashes": {"sha256": d}} for n, d in _digests().items()] if shown else []
            body = {"meta": {"api-version": "1.1"}, "name": "poisson-trace",
                    "versions": ["0.5.3", *([VERSION] if shown else [])], "files": files}
        else:
            body = {"urls": [{"filename": n, "digests": {"sha256": d}} for n, d in _digests().items()]}
        return io.BytesIO(json.dumps(body).encode("utf-8"))


@pytest.fixture
def check(monkeypatch: pytest.MonkeyPatch) -> Any:
    module = _release_check()
    monkeypatch.setattr(module.time, "sleep", lambda seconds: None)
    return module


@pytest.mark.parametrize("index", ["pypi", "testpypi"])
def test_the_check_waits_until_the_simple_index_lists_the_files(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, check: Any, index: str) -> None:
    served = _Index(listed_from=3)
    monkeypatch.setattr(check.urllib.request, "urlopen", served.urlopen)
    assert check.check_index(index, _dist(tmp_path), VERSION) == []
    simple = f"{check.INDEXES[index]}/simple/poisson-trace/"
    assert served.reads.count(simple) == 3, served.reads
    assert served.reads.index(simple) > max(i for i, url in enumerate(served.reads) if url.endswith("/json"))
    assert all("application/vnd.pypi.simple.v1+json" in accept for accept in served.accepts)


@pytest.mark.parametrize("index", ["pypi", "testpypi"])
def test_the_check_fails_when_the_simple_index_never_lists_them(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, check: Any, index: str) -> None:
    served = _Index(listed_from=None)
    monkeypatch.setattr(check.urllib.request, "urlopen", served.urlopen)
    wrong = check.check_index(index, _dist(tmp_path), VERSION)
    simple = f"{check.INDEXES[index]}/simple/poisson-trace/"
    assert len(wrong) == 1 and simple in wrong[0], wrong
    json_reads = sum(1 for url in served.reads if url.endswith("/json"))
    assert served.reads.count(simple) == 40 and json_reads == 1, served.reads


def test_files_listed_with_other_bytes_are_not_the_files(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, check: Any) -> None:
    served = _Index(listed_from=1)
    real = served.urlopen

    def urlopen(request: Any, timeout: float = 0) -> io.BytesIO:
        body = json.loads(real(request, timeout).read())
        for listed in body.get("files", []):
            listed["hashes"]["sha256"] = "0" * 64
        return io.BytesIO(json.dumps(body).encode("utf-8"))

    monkeypatch.setattr(check.urllib.request, "urlopen", urlopen)
    wrong = check.check_index("pypi", _dist(tmp_path), VERSION)
    assert len(wrong) == 1 and "/simple/poisson-trace/" in wrong[0], wrong


@pytest.mark.parametrize("job", ["testpypi-check", "pypi-check"])
def test_the_job_installs_only_after_the_check_passes(job: str) -> None:
    text = WORKFLOW.read_text(encoding="utf-8")
    found = re.search(rf"(?ms)^  {re.escape(job)}:\n(.*?)(?=^  \S|\Z)", text)
    assert found, job
    body = found.group(1)
    check = body.index("release_check.py index")
    fetch = min(body.index(word) for word in ("pip download", "pip install") if word in body)
    assert body.index("set -o pipefail") < check < fetch, job
