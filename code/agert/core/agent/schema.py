"""Immutable specification schema for an assembled agent.

This module defines ``Spec``, the frozen container holding the resolved model,
loop, context compiler, hooks, plugins, and base system prompt that compose an
``Agent`` independent of any per-run ``Session`` state.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from agert.core.context import Context
from agert.core.hook import Hook
from agert.core.loop import Loop
from agert.core.model import Model
from agert.core.plugin import Plugin


@dataclass(frozen=True)
class Spec:
    """An agent's immutable recipe containing resolved components without run state.

    Attributes:
        model: Model backend responsible for generating completions.
        loop: Execution loop driver that orchestrates turns within a session.
        context: Context compiler that builds system prompts, history views, and
            tool schemas per step.
        hooks: Ordered tuple of lifecycle hooks attached to every session.
        plugins: Ordered tuple of plugins whose shallow copies are set up per
            session and closed in reverse order.
        system: Base system prompt prepended before any plugin-contributed text.
    """

    model: Model
    loop: Loop
    context: Context
    hooks: tuple[Hook, ...] = field(default_factory=tuple)
    plugins: tuple[Plugin, ...] = field(default_factory=tuple)
    system: str = ""
