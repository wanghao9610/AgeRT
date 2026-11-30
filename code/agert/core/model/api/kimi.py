"""Moonshot Kimi OpenAI-compatible Chat Completions API backend.

Exposes ``KimiModel`` registered under ``"kimi"`` in
``agert.core.registry.MODELS``, configuring Moonshot API defaults and
``reasoning_content`` preservation across multi-turn tool calls.
"""

from __future__ import annotations

from typing import Any, ClassVar

from agert.core.model.compat import CompatModel
from agert.core.registry import MODELS


@MODELS.register("kimi")
class KimiModel(CompatModel):
    """Moonshot Kimi Chat Completions backend.

    K3 models always reason: configure ``effort`` as ``"low"``, ``"high"``, or
    ``"max"``, and leave ``temperature`` unset.

    Attributes:
        default_url: Default Moonshot OpenAI-compatible endpoint URL.
        default_key_env: Default environment variable holding the Moonshot key.
        reasoning_field: Message field carrying Kimi's reasoning trace across
            turns.
    """

    default_url: ClassVar[str] = "https://api.moonshot.ai/v1"
    default_key_env: ClassVar[str] = "MOONSHOT_API_KEY"
    reasoning_field: ClassVar[str] = "reasoning_content"

    def __init__(
        self,
        model: str,
        *,
        # Length and stopping.
        max_completion_tokens: int | None = None,
        stop: str | list[str] | None = None,
        # Output format and tools.
        response_format: dict[str, Any] | None = None,
        prediction: dict[str, Any] | None = None,
        tool_choice: str | dict[str, Any] | None = None,
        # Service.
        prompt_cache_key: str | None = None,
        prompt_cache_options: dict[str, Any] | None = None,
        safety_identifier: str | None = None,
        **kwargs: Any,
    ) -> None:
        """Initialize the Moonshot Kimi backend.

        Args:
            model: Kimi model identifier.
            max_completion_tokens: Upper bound on generated tokens including
                reasoning tokens (preferred over deprecated ``max_tokens``).
            stop: Up to 5 stop strings (32 bytes max each).
            response_format: Structured output format specification.
            prediction: Predicted output configuration for latency optimization.
            tool_choice: Tool selection policy; only sent together with tools.
            prompt_cache_key: Routing key for prompt prefix caching.
            prompt_cache_options: Prompt cache mode and TTL options.
            safety_identifier: Stable hashed end-user identifier.
            **kwargs: Base ``CompatModel`` / ``ChatModel`` arguments (such as
                ``base_url``, ``api_key_env``, ``effort``, ``temperature``,
                ``top_p``, ``max_tokens``).
        """
        super().__init__(model, **kwargs)
        self.fields.update(
            max_completion_tokens=max_completion_tokens,
            stop=stop,
            response_format=response_format,
            prediction=prediction,
            tool_choice=tool_choice,
            prompt_cache_key=prompt_cache_key,
            prompt_cache_options=prompt_cache_options,
            safety_identifier=safety_identifier,
        )
