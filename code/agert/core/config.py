"""Base configuration dataclass and top-level ``AgentConfig`` schema.

``Config`` and ``AgentConfig`` live inside ``agert.core`` rather than
``agert.configs`` because ``Agent.build`` depends on ``AgentConfig`` directly,
and ``agert.core`` must not import ``agert.configs`` (which pulls in plugin
modules and would introduce a circular dependency).
"""

from __future__ import annotations

from dataclasses import dataclass, field
# Keep Any and Self at runtime because agert.utils.serialization.convert.from_dict evaluates
# dataclass field hints via typing.get_type_hints(cls).
from typing import Any, Self

from agert.utils.serialization.convert import from_dict, to_dict


@dataclass(kw_only=True)
class Config:
    """Base of configuration dataclasses; ``type`` names the registered component.

    Attributes:
        type: Registry key identifying the component implementation represented
            by this configuration.
    """

    type: str = ""

    def to_dict(self) -> dict[str, Any]:
        """Serialize this configuration dataclass recursively into plain dicts and lists.

        Returns:
            Dictionary representation suitable for JSON serialization or
            registry ``build`` calls.
        """
        return to_dict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Self:
        """Instantiate this configuration class from a dictionary.

        Args:
            data: Plain dictionary whose keys match the dataclass ``init``
                fields; nested dataclasses are converted recursively.

        Returns:
            A populated instance of ``cls``.

        Raises:
            ValueError: If ``data`` contains an unknown field name.
        """
        return from_dict(cls, data)


@dataclass(kw_only=True)
class AgentConfig(Config):
    """Declarative configuration for all components of an ``Agent``.

    Each field holds the configuration dict for its corresponding component
    family rather than live objects; per-run execution state belongs to
    ``Session``.

    Attributes:
        type: Component type identifier, fixed by default to ``"agent"``.
        model: Model configuration dictionary resolved through ``MODELS``.
        loop: Loop configuration dictionary resolved through ``LOOPS`` to drive
            session execution.
        context: Context configuration dictionary resolved through ``CONTEXTS``
            controlling what history is sent on each model call.
        hooks: Ordered list of hook configuration dictionaries resolved through
            ``HOOKS``; execution limits belong to the budget hook.
        plugins: Ordered list of plugin configuration dictionaries resolved
            through ``PLUGINS``. Plugins are set up in list order and closed in
            reverse; tool names contributed by plugins must be unique.
        system: Base system prompt text; any fragments returned by plugin
            contributors are appended after it.
    """

    type: str = "agent"
    # Model backend configuration dictionary.
    model: dict[str, Any]
    # Loop configuration controlling how a session advances across turns.
    loop: dict[str, Any] = field(default_factory=lambda: {"type": "react"})
    # Context configuration selecting which history slice is sent per call.
    context: dict[str, Any] = field(default_factory=lambda: {"type": "full"})
    # Hook configurations in invocation order; limits belong to the budget hook.
    hooks: list[dict[str, Any]] = field(default_factory=list)
    # Plugin configurations in setup order (closed in reverse); exposed tools
    # must have distinct names.
    plugins: list[dict[str, Any]] = field(default_factory=list)
    # Base system prompt; plugin-contributed sections follow it.
    system: str = ""
