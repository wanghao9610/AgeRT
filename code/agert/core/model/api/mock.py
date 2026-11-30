"""Offline mock ``Model`` implementation for deterministic testing and replay.

Replays a preconfigured sequence of replies in order without network I/O, and
falls back to echoing the most recent user message once scripted replies are
exhausted. Registered under ``"mock"`` in ``agert.core.registry.MODELS``.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import TYPE_CHECKING

from agert.core.message import Message
from agert.core.model.base import Model
from agert.core.model.schema import ModelRequest, ModelResponse, Usage
from agert.core.registry import MODELS

if TYPE_CHECKING:
    from collections.abc import Iterable
    from typing import Any


@MODELS.register("mock")
class MockModel(Model):
    """Offline model that replays a fixed sequence of scripted replies.

    Attributes:
        replies: Ordered list of scripted strings, ``Message`` instances, or
            serialized ``Message`` mappings emitted across consecutive
            ``generate`` calls.
        _next: Zero-based cursor tracking the next scripted reply to consume.
    """

    replies: list[str | Message | Mapping[str, Any]]
    _next: int

    def __init__(
        self, replies: Iterable[str | Message | Mapping[str, Any]] = ()
    ) -> None:
        """Initialize the mock model with an optional sequence of scripted replies.

        Args:
            replies: Iterable of plain-text strings, ``Message`` objects, or
                serialized ``Message`` mappings returned one per ``generate``
                call.
        """
        self.replies = list(replies)
        self._next = 0

    async def generate(self, request: ModelRequest) -> ModelResponse:
        """Return the next scripted reply, or echo the latest user message.

        Args:
            request: Model invocation payload used for fallback user-message
                echoing after scripted replies are exhausted.

        Returns:
            ``ModelResponse`` with empty ``Usage`` and ``"stop"`` finish reason.
        """
        if self._next < len(self.replies):
            reply = self.replies[self._next]
            self._next += 1
        else:
            # Fall back to echoing the latest user turn once scripted replies run out.
            reply = next(
                (m.text for m in reversed(request.messages) if m.role == "user"), ""
            )
        if isinstance(reply, str):
            reply = Message.of("assistant", reply)
        elif isinstance(reply, Mapping):
            reply = Message.from_dict(reply)
        return ModelResponse(reply, Usage(), "stop")
