"""Event-kind enumeration and error wrapper for the programmatic Python SDK."""

from __future__ import annotations

from enum import StrEnum
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from agert.core.session import RunResult


class EventKind(StrEnum):
    """Discriminator values for ``Event.kind`` yielded during an SDK ``Run``.

    Attributes:
        TEXT: Incremental or fallback assistant reply text (payload is ``str``).
        THOUGHT: Incremental or fallback model reasoning text (payload is
            ``str``).
        TOOL_CALL: Main-session tool invocation prior to approval/execution
            (payload is ``ToolCallBlock``).
        CHILD_CALL: Nested subagent tool invocation whose result is not emitted
            to the parent stream (payload is ``ToolCallBlock``).
        TOOL_RESULT: Completed main-session tool result (payload is
            ``ToolResultBlock``).
        END: Normal run completion payload carrying ``RunResult``; failed runs
            raise ``RunError`` instead of emitting this event.
    """

    # Incremental visible reply fragment (str).
    TEXT = "text"
    # Incremental reasoning/thinking fragment (str).
    THOUGHT = "thought"
    # Main-session tool call before execution (ToolCallBlock).
    TOOL_CALL = "tool_call"
    # Nested subagent tool call (ToolCallBlock); its result is omitted.
    CHILD_CALL = "child_call"
    # Main-session tool call completion (ToolResultBlock).
    TOOL_RESULT = "tool_result"
    # Normal run termination (RunResult); errors raise RunError instead.
    END = "end"


class RunError(Exception):
    """Exception raised when an SDK ``Run`` terminates due to an error.

    The underlying exception is chained as ``__cause__``, while ``result``
    captures partial messages, token usage, and completed turns up to failure.

    Attributes:
        result: Partial ``RunResult`` accumulated before the failure occurred,
            with ``stop == "error"``.
    """

    def __init__(self, error: BaseException, result: RunResult) -> None:
        """Initialize the error wrapper with the root cause and partial result.

        Args:
            error: Underlying exception raised by the loop, model, or approval
                callback.
            result: Partial ``RunResult`` snapshot captured when the run failed.
        """
        super().__init__(f"{type(error).__name__}: {error}")
        self.result: RunResult = result
