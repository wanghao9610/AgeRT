"""Plan-then-act execution loop extending ``ReactLoop``."""

from __future__ import annotations

from typing import TYPE_CHECKING

from agert.core.registry import LOOPS

from .react import ReactLoop

if TYPE_CHECKING:
    from agert.core.message import Message
    from agert.core.session.base import Session


@LOOPS.register("plan")
class PlanLoop(ReactLoop):
    """Run one tool-free planning step, then delegate to ``ReactLoop``.

    Attributes:
        instruction: Transient planning prompt injected only for the initial
            tool-free step without being persisted in ``session.messages``.
    """

    def __init__(self, instruction: str) -> None:
        """Initialize the plan-then-react execution loop.

        Args:
            instruction: Ephemeral user prompt asking the model to plan before
                executing tools.
        """
        self.instruction: str = instruction

    async def run(self, session: Session) -> Message:
        """Perform an initial tool-disabled planning step, then run ReAct steps.

        Args:
            session: Opened ``Session`` to plan and execute within.

        Returns:
            Final assistant ``Message`` produced by the subsequent ReAct loop.
        """
        # Disable tools on the planning turn so the model outlines steps first;
        # the assistant's plan remains in history while ``instruction`` stays ephemeral.
        await session.step(instruction=self.instruction, tools=False)
        return await super().run(session)
