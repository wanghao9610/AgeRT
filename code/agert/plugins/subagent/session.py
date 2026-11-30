"""Child-session subagent runner using the parent session's ``Agent``.

Defines ``SessionSubagent``, which spawns a fresh ``Session`` from
``session.agent``, propagates nesting depth via ``DEPTH``, executes the task
prompt, and rolls child token usage back into the parent session.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from .base import Subagent
from .schema import DEPTH

if TYPE_CHECKING:
    from agert.core.session import RunResult
    from agert.core.session.base import Session

    from .schema import SubagentTask


class SessionSubagent(Subagent):
    """Execute a ``SubagentTask`` in a fresh child ``Session`` of the same agent."""

    async def run(self, task: SubagentTask, session: Session) -> RunResult:
        """Create a child session, run ``task.prompt``, and merge token usage.

        Args:
            task: Delegated prompt and nesting depth for the child session.
            session: Parent ``Session`` whose ``agent`` builds and runs the
                child session, and whose ``usage`` accumulates child costs.

        Returns:
            ``RunResult`` from running ``task.prompt`` in the child session.
        """
        child = session.agent.session()
        # Set depth before entering the session so plugins (e.g., CLI/Replay)
        # can distinguish child sessions from the root session during setup.
        child.resources[DEPTH] = task.depth
        # Share the parent's media store and policy so media:// references work in subagents.
        if "media" in session.resources:
            child.resources["media"] = session.resources["media"]
        if "media_policy" in session.resources:
            child.resources["media_policy"] = session.resources["media_policy"]
        try:
            return await session.agent.run(task.prompt, child)
        finally:
            # Always attribute child token usage to the parent, even on error.
            session.usage += child.usage
