"""Base class for OpenAI-compatible backends outside OpenAI's own API.

Provides shared endpoint defaults, optional reasoning toggles (``thinking``),
and ``reasoning_effort`` forwarding on top of ``ChatModel``.
"""

from __future__ import annotations

from typing import Any, ClassVar

from .chat import ChatModel


class CompatModel(ChatModel):
    """Base adapter for OpenAI-compatible third-party and local backends.

    ``thinking`` turns the model's reasoning on or off, and ``effort`` sets its
    ``reasoning_effort``; ``None`` leaves the choice to the server.

    Attributes:
        default_url: Default API base URL used when ``base_url`` is omitted.
        default_key_env: Default environment variable holding the API key, or
            ``None`` for unauthenticated servers.
        thinking_key: Request payload key controlling reasoning, or ``None`` if
            the backend does not expose a binary reasoning switch.
        thinking_values: Two-element ``(off_value, on_value)`` pair mapped from
            ``bool(thinking)`` when constructing the request body.
        thinking: Configured reasoning toggle override, or ``None``.
        effort: Configured ``reasoning_effort`` level, or ``None``.
    """

    default_url: ClassVar[str | None] = None
    # Environment variable of the key; None for servers that need no key.
    default_key_env: ClassVar[str | None] = None
    # Request field that switches reasoning; None when there is no switch.
    thinking_key: ClassVar[str | None] = None
    # Values of that field for off and on.
    thinking_values: ClassVar[tuple[Any, Any]] = (False, True)

    def __init__(
        self,
        model: str,
        *,
        base_url: str | None = None,
        api_key_env: str | None = None,
        thinking: bool | None = None,
        effort: str | None = None,
        **kwargs: Any,
    ) -> None:
        """Initialize an OpenAI-compatible model adapter with reasoning controls.

        Args:
            model: Model identifier understood by the target server.
            base_url: Optional endpoint URL overriding ``default_url``.
            api_key_env: Optional environment variable name overriding
                ``default_key_env``.
            thinking: Optional boolean enabling or disabling reasoning on
                backends that define ``thinking_key``.
            effort: Optional ``reasoning_effort`` value forwarded in ``extra``.
            **kwargs: Additional client and sampling options forwarded to
                ``ChatModel.__init__``.

        Raises:
            ValueError: If ``thinking`` is specified on a subclass whose
                ``thinking_key`` is ``None``.
        """
        if thinking is not None and self.thinking_key is None:
            raise ValueError(f"{type(self).__name__} has no thinking switch")
        super().__init__(
            model,
            base_url=base_url or self.default_url,
            api_key_env=api_key_env or self.default_key_env,
            **kwargs,
        )
        self.thinking: bool | None = thinking
        self.effort: str | None = effort
        # None entries are stripped later by _given when building the body.
        self.extra["reasoning_effort"] = effort
        if thinking is not None:
            self.extra.update(self.thinking_body(self.thinking_values[bool(thinking)]))

    def thinking_body(self, value: Any) -> dict[str, Any]:
        """Build extra request fields that set the reasoning switch to ``value``.

        Args:
            value: Backend-specific value selected from ``thinking_values``.

        Returns:
            Dictionary merged into ``self.extra`` (and thus ``extra_body``).
        """
        return {self.thinking_key: value}
