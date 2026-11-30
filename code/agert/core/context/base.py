"""Abstract context compiler contract for selecting model-visible history.

Defines ``Context``, which transforms mutable ``Session`` state into an
immutable ``ContextView`` prior to each model invocation.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING

from .schema import ContextView

if TYPE_CHECKING:
    from collections.abc import Iterable

    from agert.core.message import Message
    from agert.core.session.base import Session


class Context(ABC):
    """Abstract base class for strategies that build a ``ContextView`` per step."""

    @abstractmethod
    async def compile(self, session: Session) -> ContextView:
        """Build the ``ContextView`` to send to the model for the next call.

        Args:
            session: Active session providing history, tools, and resources.

        Returns:
            Compiled ``ContextView`` ready to construct a ``ModelRequest``.
        """
        ...

    async def system(self, session: Session) -> str:
        """Assemble the agent's system prompt followed by contributor outputs.

        Args:
            session: Active session whose ``agent.system`` and registered
                ``contributors`` supply prompt sections.

        Returns:
            Non-empty system prompt sections joined by blank lines.
        """
        parts: list[str] = [session.agent.system]
        for contribute in session.contributors:
            parts.append(await contribute(session))
        # Skip empty fragments so missing/inactive contributors leave no extra spacing.
        return "\n\n".join(part for part in parts if part)

    async def view(self, session: Session, messages: Iterable[Message]) -> ContextView:
        """Package selected messages with the compiled system prompt and tools.

        Args:
            session: Active session providing registered tools and contributors.
            messages: History messages selected by the concrete strategy.

        Returns:
            Frozen ``ContextView`` snapshot containing the system prompt,
            message tuple, and tool schema tuple.
        """
        tools = tuple(tool.schema() for tool in session.tools.values())
        return ContextView(await self.system(session), tuple(messages), tools)
