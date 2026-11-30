"""Budget enforcement hook that raises ``Stop`` when session limits are hit."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from agert.core.registry import HOOKS

from .base import Hook
from .schema import HookPoint, Stop

if TYPE_CHECKING:
    from agert.core.session.base import Session


@HOOKS.register("budget")
class BudgetHook(Hook):
    """Enforce optional turn, total-token, and tool-call limits on a session.

    Checks limits immediately before model/summary requests and tool executions
    so an in-progress call that pushes usage past a threshold still completes
    before the next call is blocked with ``Stop``.

    Attributes:
        points: Subscribed lifecycle points (``BEFORE_SUMMARY``,
            ``BEFORE_MODEL``, and ``BEFORE_TOOL``).
        max_turns: Maximum number of completed turns allowed, or ``None``.
        max_tokens: Maximum cumulative token count allowed, or ``None``.
        max_tool_calls: Maximum number of dispatched tool calls allowed, or
            ``None``.
    """

    points: tuple[HookPoint, ...] = (
        HookPoint.BEFORE_SUMMARY,
        HookPoint.BEFORE_MODEL,
        HookPoint.BEFORE_TOOL,
    )

    def __init__(
        self,
        max_turns: int | None = None,
        max_tokens: int | None = None,
        max_tool_calls: int | None = None,
    ) -> None:
        """Configure session resource limits.

        Args:
            max_turns: Turn limit enforced before model or summary calls.
            max_tokens: Cumulative token limit enforced before model or summary
                calls.
            max_tool_calls: Tool-invocation limit enforced before each tool
                call.
        """
        self.max_turns: int | None = max_turns
        self.max_tokens: int | None = max_tokens
        self.max_tool_calls: int | None = max_tool_calls

    async def on(self, point: HookPoint, session: Session, data: Any) -> None:
        """Check configured limits and raise ``Stop`` if any limit is reached.

        Args:
            point: Lifecycle point triggering the check.
            session: Active session providing ``turn``, ``usage``, and
                ``tool_calls`` counters.
            data: Unused event payload passed by the hook dispatcher.

        Raises:
            Stop: With reason ``"max_turns"``, ``"max_tokens"``, or
                ``"max_tool_calls"`` when the corresponding limit is met or
                exceeded.
        """
        if point in (HookPoint.BEFORE_SUMMARY, HookPoint.BEFORE_MODEL):
            if self.max_turns is not None and session.turn >= self.max_turns:
                raise Stop("max_turns")
            if self.max_tokens is not None and session.usage.total >= self.max_tokens:
                raise Stop("max_tokens")
        elif self.max_tool_calls is not None and session.tool_calls >= self.max_tool_calls:
            raise Stop("max_tool_calls")
