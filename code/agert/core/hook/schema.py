"""Lifecycle hook points, payload-replacement rules, and normal stop signal."""

from __future__ import annotations

from enum import StrEnum


class HookPoint(StrEnum):
    """Named lifecycle events emitted during a ``Session`` execution.

    Attributes:
        START: Emitted once after plugins finish ``setup``.
        BEFORE_SUMMARY: Emitted before a compaction summarization model call.
        BEFORE_MODEL: Emitted before each step's model generation call.
        AFTER_MODEL: Emitted immediately after a model response returns.
        BEFORE_TOOL: Emitted prior to dispatching a tool call.
        AFTER_TOOL: Emitted after a tool call finishes or errors.
        TURN_END: Emitted at the end of a completed ``Session.step``.
        ERROR: Emitted when a non-``Stop`` exception escapes the session.
        END: Emitted unconditionally during session exit before plugin cleanup.
    """

    START = "start"
    BEFORE_SUMMARY = "before_summary"
    BEFORE_MODEL = "before_model"
    AFTER_MODEL = "after_model"
    BEFORE_TOOL = "before_tool"
    AFTER_TOOL = "after_tool"
    TURN_END = "turn_end"
    ERROR = "error"
    END = "end"


# Points whose data a hook may replace by returning a new value.
REPLACEABLE: frozenset[HookPoint] = frozenset(
    {
        HookPoint.BEFORE_SUMMARY,
        HookPoint.BEFORE_MODEL,
        HookPoint.AFTER_MODEL,
        HookPoint.BEFORE_TOOL,
        HookPoint.AFTER_TOOL,
    }
)


class Stop(Exception):
    """Exception raised by a hook to end a session normally without error.

    Attributes:
        reason: Machine-readable identifier explaining why the run stopped,
            surfaced on ``RunResult.stop``.
    """

    def __init__(self, reason: str) -> None:
        """Initialize the normal-stop signal with its reason label.

        Args:
            reason: Short identifier describing the triggered stop condition.
        """
        super().__init__(reason)
        self.reason: str = reason
