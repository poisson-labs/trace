"""Make the Prove store the scenario filter tests read, ``store/``, and the verdicts file beside it,
``verdicts.jsonl``: small runs written through Prove's own ``Store.create_run`` and
``Store.append``, the calls Trace's importer uses, with traces built by hand at fixed
whole-nanosecond times. No model, no network, no key.

usage: python make.py DEST [--python PYTHON]

PYTHON is an interpreter with poisson-prove 0.4.0 installed (default: the one running this
script); the recipe refuses any other version. The run ids, the salts, the times, the span ids
and the manifests' creation times are all fixed, so a second run writes the same files.

A conversation with ``k`` steps is a root ``agent`` span over ``k`` leaves, alternately ``llm``
and ``tool``, so Trace's clock places it at step ``k``; a root may carry a step name. Every run
has a target of its own, so no run has a run before it on its target: the target ids hold no
``/``, since Trace's target is the id up to its first ``/``.

- ``M`` (target ``sf-m``, salt ``5f00000000000001``, capture cap 8 spans): four scenarios with
  the demo's names, its rows written ``on_time_complaint``, ``flow3_disrupted_trip``,
  ``flow2_cancel``, ``flow1_seat_change``; it declares the outcomes ``escalated``, ``gave_up``,
  ``resolved`` and ``unresolved`` and the steps ``lookup`` and ``rebook``, and only
  ``flow1_seat_change``'s rows reach ``rebook``.

  - ``on_time_complaint``, configs ``tier`` ``gold`` and ``silver``, 3 replicates each: gold
    dies ``unresolved`` at step 3, is ``escalated`` at step 2, ends ``resolved`` at step 4;
    silver dies ``unresolved`` at step 3, has no span (so no leaf span), ends ``resolved`` at
    step 2.
  - ``flow1_seat_change``, configs ``difficulty`` 0.2 and 0.6, 3 replicates each: 0.2 dies
    ``unresolved`` at step 5, has no span, errs ``infra: gateway down``; 0.6 errs ``infra:x``
    (no space), dies ``unresolved`` at step 5, ends ``resolved`` at step 6.
  - ``flow2_cancel``, one config, 3 replicates stored without traces: ``unresolved``,
    ``resolved``, ``resolved``.
  - ``flow3_disrupted_trip``, one config, 4 replicates: a ``timeout`` at step 2, a conversation
    over the cap (8 steps) that ended ``gave_up``, and deaths ``gave_up`` at steps 2 and 3; no
    ``unresolved`` and no ``escalated``.

- ``M-flow1``, ``M-flow2``, ``M-flow3``, ``M-complaint``: each exactly ``M``'s rows of one
  scenario, with ``M``'s salt, cap, declaration and start.
- ``M2`` (target ``sf-m2``, salt ``5f00000000000002``, an hour after ``M``): ``M``'s configs;
  the complaint's silver has 2 replicates, not 3; its complaint rows hold no ``escalated`` and
  die ``unresolved`` at step 4; its ``flow1_seat_change`` rows hold one ``escalated``.
  ``M2-complaint`` holds its complaint rows alone, with ``M2``'s salt and start, so it
  starts an hour after ``M-complaint``.
- ``R``: three scenarios, no ``on_time_complaint``.
- ``N``: rows whose scenarios differ by a trailing space, a case, a space for an underscore, a
  quote, the two Unicode spellings of ``café`` and a line break, written out of code-point
  order, and rows whose scenario is the number 3, the empty string, or absent. Each name has its
  own number of rows.
- ``Q``: twelve scenarios ``s01`` to ``s12``, written ``s12`` first.
- ``P`` and ``P2``: configs ``{"task_id": ...}`` only.
- ``L`` and ``L2``: a scenario named by 80 characters and one named by 81.

``verdicts.jsonl``: one line for each config of ``M`` and ``M2`` (they share their configs, so
each line joins both runs' tries of that case), giving a score, which no stored row records.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import unicodedata
from pathlib import Path
from typing import Any

PROVE = "0.4.0"  # poisson-prove==0.4.0, from PyPI
SALT = "5f00000000000001"
SALT_2 = "5f00000000000002"
SALT_OTHER = "5f00000000000003"
CAP = 8
MS = 1_000_000
HOUR_NS = 3_600 * 1_000 * MS
BASE = 1_796_551_200_000_000_000  # 2026-12-06T10:00:00Z, in nanoseconds
DECLARED = {"outcomes": ["escalated", "gave_up", "resolved", "unresolved"],
            "steps": ["lookup", "rebook"]}

COMPLAINT, FLOW1, FLOW2, FLOW3 = ("on_time_complaint", "flow1_seat_change", "flow2_cancel",
                                  "flow3_disrupted_trip")
GOLD = {"scenario": COMPLAINT, "tier": "gold"}
SILVER = {"scenario": COMPLAINT, "tier": "silver"}
EASY = {"scenario": FLOW1, "difficulty": 0.2}
HARD = {"scenario": FLOW1, "difficulty": 0.6}
CANCEL = {"scenario": FLOW2}
TRIP = {"scenario": FLOW3}
EIGHTY = "l" * 80
EIGHTY_ONE = "m" * 81
CAFE_NFC = unicodedata.normalize("NFC", "café")
CAFE_NFD = unicodedata.normalize("NFD", "café")

# A row: (config, replicate, outcome, error, steps, the root's step name); steps None is a row
# stored without a trace, 0 a trace with no span.
Row = tuple[dict[str, Any], int, str | None, str | None, int | None, str | None]


def m_rows() -> dict[str, list[Row]]:
    """``M``'s rows by scenario, each scenario's in its written order."""
    return {
        COMPLAINT: [
            (GOLD, 0, "unresolved", None, 3, "lookup"),
            (GOLD, 1, "escalated", None, 2, "lookup"),
            (GOLD, 2, "resolved", None, 4, "lookup"),
            (SILVER, 0, "unresolved", None, 3, "lookup"),
            (SILVER, 1, "resolved", None, 0, None),
            (SILVER, 2, "resolved", None, 2, "lookup"),
        ],
        FLOW3: [
            (TRIP, 0, None, "timeout", 2, None),
            (TRIP, 1, "gave_up", None, CAP, None),
            (TRIP, 2, "gave_up", None, 2, None),
            (TRIP, 3, "gave_up", None, 3, None),
        ],
        FLOW2: [
            (CANCEL, 0, "unresolved", None, None, None),
            (CANCEL, 1, "resolved", None, None, None),
            (CANCEL, 2, "resolved", None, None, None),
        ],
        FLOW1: [
            (EASY, 0, "unresolved", None, 5, "rebook"),
            (EASY, 1, "unresolved", None, 0, None),
            (EASY, 2, None, "infra: gateway down", 3, "rebook"),
            (HARD, 0, None, "infra:x", 3, "rebook"),
            (HARD, 1, "unresolved", None, 5, "rebook"),
            (HARD, 2, "resolved", None, 6, "rebook"),
        ],
    }


def m2_rows() -> dict[str, list[Row]]:
    return {
        COMPLAINT: [
            (GOLD, 0, "unresolved", None, 4, "lookup"),
            (GOLD, 1, "unresolved", None, 4, "lookup"),
            (GOLD, 2, "resolved", None, 2, "lookup"),
            (SILVER, 0, "unresolved", None, 4, "lookup"),
            (SILVER, 1, "resolved", None, 3, "lookup"),
        ],
        FLOW3: [
            (TRIP, 0, None, "timeout", 3, None),
            (TRIP, 1, "gave_up", None, CAP, None),
            (TRIP, 2, "gave_up", None, 3, None),
            (TRIP, 3, "gave_up", None, 4, None),
        ],
        FLOW2: [
            (CANCEL, 0, "unresolved", None, None, None),
            (CANCEL, 1, "resolved", None, None, None),
            (CANCEL, 2, "resolved", None, None, None),
        ],
        FLOW1: [
            (EASY, 0, "unresolved", None, 5, "rebook"),
            (EASY, 1, "escalated", None, 4, "rebook"),
            (EASY, 2, "resolved", None, 3, "rebook"),
            (HARD, 0, "unresolved", None, 5, "rebook"),
            (HARD, 1, "resolved", None, 6, "rebook"),
            (HARD, 2, "resolved", None, 2, "rebook"),
        ],
    }


def r_rows() -> list[Row]:
    return [
        (EASY, 0, "unresolved", None, 3, None),
        (EASY, 1, "resolved", None, 2, None),
        (CANCEL, 0, "unresolved", None, 2, None),
        (TRIP, 0, "gave_up", None, 2, None),
    ]


#: ``N``'s names in their written order, and how many rows each has.
N_NAMES: tuple[tuple[Any, int], ...] = (
    ("on_time_complaint ", 1),
    ('say "hi"', 2),
    (CAFE_NFC, 2),
    ("on time complaint", 1),
    ("On_time_complaint", 2),
    ("line\nbreak", 1),
    (CAFE_NFD, 1),
    ("on_time_complaint", 3),
    (3, 1),
    ("", 1),
)


def n_rows() -> list[Row]:
    rows: list[Row] = []
    for name, count in N_NAMES:
        config = {"scenario": name}
        for r in range(count):
            rows.append((config, r, "unresolved" if r == 0 else "resolved", None, 2 + r, None))
    rows.append(({"other": "x"}, 0, "unresolved", None, 2, None))
    return rows


def q_rows() -> list[Row]:
    return [({"scenario": f"s{n:02d}"}, 0, "unresolved", None, 2, None) for n in range(12, 0, -1)]


def p_rows(shift: int) -> list[Row]:
    return [({"task_id": t}, r, "unsolved" if (r + shift) % 2 == 0 else "solved", None, 2 + r + shift, None)
            for t in ("t1", "t2") for r in range(2)]


def l_rows(shift: int) -> list[Row]:
    return [({"scenario": name}, r, "unresolved" if r == 0 else "resolved", None, 2 + r + shift, None)
            for name in (EIGHTY, EIGHTY_ONE) for r in range(2)]


def _flat(by: dict[str, list[Row]], order: tuple[str, ...] = (COMPLAINT, FLOW3, FLOW2, FLOW1)) -> list[Row]:
    return [row for s in order for row in by[s]]


#: Each run: (run id, its name, target, salt, start offset in hours, environment cap, declared,
#: rows). The twins of M keep M's start: they are M's rows, read on their own.
def runs() -> list[tuple[str, str, str, str, int, bool, bool, list[Row]]]:
    m, m2 = m_rows(), m2_rows()
    return [
        ("20261206T100000Z-5f01", "M", "sf-m", SALT, 0, True, True, _flat(m)),
        ("20261206T100000Z-5f02", "M-flow1", "sf-m-flow1", SALT, 0, True, True, m[FLOW1]),
        ("20261206T100000Z-5f03", "M-flow2", "sf-m-flow2", SALT, 0, True, True, m[FLOW2]),
        ("20261206T100000Z-5f04", "M-flow3", "sf-m-flow3", SALT, 0, True, True, m[FLOW3]),
        ("20261206T100000Z-5f05", "M-complaint", "sf-m-complaint", SALT, 0, True, True, m[COMPLAINT]),
        ("20261206T110000Z-5f06", "M2", "sf-m2", SALT_2, 1, True, True, _flat(m2)),
        ("20261206T110000Z-5f07", "M2-complaint", "sf-m2-complaint", SALT_2, 1, True, True, m2[COMPLAINT]),
        ("20261206T140000Z-5f08", "R", "sf-r", SALT_OTHER, 4, False, False, r_rows()),
        ("20261206T140100Z-5f09", "N", "sf-n", SALT_OTHER, 4, False, False, n_rows()),
        ("20261206T140200Z-5f0a", "Q", "sf-q", SALT_OTHER, 4, False, False, q_rows()),
        ("20261206T140300Z-5f0b", "P", "sf-p", SALT_OTHER, 4, False, False, p_rows(0)),
        ("20261206T140400Z-5f0c", "P2", "sf-p2", SALT_OTHER, 4, False, False, p_rows(1)),
        ("20261206T140500Z-5f0d", "L", "sf-l", SALT_OTHER, 4, False, False, l_rows(0)),
        ("20261206T140600Z-5f0e", "L2", "sf-l2", SALT_OTHER, 4, False, False, l_rows(1)),
    ]


def _created(hours: int, minute: int) -> str:
    return f"2026-12-06T{10 + hours:02d}:{minute:02d}:00Z"


def _spans(span_cls: Any, steps: int, step_name: str | None, start: int, ident: str) -> tuple[Any, ...]:
    """A root agent over ``steps`` leaves, each leaf 10 ms after the last."""
    if steps == 0:
        return ()
    root = f"{ident}00000000"
    out = [span_cls(span_id=root, parent_id=None, kind="agent", name="agent", start_ns=start,
                    end_ns=start + (steps + 1) * 10 * MS, input=None, output=None, attrs={},
                    step_name=step_name)]
    for n in range(1, steps + 1):
        out.append(span_cls(span_id=f"{ident}{n:08x}", parent_id=root, kind="llm" if n % 2 else "tool",
                            name="llm" if n % 2 else "tool", start_ns=start + n * 10 * MS,
                            end_ns=start + n * 10 * MS + 5 * MS, input=None, output=None, attrs={},
                            step_name=None))
    return tuple(out)


def _ident(config: dict[str, Any], replicate: int, config_hash: Any) -> str:
    """Eight hex characters for a conversation's span ids, the same in a run and its twin."""
    return f"{int(config_hash(config)[:6], 16):06x}{replicate:02x}"


def write(dest: Path) -> Path:
    from poisson_prove.executor import derive_seed
    from poisson_prove.store import EpisodeRecord, RunManifest, Store, config_hash
    from poisson_prove.trace import Declaration, Span, Trace

    root = dest / "store"
    store = Store(root)
    for minute, (run_id, name, target, salt, hours, capped, declared, rows) in enumerate(runs()):
        environment: dict[str, Any] = {"made_by": "tests/fixtures/scenario-filter/make.py"}
        if capped:
            environment["capture"] = {"requested": True, "active": True, "reason": None,
                                      "instrumented": [], "max_spans": CAP}
        keys = sorted({k for config, *_ in rows for k in config})
        store.create_run(RunManifest(
            run_id=run_id, target_id=target, t_unit="steps", run_salt=salt,
            axis_types={k: "categorical" for k in keys}, backend="local", environment=environment,
            created_at=_created(hours, minute if hours >= 4 else 0), name=name,
            declared=Declaration(**DECLARED) if declared else None))
        # the same conversation starts at the same time in a run and its twins; M2's an hour later
        offset = HOUR_NS if salt == SALT_2 else 0
        records = []
        for config, replicate, outcome, error, steps, step_name in rows:
            h = config_hash(config)
            start = BASE + offset + (int(h[:6], 16) % 1000) * 60_000 * MS + replicate * 1_000 * MS
            seed = derive_seed(salt, h, replicate)
            if steps is None:
                meta: dict[str, Any] = {}
                t = 1.0
            else:
                spans = _spans(Span, steps, step_name, start, _ident(config, replicate, config_hash))
                trace = Trace(spans=spans, source="record",
                              truncated="timeout" if error == "timeout" else None)
                meta = {"trace": trace.to_dict()}
                t = float(steps)
            if outcome is None:
                records.append(EpisodeRecord.errored(
                    run_id=run_id, config=config, seed=seed, replicate_index=replicate,
                    error=str(error), wall_time=1.0, meta=meta))
            else:
                records.append(EpisodeRecord(
                    run_id=run_id, config_hash=h, config=config, seed=seed,
                    replicate_index=replicate, outcome=outcome, t=t, horizon=float(CAP),
                    confidence=None, meta=meta, error=None, wall_time=1.0, backend_meta={}))
        store.append(run_id, records)
        store.mark_complete(run_id)
    _verdicts(dest / "verdicts.jsonl", config_hash)
    return root


def _verdicts(path: Path, config_hash: Any) -> None:
    configs = [GOLD, SILVER, EASY, HARD, CANCEL, TRIP]
    lines = [json.dumps({"case": config_hash(c), "score": round(0.5 + i / 10, 1)}) for i, c in enumerate(configs)]
    path.write_text("".join(f"{line}\n" for line in lines), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("dest", type=Path)
    parser.add_argument("--python", default=sys.executable,
                        help=f"a Python with poisson-prove=={PROVE} installed from PyPI")
    ns = parser.parse_args()
    if ns.python != sys.executable:
        sys.exit(subprocess.call([ns.python, __file__, str(ns.dest)]))
    import poisson_prove

    if poisson_prove.__version__ != PROVE:
        sys.exit(f"{sys.executable} has poisson-prove {poisson_prove.__version__}; this recipe "
                 f"needs {PROVE}: pip install poisson-prove=={PROVE}")
    dest = ns.dest.resolve()
    if (dest / "store").exists():
        shutil.rmtree(dest / "store")
    dest.mkdir(parents=True, exist_ok=True)
    print(f"made {write(dest)}")


if __name__ == "__main__":
    main()
