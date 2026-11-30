"""Abstract contract for subagent task execution.

Defines ``Subagent``, decoupling ``SubagentPlugin`` from how a delegated
``SubagentTask`` is executed (for example, in a child session of the same agent
via ``SessionSubagent``).
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING

from agert.core.session import RunResult

from .schema import SubagentTask

if TYPE_CHECKING:
    from agert.core.session.base import Session


class Subagent(ABC):
    """Abstract base class for executing delegated ``SubagentTask`` prompts."""

    @abstractmethod
    async def run(self, task: SubagentTask, session: Session) -> RunResult:
        """Run ``task`` on behalf of the calling parent ``session``.

        Args:
            task: Delegated task prompt and child nesting depth.
            session: Active parent ``Session`` requesting the delegation.

        Returns:
            ``RunResult`` produced by executing the child task.
        """
        ...
