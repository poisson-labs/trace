"""A conversation's id is seen wherever an attribute is looked for: the span, then its
instrumentation scope, then its resource (``docs/integrations/otel.md``).

With ``--episode-from trace`` the summary names an id two or more traces share and the flag that
joins them, and ``init`` leaves ``--episode-from`` to the user where a file carries one. An id that
is empty, or has no value, is none.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from conftest import run_cli
from otel_support import MS, batch, jsonl, otel_argv, request, sid, span, tid, write

KEYS = ("gen_ai.conversation.id", "session.id", "gen_ai.session.id", "traceloop.association.properties.session_id")
PLACES = ("span", "scope", "resource")
T0 = 1_780_000_000_000 * MS
NO_VALUE = object()


def _file(tmp_path: Path, key: str, held: list[dict[str, Any]]) -> Path:
    """One trace for each of ``held``, a mapping of the places the key is at to its value there."""
    payloads = []
    for n, at in enumerate(held, 1):
        one = span(tid(n), sid(n, 1), "agent", T0 + n * MS, T0 + n * MS + 5, attrs={"openinference.span.kind": "AGENT"})
        made = batch([one])
        scope = made["scopeSpans"][0].setdefault("scope", {})
        resource = made.setdefault("resource", {})
        for place, value in at.items():
            into = {"span": one, "scope": scope, "resource": resource}[place]
            said = {} if value is NO_VALUE else {"stringValue": value}
            into["attributes"] = [*(into.get("attributes") or []), {"key": key, "value": said}]
        payloads.append(request(made))
    return write(tmp_path / "traces.jsonl", jsonl(*payloads))


def _import(path: Path, root: Path, episode: str = "trace") -> str:
    got = run_cli(["import", *otel_argv(path, root, "r", case="none", episode=episode)])
    assert got.code == 0, got.err
    return got.out


def _warned(text: str, key: str) -> list[str]:
    return [line for line in text.splitlines() if f"--episode-from attr:{key}" in line]


def _carries(path: Path) -> bool:
    from poisson_trace.ingest.otel import carries_conversation_ids

    return carries_conversation_ids(path)


@pytest.mark.parametrize("place", PLACES)
@pytest.mark.parametrize("key", KEYS)
def test_a_shared_id_is_named_wherever_it_is_set(tmp_path: Path, key: str, place: str) -> None:
    path = _file(tmp_path, key, [{place: "chat-1"}] * 3)
    assert len(_warned(_import(path, tmp_path / "st"), key)) == 1
    assert _carries(path)
    # the flag it names reads the traces as the one conversation
    joined = _import(path, tmp_path / "joined", episode=f"attr:{key}")
    assert "1 rows, 1 cases" in joined, joined


@pytest.mark.parametrize("place", PLACES)
def test_ids_that_differ_bring_no_sentence(tmp_path: Path, place: str) -> None:
    path = _file(tmp_path, "session.id", [{place: f"chat-{n}"} for n in range(3)])
    assert not _warned(_import(path, tmp_path / "st"), "session.id")
    assert _carries(path)


@pytest.mark.parametrize("value", ["", NO_VALUE])
@pytest.mark.parametrize("place", PLACES)
def test_an_id_with_no_value_is_none(tmp_path: Path, place: str, value: Any) -> None:
    path = _file(tmp_path, "session.id", [{place: value}] * 3)
    assert not _warned(_import(path, tmp_path / "st"), "session.id")
    assert not _carries(path)


def test_the_spans_own_id_wins(tmp_path: Path) -> None:
    """A resource shared by every trace does not hide that each trace names its own."""
    path = _file(tmp_path, "session.id", [{"span": f"chat-{n}", "scope": "s", "resource": "r"} for n in range(3)])
    assert not _warned(_import(path, tmp_path / "st"), "session.id")


def test_an_empty_id_on_the_span_leaves_the_resources(tmp_path: Path) -> None:
    path = _file(tmp_path, "session.id", [{"span": "", "resource": "chat-1"}] * 3)
    assert len(_warned(_import(path, tmp_path / "st"), "session.id")) == 1
    assert _carries(path)


def test_the_shared_id_is_not_kept(tmp_path: Path) -> None:
    _import(_file(tmp_path, "session.id", [{"resource": "chat-PLANTED"}] * 3), tmp_path / "st")
    for held in (tmp_path / "st").rglob("*"):
        assert not held.is_file() or b"chat-PLANTED" not in held.read_bytes(), held


@pytest.mark.parametrize(("value", "want"), [("chat-1", "EPISODE"), ("", "trace")])
@pytest.mark.parametrize("place", PLACES)
def test_init_leaves_the_episode_to_the_user_where_an_id_is_there(
    tmp_path: Path, place: str, value: str, want: str
) -> None:
    import shlex

    from setup_support import here, work

    folder = work(tmp_path)
    _file(folder / "results", "session.id", [{place: value}] * 2)
    ran = here(folder, ["init", "--yes", "--no-import"])
    assert ran.code == 0, ran.out + ran.err
    (line,) = [x for x in ran.out.splitlines() if x.strip().startswith("poisson-trace import otel ")]
    words = shlex.split(line.strip())
    assert words[words.index("--episode-from") + 1] == want, line
