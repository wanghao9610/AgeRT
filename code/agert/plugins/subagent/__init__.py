"""Subagent delegation plugin package for ``agert.plugins.subagent``.

Re-exports the ``DEPTH`` resource key, the abstract ``Subagent`` contract,
``SubagentTask``, the same-agent ``SessionSubagent`` runner, and
``SubagentPlugin`` which exposes the ``task`` delegation tool.
"""

from .base import Subagent
from .plugin import SubagentPlugin
from .schema import DEPTH, SubagentTask
from .session import SessionSubagent

__all__ = ["DEPTH", "SessionSubagent", "Subagent", "SubagentPlugin", "SubagentTask"]
