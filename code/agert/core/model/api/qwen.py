"""Alibaba Qwen (DashScope Model Studio) OpenAI-compatible API backend.

Exposes ``QwenModel`` registered under ``"qwen"`` in
``agert.core.registry.MODELS``, supporting DashScope's ``enable_thinking``
switch, ``reasoning_content`` preservation, and Alibaba Model Studio extensions
for search, code interpretation, vision resolution, and prompt caching.
"""

from __future__ import annotations

from typing import Any, ClassVar

from agert.core.model.compat import CompatModel
from agert.core.registry import MODELS


@MODELS.register("qwen")
class QwenModel(CompatModel):
    """Alibaba Qwen (Model Studio) Chat Completions backend.

    The default address targets the legacy mainland DashScope endpoint; Alibaba
    recommends using each workspace's dedicated endpoint
    ``https://{WorkspaceId}.{region}.maas.aliyuncs.com/compatible-mode/v1``.
    Some open-source checkpoints only answer streamed requests (triggered by
    setting ``on_delta`` or ``on_think_delta`` on ``ModelRequest``).

    Attributes:
        default_url: Default legacy DashScope compatible-mode base URL.
        default_key_env: Default environment variable holding the DashScope key.
        thinking_key: Request field name (``"enable_thinking"``) toggling
            reasoning mode.
        reasoning_field: Message field carrying Qwen reasoning text.
        image_detail: Optional image resolution hint applied to image blocks.
    """

    default_url: ClassVar[str] = "https://dashscope.aliyuncs.com/compatible-mode/v1"
    default_key_env: ClassVar[str] = "DASHSCOPE_API_KEY"
    thinking_key: ClassVar[str] = "enable_thinking"
    reasoning_field: ClassVar[str] = "reasoning_content"

    image_detail: str | None

    def __init__(
        self,
        model: str,
        *,
        # Reasoning.
        thinking_budget: int | None = None,
        preserve_thinking: bool | None = None,
        clear_thinking: bool | None = None,
        # Length and sampling.
        max_completion_tokens: int | None = None,
        stop: str | list[str] | None = None,
        seed: int | None = None,
        top_k: int | None = None,
        frequency_penalty: float | None = None,
        presence_penalty: float | None = None,
        repetition_penalty: float | None = None,
        # Output format and tools.
        response_format: dict[str, Any] | None = None,
        tool_choice: str | dict[str, Any] | None = None,
        parallel_tool_calls: bool | None = None,
        tool_stream: bool | None = None,
        enable_search: bool | None = None,
        search_options: dict[str, Any] | None = None,
        enable_code_interpreter: bool | None = None,
        # Input.
        image_detail: str | None = None,
        vl_high_resolution_images: bool | None = None,
        # Service.
        prompt_cache_options: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> None:
        """Initialize the Alibaba Qwen (Model Studio) backend.

        Args:
            model: Qwen or Model Studio hosted model identifier.
            thinking_budget: Maximum reasoning token budget per request.
            preserve_thinking: Whether reasoning from earlier turns stays in
                context for multi-turn requests.
            clear_thinking: Reverse thinking-retention switch for GLM models
                hosted on Alibaba Model Studio.
            max_completion_tokens: Upper bound on generated tokens including
                reasoning tokens (supported by newer models).
            stop: Stop string or list of stop strings.
            seed: Deterministic sampling seed in ``[0, 2147483647]``.
            top_k: Top-k sampling cutoff (values above 100 disable top-k).
            frequency_penalty: Token frequency penalty (``qwen4-max`` only).
            presence_penalty: Token presence penalty in ``[-2.0, 2.0]``.
            repetition_penalty: Repetition penalty factor (> 0; 1.0 disables).
            response_format: Structured output format specification.
            tool_choice: Tool selection policy; only sent together with tools.
            parallel_tool_calls: Whether multiple tool calls may be emitted per
                turn; only sent together with tools.
            tool_stream: Whether to stream array and object tool-call
                arguments incrementally; only sent together with tools.
            enable_search: Whether to enable Model Studio built-in web search.
            search_options: Web search strategy and forcing options.
            enable_code_interpreter: Whether to enable the built-in code
                interpreter tool.
            image_detail: Resolution hint applied to encoded image blocks.
            vl_high_resolution_images: Whether to raise the per-image token
                budget to 16384 tokens for vision-language models.
            prompt_cache_options: Prompt cache mode and TTL configuration.
            **kwargs: Base ``CompatModel`` / ``ChatModel`` arguments (such as
                ``base_url``, ``api_key_env``, ``thinking``, ``effort``,
                ``temperature``, ``top_p``, ``max_tokens``).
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
            parallel_tool_calls=parallel_tool_calls,
        )
        # DashScope-specific parameters unsupported by OpenAI's SDK go into extra_body.
        self.extra.update(
            thinking_budget=thinking_budget,
            preserve_thinking=preserve_thinking,
            clear_thinking=clear_thinking,
            top_k=top_k,
            repetition_penalty=repetition_penalty,
            tool_stream=tool_stream,
            enable_search=enable_search,
            search_options=search_options,
            enable_code_interpreter=enable_code_interpreter,
            vl_high_resolution_images=vl_high_resolution_images,
            prompt_cache_options=prompt_cache_options,
        )
