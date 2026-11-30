"""Abstract model backend contract for ``agert.core.model``.

All provider adapters (cloud APIs, OpenAI-compatible servers, local engines,
and test mocks) implement ``Model`` so the agent loop and session layers remain
provider-agnostic.
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from .schema import ModelRequest, ModelResponse


class Model(ABC):
    """Abstract base class defining the asynchronous inference contract."""

    @abstractmethod
    async def generate(self, request: ModelRequest) -> ModelResponse:
        """Execute a single model turn and return the decoded response.

        Args:
            request: Normalized prompt, conversation history, tool schemas, and
                optional streaming callbacks for the turn.

        Returns:
            Assistant message, token usage statistics, and stop reason.

        Raises:
            RuntimeError: If the underlying backend fails, times out, or
                returns a malformed or truncated response.
        """
        ...
