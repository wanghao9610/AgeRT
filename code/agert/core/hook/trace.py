"""JSONL event tracing hook for session observability and state restoration."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from agert.core.registry import HOOKS
from agert.core.session.schema import Event
from agert.utils.files.persistence import append_jsonl

from .base import Hook
from .schema import HookPoint

if TYPE_CHECKING:
    from pathlib import Path

    from agert.core.session.base import Session


@HOOKS.register("trace")
class TraceHook(Hook):
    """Append one line per hook point to ``path``.

    A ``turn_end`` event also holds the session state at that turn, so the
    session can be restored from the file. Each line carries the session id,
    because sessions (a subagent's too) may share one file.

    Attributes:
        path: Destination JSONL file path written atomically line-by-line via
            locked append.
    """

    def __init__(self, path: str | Path) -> None:
        """Initialize the trace hook targeting ``path``.

        Args:
            path: File path where serialized session events are appended.
        """
        self.path: str | Path = path

    async def on(self, point: HookPoint, session: Session, data: Any) -> None:
        """Serialize the lifecycle event and append it to the JSONL trace file.

        Args:
            point: Lifecycle event being recorded.
            session: Active session providing ``id``, ``turn``, and (on
                ``TURN_END``) full checkpoint state.
            data: Event payload attached to the serialized ``Event``.
        """
        if point is HookPoint.TURN_END:
            # Snapshot full session state on turn boundaries so replay/resume
            # can reconstruct the conversation without replaying earlier turns.
            data = {
                "message": data,
                "messages": session.messages,
                "usage": session.usage,
                "tool_calls": session.tool_calls,
            }
        event = Event(point, session.turn, data).to_dict()
        append_jsonl(self.path, {"session": session.id, **event})
