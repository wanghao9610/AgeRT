"""MiniMax OpenAI-compatible Chat Completions API backend.

Exposes ``MiniMaxModel`` registered under ``"minimax"`` in
``agert.core.registry.MODELS``, enabling ``reasoning_split`` so reasoning traces
arrive in ``reasoning_content`` instead of inline content tags, and permitting
both image and video media blocks.
"""

from __future__ import annotations

from typing import Any, ClassVar

from agert.core.model.compat import CompatModel
from agert.core.registry import MODELS


@MODELS.register("minimax")
class MiniMaxModel(CompatModel):
    """MiniMax Chat Completions backend.

    Leave ``thinking`` on or unset for M3.1-Flash, which always reasons;
    ``effort`` applies only to that model. ``temperature`` has no effect on
    MiniMax reasoning models.

    Attributes:
        default_url: Default MiniMax OpenAI-compatible API endpoint URL.
        default_key_env: Default environment variable holding the MiniMax key.
        thinking_key: Request field name toggling reasoning mode.
        thinking_values: Pair of ``(off, on)`` payloads using MiniMax's
            ``"disabled"`` / ``"adaptive"`` types.
        reasoning_field: Message field receiving split reasoning text.
        media_kinds: Media MIME prefixes accepted by MiniMax (image and video).
    """

    default_url: ClassVar[str] = "https://api.minimax.io/v1"
    default_key_env: ClassVar[str] = "MINIMAX_API_KEY"
    thinking_key: ClassVar[str] = "thinking"
    thinking_values: ClassVar[tuple[dict[str, str], dict[str, str]]] = (
        {"type": "disabled"},
        {"type": "adaptive"},
    )
    reasoning_field: ClassVar[str] = "reasoning_content"
    media_kinds: ClassVar[tuple[str, ...]] = ("image", "video")

    def __init__(
        self,
        model: str,
        *,
        # Length.
        max_completion_tokens: int | None = None,
        # Service.
        service_tier: str | None = None,
        **kwargs: Any,
    ) -> None:
        """Initialize the MiniMax Chat Completions backend.

        Args:
            model: MiniMax model identifier.
            max_completion_tokens: Upper bound on generated tokens including
                reasoning tokens (preferred over deprecated ``max_tokens``).
            service_tier: Service tier selector (``"standard"`` or
                ``"priority"``).
            **kwargs: Base ``CompatModel`` / ``ChatModel`` arguments (such as
                ``base_url``, ``api_key_env``, ``thinking``, ``effort``,
                ``temperature``, ``top_p``, ``max_tokens``).
        """
        super().__init__(model, **kwargs)
        self.fields.update(
            max_completion_tokens=max_completion_tokens,
            service_tier=service_tier,
        )
        # Without it, M3 may leave the reasoning inside the content.
        self.extra["reasoning_split"] = True
