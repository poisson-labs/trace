"""One conversation of a team's trace files, as ``poisson-trace conversation`` prints it.

``poisson-trace conversation READER FILE [FILE ...] --conversation ID --with-text --json`` prints
one conversation to standard output as the JSON document ``poisson-trace.conversation/1``: the
customer's turns, the tool calls with their arguments and results, whether it ended, and what
the files did not hold. It is the one command that prints text a customer wrote.

It writes nothing and keeps nothing. No file or folder is made, changed or removed: no store, no
run, no raw copy, no cache, no errors log, no temporary file. Every file is opened by this
package, for reading, and only the files the caller gave (a folder's entries for a folder) and
the config. No connection is opened, no name is looked up and no other program is started. Prove
is asked for span kinds alone, through ``poisson_trace.kinds``; its store is never loaded.

A reader is a conversation reader when its module has a ``conversation(ns, asked)`` function.
It reads the files as its import reads them, up to its list of conversations, and keeps no text
in that pass; it finds the one conversation whose id in the files is ``asked``; then it reads
the files again and takes text only from that conversation's records. It hands back a ``Read``,
raises ``NoSuch`` or ``Several`` with the count of conversations read, or raises its own
``Refusal``, whose words are never printed here: they can hold an id, a score or a version from
the files, so the command says one fixed line of its own and sends the person to ``import`` for
the reason.

What is shared between the readers is here: the document and its fixed words, how a list of
messages gives customer turns, and the rule that joins the lists of a conversation into its
turns.
"""

from __future__ import annotations

import argparse
import json
import os
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from poisson_trace import look
from poisson_trace.ingest.rows import Refusal, could_mean

SCHEMA = "poisson-trace.conversation/1"
PROG = "poisson-trace conversation"

#: What the files did not hold, in the order listed.
CUSTOMER_TEXT = "customer_text"
TOOL_ARGUMENTS = "tool_arguments"
TOOL_RESULTS = "tool_results"

#: The setting that makes each source hold what is missing.
SETTING_OTEL = "OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT=true"
SETTING_PULL = "poisson-trace import langsmith langsmith:NAME --keep-raw-text"
SETTING_EXPORT = "langsmith runs export --full"

_NOTE_LEFT_OUT = (
    "Model calls left out because their user messages do not continue this conversation's: {n}."
)
_NOTE_TOOLS = (
    "No tool span or tool run was found, and model messages name tool calls; those are not read."
)
_NOTE_ROOT = "A root's input has no roles, so it was not printed."

#: The line Ctrl-C prints, and the unexpected failure's, which names the exception's class alone.
STOPPED = "stopped  interrupted; no conversation was printed"
UNEXPECTED = "an unexpected failure inside poisson-trace conversation ({cls})"

_DOES = f"{PROG} reads traces"
#: What this command imports of Prove: the module that reads span kinds, and nothing of the store.
_PROVE = ("poisson_prove.trace",)

_INFINITY = float("inf")

#: The types of a message part that name a tool call or its result.
_TOOL_PARTS = frozenset({"tool_call", "tool_call_response", "tool_use", "tool_result"})


# ---------- what a reader hands back ----------


@dataclass(frozen=True)
class Call:
    """One tool call as printed: its name, its arguments and result as the JSON values they
    are (None where the files held none), ``ok`` or ``error``, and when it started."""

    name: str
    arguments: Any
    result: Any
    status: str
    at: str | None


@dataclass(frozen=True)
class Read:
    """One conversation as a reader read it. ``left_out`` counts the model calls whose user
    messages do not continue the conversation's; ``names_tools`` says a list of messages read
    for turns names a tool call; ``role_less`` that a root holds an input with no roles;
    ``setting`` is what makes the source hold what is missing."""

    id: str
    case: str | None
    turns: tuple[str, ...]
    calls: tuple[Call, ...]
    ended: bool
    setting: str
    left_out: int = 0
    names_tools: bool = False
    role_less: bool = False


class NoSuch(Exception):
    """No conversation of the reading has the id asked for; ``read`` is how many it has."""

    def __init__(self, read: int) -> None:
        super().__init__(read)
        self.read = read


class Several(Exception):
    """The id asked for could mean ``found`` of the ``read`` conversations of the reading."""

    def __init__(self, found: int, read: int) -> None:
        super().__init__(found, read)
        self.found = found
        self.read = read


def the_one(ids: Sequence[str], asked: str) -> int:
    """Which of the conversations, whose ids in the files are ``ids``, the id ``asked`` means.
    ``NoSuch`` when it is none, and ``Several`` when it could be more than one: its text is never
    a guess."""
    found = [n for n, text in enumerate(ids) if could_mean(text, asked)]
    if not found:
        raise NoSuch(len(ids))
    if len(found) > 1:
        raise Several(len(found), len(ids))
    return found[0]


class NoRuns(Exception):
    """A file given holds an experiment page's rows and no runs, so no conversation's turns."""


# ---------- messages and turns ----------


@dataclass(frozen=True)
class Messages:
    """One list of messages as it is read for turns: the customer's turns in it, in order, and
    whether any message of it names a tool call."""

    turns: tuple[str, ...]
    names_tools: bool = False


def turn(texts: Iterable[str] | None) -> str | None:
    """The text parts of one message as one turn: joined by a newline, the empty ones dropped
    first. None for a message with no text part, and for a turn that is empty or only white
    space."""
    if texts is None:
        return None
    joined = "\n".join(text for text in texts if text != "")
    return joined if joined.strip() else None


def part_texts(parts: Any) -> list[str] | None:
    """The texts of a list of parts whose ``type`` is ``text`` (or absent), each under
    ``content`` or ``text``; None when the list holds no text part."""
    if not isinstance(parts, list):
        return None
    out: list[str] = []
    found = False
    for part in parts:
        if not isinstance(part, Mapping) or part.get("type", "text") != "text":
            continue
        for key in ("content", "text"):
            if isinstance(part.get(key), str):
                found = True
                out.append(part[key])
                break
    return out if found else None


def is_tool_part(part: Any) -> bool:
    """Whether a part of a message is a tool call or a tool's answer, by its ``type``. A part whose
    type is no text, which a file can hold, is neither."""
    kind = part.get("type") if isinstance(part, Mapping) else None
    return isinstance(kind, str) and kind in _TOOL_PARTS


def _names_tools(message: Mapping[str, Any]) -> bool:
    """Whether a message names a tool call: its role is ``tool``, it holds a ``tool_calls`` that
    is not empty, or one of its parts is a tool call or a tool's answer."""
    if message.get("role") == "tool":
        return True
    calls = message.get("tool_calls")
    if isinstance(calls, list) and calls:
        return True
    for key in ("parts", "content"):
        held = message.get(key)
        if isinstance(held, list) and any(is_tool_part(part) for part in held):
            return True
    return False


def role_messages(value: Any) -> list[Mapping[str, Any]] | None:
    """A decoded value as a list of messages with roles: a list, or an object whose
    ``messages`` is one. None when it is neither, or no message of it says a role."""
    if isinstance(value, Mapping):
        value = value.get("messages")
    if not isinstance(value, list):
        return None
    messages = [item for item in value if isinstance(item, Mapping)]
    if not any(isinstance(message.get("role"), str) for message in messages):
        return None
    return messages


def user_turns(messages: Sequence[Mapping[str, Any]]) -> Messages:
    """The customer's turns in a list of messages with roles. Only a message whose role is
    ``user``, spelt exactly so, is the customer's: its text is its parts' text, else its
    ``content`` when that is text or a list of parts."""
    turns: list[str] = []
    for message in messages:
        if message.get("role") != "user":
            continue
        content = message.get("content")
        if isinstance(message.get("parts"), list):
            found = turn(part_texts(message["parts"]))
        elif isinstance(content, str):
            found = turn([content])
        elif isinstance(content, list):
            found = turn(part_texts(content))
        else:
            found = None
        if found is not None:
            turns.append(found)
    return Messages(tuple(turns), any(_names_tools(message) for message in messages))


def within(lists: Sequence[Sequence[str]], root_first: bool) -> tuple[list[str], int]:
    """The turns of one trace from its lists of turns, in the order the lists are read, and how
    many lists were left out. The trace's list starts as the first. A later list that equals it
    or begins it changes nothing; one it begins replaces it (the call carries one more turn);
    while it is still the root's own, one it ends replaces it too (a root that carries only the
    new turn, under model calls that carry the history before it). Any other list is another
    context, whose user messages are not the customer's: left out and counted."""
    if not lists:
        return [], 0
    held = list(lists[0])
    of_root = root_first
    left = 0
    for later in lists[1:]:
        found = list(later)
        if found == held[: len(found)]:
            continue
        if len(found) > len(held) and found[: len(held)] == held:
            held, of_root = found, False
        elif of_root and len(found) > len(held) and found[len(found) - len(held) :] == held:
            held, of_root = found, False
        else:
            left += 1
    return held, left


def across(turns: Sequence[str], following: Sequence[str]) -> list[str]:
    """The next trace's turns joined onto the turns so far, after the longest run of turns that
    ends the turns so far and begins the next trace's: a trace that carries the whole history
    adds only what is new, and so does one whose history was cut short at the front."""
    for shared in range(min(len(turns), len(following)), 0, -1):
        if list(turns[len(turns) - shared :]) == list(following[:shared]):
            return [*turns, *following[shared:]]
    return [*turns, *following]


def finite(value: Any) -> Any:
    """A value as JSON can hold it: a number that is not finite as the word for it. It does not
    call itself: a file is read to 512 levels, more than half of what a Python may recurse."""
    top: list[Any] = [value]
    # each list or object still to be filled, and what it is filled from: its place is set to
    # the new one, whose own values are then walked in their turn
    todo: list[tuple[Any, Iterable[tuple[Any, Any]]]] = [(top, [(0, value)])]
    while todo:
        out, items = todo.pop()
        for key, held in items:
            if isinstance(held, float):
                out[key] = _finite_number(held)
            elif isinstance(held, Mapping):
                # the keys are set now, so that they stand in the order given
                out[key] = {str(name): None for name in held}
                todo.append((out[key], [(str(name), v) for name, v in held.items()]))
            elif isinstance(held, (list, tuple)):
                out[key] = [None] * len(held)
                todo.append((out[key], enumerate(held)))
            else:
                out[key] = held
    return top[0]


def _finite_number(value: float) -> float | str:
    if value != value:
        return "NaN"
    if value in (_INFINITY, -_INFINITY):
        return "Infinity" if value > 0 else "-Infinity"
    return value


# ---------- the readers ----------


def readers() -> list[str]:
    """The conversation readers in the install, in the order the import names its readers."""
    from poisson_trace.ingest import importing

    return [
        name for name in importing.present() if hasattr(importing.reader(name), "conversation")
    ]


def listing() -> dict[str, Any]:
    """What ``--readers`` prints: the schema and the conversation readers, and nothing else."""
    return {"schema": SCHEMA, "readers": readers()}


def stopped() -> dict[str, Any]:
    """The document Ctrl-C prints."""
    verdict, _, sentence = STOPPED.partition("  ")
    return {"schema": SCHEMA, "verdict": verdict, "sentence": sentence, "next": None}


def printed(document: Mapping[str, Any]) -> str:
    """A document as it is printed: two-space indentation, a final newline, characters outside
    ASCII as themselves. A character UTF-8 cannot write (a lone surrogate, from an escape in a
    file) is printed as U+FFFD."""
    text = json.dumps(document, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
    if text.isascii():
        return text
    return "".join("\ufffd" if 0xD800 <= ord(ch) <= 0xDFFF else ch for ch in text)


# ---------- the command, once its line is read ----------


def _files(tool: str, given: Sequence[str]) -> list[str]:
    """The files to read: the files given, or the reader's files of the one folder given, found
    without asking Prove whether the folder is a store."""
    from poisson_trace.ingest import folder

    if len(given) == 1 and folder.is_folder(given[0]):
        return [str(path) for path in folder.files_of(Path(given[0]), tool)]
    return list(given)


def _not_there(given: Sequence[str]) -> str | None:
    """The first file or folder given that is not there or cannot be opened for reading, as the
    caller wrote it."""
    for name in given:
        try:
            os.stat(name)
        except (OSError, ValueError):
            return name
        if not os.access(name, os.R_OK):
            return name
    return None


def document(ns: argparse.Namespace) -> dict[str, Any]:
    """The conversation ``ns.conversation`` of ``ns.files``, read by the reader ``ns.tool``
    under the declarations ``ns`` holds, as the document. ``look.Refused`` for a refusal, in
    the command's own words alone."""
    from poisson_trace.ingest import importing

    tool = str(ns.tool)
    given = [str(f) for f in ns.files]
    address = importing.pulls(tool)
    if address is not None and any(word.startswith(address) for word in given):
        raise look.Refused(
            "conversation reads files on this machine and never pulls; pull with "
            f"{SETTING_PULL}, then give it the raw copy"
        )
    refusal = look.prove_refusal(_DOES, _PROVE)
    if refusal is not None:
        raise look.Refused(refusal, *look.prove_nexts(_PROVE))
    missing = _not_there(given)
    if missing is not None:
        raise look.Refused(f"a file given is not there or cannot be read: {look.shown(missing)}")
    could_not = look.Refused(
        f"{look.shown(tool)} could not read these files as given; poisson-trace import "
        f"{look.shown(tool)} prints the reason"
    )
    try:
        ns.files = _files(tool, given)
        read: Read = importing.reader(tool).conversation(ns, str(ns.conversation))
    except NoRuns:
        raise look.Refused(
            "an experiment page's CSV holds no runs, so it holds no conversation's turns; export "
            f"the runs with {SETTING_EXPORT}"
        ) from None
    except Refusal:
        # the reader's own words can hold an id, a score or a version from the files
        raise could_not from None
    except NoSuch as e:
        raise look.Refused(
            f"the files hold no conversation with that id; conversations read: {e.read}"
        ) from None
    except Several as e:
        raise look.Refused(
            f"the files hold {e.found} conversations that id could mean, so none was printed; "
            f"conversations read: {e.read}"
        ) from None
    return _document(tool, read)


def _document(tool: str, read: Read) -> dict[str, Any]:
    import poisson_trace

    not_held = []
    if not read.turns:
        not_held.append(CUSTOMER_TEXT)
    if any(call.arguments is None for call in read.calls):
        not_held.append(TOOL_ARGUMENTS)
    if any(call.result is None for call in read.calls):
        not_held.append(TOOL_RESULTS)
    note = []
    if read.left_out:
        note.append(_NOTE_LEFT_OUT.format(n=read.left_out))
    if not read.calls and read.names_tools:
        note.append(_NOTE_TOOLS)
    if not read.turns and read.role_less:
        note.append(_NOTE_ROOT)
    return {
        "schema": SCHEMA,
        "reader": tool,
        "versions": {
            "trace": str(poisson_trace.__version__),
            "prove": str(look.prove_found()),
        },
        "id": read.id,
        "case": read.case,
        "turns": list(read.turns),
        "tool_calls": [
            {
                "name": call.name,
                "arguments": finite(call.arguments),
                "result": finite(call.result),
                "status": call.status,
                "at": call.at,
            }
            for call in read.calls
        ],
        "ended": read.ended,
        "not_held": not_held,
        "capture_setting": read.setting if not_held else None,
        "note": note,
        "readers": readers(),
    }

