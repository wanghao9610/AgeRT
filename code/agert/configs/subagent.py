"""Subagent delegation plugin configuration.

Defines ``SubagentPluginConfig`` for exposing the ``task`` tool, which delegates
a prompt to a nested session of the same agent up to a configured recursion
depth.
"""

from __future__ import annotations

from dataclasses import dataclass

from agert.core.config import Config


@dataclass(kw_only=True)
class SubagentPluginConfig(Config):
    """Plugin configuration exposing the ``task`` subagent delegation tool.

    Attributes:
        type: Registry key identifying the subagent plugin (``"subagent"``).
        max_depth: Maximum nesting depth allowed for child sessions; a direct
            child of the main session runs at depth ``1``, and ``0`` rejects all
            subagent tasks.
    """

    type: str = "subagent"
    # Main session sits at depth 0, its direct children at depth 1; 0 blocks all tasks.
    max_depth: int = 1
