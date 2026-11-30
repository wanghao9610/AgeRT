"""Execution loop configurations controlling how a session advances turns.

Loop strategies govern turn progression (ReAct vs. plan-then-act), whereas
iteration and resource limits belong to ``BudgetHookConfig``.
"""

from __future__ import annotations

from dataclasses import dataclass

from agert.core.config import Config


@dataclass(kw_only=True)
class ReactLoopConfig(Config):
    """Loop strategy that steps repeatedly until a reply emits no tool calls.

    Attributes:
        type: Registry key identifying the ReAct loop (``"react"``).
    """

    type: str = "react"


@dataclass(kw_only=True)
class PlanLoopConfig(Config):
    """Loop strategy that runs an initial tool-free planning step before ReAct.

    Attributes:
        type: Registry key identifying the planning loop (``"plan"``).
        instruction: Prompt sent on the initial planning turn (without tools);
            the planning prompt itself is omitted from persisted history.
    """

    type: str = "plan"
    # Initial planning prompt; omitted from the session history afterward.
    instruction: str
