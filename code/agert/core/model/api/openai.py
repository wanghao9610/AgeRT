"""OpenAI Chat Completions API backend and compatible endpoints.

Exposes ``OpenAIModel`` registered under ``"openai"`` in
``agert.core.registry.MODELS``, extending ``ChatModel`` with OpenAI-specific
client organization/project routing and chat completion request options.
"""

from __future__ import annotations

from typing import Any

from agert.core.model.chat import ChatModel
from agert.core.registry import MODELS


@MODELS.register("openai")
class OpenAIModel(ChatModel):
    """OpenAI Chat Completions backend, or a compatible server following it.

    Setting ``api_key_env`` to ``None`` sends a placeholder key so local or
    unauthenticated OpenAI-compatible servers can be targeted without credentials.

    Attributes:
        organization: Optional OpenAI organization ID forwarded to the SDK
            client; ``None`` defers to ``OPENAI_ORG_ID``.
        project: Optional OpenAI project ID forwarded to the SDK client;
            ``None`` defers to ``OPENAI_PROJECT_ID``.
        image_detail: Default image detail level (``"low"``, ``"high"``,
            ``"original"``, or ``"auto"``) attached to image content blocks.
        effort: Optional reasoning effort level forwarded as
            ``reasoning_effort`` and inspected by UI status displays.
    """

    organization: str | None
    project: str | None
    image_detail: str | None
    effort: str | None

    def __init__(
        self,
        model: str,
        *,
        base_url: str = "https://api.openai.com/v1",
        api_key_env: str | None = "OPENAI_API_KEY",
        organization: str | None = None,
        project: str | None = None,
        # Length and sampling.
        max_completion_tokens: int | None = None,
        stop: str | list[str] | None = None,
        seed: int | None = None,
        frequency_penalty: float | None = None,
        presence_penalty: float | None = None,
        logit_bias: dict[str, float] | None = None,
        # Reasoning and style.
        effort: str | None = None,
        verbosity: str | None = None,
        # Output format and tools.
        response_format: dict[str, Any] | None = None,
        prediction: dict[str, Any] | None = None,
        tool_choice: str | dict[str, Any] | None = None,
        parallel_tool_calls: bool | None = None,
        web_search_options: dict[str, Any] | None = None,
        # Input.
        image_detail: str | None = None,
        # Service.
        service_tier: str | None = None,
        prompt_cache_key: str | None = None,
        prompt_cache_options: dict[str, Any] | None = None,
        safety_identifier: str | None = None,
        store: bool | None = None,
        metadata: dict[str, str] | None = None,
        **kwargs: Any,
    ) -> None:
        """Initialize the OpenAI Chat Completions backend.

        Args:
            model: Model identifier recognized by the OpenAI API or compatible
                server.
            base_url: Base URL of the Chat Completions API endpoint.
            api_key_env: Environment variable holding the API key, or ``None``
                for unauthenticated servers.
            organization: Optional OpenAI organization identifier for client
                scoping.
            project: Optional OpenAI project identifier for client scoping.
            max_completion_tokens: Upper bound on generated tokens including
                reasoning tokens; preferred over ``max_tokens`` on reasoning
                models.
            stop: Up to four stop sequences that halt generation.
            seed: Best-effort deterministic sampling seed.
            frequency_penalty: Token frequency penalty in ``[-2.0, 2.0]``.
            presence_penalty: Token presence penalty in ``[-2.0, 2.0]``.
            logit_bias: Mapping from token ID string to bias in
                ``[-100.0, 100.0]``.
            effort: Reasoning effort level (e.g., ``"none"`` through ``"max"``,
                model-dependent), mapped to ``reasoning_effort``.
            verbosity: Response length hint (``"low"``, ``"medium"``, or
                ``"high"``).
            response_format: Structured output constraint (``text``,
                ``json_object``, or ``json_schema``).
            prediction: Predicted output configuration for latency optimization.
            tool_choice: Tool selection policy; only included in requests that
                declare tools.
            parallel_tool_calls: Whether multiple tool calls may be emitted in
                one assistant turn; only sent together with tools.
            web_search_options: Built-in web search configuration dictionary.
            image_detail: Resolution hint applied to encoded image blocks.
            service_tier: Service tier selector (e.g., ``"auto"``, ``"flex"``,
                ``"priority"``).
            prompt_cache_key: Routing key for prompt prefix caching.
            prompt_cache_options: Prompt cache mode and TTL options.
            safety_identifier: Stable hashed end-user identifier for safety
                monitoring.
            store: Whether to persist the completion on OpenAI servers.
            metadata: Up to 16 string key-value pairs attached when ``store``
                is enabled.
            **kwargs: Base ``ChatModel`` client and sampling arguments (such as
                ``timeout``, ``max_retries``, ``temperature``, ``top_p``,
                ``max_tokens``, and ``extra_body``).
        """
        super().__init__(
            model,
            base_url=base_url or "https://api.openai.com/v1",
            api_key_env=api_key_env,
            **kwargs,
        )
        self.organization = organization
        self.project = project
        self.image_detail = image_detail
        self.effort = effort
        # Populate standard Chat Completions parameters; None values are omitted at send time.
        self.fields.update(
            max_completion_tokens=max_completion_tokens,
            stop=stop,
            seed=seed,
            frequency_penalty=frequency_penalty,
            presence_penalty=presence_penalty,
            logit_bias=logit_bias,
            reasoning_effort=effort,
            verbosity=verbosity,
            response_format=response_format,
            prediction=prediction,
            tool_choice=tool_choice,
            parallel_tool_calls=parallel_tool_calls,
            web_search_options=web_search_options,
            service_tier=service_tier,
            prompt_cache_key=prompt_cache_key,
            prompt_cache_options=prompt_cache_options,
            safety_identifier=safety_identifier,
            store=store,
            metadata=metadata,
        )

    def client_options(self) -> dict[str, Any]:
        """Return ``AsyncOpenAI`` client keyword arguments excluding ``api_key``.

        Returns:
            Dictionary extending ``ChatModel.client_options`` with
            ``organization`` and ``project``.
        """
        return {
            **super().client_options(),
            "organization": self.organization,
            "project": self.project,
        }
