"""A pull whose answer holds a lone surrogate is stored.

Text in a service's answer can hold half of a surrogate pair, the JSON escape ``\\ud800`` with no
other half. Its raw copy was encoded as strict UTF-8, which has no bytes for one, so a pull from
LangSmith, Braintrust or Weave ended in an unexpected failure. The raw copy now holds the escape, as
Trace's saved files do, and is byte for byte what it was where the answer holds none."""

from __future__ import annotations

import hashlib
import io
import json
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import braintrust_support as bt
import langsmith_support as ls
import pytest
import weave_support as wv

ARGV = {"langsmith": ls.ls_argv, "braintrust": bt.bt_argv, "weave": wv.wv_argv}
TOOLS: dict[str, ModuleType] = {"langsmith": ls, "braintrust": bt, "weave": wv}
#: A lone high half and a lone low half, each as JSON spells it.
HALVES = ["\\ud800", "\\udc00"]
#: A score's name in each tool's answers, which a raw copy keeps: it is no content.
SCORE = {"langsmith": "judge_correct", "braintrust": "gave_answer", "weave": "gave_answer"}


def _pull(tool: str, root: Path, old: bytes, new: bytes, *extra: str) -> tuple[Any, bytes]:
    """The candidate pulled with ``old`` in every answer written ``new``: the command's result and
    the raw copy's bytes."""
    support: Any = TOOLS[tool]

    class Edited(support.Transport):  # type: ignore[misc]
        def answer(self, *args: Any) -> bytes:
            out: bytes = super().answer(*args)
            return out.replace(old, new)

    with support.pulling(Edited()):
        ran = support.run_import([*ARGV[tool](support.address("candidate"), root, "r"), *extra])
    assert ran.code == 0, ran.out + ran.err
    return ran, (support.raw_folder(root, "r") / "raw.jsonl").read_bytes()


@pytest.mark.parametrize("half", HALVES)
@pytest.mark.parametrize("tool", list(TOOLS))
def test_a_kept_raw_copy_holds_the_escape(tmp_path: Path, tool: str, half: str) -> None:
    text = TOOLS[tool].CONTENT[0].encode("utf-8")
    ran, raw = _pull(tool, tmp_path / "st", text, half.encode() + text, "--keep-raw-text")
    assert half.encode() + text in raw
    # each line reads back as the answer's own value
    rows = [json.loads(line) for line in raw.decode("utf-8").splitlines()]
    assert json.loads(f'"{half}"') + text.decode() in "".join(_texts(rows))
    folder = TOOLS[tool].raw_folder(tmp_path / "st", "r")
    listed = json.loads((folder / "pull.json").read_text(encoding="utf-8"))["files"]
    assert listed == [{"path": "raw.jsonl", "sha256": hashlib.sha256(raw).hexdigest(), "rows": len(rows)}]
    # and the run is the one pulled without it, but for what is measured of the text
    _, plain = _pull(tool, tmp_path / "plain", b"", b"", "--keep-raw-text")
    assert raw.replace(half.encode(), b"") == plain
    assert ran.err == ""


@pytest.mark.parametrize("tool", list(TOOLS))
def test_a_stripped_raw_copy_holds_the_escape_in_a_name_it_keeps(tmp_path: Path, tool: str) -> None:
    name = SCORE[tool].encode()
    _, raw = _pull(tool, tmp_path / "st", b'"%s"' % name, b'"%s\\ud800"' % name)
    assert b'"%s\\ud800"' % name in raw
    raw.decode("utf-8")
    # the run is the one pulled without it, but for that name
    _pull(tool, tmp_path / "plain", b"", b"")
    got, plain = (TOOLS[tool].recs(root, "r") for root in (tmp_path / "st", tmp_path / "plain"))
    assert list(got) == list(plain)
    for case, rec in plain.items():
        assert {k: v for k, v in got[case].items() if k != "scores"} == {k: v for k, v in rec.items() if k != "scores"}
        assert sorted(got[case]["scores"].values()) == sorted(rec["scores"].values())
        assert SCORE[tool] not in got[case]["scores"]


@pytest.mark.parametrize("tool", list(TOOLS))
def test_a_raw_copy_that_holds_none_is_the_answer_s_text(tmp_path: Path, tool: str) -> None:
    text = TOOLS[tool].CONTENT[0].encode("utf-8")
    pair = "naïve 名前 \U0001f600 ".encode()
    _, raw = _pull(tool, tmp_path / "st", text, pair + text, "--keep-raw-text")
    assert pair + text in raw  # as UTF-8, not as escapes
    rows = [json.loads(line) for line in raw.decode("utf-8").splitlines()]
    assert raw.decode("utf-8") == "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows)


def _texts(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [t for k, v in value.items() for t in (*_texts(k), *_texts(v))]
    return [t for v in value for t in _texts(v)] if isinstance(value, list) else []


def test_a_json_document_on_stdout_is_utf_8_whatever_it_holds(monkeypatch: pytest.MonkeyPatch) -> None:
    from poisson_trace import look

    for encoding in ("utf-8", "ascii"):
        under = io.BytesIO()
        monkeypatch.setattr(sys, "stdout", io.TextIOWrapper(under, encoding=encoding))
        value = {"turns": ["\ud800abc", "名前 \U0001f600", "a\udc00"]}
        look.out_utf8(json.dumps(value, ensure_ascii=False) + "\n")
        written = under.getvalue()
        monkeypatch.undo()
        assert written == '{"turns": ["\\ud800abc", "名前 \U0001f600", "a\\udc00"]}\n'.encode()
        assert json.loads(written) == value
