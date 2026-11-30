"""Schema describing the compiled context snapshot sent to a model call."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from agert.core.message import Message


@dataclass(frozen=True)
class ContextView:
    """Immutable view of system prompt, messages, and tools for one model call.

    Attributes:
        system: Assembled system prompt combining the agent prompt and any
            session contributor outputs.
        messages: Ordered sequence of messages visible to the model for this
            step.
        tools: JSON schemas of the tools exposed in this call in OpenAI
            function-calling format.
    """

    system: str
    messages: tuple[Message, ...]
    # JSON schemas of the tools exposed in this call.
    tools: tuple[dict[str, Any], ...]
