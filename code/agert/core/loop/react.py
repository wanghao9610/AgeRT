"""ReAct execution loop that steps until a reply emits no tool calls."""

from __future__ import annotations

from typing import TYPE_CHECKING

from agert.core.registry import LOOPS

from .base import Loop

if TYPE_CHECKING:
    from agert.core.message import Message
    from agert.core.session.base import Session


@LOOPS.register("react")
class ReactLoop(Loop):
    """Run ``session.step()`` repeatedly until ``StepResult.done`` is ``True``."""

    async def run(self, session: Session) -> Message:
        """Advance turns until the model responds without requesting tools.

        Args:
            session: Opened ``Session`` executing model calls and tools.

        Returns:
            Final assistant ``Message`` containing no tool calls.
        """
        while True:
            result = await session.step()
            if result.done:
                return result.message
