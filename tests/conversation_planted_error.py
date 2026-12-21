"""An exception class of the tests' own, in a module of its own, for the conversation command's
unexpected-failure path: the audit runner raises it while the command reads a trace file. Not a
test module and not collected."""

from __future__ import annotations


class PlantedReadFailure(Exception):
    """Raised in place of a read, with a marker as its message."""
