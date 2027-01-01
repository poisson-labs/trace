"""The module under ``ingest/`` that writes through ``poisson_prove``: a Run becomes one new run.

Every record is built before the store is touched, so a row Prove would not take is refused
with nothing written. The run is created, its rows appended in one part, and it is marked
complete; a run name the store already holds is refused, never appended to.

Each row is classified by the taxonomy before it is written, and its normalised signals go into the
record's ``meta["trace_signals"]`` as the ``poisson.trace-signals/1`` record: ``wall_time``, ``t``,
``horizon`` and ``confidence`` take the row's signals where recorded, ``meta["cost_usd"]`` is
written where a cost was recorded, a row without an outcome stays an errored record, and the digest
of the rules that classified the run is recorded in the manifest beside what the import declared.

The run record: the store descriptor ``.poisson/store.json``
is written on the first write into a store, or Trace is added to its ``writers`` once, as a saved
verdict writes it (``saved.write_store_descriptor``), after a descriptor in a newer major, or one
that is not a descriptor, has been refused with nothing written. The run's ``events.jsonl`` is
Prove's full log: ``planned``, ``started``, ``progress`` at most once a second and once at the end,
then ``finished``; or a closing ``progress`` and ``interrupted`` when Ctrl-C stops the import after
its run folder exists, with what Prove holds. Rows are counted as Prove counts its own: a row with
no outcome is ``errored``, the rest ``kept``. The run is created with ``produced_by`` in its
manifest (Trace's version, the files the run was made from with the verdicts file last, the tool,
the reader and the import's options), which Prove's own later writes of the manifest carry over;
nothing writes the manifest once the run is complete, and a run that Ctrl-C stops after its folder
exists names its writer as a complete one does. A row with
an outcome and no recorded steps and no spans is stored as one step, so Prove's pages build over the
store. The rows of a run whose source recorded no horizon share one, the most steps any of them
took, so that the pages also build over a run whose rows took different numbers of steps.
"""

from __future__ import annotations

import json
import shutil
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from poisson_prove.store import EpisodeRecord, RunManifest, Store, config_hash
from poisson_prove.trace import Trace, from_otel

import poisson_trace
from poisson_trace import saved
from poisson_trace.ingest.cut import MET, MISSED
from poisson_trace.ingest.rows import STARTED_FROM, Refusal, Row, Run, source_id, zone_of
from poisson_trace.ingest.taxonomy import Budgets, Rule, classify, taxonomy_sha256
from poisson_trace.kinds import without_content as _without_content
from poisson_trace.look import why
from poisson_trace.names import taken

#: The condition, as Prove names one, of the rows ``poisson-tasks export --to prove`` adds beside
#: each setting's own: the same jobs once more, over the whole set.
WHOLE_SET = config_hash({"setting": "whole set"})

#: The signals record's schema, and its keys in the order written.
RECORD_SCHEMA = "poisson.trace-signals/1"
RECORD_KEYS: tuple[str, ...] = (
    "schema",
    "case",
    "repeat",
    "outcome",
    "failure_kind",
    "error_type",
    "error_span_kind",
    "wall_time_s",
    "working_time_s",
    "ttft_s",
    "input_chars",
    "output_chars",
    "input_tokens",
    "output_tokens",
    "cached_tokens",
    "reasoning_tokens",
    "total_tokens",
    "cost_usd",
    "steps",
    "horizon",
    "llm_calls",
    "tool_call_count",
    "tool_error_count",
    "tool_calls",
    "retries",
    "score",
    "scores",
    "feedback",
    "signals",
    "source_id",
    "started_at",
    "ended",
    "service_name",
    "service_namespace",
    "service_version",
    "deployment_environment",
    "memory_call_count",
    "memory_calls",
)
#: The fields of the record copied from the row under their own name.
_COPIED: tuple[str, ...] = (
    "failure_kind",
    "error_type",
    "error_span_kind",
    "wall_time_s",
    "working_time_s",
    "ttft_s",
    "input_chars",
    "output_chars",
    "input_tokens",
    "output_tokens",
    "cached_tokens",
    "reasoning_tokens",
    "total_tokens",
    "cost_usd",
    "steps",
    "horizon",
    "llm_calls",
)
EVENT_SCHEMA = "poisson.run-event/1"
EVENTS = "events.jsonl"
MANIFEST = "manifest.json"


@dataclass(frozen=True)
class Written:
    run: str
    rows: int
    cases: int
    repeats_min: int
    repeats_max: int
    outcomes: Mapping[str, int]
    no_outcome: Mapping[str, int]


def _leaves(trace: Trace) -> int:
    parents = {span.parent_id for span in trace.spans}
    return sum(1 for span in trace.spans if span.span_id not in parents)


def trace_signals(row: Row, repeat: int) -> dict[str, Any]:
    """The ``poisson.trace-signals/1`` record of ``row`` as the repeat ``repeat`` of its case:
    every key of ``RECORD_KEYS`` in order, ``None`` kept where the source recorded nothing. Its
    ``outcome`` is the row's normalised result. It carries no error text."""
    calls = row.tool_calls
    record: dict[str, Any] = {
        "schema": RECORD_SCHEMA,
        "case": row.case,
        "repeat": repeat,
        "outcome": row.result,
    }
    for name in _COPIED:
        record[name] = getattr(row, name)
    record["tool_call_count"] = None if calls is None else len(calls)
    record["tool_error_count"] = (
        None if calls is None else sum(1 for c in calls if c.status == "error")
    )
    record["tool_calls"] = (
        None
        if calls is None
        else [
            {
                "name": c.name,
                "status": c.status,
                "duration_s": c.duration_s,
                "error_type": c.error_type,
                "attempt": c.attempt,
            }
            for c in calls
        ]
    )
    record["retries"] = row.retries
    record["score"] = row.score
    record["scores"] = dict(row.scores)
    record["feedback"] = dict(row.feedback)
    record["signals"] = list(row.signals)
    record["source_id"] = None if row.source_id is None else source_id(row.source_id)
    record["started_at"] = row.started_at
    record["ended"] = row.ended
    record["service_name"] = row.service_name
    record["service_namespace"] = row.service_namespace
    record["service_version"] = row.service_version
    record["deployment_environment"] = row.deployment_environment
    memory = row.memory_calls
    record["memory_call_count"] = None if memory is None else len(memory)
    record["memory_calls"] = (
        None
        if memory is None
        else [
            {
                "operation": c.operation,
                "status": c.status,
                "duration_s": c.duration_s,
                "error_type": c.error_type,
            }
            for c in memory
        ]
    )
    return record


def _record(run: str, row: Row, repeat: int) -> EpisodeRecord:
    """``row``, already classified, as the record Prove stores."""
    config = {"case": row.case}
    meta: dict[str, Any] = {"import": {"score": row.score, **row.detail}}
    if row.cost_usd is not None:
        meta["cost_usd"] = row.cost_usd
    # no recorded steps and no spans: one step, so that Prove's pages build over the store
    steps = 1.0
    if row.spans:
        trace = from_otel([_without_content(span) for span in row.spans])
        meta["trace"] = trace.to_dict()
        steps = float(_leaves(trace))
    meta["trace_signals"] = trace_signals(row, repeat)
    # the column cannot say "not recorded": the record keeps that apart
    wall_time = 0.0 if row.wall_time_s is None else row.wall_time_s
    if row.outcome is None:
        if row.error is None:
            raise Refusal(f"a row of case {row.case} has neither an outcome nor a reason")
        return EpisodeRecord.errored(
            run_id=run,
            config=config,
            seed=0,
            replicate_index=repeat,
            error=row.error,
            wall_time=wall_time,
            meta=meta,
        )
    t = steps if row.steps is None else float(row.steps)
    return EpisodeRecord(
        run_id=run,
        config_hash=config_hash(config),
        config=config,
        seed=0,
        replicate_index=repeat,
        outcome=row.outcome,
        t=t,
        horizon=t if row.horizon is None else float(row.horizon),
        confidence=row.score,
        meta=meta,
        error=row.error,
        wall_time=wall_time,
        backend_meta={},
    )


def _sharing_a_horizon(rows: Sequence[Row], records: list[EpisodeRecord]) -> list[EpisodeRecord]:
    """The records, with one horizon for the rows whose source recorded none: the most steps
    any of them took. Each such row's horizon was its own step count, which Prove's pages
    refuse once the rows of a run take different numbers of steps ("mixed horizons within a
    run"). A horizon the source recorded is kept, a row with no outcome has none, and the
    signals record still says the horizon was not recorded."""
    free = [i for i, row in enumerate(rows) if row.outcome is not None and row.horizon is None]
    if not free:
        return records
    shared = max(records[i].t or 0.0 for i in free)
    out = list(records)
    for i in free:
        out[i] = replace(records[i], horizon=shared)
    return out


def _written(at: datetime) -> str:
    return at.strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _now() -> str:
    return _written(datetime.now(UTC))


def _event(at: str, kind: str, detail: Mapping[str, Any]) -> str:
    return json.dumps({"schema": EVENT_SCHEMA, "at": at, "kind": kind, "detail": dict(detail)})


class _Log:
    """The run's event log, in Prove's line format: one line per event, each stamped when it
    is emitted; a line emitted before the run's folder exists is held and written once the
    folder is there, ahead of the next; progress at most once a second, plus the closing one
    the writer emits itself.

    Progress is paced by the clock it is stamped with, not as Prove's own ``_Events`` paces
    it (by the monotonic clock, stamped with the wall clock a moment later). One reading of
    the wall clock both decides whether a progress line is written and is the time written on
    it: the first progress is written, and after it a line goes out when that reading is at
    least a second after the time written on the last paced line, so the log's own times keep
    the promise however long the process stalls between readings. A clock set back writes no
    progress until it is a second past the last line again; the closing progress and the
    other events are not paced, and carry the clock's time as it is."""

    def __init__(self, root: Path, run: str) -> None:
        self.path = root / run / EVENTS
        # every event of the log and its line, in order; the file holds the first of them
        self.lines: list[tuple[str, str]] = []
        self.last_progress: datetime | None = None

    def emit(self, kind: str, detail: Mapping[str, Any], at: datetime | None = None) -> None:
        self.lines.append((kind, _event(_now() if at is None else _written(at), kind, detail)))
        self.flush()

    def flush(self) -> None:
        """Write the lines the file does not hold yet. How many it holds is read from the file
        and never noted beside it: Ctrl-C can land between a write and the note of it, and the
        line would be written again."""
        if not self.path.parent.is_dir():
            return
        there = self.path.read_bytes().count(b"\n") if self.path.is_file() else 0
        if there < len(self.lines):
            with self.path.open("a", encoding="utf-8") as fh:
                fh.write("".join(f"{line}\n" for _, line in self.lines[there:]))

    def progress(self, done: int, kept: int, errored: int, total: int) -> None:
        now = datetime.now(UTC)
        if self.last_progress is None or now - self.last_progress >= timedelta(seconds=1):
            self.last_progress = now
            self.emit(
                "progress", {"done": done, "kept": kept, "errored": errored, "total": total}, now
            )


def _check_descriptor(root: Path) -> None:
    """Refuse a store whose descriptor is in a newer major than Trace writes, is not a
    descriptor at all, or is there and cannot be read, before
    anything is written."""
    try:
        saved.check_store_descriptor(root)
    except saved.Unwritable as e:
        raise Refusal(f"{e}; nothing was written") from e
    except OSError as e:
        file = saved.descriptor_path(root)
        raise Refusal(f"cannot read {file} ({why(e)}); nothing was written") from e


def _check_name(store: Store, root: Path, name: str, form: str, *, held: bool = True) -> None:
    """Refuse a run named ``name`` that the store at ``root`` already holds, or that another
    of its runs answers to, the names from the manifests in ``form``. With ``held`` False a
    name the store holds is passed over, for the caller that refuses it later."""
    try:
        stored = store.runs()
        there = name in stored or (root / name).exists()
    except OSError as e:
        raise Refusal(
            f"the store at {root} cannot take a run named {name} ({why(e)}); nothing was written"
        ) from e
    if there and not held:
        return
    if there:
        raise Refusal(
            f"the store at {root} already holds a run named {name}; an import writes a "
            "new run and never adds to one, so give this one another name"
        )
    # the import's name is the word for its run, so no other run may answer to it
    in_use = taken(store, stored, root, name, form) if stored else None
    if in_use is not None:
        raise Refusal(in_use)


def check_before_reading(root: Path, name: str, form: str = "target", *, held: bool = True) -> None:
    """What ``write`` refuses about the store and the run's name, asked before any file is read
    and before any service is pulled, in the same sentences: a name the store holds, a name
    another run of the store answers to, and a ``store.json`` that is not a descriptor, is in
    a newer format, or cannot be read. ``write`` asks again, since it is also called on its
    own. A store that is not there yet holds no run, and nothing of it is made here. With
    ``held`` False a name the store itself holds is passed over: a pull refuses it before it
    asks its service anything, in its own words."""
    if root.is_dir():
        _check_name(Store(root), root, name, form, held=held)
    _check_descriptor(root)


def _produced_by(run: Run, verdicts: Mapping[str, Any] | None) -> dict[str, Any]:
    """The manifest's ``produced_by``: the shared ``version`` and
    ``from``, then Trace's own ``tool``, ``reader`` and ``options``."""
    made_from = [{"name": str(f["name"]), "sha256": str(f["sha256"])} for f in run.files]
    if verdicts is not None:
        made_from.append({"name": str(verdicts["name"]), "sha256": str(verdicts["sha256"])})
    return {
        "version": poisson_trace.__version__,
        "from": made_from,
        "tool": saved.TOOL,
        "reader": run.tool,
        "options": dict(run.declared),
    }


def _held(store: Store, run: str) -> int:
    """The rows Prove holds of a run stopped short, as Prove's own closing progress reads them."""
    try:
        return store.count(run)
    except Exception:
        return 0


def _whole(root: Path, run: str) -> bool:
    """Whether the run's own record says it is complete; False where it cannot be read."""
    try:
        return status(root, run) == "complete"
    except Exception:
        return False


def _create(
    store: Store, root: Path, manifest: RunManifest, produced_by: Mapping[str, Any]
) -> None:
    """The run's folder and its manifest, made by Prove; a run Prove refuses is refused here with
    whatever is there left as it is."""
    try:
        store.create_run(manifest, produced_by=produced_by)
    except Exception as e:
        raise Refusal(
            f"Prove could not create the run {manifest.run_id} in {root} ({why(e)}); "
            "nothing was written"
        ) from e


def _describe(root: Path) -> None:
    """The store's descriptor, once the run's folder is there, as Prove writes its own. Where it
    cannot be written the import is refused."""
    try:
        saved.write_store_descriptor(root)
    except saved.Unwritable as e:
        # the descriptor changed under the import, after the check before the run read it
        raise Refusal(f"{e}; nothing was written") from e
    except OSError as e:
        raise Refusal(
            f"the store at {root} cannot be written to ({why(e)}); nothing was written"
        ) from e


@dataclass(frozen=True)
class _Before:
    """What of the store an import writes into was there before it wrote, so that an import
    refused once it has begun to write takes back what it made, and nothing else: the run's
    folder; the store's descriptor as it was, or none; the store's ``.poisson`` folder, the
    store's folder and the folders above it, where the import made them."""

    root: Path
    run: str
    run_there: bool
    poisson_there: bool
    descriptor: bytes | None
    #: the folders the import would make, from the store's folder up
    made: tuple[Path, ...]

    @classmethod
    def of(cls, root: Path, run: str) -> _Before:
        made: list[Path] = []
        at = root.absolute()
        while not at.exists() and at != at.parent:
            made.append(at)
            at = at.parent
        path = saved.descriptor_path(root)
        try:
            held: bytes | None = path.read_bytes()
        except OSError:
            held = None
        return cls(root, run, (root / run).exists(), path.parent.exists(), held, tuple(made))

    def restore(self) -> None:
        """Take back what the import made; a folder is removed only once it is empty."""
        if not self.run_there:
            shutil.rmtree(self.root / self.run, ignore_errors=True)
        path = saved.descriptor_path(self.root)
        try:
            if self.descriptor is None:
                path.unlink(missing_ok=True)
            elif path.read_bytes() != self.descriptor:
                path.write_bytes(self.descriptor)
        except OSError:
            pass
        folders = [] if self.poisson_there else [path.parent]
        for folder in [*folders, *self.made]:
            try:
                folder.rmdir()
            except OSError:
                pass


def stored(root: Path, name: str) -> Any:
    """Every row of the run ``name`` of the store at ``root``, with its meta and its whole trace,
    as Prove reads them: the frame the Prove reader (``ingest/prove.py``) reads rows from, here
    so that this module stays the one under ``ingest/`` that imports ``poisson_prove``."""
    return Store(root).read(name, meta=True, trace="full")


def opened(root: Path) -> Any:
    """The store at ``root`` as Prove opens it. Here so that the import (``ingest/importing.py``)
    looks at the runs beside the one it wrote without importing Prove."""
    return Store(root)


def runs_in(root: Path) -> list[str]:
    """The runs Prove reads in the folder ``root`` as a store, by their folders' names in
    order; none for a folder Prove does not read as one. A name starting with a dot (the store's
    own ``.poisson`` folder) is never a run. Here so that the folder resolver
    (``ingest/folder.py``) asks Prove without importing it."""
    try:
        held = Store(root).runs()
    except OSError:
        return []
    return [run_id for run_id in held if not run_id.startswith(".")]


def status(root: Path, name: str) -> str | None:
    """The status Prove records for a run of the store, or None when it cannot be read."""
    try:
        return Store(root).manifest(name).status
    except Exception:
        return None


def write(
    run: Run,
    root: Path,
    form: str = "target",
    *,
    rules: Sequence[Rule] = (),
    budgets: Budgets | None = None,
    verdicts: Mapping[str, Any] | None = None,
) -> Written:
    """Write ``run`` as one new run of the store at ``root``; ``form`` is how the store's runs
    are named from their manifests, for the check that no other run answers to its name. Each
    row is classified with ``rules`` and ``budgets`` (the config's, or none), and with what the
    reader found beside it (``run.found``), before it is written, and the digest of the rules
    and budgets is recorded in the manifest; so is ``verdicts``, what a ``--verdicts`` join did,
    when one was given."""
    if run.started_from not in STARTED_FROM:
        raise Refusal(f"the start time's source is one of {', '.join(STARTED_FROM)}")
    store = Store(root)
    _check_name(store, Path(root), run.name, form)
    _check_descriptor(Path(root))
    log = _Log(Path(root), run.name)
    total = len(run.rows)
    log.emit(
        "planned",
        {
            "run_id": run.name,
            "reader": run.tool,
            "files": [str(f["name"]) for f in run.files],
            "rows": total,
        },
    )
    log.emit("started", {"run_id": run.name})
    seen: Counter[str] = Counter()
    records = []
    kept = errored = 0
    found = run.found or ((False, False),) * total
    try:
        for row, (limit_found, recovered) in zip(run.rows, found, strict=True):
            classified = classify(row, rules, budgets, limit_found=limit_found, recovered=recovered)
            records.append(_record(run.name, classified, seen[row.case]))
            seen[row.case] += 1
            if row.outcome is None:
                errored += 1
            else:
                kept += 1
            log.progress(kept + errored, kept, errored, total)
        records = _sharing_a_horizon(run.rows, records)
    except (TypeError, ValueError) as e:
        raise Refusal(f"a row could not be written as Prove stores it ({why(e)})") from e
    recorded: dict[str, Any] = {
        "tool": run.tool,
        "started_from": run.started_from,
        "declared": dict(run.declared),
        "taxonomy_sha256": taxonomy_sha256(rules, budgets),
        "files": [dict(f) for f in run.files],
        "poisson_trace": poisson_trace.__version__,
    }
    if verdicts is not None:
        recorded["verdicts"] = dict(verdicts)
    if run.started_from == "file name":
        # a time in a file's name carries no zone: the one it was read in is kept with it
        recorded["zone"] = zone_of(run.started)
    if run.started_from == "file":
        # one the tool wrote with no zone was read as UTC, and may be hours off
        recorded["zoned"] = run.zoned
    manifest = RunManifest(
        run_id=run.name,
        target_id=f"import/{run.tool}",
        t_unit="steps",
        run_salt="import",
        axis_types={"case": "categorical"},
        backend=f"import:{run.tool}",
        environment={"import": recorded},
        created_at=run.started,
    )
    produced_by = _produced_by(run, verdicts)
    before = _Before.of(Path(root), run.name)
    closing = {"done": total, "kept": kept, "errored": errored, "total": total}
    opening = len(log.lines)
    try:
        _create(store, Path(root), manifest, produced_by)
        # the log before anything else, so that an import killed outright from here leaves it too
        log.flush()
        _describe(Path(root))
        store.append(run.name, records)
        store.mark_complete(run.name)
        log.emit("progress", closing)
        log.emit("finished", {"status": "complete", "kept": kept})
    except KeyboardInterrupt:
        # the run stays. Stopped before the run has a folder, the log has nowhere to be written,
        # and nothing is. The log itself says which of its two last events it has taken: neither
        # is given to it twice.
        taken = [kind for kind, _ in log.lines[opening:]]
        if "finished" in taken:
            log.flush()
        elif _whole(Path(root), run.name):
            # stopped once Prove had marked the run complete: the log ends as the run did
            if not taken:
                log.emit("progress", closing)
            log.emit("finished", {"status": "complete", "kept": kept})
        else:
            # partial; the closing count is of the rows Prove holds, which it appends in order
            held_rows = _held(store, run.name)
            held_kept = sum(1 for row in run.rows[:held_rows] if row.outcome is not None)
            log.emit(
                "progress",
                {
                    "done": held_rows,
                    "kept": held_kept,
                    "errored": held_rows - held_kept,
                    "total": total,
                },
            )
            log.emit("interrupted", {"kept": held_kept, "status": "partial"})
        raise
    except Refusal:
        before.restore()
        raise
    except Exception as e:
        before.restore()
        raise Refusal(
            f"Prove could not write the run {run.name} into {root} ({why(e)}); nothing was kept"
        ) from e
    outcomes = Counter(row.outcome for row in run.rows if row.outcome is not None)
    words = [MET, MISSED, *sorted(o for o in outcomes if o not in (MET, MISSED))]
    no_outcome = Counter(str(row.error) for row in run.rows if row.outcome is None)
    return Written(
        run=run.name,
        rows=len(run.rows),
        cases=len(seen),
        repeats_min=min(seen.values(), default=0),
        repeats_max=max(seen.values(), default=0),
        outcomes={word: outcomes[word] for word in words},
        no_outcome={reason: no_outcome[reason] for reason in sorted(no_outcome)},
    )


def read_produced_by(root: Path | str, run: str) -> dict[str, Any]:
    """An imported run's ``produced_by``, as its record keeps it (the files it was read from,
    each with its digest, and the reader): empty for a run Prove stored, and for a record that
    cannot be read. Read here, beside the writer, since Prove's own reading of a record leaves
    the key out."""
    try:
        doc = json.loads((Path(root) / run / MANIFEST).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    held = doc.get("produced_by") if isinstance(doc, Mapping) else None
    return dict(held) if isinstance(held, Mapping) else {}
