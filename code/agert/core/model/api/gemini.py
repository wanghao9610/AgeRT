"""Google Gemini OpenAI-compatible Chat Completions API backend.

Exposes ``GeminiModel`` registered under ``"gemini"`` in
``agert.core.registry.MODELS``, preserving tool-call thought signatures via
``call_extra`` and wrapping Google-specific extensions inside
``extra_body["google"]``.
"""

from __future__ import annotations

from typing import Any, ClassVar

from agert.core.model.compat import CompatModel
from agert.core.registry import MODELS


@MODELS.register("gemini")
class GeminiModel(CompatModel):
    """Google Gemini backend via its OpenAI-compatible endpoint.

    Reasoning is configured via ``effort`` (or ``thinking_config``); Gemini 3
    and 4 models cannot disable reasoning completely. Gemini attaches thought
    signatures to tool calls in ``extra_content``, which must be echoed back
    across turns for subsequent requests to succeed.

    Attributes:
        default_url: Default Google Gemini OpenAI-compatible endpoint URL.
        default_key_env: Default environment variable holding the Gemini key.
        call_extra: Tool-call dictionary keys preserved across turns so thought
            signatures in ``extra_content`` round-trip unchanged.
        image_detail: Media resolution hint applied to encoded image blocks.
    """

    default_url: ClassVar[str] = "https://generativelanguage.googleapis.com/v1beta/openai/"
    default_key_env: ClassVar[str] = "GEMINI_API_KEY"
    # Holds the thought signature, without which Gemini 3 and later reject the
    # next request.
    call_extra: ClassVar[tuple[str, ...]] = ("extra_content",)

    image_detail: str | None

    def __init__(
        self,
        model: str,
        *,
        # Length and sampling.
        max_completion_tokens: int | None = None,
        stop: str | list[str] | None = None,
        seed: int | None = None,
        frequency_penalty: float | None = None,
        presence_penalty: float | None = None,
        # Output format and tools.
        response_format: dict[str, Any] | None = None,
        tool_choice: str | dict[str, Any] | None = None,
        web_search_options: dict[str, Any] | None = None,
        # Input.
        image_detail: str | None = None,
        # Service.
        service_tier: str | None = None,
        # Gemini's own features.
        thinking_config: dict[str, Any] | None = None,
        safety_settings: list[dict[str, Any]] | None = None,
        cached_content: str | None = None,
        **kwargs: Any,
    ) -> None:
        """Initialize the Google Gemini OpenAI-compatible backend.

        Args:
            model: Gemini model identifier (e.g., ``"gemini-2.5-pro"``).
            max_completion_tokens: Upper bound on generated tokens (equivalent
                to ``max_tokens`` on Gemini).
            stop: Stop string or list of stop strings.
            seed: Deterministic sampling seed.
            frequency_penalty: Token frequency penalty.
            presence_penalty: Token presence penalty.
            response_format: Structured output format (no recursive schemas).
            tool_choice: Tool selection policy; only sent together with tools.
            web_search_options: Google Search grounding dictionary (``{}``
                enables default search grounding).
            image_detail: Request-wide media resolution hint.
            service_tier: Service tier selector (``"standard"``, ``"flex"``, or
                ``"priority"``).
            thinking_config: Gemini-specific thinking settings dictionary; do
                not combine with ``effort``.
            safety_settings: List of category/threshold safety filter entries.
            cached_content: Resource name of a Gemini context cache
                (``"cachedContents/..."``).
            **kwargs: Base ``CompatModel`` / ``ChatModel`` arguments (such as
                ``base_url``, ``api_key_env``, ``effort``, ``temperature``,
                ``top_p``, ``max_tokens``).
        """
        super().__init__(model, **kwargs)
        self.image_detail = image_detail
        self.fields.update(
            max_completion_tokens=max_completion_tokens,
            stop=stop,
            seed=seed,
            frequency_penalty=frequency_penalty,
            presence_penalty=presence_penalty,
            response_format=response_format,
            tool_choice=tool_choice,
            web_search_options=web_search_options,
            service_tier=service_tier,
        )
        google = {
            "thinking_config": thinking_config,
            "safety_settings": safety_settings,
            "cached_content": cached_content,
        }
        # These go in a field that is itself called ``extra_body``.
        if google := {name: value for name, value in google.items() if value is not None}:
            self.extra["extra_body"] = {"google": google}
