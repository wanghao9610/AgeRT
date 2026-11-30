"""DeepSeek OpenAI-compatible Chat Completions API backend.

Exposes ``DeepSeekModel`` registered under ``"deepseek"`` in
``agert.core.registry.MODELS``, configuring DeepSeek's reasoning toggle,
``reasoning_content`` preservation across tool-calling turns, and provider
extensions.
"""

from __future__ import annotations

from typing import Any, ClassVar

from agert.core.model.compat import CompatModel
from agert.core.registry import MODELS


@MODELS.register("deepseek")
class DeepSeekModel(CompatModel):
    """DeepSeek Chat Completions backend with toggleable reasoning output.

    DeepSeek's API requires earlier reasoning traces to be echoed back in
    ``reasoning_content`` during multi-turn tool execution, which ``ChatModel``
    handles automatically via ``reasoning_field``.

    Attributes:
        default_url: Default DeepSeek API base URL.
        default_key_env: Default environment variable holding the DeepSeek key.
        thinking_key: Request field name toggling reasoning mode.
        thinking_values: Pair of ``(off, on)`` payloads for ``thinking_key``.
        reasoning_field: Response/request message field carrying reasoning text.
        image_detail: Optional image resolution hint applied to image blocks.
    """

    default_url: ClassVar[str] = "https://api.deepseek.com"
    default_key_env: ClassVar[str] = "DEEPSEEK_API_KEY"
    thinking_key: ClassVar[str] = "thinking"
    thinking_values: ClassVar[tuple[dict[str, str], dict[str, str]]] = (
        {"type": "disabled"},
        {"type": "enabled"},
    )
    # With tools, the API requires the earlier reasoning to be sent back.
    reasoning_field: ClassVar[str] = "reasoning_content"

    image_detail: str | None

    def __init__(
        self,
        model: str = "deepseek-v4-flash",
        *,
        # Output.
        stop: str | list[str] | None = None,
        response_format: dict[str, Any] | None = None,
        # Tools.
        tool_choice: str | dict[str, Any] | None = None,
        # Input.
        image_detail: str | None = None,
        # Service.
        user_id: str | None = None,
        safety_check: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> None:
        """Initialize the DeepSeek backend.

        Args:
            model: DeepSeek model identifier.
            stop: Up to 16 stop strings (512 bytes max each) halting generation.
            response_format: Structured output format (``text`` or
                ``json_object``).
            tool_choice: Tool selection policy; only sent together with tools.
            image_detail: Resolution hint applied to encoded image blocks.
            user_id: End-user identifier (up to 512 bytes, no personal data) for
                review, caching, and scheduling isolation.
            safety_check: Content moderation configuration dictionary.
            **kwargs: Base ``CompatModel`` / ``ChatModel`` arguments (such as
                ``base_url``, ``api_key_env``, ``thinking``, ``effort``,
                ``temperature``, ``top_p``, ``max_tokens``).
        """
        super().__init__(model, **kwargs)
        self.image_detail = image_detail
        self.fields.update(
            stop=stop,
            response_format=response_format,
            tool_choice=tool_choice,
        )
        # Provider-specific fields outside OpenAI's SDK schema go into extra_body.
        self.extra.update(
            user_id=user_id,
            safety_check=safety_check,
        )
