"""Full-history context strategy that forwards all session messages verbatim."""

from __future__ import annotations

from typing import TYPE_CHECKING

from agert.core.registry import CONTEXTS

from .base import Context

if TYPE_CHECKING:
    from agert.core.session.base import Session

    from .schema import ContextView


@CONTEXTS.register("full")
class FullContext(Context):
    """Context strategy that sends the entire conversation history every step."""

    async def compile(self, session: Session) -> ContextView:
        """Compile a view containing every recorded message in ``session``.

        Args:
            session: Active session whose full ``messages`` list is included.

        Returns:
            ``ContextView`` containing the assembled system prompt, all session
            messages, and registered tool schemas.
        """
        return await self.view(session, session.messages)
