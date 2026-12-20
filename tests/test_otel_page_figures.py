"""Two statements of ``docs/integrations/otel.md`` held to what the import does: the error type a
finish reason gives a failed conversation, and the size past which a whole number is no number."""

from __future__ import annotations

from pathlib import Path

import pytest
from poisson_prove.store import Store

from conftest import run_cli
from otel_support import MS, batch, jsonl, otel_argv, request, sid, span, tid, write

PAGE = " ".join(
    (Path(__file__).resolve().parent.parent / "docs" / "integrations" / "otel.md").read_text(encoding="utf-8").split()
)
T0 = 1_780_000_000_000 * MS


def _signals(tmp_path: Path, attrs: dict[str, object]) -> dict[str, object]:
    """What is recorded of a conversation that failed with no error type, whose one model call
    carries the attributes."""
    call = span(tid(1), sid(1, 1), "chat", T0, T0 + 5, status="error",
                attrs={"gen_ai.operation.name": "chat", "gen_ai.request.model": "gpt-5", **attrs})
    path = write(tmp_path / "otel.jsonl", jsonl(request(batch([call]))))
    got = run_cli(["import", *otel_argv(path, tmp_path / "st", "r", case="none", outcome="status")])
    assert got.code == 0, got.err
    (meta,) = Store(tmp_path / "st").read("r", meta=True, trace="none")["meta"]
    return dict(meta["trace_signals"])


@pytest.mark.parametrize(("reason", "kept"), [
    ("content_filter", "content_filter"), ("length", "max_tokens"), ("stop", None),
])
def test_the_page_names_the_error_type_a_finish_reason_gives(tmp_path: Path, reason: str, kept: str | None) -> None:
    assert _signals(tmp_path, {"gen_ai.response.finish_reasons": [reason]}).get("error_type") == kept
    assert "`content_filter`, or `max_tokens` where the reason is `length`." in PAGE


@pytest.mark.parametrize(("count", "read"), [(10**308, True), (17 * 10**307, True), (18 * 10**307, False), (10**309, False)])
def test_the_page_gives_the_size_past_which_a_number_is_none(tmp_path: Path, count: int, read: bool) -> None:
    """Numbers of one length lie on both sides of the limit, so it is no count of digits."""
    said = _signals(tmp_path, {"gen_ai.usage.input_tokens": count, "gen_ai.usage.output_tokens": 1})
    assert (str(count) in str(said)) is read, said
    assert "above about `1.8e308`, is no number" in PAGE
    assert "309 digits" not in PAGE
