"""ByteDance Doubao API backend via Volcengine Ark.

Exposes ``DoubaoModel`` registered under ``"doubao"`` in
``agert.core.registry.MODELS``, configuring Volcengine Ark defaults, reasoning
toggles, and encrypted reasoning round-tripping across turns.
"""

from __future__ import annotations

from typing import Any, ClassVar

from agert.core.model.compat import CompatModel
from agert.core.registry import MODELS


@MODELS.register("doubao")
class DoubaoModel(CompatModel):
    """ByteDance Doubao (Volcengine Ark) OpenAI-compatible backend.

    Ark returns a readable reasoning summary in ``reasoning_content`` alongside
    an opaque ``encrypted_content`` field; both are preserved on ``ThinkBlock``
    and replayed across turns via ``reasoning_field`` and ``reasoning_extra``.

    Attributes:
        default_url: Default Volcengine Ark v3 base URL.
        default_key_env: Default environment variable holding the Ark API key.
        thinking_key: Request field name toggling reasoning mode.
        thinking_values: Pair of ``(off, on)`` payloads for ``thinking_key``.
        reasoning_field: Message field carrying the reasoning summary text.
        reasoning_extra: Additional message fields preserved alongside
            reasoning across turns.
    """

    default_url: ClassVar[str] = "https://ark.cn-beijing.volces.com/api/v3"
    default_key_env: ClassVar[str] = "ARK_API_KEY"
    thinking_key: ClassVar[str] = "thinking"
    thinking_values: ClassVar[tuple[dict[str, str], dict[str, str]]] = (
        {"type": "disabled"},
        {"type": "enabled"},
    )
    # The reasoning field is a summary; the original comes encrypted beside it.
    reasoning_field: ClassVar[str] = "reasoning_content"
    reasoning_extra: ClassVar[tuple[str, ...]] = ("encrypted_content",)

    def __init__(
        self,
        model: str,
        *,
        # Length and sampling.
        max_completion_tokens: int | None = None,
        stop: str | list[str] | None = None,
        frequency_penalty: float | None = None,
        presence_penalty: float | None = None,
        logit_bias: dict[str, float] | None = None,
        # Output format and tools.
        response_format: dict[str, Any] | None = None,
        tool_choice: str | dict[str, Any] | None = None,
        parallel_tool_calls: bool | None = None,
        web_search_options: dict[str, Any] | None = None,
        # Service.
        service_tier: str | None = None,
        prompt_cache_key: str | None = None,
        **kwargs: Any,
    ) -> None:
        """Initialize the Volcengine Ark Doubao backend.

        Args:
            model: Endpoint or model identifier configured in Volcengine Ark.
            max_completion_tokens: Upper bound on generated tokens including
                reasoning tokens.
            stop: Stop string or list of stop strings.
            frequency_penalty: Token frequency penalty in ``[-2.0, 2.0]``.
            presence_penalty: Token presence penalty in ``[-2.0, 2.0]``.
            logit_bias: Mapping from token ID string to bias in
                ``[-100.0, 100.0]``.
            response_format: Structured output specification.
            tool_choice: Tool selection policy; only sent together with tools.
            parallel_tool_calls: Whether multiple tool calls may be emitted per
                turn; only sent together with tools.
            web_search_options: Built-in web search configuration dictionary.
            service_tier: Service tier selector (``"auto"``, ``"default"``,
                ``"fast"``, or ``"flex"``).
            prompt_cache_key: Routing key for prompt prefix caching.
            **kwargs: Base ``CompatModel`` / ``ChatModel`` arguments (such as
                ``base_url``, ``api_key_env``, ``thinking``, ``effort``,
                ``temperature``, ``top_p``, ``max_tokens``).
        """
        super().__init__(model, **kwargs)
        self.fields.update(
            max_completion_tokens=max_completion_tokens,
            stop=stop,
            frequency_penalty=frequency_penalty,
            presence_penalty=presence_penalty,
            logit_bias=logit_bias,
            response_format=response_format,
            tool_choice=tool_choice,
            parallel_tool_calls=parallel_tool_calls,
            web_search_options=web_search_options,
            service_tier=service_tier,
            prompt_cache_key=prompt_cache_key,
        )
