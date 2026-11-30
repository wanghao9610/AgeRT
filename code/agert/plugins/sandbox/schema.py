"""Immutable result schema for commands executed inside a ``Sandbox``."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class CommandResult:
    """Captured output and exit status from a sandboxed shell command.

    Attributes:
        stdout: Decoded standard output text (possibly truncated).
        stderr: Decoded standard error text (possibly truncated).
        code: Process exit code; ``124`` indicates command timeout.
    """

    stdout: str
    stderr: str
    code: int
