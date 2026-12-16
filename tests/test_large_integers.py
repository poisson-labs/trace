"""An integer too large to be a float is no number, in every reader, and never a traceback.

A float holds no integer of 309 digits or more (``2**1024`` and up), so ``float()`` and
``math.isfinite()`` raise ``OverflowError`` on one. Where Trace reads a number such an integer is
read as no number, as a number of more than 4,300 digits already is:

- ``import otel`` drops it, and counts a token count or a cost among the values not read, so
  nothing it stores holds a number the commands that read the run cannot measure;
- a number of more than 4,300 digits is no number whatever the interpreter converts;
- the verdicts file is refused at the line that gives it;
- a run Prove swept reads it as no cost and no count;
- ``Row`` refuses it as it refuses a number that is not finite.

An integer that fits a float is read as it is, past ``2**63`` too.
"""

from __future__ import annotations

import json
import sys
from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import Any

import pytest
from poisson_prove.store import EpisodeRecord, RunManifest, Store, config_hash
from poisson_prove.trace import Span, Trace

from conftest import run_cli

#: 310 digits: past the largest float, well under 4,300 digits.
BIG = 10**309
#: 5,000 digits: past the digits read as a number.
HUGE = "7" * 5_000
T0 = 1_796_052_226_815_504_000
TRACE = "6c310023b744fb518d15208c6b5ae34c"


def _value(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        return {"stringValue": value}
    if isinstance(value, int):
        return {"intValue": str(value)}
    return {"doubleValue": value}


def _otlp(path: Path, call: Mapping[str, Any], root: Mapping[str, Any] | None = None) -> Path:
    """One conversation: a root span and one model call under it, with the attributes given."""

    def span(sid: str, parent: str | None, attrs: Mapping[str, Any], end: int) -> dict[str, Any]:
        out: dict[str, Any] = {
            "traceId": TRACE,
            "spanId": sid,
            "name": "call" if parent else "agent",
            "startTimeUnixNano": str(T0),
            "endTimeUnixNano": str(T0 + end),
            "attributes": [{"key": k, "value": _value(v)} for k, v in attrs.items()],
            "status": {"code": 1},
        }
        if parent:
            out["parentSpanId"] = parent
        return out

    spans = [
        span("a000000000000001", None, {"case.id": "c01", **(root or {})}, 10**9),
        span(
            "a000000000000002",
            "a000000000000001",
            {"gen_ai.operation.name": "chat", **call},
            10**8,
        ),
    ]
    path.write_text(
        json.dumps(
            {
                "resourceSpans": [
                    {
                        "resource": {"attributes": []},
                        "scopeSpans": [{"scope": {"name": "agent"}, "spans": spans}],
                    }
                ]
            }
        )
        + "\n"
    )
    return path


def _import(tmp_path: Path, src: Path, *flags: str) -> Any:
    store = tmp_path / "st"
    result = run_cli(
        [
            "import", "otel", str(src), "--store", str(store), "--run", "r",
            "--episode-from", "trace", "--case-from", "attr:case.id", "--json",
            *(flags or ("--outcome-from", "status")),
        ]
    )
    return result, store


def _row(store: Path) -> Any:
    from poisson_trace.ingest.prove import read_rows

    (run_dir,) = [p for p in store.iterdir() if (p / "manifest.json").is_file()]
    (row,) = read_rows(store, run_dir.name, ("missed",))
    return row


def _not_read(result: Any) -> int:
    """The import's count of values it could not take, from its JSON document."""
    return int(json.loads(result.out)["counts"]["values not read"])


# ---------- import otel ----------

#: Each number the import reads from a model call, and the row's field it is read into.
CALL_NUMBERS = {
    "gen_ai.usage.input_tokens": "input_tokens",
    "gen_ai.usage.output_tokens": "output_tokens",
    "llm.cost.total": "cost_usd",
    "gen_ai.response.time_to_first_chunk": "ttft_s",
}


@pytest.mark.parametrize("key", list(CALL_NUMBERS))
def test_import_otel_reads_an_integer_too_large_for_a_float_as_no_number(
    tmp_path: Path, key: str
) -> None:
    src = _otlp(tmp_path / "big.json", {key: BIG})
    result, store = _import(tmp_path, src)
    assert result.code == 0, result.err
    assert "unexpected failure" not in result.err
    assert getattr(_row(store), CALL_NUMBERS[key]) is None


@pytest.mark.parametrize("key", ["gen_ai.usage.input_tokens", "llm.cost.total"])
def test_import_otel_counts_a_count_or_cost_too_large_for_a_float_as_not_read(
    tmp_path: Path, key: str
) -> None:
    result, _ = _import(tmp_path, _otlp(tmp_path / "big.json", {key: BIG}))
    assert result.code == 0, result.err
    assert _not_read(result) == 1


def test_import_otel_reads_a_case_of_310_digits_as_the_same_digits_written_as_text(
    tmp_path: Path,
) -> None:
    """A case is text: an integer that names one is read as its digits, and is not measured."""
    as_text = _otlp(tmp_path / "text.json", {}, root={"case.num": str(BIG)})
    text_result = run_cli(
        [
            "import", "otel", str(as_text), "--store", str(tmp_path / "text"), "--run", "r",
            "--episode-from", "trace", "--case-from", "attr:case.num", "--outcome-from", "status",
        ]
    )
    assert text_result.code == 0, text_result.err
    src = _otlp(tmp_path / "big.json", {}, root={"case.num": BIG})
    result = run_cli(
        [
            "import", "otel", str(src), "--store", str(tmp_path / "st"), "--run", "r",
            "--episode-from", "trace", "--case-from", "attr:case.num", "--outcome-from", "status",
        ]
    )
    assert "unexpected failure" not in result.err
    assert result.code == 0, result.err
    assert _row(tmp_path / "st").case == _row(tmp_path / "text").case


def test_import_otel_reads_a_score_too_large_for_a_float_as_no_score(tmp_path: Path) -> None:
    src = _otlp(tmp_path / "big.json", {}, root={"eval.score": BIG})
    result = run_cli(
        [
            "import", "otel", str(src), "--store", str(tmp_path / "st"), "--run", "r",
            "--episode-from", "trace", "--case-from", "attr:case.id",
            "--outcome-from", "attr:eval.score", "--cut", "0.5", "--below",
        ]
    )
    assert "unexpected failure" not in result.err
    assert result.code == 1, result.err


@pytest.fixture
def any_digits() -> Iterator[None]:
    """Python converting a number of any number of digits, as a library caller may set it."""
    held = sys.get_int_max_str_digits()
    sys.set_int_max_str_digits(0)
    try:
        yield
    finally:
        sys.set_int_max_str_digits(held)


@pytest.mark.usefixtures("any_digits")
def test_more_than_4300_digits_are_no_number_whatever_python_converts(tmp_path: Path) -> None:
    src = _otlp(tmp_path / "huge.json", {"gen_ai.usage.input_tokens": {"intValue": HUGE}})
    result, store = _import(tmp_path, src)
    assert result.code == 0, result.err
    assert _row(store).input_tokens is None


def test_the_commands_that_measure_a_run_read_it_after_such_a_count(tmp_path: Path) -> None:
    src = _otlp(tmp_path / "big.json", {"gen_ai.usage.input_tokens": BIG})
    store = tmp_path / "st"
    for run in ("old", "new"):
        made = run_cli(
            [
                "import", "otel", str(src), "--store", str(store), "--run", run,
                "--episode-from", "trace", "--case-from", "attr:case.id", "--outcome-from", "status",
            ]
        )
        assert made.code == 0, made.err
    result = run_cli(
        [
            "fix-check", "old", "new", "--store", str(store), "--event", "missed",
            "--inputs", "all", "--max-mde", "0.9", "--measures",
        ]
    )
    assert "unexpected failure" not in result.err
    assert result.code == 0, result.err


def test_an_integer_past_64_bits_that_fits_a_float_is_read_as_it_is(tmp_path: Path) -> None:
    src = _otlp(
        tmp_path / "wide.json",
        {"gen_ai.usage.input_tokens": 2**64, "gen_ai.usage.output_tokens": 2**63},
    )
    result, store = _import(tmp_path, src)
    assert result.code == 0, result.err
    row = _row(store)
    assert (row.input_tokens, row.output_tokens, row.total_tokens) == (2**64, 2**63, 2**64 + 2**63)


# ---------- the verdicts file ----------


@pytest.mark.parametrize(
    ("given", "says"),
    [
        ({"score": BIG}, "which is not a finite number"),
        ({"scores": {"judge": BIG}}, "which is not a finite number"),
        ({"feedback": {"judge": BIG}}, "a value that is not a number, text or true or false"),
    ],
    ids=["score", "scores", "feedback"],
)
def test_a_verdict_too_large_for_a_float_is_refused_at_its_line(
    tmp_path: Path, given: Mapping[str, Any], says: str
) -> None:
    src = _otlp(tmp_path / "plain.json", {"gen_ai.usage.input_tokens": 10})
    verdicts = tmp_path / "verdicts.jsonl"
    line = json.dumps({"case": "c01", "outcome": "pass", **given})
    verdicts.write_text(line + "\n")
    result, _ = _import(
        tmp_path, src, "--outcome-from", "verdicts", "--verdicts", str(verdicts)
    )
    assert "unexpected failure" not in result.err
    assert result.code == 1, result.err
    assert "line 1 of the verdicts file" in result.err
    assert says in " ".join(result.err.split())


# ---------- a run Prove swept ----------


def _two_runs(root: Path, meta_b: Mapping[str, Any], tokens_b: Any) -> Path:
    """Runs a and b, three tries each, every try one model call. ``tokens_b`` is run b's
    ``tokens``, or ``"attrs"`` for a call with no tokens of Prove's own whose OpenInference
    attribute counts 310 digits in."""
    store = Store(root)
    for run_id, meta, tokens in (("a", {}, {"in": 1, "out": 1}), ("b", meta_b, tokens_b)):
        store.create_run(
            RunManifest(
                run_id=run_id, target_id="t", t_unit="steps", run_salt="s", axis_types={},
                backend="local", environment={},
            )
        )
        records = []
        for i in range(3):
            attrs = {"llm.token_count.prompt": BIG} if tokens == "attrs" else {}
            spans = (
                Span(span_id="s1", parent_id=None, kind="llm", name="m", start_ns=1, end_ns=2,
                     tokens=None if tokens == "attrs" else tokens, attrs=attrs),
            )
            cfg = {"x": 1}
            records.append(
                EpisodeRecord(
                    run_id=run_id, config_hash=config_hash(cfg), config=cfg, seed=i,
                    replicate_index=i, outcome="fail" if i else "pass", t=1, horizon=10,
                    confidence=None,
                    meta={**meta, "trace": Trace(spans=spans, source="record").to_dict()},
                    error=None, wall_time=1.0, backend_meta={},
                )
            )
        store.append(run_id, records)
        store.mark_complete(run_id)
    return root


@pytest.mark.parametrize(
    ("meta", "tokens", "field"),
    [
        ({"cost_usd": BIG}, None, "cost_usd"),
        ({}, {"in": BIG, "out": 1}, "input_tokens"),
        ({}, "attrs", "input_tokens"),
    ],
    ids=["cost", "tokens", "OpenInference count"],
)
def test_a_run_prove_swept_reads_an_integer_too_large_for_a_float_as_no_number(
    tmp_path: Path, meta: Mapping[str, Any], tokens: Any, field: str
) -> None:
    from poisson_trace.ingest.prove import read_rows

    root = _two_runs(tmp_path / "st", meta, tokens)
    assert all(getattr(row, field) is None for row in read_rows(root, "b", ("fail",)))
    result = run_cli(
        ["compare", "a", "b", "--store", str(root), "--event", "fail", "--max-mde-hr", "2.0"]
    )
    assert "unexpected failure" not in result.err
    assert result.code == 0, result.err


# ---------- Row ----------


@pytest.mark.parametrize(
    ("kw", "error"),
    [
        ({"cost_usd": BIG}, ValueError),
        ({"wall_time_s": BIG}, ValueError),
        ({"scores": {"judge": BIG}}, ValueError),
        ({"feedback": {"judge": BIG}}, TypeError),
    ],
    ids=["cost", "wall time", "scores", "feedback"],
)
def test_row_refuses_an_integer_too_large_for_a_float_as_it_refuses_one_not_finite(
    kw: Mapping[str, Any], error: type[Exception]
) -> None:
    from poisson_trace.ingest.rows import Row

    with pytest.raises(error):
        Row("c1", "missed", None, **kw)
