"""The import: ``poisson-trace import``, and the console script ``poisson-trace-import``.

``poisson-trace import TOOL FILE [FILE ...] --store ROOT --run NAME`` reads the files with the
tool's reader, writes one new run through the writer, and prints a summary that ends with the
Trace command to run next. ``poisson-trace-import`` is the same command under its first name:
the main command hands it every word but ``import``, so both print the same bytes. Options may
come before or after the tool. A refusal is one ``error:`` line on stderr, exit 1, nothing
written; a wrong command line exits 2; Ctrl-C and an unexpected failure follow the look
(``poisson_trace.look``).

A thin caller of the Python API: it reads the command line, calls
``poisson_trace.api.import_run`` once with what was typed, and prints what the result gives.
The readers, their options and the import's work are ``poisson_trace.ingest.importing``,
reached through ``api``; ``READERS``, ``module_name``, ``reader`` and ``present`` are kept
here for what imports them.

A config's ``[signals]`` field mappings stand in for a reader's flags when the command line
leaves them out: they are filled into the command line before it is parsed, so each reader's
help and its refusal of a missing flag are as they were, and a flag given wins.

``poisson-trace conversation READER FILE [FILE ...] --conversation ID --with-text --json`` is
read here too (``conversation``), since it takes each reader's own options as the import does.
It prints one conversation of the files as JSON and writes nothing; what it reads and prints
is ``poisson_trace.ingest.conversation``, reached through ``api``. Its refusals are its own,
checked in one order, and none holds a word from the files or the conversation's id: the id is
taken off the command line before a parser sees it. ``--with-text`` is checked before the
config or any file is opened. An unexpected failure prints the class of what was raised and
writes no errors log, and there is no ``--debug``: a traceback can carry the text being read.
"""

from __future__ import annotations

import argparse
import functools
import json
import sys
from collections.abc import Callable, Mapping, Sequence
from typing import Any

from poisson_trace import api, look

_Further = Callable[[argparse.Namespace], int]

SCHEMA = "poisson-trace.import/1"

PROG = "poisson-trace import"
CONVERSATION = "poisson-trace conversation"

# the command's own option, which stays where it is written
_KEPT = ("--version",)

_ABOUT = """\
Read the result files another tool already wrote and write them as one new run of a store in
Prove's format, for Poisson Trace's verbs to read. One import is one version: import the old
version and the new one into the same store, then compare them with poisson-trace fix-check.
A store is the folder Prove keeps runs in; a case is one test case or question of the tool's
files, and the rows that share a case are its repeats.

A folder of results may be given in place of the files, and in place of the tool too
(poisson-trace import ./results --store trace-store): its files are found by the readers'
own detectors and read as one run, named after the folder unless --run names it.
"""

READERS: tuple[str, ...] = api._readers()


def module_name(tool: str) -> str:
    """The reader module of the tool ``tool``: its name with ``-`` as ``_``."""
    return api._module_name(tool)


def reader(tool: str) -> Any:
    """The reader module of the tool ``tool``."""
    return api._reader(tool)


def present() -> tuple[str, ...]:
    """The readers whose modules are in the install, in the order ``READERS`` names them."""
    return api._present()


def _examples(commands: Sequence[str]) -> str | None:
    return "examples:\n" + "".join(f"  {c}\n" for c in commands) if commands else None


def _build_parser(
    present: Sequence[str],
) -> tuple[look.Parser, dict[str, look.Parser], dict[str, _Further]]:
    modules = {name: reader(name) for name in present}
    shown = [module.EXAMPLE for module in modules.values() if hasattr(module, "EXAMPLE")]
    parser = look.Parser(prog=PROG, description=_ABOUT, epilog=_examples(shown))
    parser.add_argument(
        "--version", action="store_true", help="print the versions of Trace, Prove and Python"
    )
    parser.add_argument(
        "--plain",
        action="store_true",
        help="print plain text with no colour, as on a pipe; may come before or after the tool",
    )
    parser.add_argument("--debug", action="store_true", help=argparse.SUPPRESS)
    tools = parser.add_subparsers(dest="tool", metavar="TOOL", title="tools")
    subs: dict[str, look.Parser] = {}
    further: dict[str, _Further] = {}
    for name, module in modules.items():
        about = (module.__doc__ or name).strip().splitlines()[0]
        example = getattr(module, "EXAMPLE", None)
        sub = tools.add_parser(
            name,
            help=about,
            description=getattr(module, "DESCRIPTION", about),
            epilog=_examples([example] if example else []),
        )
        sub.add_argument(
            "files",
            nargs="+",
            metavar="FILE",
            help="a result file of the tool's, repeatable, or one folder of them: its files of "
            "the tool's are read as one run, and a folder holding more than one run is refused",
        )
        sub.add_argument(
            "--store",
            metavar="ROOT",
            help="the store to write the run into, made if it is not there, or the name of a "
            "store trace.toml names (default: the store trace.toml names)",
        )
        sub.add_argument(
            "--config",
            metavar="PATH",
            help="the config file to read (default: trace.toml in the current folder, if any)",
        )
        sub.add_argument(
            "--run",
            metavar="NAME",
            help="the new run's name, which the store must not hold yet (default: the folder's "
            "name, for a folder; for files there is none, and it is required)",
        )
        sub.add_argument(
            "--started",
            metavar="ISO-8601",
            help="when this version's run started, with its zone, such as "
            "2026-09-05T18:54:07Z (default: read from the files)",
        )
        sub.add_argument(
            "--verdicts",
            metavar="FILE",
            help="a .csv or .jsonl file of outcomes, scores, failure kinds and feedback to join "
            "onto the rows, by case or else by input; it fills what the files left out and is "
            "refused where it differs from what they recorded (no default)",
        )
        sub.add_argument(
            "--json", action="store_true", help="print the summary as JSON instead of text"
        )
        sub.add_argument(
            "--debug",
            action="store_true",
            help="on an unexpected failure, print its details on stderr as well as in the log",
        )
        module.add_arguments(sub)
        subs[name] = sub
        for extra, (add, run) in getattr(module, "FURTHER", {}).items():
            about = (run.__doc__ or extra).strip().splitlines()[0]
            subs[extra] = tools.add_parser(extra, help=about, description=about)
            add(subs[extra])
            further[extra] = run
    return parser, subs, further


@functools.cache
def parsers() -> tuple[look.Parser, dict[str, look.Parser], dict[str, _Further]]:
    """The import's parser, each reader's and each further command's, for this install,
    built once (as ``cli.parsers`` is)."""
    return _build_parser(present())


# the flags every tool's parser has, the import's own: never a reader's option
_OWN = ("files", "store", "config", "run", "started", "verdicts", "json", "debug", "help")


def _end(args: Sequence[str]) -> int:
    """Where the options of the command line end: at ``--``, after which every word is a file."""
    words = list(args)
    return words.index("--") if "--" in words else len(words)


def _config_word(args: Sequence[str]) -> str | None:
    """The value ``--config`` carries on the command line, the last when it is given twice."""
    found = None
    words = list(args[: _end(args)])
    for i, word in enumerate(words):
        if word == "--config" and i + 1 < len(words):
            found = words[i + 1]
        elif word.startswith("--config="):
            found = word[len("--config=") :]
    return found


def _with_stand_ins(args: Sequence[str], tool: str, filled: Mapping[str, Any]) -> list[str]:
    """The command line with the flags ``[signals]`` stands in for (``filled``, by dest)
    filled in where the line leaves them out, before the ``--`` that ends its options. A cut
    from the config with no side on the line reads below. For a table, the form the line reads
    (its outcome column, or its score column) is the one filled, and the outcome form when the
    line says neither and the config gives both."""
    end = _end(args)
    out, files = list(args[:end]), list(args[end:])
    given = {w.split("=", 1)[0] for w in out if w.startswith("--")}
    held = dict(filled)
    if tool == "table":
        by_outcome = bool({"--outcome-column", "--failed"} & given)
        by_score = bool({"--score-column", "--cut", "--below", "--above"} & given)
        if by_outcome or (not by_score and "outcome_column" in held):
            held.pop("score_column", None)
            held.pop("cut", None)
        if by_score:
            held.pop("outcome_column", None)
    for dest, value in held.items():
        flag = "--" + dest.replace("_", "-")
        if flag in given:
            continue
        if dest == "cut":
            out.append(f"--cut={float(value)!r}")
            if not {"--below", "--above"} & given:
                out.append("--below")
        else:
            # joined by "=": a value that opens with a dash would read as an option of its own
            out.append(f"{flag}={value}")
    return out + files


def main(argv: Sequence[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    return look.run(PROG, args, _main, ())


def _main(session: look.Session) -> int:
    if look.json_asked(session.argv):
        # known from the words alone, before the parsers are built: Ctrl-C at any point after
        # this prints the import's stop document, and stdout stays one document
        session.render = _stopped_json
    parser, subs, further = parsers()
    every = [parser, *subs.values()]
    valued = look.takes_value(every)
    # with the parsers built, a word that is an option's value is no longer read as --json
    session.render = _stopped_json if look.asks(session.argv, valued, "--json") else None
    if look.version_asked(session.argv, valued, PROG):
        look.out(look.version_line())
        return look.DONE
    known = look.options(every)
    args, at = look.verb_first(session.argv, valued, _KEPT, known, PROG, past_end=True)
    try:
        return _read(session, parser, subs, further, args, at)
    except api.Refusal as e:
        raise _raised(e) from None


def _read(
    session: look.Session,
    parser: look.Parser,
    subs: Mapping[str, look.Parser],
    further: Mapping[str, _Further],
    args: list[str],
    at: int | None,
) -> int:
    if at is not None and args[at] not in subs and api._is_folder(args[at]):
        # a folder in the tool's place: the tool is the one whose files it holds, and the folder
        # is a file of the line, after the -- that ends the options where there is one
        folder, rest = args[at], args[at + 1 :]
        end = _end(rest) + 1 if "--" in rest else 0
        named = _config_word(args)
        settings = api.load_config(named) if named is not None else api._config_here()
        tool = api._import_folder_tool(
            folder, api._typed(args).get("store"), None if settings is None else settings._held
        )
        args = [*args[:at], tool, *rest[:end], folder, *rest[end:]]
    if at is not None and args[at] not in subs:
        api._not_a_report(args[at:])
        raise look.Refused(
            f"unknown tool {look.shown(args[at])}; this install reads: "
            f"{', '.join(subs) or 'nothing'}",
            f"{PROG} --help",
        )
    config: Any = None
    if at is not None and args[at] not in further:
        # the config is read before the command line is parsed, so that what [signals] stands
        # in for is on the line when the reader's required flags are checked
        word = _config_word(args)
        config = api.load_config(word) if word is not None else api._config_here()
        if config is not None:
            filled = api._stand_ins(args[at], config, args)
            if filled:
                args = _with_stand_ins(args, args[at], filled)
        if word is not None:
            config = word
    ns, extra = parser.parse_known_args(args)
    if ns.tool is None:
        raise look.Usage(
            f"no tool was given; this install reads: {', '.join(subs) or 'nothing'}",
            f"{PROG} --help",
        )
    if extra:
        subs[ns.tool].error(f"unrecognized arguments: {' '.join(extra)}")
    folders = [] if ns.tool in further else [f for f in ns.files if api._is_folder(f)]
    if ns.tool not in further and not folders and ns.run is None:
        subs[ns.tool].error("the following arguments are required: --run")
    if len(folders) > 1 or (folders and len(ns.files) > 1):
        subs[ns.tool].error(
            "a folder is given alone, in place of the files: give one folder, or files"
        )
    if ns.tool not in further:
        said = api._import_usage(ns)
        if said is not None:
            subs[ns.tool].error(said)
    session.debug = bool(getattr(ns, "debug", False))
    if ns.tool in further:
        return further[ns.tool](ns)
    options = args[: _end(args)]
    typed = {w.split("=", 1)[0] for w in options if w.startswith("--")}
    kwargs: dict[str, Any] = {}
    for action in subs[ns.tool]._actions:
        if not action.option_strings or action.dest not in ("run", "started", "verdicts"):
            continue
        if set(action.option_strings) & typed:
            kwargs[action.dest] = getattr(ns, action.dest)
    if config is not None:
        kwargs["config"] = config
    kwargs.update(_reader_flags(subs[ns.tool], ns, options))
    result = api.import_run(ns.store, ns.tool, list(ns.files), **kwargs)
    if ns.json:
        # the text says each of these itself
        for note in result.notes:
            look.err(f"note: {note}\n")
    look.out(result.to_json() if ns.json else result.to_markdown())
    return int(result.exit_code)


def _reader_flags(
    parser: look.Parser, ns: argparse.Namespace, args: Sequence[str]
) -> dict[str, Any]:
    """The reader's flags typed, each as its keyword with the value the parser gave, in the
    order typed."""
    by_flag = {o: a for a in parser._actions if a.dest not in _OWN for o in a.option_strings}
    out: dict[str, Any] = {}
    for word in args:
        if word.startswith("-") and word != "-":
            action = by_flag.get(word.split("=", 1)[0])
            if action is not None:
                name = max(action.option_strings, key=len).lstrip("-").replace("-", "_")
                out[name] = getattr(ns, action.dest)
    return out


def _raised(e: api.Refusal) -> BaseException:
    """The API's refusal as the command prints it: its notes first, then one ``error:`` line
    with the commands under it, at its exit code."""
    for note in e.notes:
        look.err(f"note: {note}\n")
    if e.exit_code == look.USAGE:
        return look.Usage(e.message, *e.next)
    if e.exit_code == look.FAILED:
        return look.Failed(e.message)
    return look.Refused(e.message, *e.next)


# ---------- poisson-trace conversation ----------

_CONVERSATION_ABOUT = """\
Print one conversation of your trace files to standard output as one JSON document: the
customer's turns, the tool calls with their arguments and results, whether it ended, and what
the files did not hold. This is the one command that prints text from your traces. It prints to
standard output and keeps nothing: no file is written, no store is made, nothing is sent.

The files are read as poisson-trace import READER reads them, so the reader's own options are
given as they were given to the import; poisson-trace conversation READER --help lists them.
The conversation is named by its id in the files, which the rows imported from them hold as
source_id.
"""
_CONVERSATION_EXAMPLES = (
    "poisson-trace conversation otel traces/new.jsonl --episode-from trace \\",
    "    --case-from attr:case.id --outcome-from status --conversation ID --with-text --json",
    "poisson-trace conversation --readers --json",
)
_WITH_TEXT = (
    "conversation prints one conversation's customer text, tool arguments and tool results to "
    "standard output and keeps none of it; give --with-text to print them"
)
_ONE_ID = "--conversation takes one conversation's source id, once"


def _conversation_options(parser: look.Parser) -> None:
    """The command's own three options, shown as required in the usage line; the command
    checks each itself, so that a missing one is its own refusal."""
    for action in (
        parser.add_argument(
            "--conversation",
            metavar="ID",
            help="the conversation's id in the files, as an imported row holds it in source_id: "
            "the next word, whatever it begins with (no default)",
        ),
        parser.add_argument(
            "--with-text",
            action="store_true",
            help="say that the customer's text, the tool arguments and the tool results are to "
            "be printed; without it nothing is opened and nothing is printed (no default)",
        ),
        parser.add_argument(
            "--json",
            action="store_true",
            help="print the conversation as JSON, the one form it is printed in (required)",
        ),
    ):
        parser.show_required(action)


def _build_conversation(readers: Sequence[str]) -> tuple[look.Parser, dict[str, look.Parser]]:
    parser = look.Parser(
        prog=CONVERSATION,
        description=_CONVERSATION_ABOUT,
        epilog=_examples(_CONVERSATION_EXAMPLES),
    )
    _conversation_options(parser)
    parser.add_argument(
        "--readers",
        action="store_true",
        help="print the readers that read conversations and read no file; given with --json "
        "alone",
    )
    tools = parser.add_subparsers(dest="tool", metavar="READER", title="readers")
    subs: dict[str, look.Parser] = {}
    for name in readers:
        module = reader(name)
        about = (module.__doc__ or name).strip().splitlines()[0]
        sub = tools.add_parser(
            name,
            help=about,
            description=(
                f"Print one conversation of these files as JSON, read as poisson-trace import "
                f"{name} reads\nthem: give the options that import took. Nothing is written."
            ),
        )
        sub.add_argument(
            "files",
            nargs="+",
            metavar="FILE",
            help="a trace file of the reader's, repeatable, or one folder of them: its files of "
            "the reader's are read together",
        )
        sub.add_argument(
            "--config",
            metavar="PATH",
            help="the config file whose [signals] stand in for the reader's options left out "
            "(default: trace.toml in the current folder, if any)",
        )
        sub.add_argument(
            "--started",
            metavar="ISO-8601",
            help="taken as the import takes it, and not read: no run is written",
        )
        sub.add_argument(
            "--verdicts",
            metavar="FILE",
            help="taken as the import takes it, and never opened: no outcome is read",
        )
        _conversation_options(sub)
        module.add_arguments(sub)
        subs[name] = sub
    return parser, subs


@functools.cache
def conversation_parsers() -> tuple[look.Parser, dict[str, look.Parser]]:
    """The parser of ``conversation`` and each conversation reader's, for this install, built
    once."""
    return _build_conversation(api._conversation_readers())


def conversation(argv: Sequence[str] | None = None) -> int:
    """``poisson-trace conversation``, given every word of the command line but the verb."""
    args = list(sys.argv[1:] if argv is None else argv)
    return look.run(CONVERSATION, args, _conversation, ())


class _Line:
    """A command line as its words alone say it, before any parser reads it: ``words`` are the
    words that are no option and no option's value; ``given`` each option given; ``help`` whether
    help is asked, and ``before_help`` the first word before it that is no option; ``ids`` the
    values ``--conversation`` was given (the word after it, whatever that begins with), and
    ``no_id`` whether it ends the line, given with none; ``rest`` the line with
    ``--conversation`` and its value taken off, so that an id never reaches a parser, whose
    errors quote the command line, and ``first_at`` where the first of ``words`` stands in it.
    After ``--`` every word is one of ``words``."""

    def __init__(self, args: Sequence[str], valued: set[str]) -> None:
        self.words: list[str] = []
        self.given: list[str] = []
        self.ids: list[str] = []
        self.rest: list[str] = []
        self.help = self.no_id = False
        self.before_help: str | None = None
        self.first_at: int | None = None
        i = 0
        while i < len(args):
            word = args[i]
            if word == "--":
                if self.first_at is None and i + 1 < len(args):
                    self.first_at = len(self.rest) + 1
                self.words += args[i + 1 :]
                self.rest += args[i:]
                break
            if not word.startswith("-") or word == "-":
                if self.first_at is None:
                    self.first_at = len(self.rest)
                self.words.append(word)
                self.rest.append(word)
                i += 1
                continue
            name, equals, value = word.partition("=")
            self.given.append(name)
            if name in ("-h", "--help") and not self.help:
                self.help, self.before_help = True, self.words[0] if self.words else None
            if name == "--conversation":
                if equals:
                    self.ids.append(value)
                elif i + 1 < len(args):
                    self.ids.append(args[i + 1])
                    i += 1
                else:
                    self.no_id = True
            else:
                self.rest.append(word)
                if not equals and name in valued and i + 1 < len(args):
                    self.rest.append(args[i + 1])
                    i += 1
            i += 1


def _conversation(session: look.Session) -> int:
    # under --json stdout is one JSON document, so Ctrl-C at any point prints the stop document;
    # and nothing that goes wrong here is written anywhere but as one line
    if look.json_asked(session.argv):
        session.render = lambda line: api._conversation_stopped()
    try:
        return _converse(session)
    except (look.Usage, look.Refused, look.Failed):
        raise
    except Exception as e:
        raise look.Failed(api._conversation_failure(e)) from None


def _converse(session: look.Session) -> int:
    parser, subs = conversation_parsers()
    _, imports, _ = parsers()
    valued = look.takes_value([parser, *subs.values(), *imports.values()])
    line = _Line(session.argv, valued)
    takes = look.listed(list(subs)) if subs else "nothing"
    if line.help:
        asked = subs.get(line.before_help or "", parser)
        look.out(asked.format_help())
        return look.DONE
    if "--readers" in line.given:
        if line.words or set(line.given) - {"--readers", "--json"}:
            raise look.Usage("--readers is given with --json alone")
    if "--json" not in line.given:
        raise look.Usage("conversation prints JSON alone: give --json")
    if "--readers" in line.given:
        look.out_utf8(api._conversation_listing())
        return look.DONE
    if not line.words:
        raise look.Usage(f"no reader was given; conversation takes: {takes}")
    tool = line.words[0]
    if tool not in subs:
        raise look.Refused(
            f"{look.shown(tool)} reads no conversations; conversation takes: {takes}",
            f"{CONVERSATION} --readers --json",
        )
    if "--store" in line.given or "--run" in line.given:
        raise look.Usage("conversation writes no run: leave out --store and --run")
    if line.given.count("--conversation") != 1 or line.no_id or line.ids[0] == "":
        raise look.Usage(_ONE_ID)
    if "--with-text" not in line.given:
        raise look.Refused(_WITH_TEXT)
    # from here the config and the files may be opened: the caller asked for the text
    # the reader word is taken off where it stands: the same word may be an option's value
    args = [word for at, word in enumerate(line.rest) if at != line.first_at]
    word = _config_word(args)
    try:
        config = api.load_config(word) if word is not None else api._config_here()
    except api.Refusal as e:
        raise look.Usage(e.message, *e.next) from None
    if config is not None:
        filled = api._stand_ins(tool, config, args)
        if filled:
            args = _with_stand_ins(args, tool, filled)
    sub = subs[tool]
    ns, extra = sub.parse_known_args(args)
    if extra:
        sub.error(f"unrecognized arguments: {' '.join(extra)}")
    folders = [f for f in ns.files if api._is_folder(f)]
    if len(folders) > 1 or (folders and len(ns.files) > 1):
        sub.error("a folder is given alone, in place of the files: give one folder, or files")
    ns.tool = tool
    said = api._import_usage(ns)
    if said is not None:
        sub.error(said)
    ns.conversation = line.ids[0]
    look.out_utf8(api._conversation(ns))
    return look.DONE


def _stopped_json(line: str) -> str:
    """The stopped line as the import's JSON document: stdout stays one document."""
    verdict, _, sentence = line.partition("  ")
    doc = {"schema": SCHEMA, "verdict": verdict, "sentence": sentence, "next": None}
    return json.dumps(doc, indent=2) + "\n"


if __name__ == "__main__":
    raise SystemExit(main())
