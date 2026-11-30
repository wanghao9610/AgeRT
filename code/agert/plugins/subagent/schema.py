"""Immutable subagent task schema and session depth resource key.

Defines ``DEPTH`` (used in ``session.resources`` to track nesting level across
recursive subagent calls) and ``SubagentTask``.
"""

from __future__ import annotations

from dataclasses import dataclass

# Key in ``session.resources`` holding how deeply a session is nested.
DEPTH: str = "subagent_depth"


@dataclass(frozen=True)
class SubagentTask:
    """Delegated unit of work passed to a ``Subagent`` implementation.

    Attributes:
        prompt: Natural-language task instructions for the child session.
        depth: Nesting depth of the child session (``1`` for a direct child of
            the main session).
    """

    prompt: str
    # 1 for a child of the main session.
    depth: int
