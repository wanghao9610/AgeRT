"""Lifecycle hook configurations for execution budgets and event tracing.

Provides declarative schemas for hooks registered in ``HOOKS`` and attached to
an ``AgentConfig.hooks`` list.
"""

from __future__ import annotations

from dataclasses import dataclass

from agert.core.config import Config


@dataclass(kw_only=True)
class BudgetHookConfig(Config):
    """Execution limits for a session; ``None`` disables the corresponding cap.

    Limits are checked before the next model or tool call, so an in-flight call
    that crosses a threshold completes before the session stops with
    ``RunResult.stop`` set to the triggered limit's name.

    Attributes:
        type: Registry key identifying the budget hook (``"budget"``).
        max_turns: Maximum number of turns (each comprising a model call and its
            resulting tool calls), or ``None`` for unlimited turns.
        max_tokens: Maximum cumulative input and output tokens across all calls,
            including subagents and context summaries, or ``None`` for unlimited.
        max_tool_calls: Maximum number of tool invocations (including failed
            calls), or ``None`` for unlimited tool calls.
    """

    type: str = "budget"
    # Turn budget: one turn covers a model response and its associated tool calls.
    max_turns: int | None = None
    # Cumulative token budget across all calls, including subagents and summaries.
    max_tokens: int | None = None
    # Total tool-call budget, counting failed invocations as well.
    max_tool_calls: int | None = None


@dataclass(kw_only=True)
class TraceHookConfig(Config):
    """Configuration for appending full session events and messages to JSONL.

    Attributes:
        type: Registry key identifying the trace hook (``"trace"``).
        path: Filesystem path to the JSONL trace file to append to. Multiple
            sessions may share a file, though ``ReplayPluginConfig`` reads only
            the first recorded session.
    """

    type: str = "trace"
    # JSONL output path; shared files are valid, but replay reads only the first session.
    path: str
