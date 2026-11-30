"""Immutable value objects for session replay state snapshots."""

from __future__ import annotations

from dataclasses import dataclass

from agert.core.message import Message
from agert.core.model.schema import Usage


@dataclass(frozen=True)
class Checkpoint:
    """State of a session captured at the end of a turn.

    Attributes:
        messages: Ordered tuple of ``Message`` objects accumulated up to the
            checkpointed turn.
        turn: Completed turn counter at the checkpoint boundary.
        usage: Cumulative token ``Usage`` recorded through the checkpointed
            turn.
        tool_calls: Total number of tool invocations executed so far.
    """

    messages: tuple[Message, ...] = ()
    turn: int = 0
    usage: Usage = Usage()
    tool_calls: int = 0
