"""Base class for locally served inference engines with OpenAI-compatible APIs.

Shared by the vLLM and SGLang backends to manage engine-specific sampling,
multimodal processor, scheduling, and ``chat_template_kwargs`` parameters.
"""

from __future__ import annotations

from typing import Any, ClassVar

from .compat import CompatModel


class ServedModel(CompatModel):
    """Shared base adapter for vLLM and SGLang OpenAI-compatible servers.

    ``thinking_key`` is forwarded inside ``chat_template_kwargs`` rather than
    as a top-level request field.

    Attributes:
        media_kinds: Multimodal content part prefixes accepted by local
            inference servers (``"image"``, ``"video"``, ``"audio"``).
    """

    media_kinds: ClassVar[tuple[str, ...]] = ("image", "video", "audio")

    def __init__(
        self,
        model: str,
        *,
        # Length and stopping.
        max_completion_tokens: int | None = None,
        min_tokens: int | None = None,
        stop: str | list[str] | None = None,
        stop_token_ids: list[int] | None = None,
        ignore_eos: bool | None = None,
        # Sampling.
        seed: int | None = None,
        top_k: int | None = None,
        min_p: float | None = None,
        frequency_penalty: float | None = None,
        presence_penalty: float | None = None,
        repetition_penalty: float | None = None,
        logit_bias: dict[str, float] | None = None,
        # Output format and tools.
        response_format: dict[str, Any] | None = None,
        skip_special_tokens: bool | None = None,
        tool_choice: str | dict[str, Any] | None = None,
        parallel_tool_calls: bool | None = None,
        # Input.
        chat_template_kwargs: dict[str, Any] | None = None,
        mm_processor_kwargs: dict[str, Any] | None = None,
        # Scheduling and cache.
        priority: int | None = None,
        cache_salt: str | None = None,
        **kwargs: Any,
    ) -> None:
        """Initialize a served-engine model adapter with engine request options.

        Args:
            model: Model identifier or checkpoint path served by the engine.
            max_completion_tokens: Maximum output tokens including reasoning.
            min_tokens: Minimum tokens generated before EOS is permitted.
            stop: Stop string or list of stop strings terminating generation.
            stop_token_ids: Token IDs that terminate generation when emitted.
            ignore_eos: Whether to continue generating past the EOS token.
            seed: Random seed for reproducible sampling where supported.
            top_k: Top-k token filtering cutoff.
            min_p: Minimum probability threshold relative to the top token.
            frequency_penalty: Repetition penalty proportional to token count.
            presence_penalty: Flat penalty applied to previously seen tokens.
            repetition_penalty: Multiplicative penalty for repeated tokens.
            logit_bias: Mapping from token IDs to additive logit biases.
            response_format: Structured output constraint dictionary.
            skip_special_tokens: Whether special tokens are stripped from text.
            tool_choice: Tool selection policy forwarded when tools are present.
            parallel_tool_calls: Whether multiple tool calls may be emitted per
                turn; forwarded only when tools are present.
            chat_template_kwargs: Extra template variables merged with any
                reasoning toggle from ``thinking``.
            mm_processor_kwargs: Keyword arguments forwarded to the multimodal
                input processor.
            priority: Request scheduling priority on servers that support it.
            cache_salt: Tenant isolation salt for prefix caching.
            **kwargs: Base client, reasoning, and sampling options forwarded to
                ``CompatModel.__init__``.
        """
        super().__init__(model, **kwargs)
        self.fields.update(
            max_completion_tokens=max_completion_tokens,
            stop=stop,
            seed=seed,
            frequency_penalty=frequency_penalty,
            presence_penalty=presence_penalty,
            logit_bias=logit_bias,
            response_format=response_format,
            tool_choice=tool_choice,
            parallel_tool_calls=parallel_tool_calls,
        )
        # The reasoning switch is already in ``extra`` when set by CompatModel,
        # so give it precedence over generic chat_template_kwargs entries.
        variables = {**(chat_template_kwargs or {}), **self.extra.get("chat_template_kwargs", {})}
        self.extra.update(
            min_tokens=min_tokens,
            stop_token_ids=stop_token_ids,
            ignore_eos=ignore_eos,
            top_k=top_k,
            min_p=min_p,
            repetition_penalty=repetition_penalty,
            skip_special_tokens=skip_special_tokens,
            chat_template_kwargs=variables or None,
            mm_processor_kwargs=mm_processor_kwargs,
            priority=priority,
            cache_salt=cache_salt,
        )

    def thinking_body(self, value: Any) -> dict[str, Any]:
        """Wrap the reasoning switch value inside ``chat_template_kwargs``.

        Args:
            value: Backend-specific toggle value from ``thinking_values``.

        Returns:
            Dictionary mapping ``"chat_template_kwargs"`` to
            ``{self.thinking_key: value}``.
        """
        return {"chat_template_kwargs": {self.thinking_key: value}}
