"""Sliding-window context strategy that retains the opening prompt and tail."""

from __future__ import annotations

from typing import TYPE_CHECKING

from agert.core.registry import CONTEXTS

from .base import Context

if TYPE_CHECKING:
    from agert.core.session.base import Session

    from .schema import ContextView


@CONTEXTS.register("window")
class WindowContext(Context):
    """Keep the first user message and the most recent ones, ``max_messages`` at most.

    A window never starts inside a tool call's results; when the latest tool
    exchange alone is longer than the limit, it is kept whole.

    Attributes:
        max_messages: Target upper bound on the number of messages included in
            the compiled view (exceeded only if the latest tool exchange alone
            exceeds the limit).
    """

    def __init__(self, max_messages: int) -> None:
        """Initialize the sliding-window context strategy.

        Args:
            max_messages: Maximum number of messages to keep when trimming
                history, including the preserved initial user message.
        """
        self.max_messages: int = max_messages

    async def compile(self, session: Session) -> ContextView:
        """Compile a trimmed view preserving the first user turn and recent tail.

        Args:
            session: Active session providing the full conversation history.

        Returns:
            ``ContextView`` with at most ``max_messages`` messages when possible,
            never splitting a trailing tool-result sequence from its call.
        """
        messages = session.messages
        if self.max_messages <= 0:
            return await self.view(session, [])
        if len(messages) <= self.max_messages:
            return await self.view(session, messages)
        first = next((i for i, m in enumerate(messages) if m.role == "user"), None)
        # Reserve one slot for the initial user message only when it can fit
        # alongside at least one tail message.
        reserve = 1 if first is not None and self.max_messages > 1 else 0
        start = max(0, len(messages) - (self.max_messages - reserve))
        # Move forward past the results of a call whose assistant message is out of window.
        while start < len(messages) and messages[start].role == "tool":
            start += 1
        # If the trailing tool exchange fills the entire suffix, walk backward so
        # the assistant message that issued those tool calls is included too.
        if start == len(messages):
            start = len(messages) - 1
            while start > 0 and messages[start].role == "tool":
                start -= 1
        kept = messages[start:]
        if reserve and first is not None and first < start:
            kept = [messages[first], *kept]
        return await self.view(session, kept)
