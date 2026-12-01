"""xAI Grok API backend using the OpenAI-compatible Responses endpoint.

Exposes ``GrokModel`` registered under ``"grok"`` in
``agert.core.registry.MODELS``, subclassing ``ResponsesModel`` with xAI-specific
defaults, item metadata keys, and sampling/search extensions.
"""

from __future__ import annotations

from typing import Any, ClassVar

from agert.core.model.responses import ResponsesModel
from agert.core.registry import MODELS


@MODELS.register("grok")
class GrokModel(ResponsesModel):
    """xAI Grok backend over the stateless Responses protocol.

    Unlike ``ResponsesModel``, xAI's endpoint supports a narrower parameter set
    and rejects unknown OpenAI fields, so the constructor explicitly accepts
    only Grok-supported arguments instead of forwarding arbitrary ``**kwargs``.

    Attributes:
        default_url: Default xAI Responses API base URL.
        default_key_env: Default environment variable holding the xAI API key.
        item_key: Block ``meta`` key storing raw xAI output items for round-trip
            replay across turns.
        tool_options: Extra per-tool payload fields; empty because xAI does not
            accept OpenAI's ``strict`` toggle.
    """

    default_url: ClassVar[str] = "https://api.x.ai/v1"
    default_key_env: ClassVar[str] = "XAI_API_KEY"
    item_key: ClassVar[str] = "grok_item"
    tool_options: ClassVar[dict[str, Any]] = {}

    # Fewer parameters than OpenAI's endpoint has, so none are passed on unseen.
    def __init__(
        self,
        model: str,
        *,
        base_url: str | None = None,
        api_key_env: str | None = None,
        # Client.
        timeout: float = 600.0,
        max_retries: int = 2,
        extra_headers: dict[str, str] | None = None,
        extra_query: dict[str, Any] | None = None,
        extra_body: dict[str, Any] | None = None,
        # Length and sampling.
        max_tokens: int | None = None,
        temperature: float | None = None,
        top_p: float | None = None,
        top_k: int | None = None,
        min_p: float | None = None,
        # Reasoning.
        effort: str | None = None,
        # Output format and tools.
        text_format: dict[str, Any] | None = None,
        tool_choice: str | dict[str, Any] | None = None,
        parallel_tool_calls: bool | None = None,
        search_parameters: dict[str, Any] | None = None,
        # Input.
        image_detail: str = "auto",
        # Service.
        service_tier: str | None = None,
        prompt_cache_key: str | None = None,
        safety_identifier: str | None = None,
        guidelines: list[dict[str, Any]] | None = None,
    ) -> None:
        """Initialize the xAI Grok Responses backend.

        Args:
            model: Grok model identifier recognized by the xAI API.
            base_url: Override API base URL, or ``None`` to use ``default_url``.
            api_key_env: Override API key environment variable name, or
                ``None`` to use ``default_key_env``.
            timeout: Per-attempt HTTP request timeout in seconds.
            max_retries: Maximum retry attempts on transient connection or
                server errors.
            extra_headers: Additional HTTP headers merged into every request.
            extra_query: Additional URL query parameters merged into every
                request.
            extra_body: Additional JSON body fields overriding configured
                options.
            max_tokens: Upper bound on visible output tokens.
            temperature: Sampling temperature in ``[0.0, 2.0]`` (values above
                ``1.0`` are clamped server-side).
            top_p: Nucleus sampling probability threshold.
            top_k: Top-k token sampling cutoff.
            min_p: Minimum probability threshold relative to the top token.
            effort: Reasoning effort level accepted by reasoning-capable Grok
                models.
            text_format: Structured text output schema configuration.
            tool_choice: Tool selection policy; only sent together with tools.
            parallel_tool_calls: Whether multiple tool calls may be emitted in
                one response; only sent together with tools.
            search_parameters: xAI live-search configuration dictionary.
            image_detail: Detail level hint applied to ``input_image`` blocks.
            service_tier: Service tier selector (``"default"``, ``"priority"``,
                or ``"fast"``).
            prompt_cache_key: Routing key for prompt prefix caching.
            safety_identifier: Stable hashed end-user identifier.
            guidelines: Per-category output guidance rules forwarded via
                ``extra_body``.
        """
        super().__init__(
            model,
            base_url=base_url,
            api_key_env=api_key_env,
            timeout=timeout,
            max_retries=max_retries,
            extra_headers=extra_headers,
            extra_query=extra_query,
            extra_body=extra_body,
            max_tokens=max_tokens,
            temperature=temperature,
            top_p=top_p,
            effort=effort,
            text_format=text_format,
            tool_choice=tool_choice,
            parallel_tool_calls=parallel_tool_calls,
            image_detail=image_detail,
            service_tier=service_tier,
            prompt_cache_key=prompt_cache_key,
            safety_identifier=safety_identifier,
        )
        # Grok-only parameters outside OpenAI's Responses schema go into extra_body.
        self.extra.update(
            top_k=top_k,
            min_p=min_p,
            search_parameters=search_parameters,
            guidelines=guidelines,
        )
