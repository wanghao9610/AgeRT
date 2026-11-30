"""Lifecycle hook that installs tool guards and forwards events to the UI."""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING, Any

from agert.core.hook import Hook, HookPoint
from agert.plugins.subagent import DEPTH

from .guard import GuardedTool

if TYPE_CHECKING:
    from agert.core.model.schema import ModelRequest
    from agert.core.session.base import Session
    from agert.plugins.cli.plugin import CLIPlugin


class TerminalHook(Hook):
    """Bridge between ``Session`` lifecycle hooks and a ``Follower``/``Terminal``.

    On ``HookPoint.START``, wraps all registered session tools with
    ``GuardedTool``. During execution, routes main-session model and tool
    events to ``plugin.terminal`` while filtering nested subagent sessions down
    to ``child_called`` notifications.

    Attributes:
        points: Subscribed lifecycle points (``START``, ``BEFORE_MODEL``,
            ``AFTER_MODEL``, ``BEFORE_TOOL``, and ``AFTER_TOOL``).
        plugin: Owning ``CLIPlugin`` providing ``terminal`` and ``permission``.
    """

    points: tuple[HookPoint, ...] = (
        HookPoint.START,
        HookPoint.BEFORE_MODEL,
        HookPoint.AFTER_MODEL,
        HookPoint.BEFORE_TOOL,
        HookPoint.AFTER_TOOL,
    )

    def __init__(self, plugin: CLIPlugin) -> None:
        """Initialize the hook bound to a ``CLIPlugin`` instance.

        Args:
            plugin: ``CLIPlugin`` whose ``terminal`` and ``permission`` this hook
                uses during session execution.
        """
        self.plugin: CLIPlugin = plugin

    async def on(
        self, point: HookPoint, session: Session, data: Any
    ) -> ModelRequest | None:
        """Handle a session lifecycle event and forward it to the interface.

        Args:
            point: Lifecycle event currently firing.
            session: Active main or subagent ``Session`` emitting the event.
            data: Event payload (``None`` at ``START``, ``ModelRequest`` at
                ``BEFORE_MODEL``, ``ModelResponse`` at ``AFTER_MODEL``,
                ``ToolCallBlock`` at ``BEFORE_TOOL``, or ``ToolResultBlock`` at
                ``AFTER_TOOL``).

        Returns:
            Updated ``ModelRequest`` with streaming callbacks attached on
            ``BEFORE_MODEL`` for the main session, or ``None`` otherwise.
        """
        terminal = self.plugin.terminal
        if point is HookPoint.START:
            # Wrap tools at START because all plugins have finished registering
            # their tools by this point (works for both main and child sessions).
            for name, tool in session.tools.items():
                session.tools[name] = GuardedTool(tool, self.plugin)
        elif session.resources.get(DEPTH):
            # Subagent sessions only surface tool calls to the UI so nested
            # model text/thinking streams do not interleave with the main turn.
            if point is HookPoint.BEFORE_TOOL:
                terminal.child_called(data)
        elif point is HookPoint.BEFORE_MODEL:
            terminal.model_called()
            return replace(
                data, on_delta=terminal.model_wrote, on_think_delta=terminal.model_thought
            )
        elif point is HookPoint.AFTER_MODEL:
            terminal.model_replied(data)
        elif point is HookPoint.BEFORE_TOOL:
            await terminal.tool_called(data, session)
        else:
            terminal.tool_returned(data)
        return None
