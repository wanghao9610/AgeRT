"""Provider-agnostic model request, response, and token usage schemas.

Defines the immutable value objects exchanged between the session/loop layer
and ``Model`` implementations.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from agert.core.message import Message


@dataclass(frozen=True)
class Usage:
    """Immutable token accounting record for one or more model calls.

    Attributes:
        input: Number of prompt/input tokens consumed.
        output: Number of completion/output tokens generated.
    """

    input: int = 0
    output: int = 0

    def __add__(self, other: Usage) -> Usage:
        """Combine two ``Usage`` records by summing input and output counts.

        Args:
            other: Another ``Usage`` instance to accumulate into a new total.

        Returns:
            New ``Usage`` holding the element-wise sum of both records.
        """
        return Usage(self.input + other.input, self.output + other.output)

    @property
    def total(self) -> int:
        """Return total token count across input and output.

        Returns:
            Sum of ``input`` and ``output`` tokens.
        """
        return self.input + self.output


@dataclass(frozen=True)
class ModelRequest:
    """Normalized inference request passed to ``Model.generate``.

    Attributes:
        system: System prompt instruction string for the turn.
        messages: Ordered tuple of conversation ``Message`` objects compiled by
            the context strategy.
        tools: Tuple of JSON-schema tool definitions in OpenAI function-tool
            format available for the model to call.
        on_delta: Optional callback invoked with visible text chunks during
            streaming responses.
        on_think_delta: Optional callback invoked with reasoning/thinking text
            chunks during streaming when supported by the backend.
    """

    system: str
    messages: tuple[Message, ...]
    tools: tuple[dict[str, Any], ...]
    # Receives streamed text increments.
    on_delta: Callable[[str], Any] | None = None
    # Receives streamed thinking text when the model exposes it.
    on_think_delta: Callable[[str], Any] | None = None


@dataclass(frozen=True)
class ModelResponse:
    """Normalized outcome returned by ``Model.generate``.

    Attributes:
        message: Assistant ``Message`` decoded from the backend reply.
        usage: Token ``Usage`` reported by the backend for this call.
        stop: Backend stop/finish reason (for example ``"stop"``,
            ``"tool_calls"``, ``"length"``, or ``"refusal"``).
    """

    message: Message
    usage: Usage
    stop: str
