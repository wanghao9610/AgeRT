"""Schema returned by a single ``Session.step`` execution."""

from __future__ import annotations

from dataclasses import dataclass

from agert.core.message import Message


@dataclass(frozen=True)
class StepResult:
    """Outcome of one model-and-tools turn returned to an enclosing ``Loop``.

    Attributes:
        message: Assistant ``Message`` produced in this step (with any
            disallowed tool calls stripped when ``tools=False``).
        done: ``True`` if ``message`` contained no tool calls, indicating the
            model produced a terminal reply for the current loop.
    """

    message: Message
    # Whether the step made no tool calls.
    done: bool
