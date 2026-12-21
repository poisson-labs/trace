"""What Prove makes of the spans a reader holds, asked without Prove's store.

A reader hands its spans to Prove and reads the kinds back from what Prove made of them, so its
counts and the stored trace are one reading of the spans. ``poisson_prove.trace`` alone does
that: it needs no store, and importing it loads neither NumPy nor pandas. The writer, which
stores the spans, and ``poisson-trace conversation``, which stores nothing and may load nothing
that writes or opens a library by name, both read the kinds here.

``poisson_prove`` is imported inside the functions, so importing this module needs nothing
installed.
"""

from __future__ import annotations

import functools
from collections.abc import Mapping, Sequence
from typing import Any


@functools.cache
def _content_keys() -> tuple[Any, Any]:
    """Prove's two lists of content keys, each asked with ``in``: a list answers for its exact
    keys and for its families of keys, which a copy of its members would lose."""
    from poisson_prove.trace import CONTENT_KEYS, OBSERVATION_KEYS

    return CONTENT_KEYS, OBSERVATION_KEYS


def _is_content(key: Any) -> bool:
    content, observation = _content_keys()
    return key in content or key in observation


def without_content(span: Mapping[str, Any]) -> dict[str, Any]:
    """The span with every attribute dropped whose key is one of Prove's content keys. The
    list of content keys is Prove's and exists once."""
    out = dict(span)
    attributes = out.get("attributes")
    if isinstance(attributes, Mapping):
        out["attributes"] = {k: v for k, v in attributes.items() if not _is_content(k)}
    elif isinstance(attributes, (list, tuple)):
        out["attributes"] = [
            item
            for item in attributes
            if not (isinstance(item, Mapping) and _is_content(item.get("key")))
        ]
    return out


def read_back(spans: Sequence[Mapping[str, Any]]) -> tuple[list[tuple[str, str | None, str]], int]:
    """What Prove makes of the spans a reader hands the writer, before any is written: each
    span Prove keeps, as its id, its parent's id and its kind, in the order kept, and how many
    it dropped. A reader that counts model calls, tool calls and steps reads them from here,
    so its counts and the stored trace are one reading of the spans."""
    from poisson_prove.trace import from_otel

    trace = from_otel([without_content(span) for span in spans])
    return [(span.span_id, span.parent_id, span.kind) for span in trace.spans], trace.dropped


def stored_spans(spans: Sequence[Mapping[str, Any]]) -> tuple[list[dict[str, Any]], int]:
    """The spans a reader hands the writer as Prove stores them, each a mapping in the order
    kept, and how many Prove dropped: what ``where`` later reads of the conversation, so that a
    reader that tells whose a span is, or what it is, reads it as the clock will."""
    from poisson_prove.trace import from_otel

    trace = from_otel([without_content(span) for span in spans])
    return [dict(span) for span in trace.to_dict()["spans"]], trace.dropped
