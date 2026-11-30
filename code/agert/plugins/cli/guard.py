"""Permission-checking tool wrapper that gates execution on user approval."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, Any

from .schema import Answer, Approval

if TYPE_CHECKING:
    from agert.core.plugin.schema import SessionTool, ToolOutput
    from agert.core.session.base import Session
    from agert.plugins.cli.plugin import CLIPlugin


class GuardedTool:
    """Proxy wrapping a ``SessionTool`` to enforce ``Permission`` before execution.

    Satisfies the ``SessionTool`` protocol by forwarding ``schema`` and delegating
    ``execute`` to the underlying tool once permitted or explicitly approved.

    Attributes:
        tool: Wrapped ``SessionTool`` implementation executed when allowed.
        plugin: Owning ``CLIPlugin`` supplying ``permission`` and ``terminal``.
        name: Tool identifier mirrored from ``tool.name`` for session lookup.
    """

    def __init__(self, tool: SessionTool, plugin: CLIPlugin) -> None:
        """Initialize the approval wrapper around a registered session tool.

        Args:
            tool: Underlying ``SessionTool`` to guard.
            plugin: ``CLIPlugin`` instance holding active permissions and
                interface handles.
        """
        self.tool: SessionTool = tool
        self.plugin: CLIPlugin = plugin
        self.name: str = tool.name

    def schema(self) -> dict[str, Any]:
        """Return the wrapped tool's OpenAI function-calling schema unchanged.

        Returns:
            Dictionary describing the underlying tool's name, description, and
            JSON Schema parameters.
        """
        return self.tool.schema()

    async def execute(self, args: dict[str, Any], session: Session) -> ToolOutput:
        """Execute the wrapped tool after checking or requesting permission.

        Args:
            args: Parsed JSON argument mapping supplied by the model's tool call.
            session: Active ``Session`` in which the tool call is running.

        Returns:
            ``ToolOutput`` produced by the wrapped tool.

        Raises:
            asyncio.CancelledError: When the approval prompt returns anything
                other than ``Answer.YES`` or ``Answer.ALWAYS``; raised as
                ``CancelledError`` (a ``BaseException``) so ``Session._call``
                aborts the run rather than turning the refusal into a tool error
                for the model.
        """
        permission = self.plugin.permission
        if not permission.allows(self.name):
            answer = await self.plugin.terminal.ask(Approval(self.name, args, session))
            if answer is Answer.ALWAYS:
                permission.remember(self.name)
            elif answer is not Answer.YES:
                # Raise CancelledError (not Exception) so the run stops immediately
                # instead of returning a recoverable error message to the model.
                raise asyncio.CancelledError
        return await self.tool.execute(args, session)
