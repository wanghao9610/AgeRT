"""Session plugin exposing the ``task`` tool for recursive subagent delegation.

Registers ``SubagentPlugin`` under ``PLUGINS["subagent"]``. It enforces a
configurable ``max_depth`` using ``session.resources[DEPTH]`` and delegates
subtasks to a ``Subagent`` runner (``SessionSubagent`` by default).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from agert.core.plugin import Plugin
from agert.core.registry import PLUGINS
from agert.plugins.tool import ToolResult, tool

from .schema import DEPTH, SubagentTask
from .session import SessionSubagent

if TYPE_CHECKING:
    from agert.core.session.base import Session

    from .base import Subagent


@PLUGINS.register("subagent")
class SubagentPlugin(Plugin):
    """Plugin adding a ``task`` tool that delegates work to a child session.

    Attributes:
        max_depth: Maximum permitted nesting depth (``1`` allows children of the
            main session but forbids grandchildren; ``0`` rejects all tasks).
        subagent: Optional ``Subagent`` runner implementation; defaults to
            ``SessionSubagent()`` during ``setup``.
    """

    def __init__(self, max_depth: int = 1, subagent: Subagent | None = None) -> None:
        """Initialize the subagent plugin with a nesting limit.

        Args:
            max_depth: Maximum subagent nesting depth allowed before returning
                an error ``ToolResult``.
            subagent: Optional ``Subagent`` implementation used to execute
                delegated tasks; defaults to ``SessionSubagent()``.
        """
        self.max_depth: int = max_depth
        self.subagent: Subagent | None = subagent

    async def setup(self, session: Session) -> None:
        """Register the ``task`` delegation tool on ``session``.

        Args:
            session: Active ``Session`` being initialized.
        """
        max_depth = self.max_depth
        subagent = self.subagent or SessionSubagent()

        # Keep the docstring concise because @tool uses inspect.getdoc(fn) as
        # the model-facing tool description; session uses Any because
        # function_schema calls inspect.signature(..., eval_str=True) on all
        # parameters before filtering excluded ones.
        @tool
        async def task(prompt: str, session: Any) -> str | ToolResult:
            """Give a subtask to a new agent session and return its final answer."""
            depth = session.resources.get(DEPTH, 0) + 1
            if depth > max_depth:
                return ToolResult.of(
                    f"subagent depth limit {max_depth} reached", is_error=True
                )
            result = await subagent.run(SubagentTask(prompt, depth), session)
            text = result.message.text if result.message else ""
            if result.stop:
                # Fall back to the last non-empty assistant text when Stop
                # aborted the child before a final reply message was returned.
                if not text:
                    text = next(
                        (
                            m.text
                            for m in reversed(result.messages)
                            if m.role == "assistant" and m.text
                        ),
                        "",
                    )
                message = f"Subagent stopped before completing the task: {result.stop}"
                return ToolResult.of(
                    f"{message}\n\n{text}" if text else message, is_error=True
                )
            return text

        session.add_tool(task)
