"""Declarative configuration dataclasses for all supported model backends.

Each dataclass mirrors the constructor parameters of its corresponding backend
under ``agert.core.model`` and serializes to a plain dictionary passed to the
``MODELS`` registry via ``AgentConfig.model``. Any field left as ``None`` is
omitted from outgoing requests so the server applies its own default. Parameter
ranges and model names reflect each API's documentation as of November 2026;
``extra_body`` carries request fields not modeled as explicit dataclass fields.

Per-request or per-session identifiers (request IDs, session IDs) and
discarded output controls (``n``, log probabilities, audio output) are
intentionally excluded from configuration schemas.
"""

from __future__ import annotations

from dataclasses import dataclass
# Keep Any at runtime because agert.utils.serialization.convert.from_dict resolves dataclass
# field annotations via typing.get_type_hints(cls).
from typing import Any

from agert.core.config import Config


@dataclass(kw_only=True)
class ChatModelConfig(Config):
    """Base configuration shared by OpenAI-style chat completions backends.

    Attributes:
        model: Model identifier understood by the target server.
        base_url: Base URL of the API endpoint.
        api_key_env: Name of the environment variable holding the API key, or
            ``None`` when no authentication key is sent. The secret itself is
            never stored in configuration.
        timeout: Per-attempt HTTP request timeout in seconds.
        max_retries: Maximum retry attempts after a connection error, 408, 409,
            429, or 5xx response.
        extra_headers: Additional HTTP headers added to every request. Do not
            place secrets here because configurations may be logged.
        extra_query: Additional URL query parameters attached to every request.
        extra_body: Additional JSON fields merged into the request body; takes
            precedence over explicit configuration fields.
        temperature: Sampling temperature (typically 0 to 2); reasoning models
            often ignore or reject this parameter. Should not be set alongside
            ``top_p``.
        top_p: Nucleus sampling probability threshold (above 0 up to 1). Should
            not be set alongside ``temperature``.
        max_tokens: Maximum output tokens per call; whether reasoning tokens
            count toward this limit depends on the backend API.
    """

    # Model name as known by the target server.
    model: str
    base_url: str
    # Environment variable holding the API key; the key value itself is never configured.
    api_key_env: str | None

    # Client transport and retry settings.
    # Seconds allowed for a single request attempt.
    timeout: float = 600.0
    # Retry attempts after a connection error, 408, 409, 429, or 5xx status.
    max_retries: int = 2
    # Added to every request; never store API keys here because configs are logged.
    extra_headers: dict[str, str] | None = None
    # Added to the query string of every request.
    extra_query: dict[str, Any] | None = None
    # Added to the request body; overrides explicit fields below when keys collide.
    extra_body: dict[str, Any] | None = None

    # Sampling controls (set at most one of temperature or top_p).
    # Typically 0 to 2; reasoning models often ignore or reject it.
    temperature: float | None = None
    # Nucleus sampling threshold, strictly above 0 and up to 1.
    top_p: float | None = None
    # Output tokens per call; inclusion of reasoning tokens depends on the API.
    max_tokens: int | None = None


@dataclass(kw_only=True)
class OpenAIModelConfig(ChatModelConfig):
    """Configuration for the OpenAI Chat Completions API or compliant servers.

    Inherits transport, retry, and base sampling fields from
    ``ChatModelConfig``.

    Attributes:
        type: Registry key identifying the OpenAI chat backend (``"openai"``).
        base_url: Endpoint URL, defaulting to ``"https://api.openai.com/v1"``.
        api_key_env: Environment variable holding the API key, defaulting to
            ``"OPENAI_API_KEY"``; ``None`` sends no key.
        organization: Optional OpenAI organization ID; ``None`` falls back to
            ``OPENAI_ORG_ID``.
        project: Optional OpenAI project ID; ``None`` falls back to
            ``OPENAI_PROJECT_ID``.
        max_completion_tokens: Output token budget including reasoning tokens;
            replaces ``max_tokens``, which reasoning models reject.
        stop: Up to 4 stop sequences terminating generation; rejected by some
            reasoning models.
        seed: Best-effort deterministic sampling seed.
        frequency_penalty: Token repetition penalty in ``[-2, 2]`` scaled by
            occurrence frequency.
        presence_penalty: Token repetition penalty in ``[-2, 2]`` applied if a
            token appeared at all.
        logit_bias: Mapping from token IDs to additive logit biases in
            ``[-100, 100]``.
        effort: Reasoning effort level (``"none"``, ``"minimal"``, ``"low"``,
            ``"medium"``, ``"high"``, ``"xhigh"``, or ``"max"`` depending on
            model).
        verbosity: Target answer length (``"low"``, ``"medium"``, or
            ``"high"``).
        response_format: Structured output format specification (``text``,
            ``json_object``, or ``json_schema``).
        prediction: Predicted output payload for speculative repetition
            (``{"type": "content", "content": ...}``).
        tool_choice: Tool selection policy (``"auto"``, ``"none"``,
            ``"required"``, or forced function dict), sent only when tools are
            present.
        parallel_tool_calls: Whether multiple tool calls are allowed in one
            reply, sent only when tools are present.
        web_search_options: Built-in web search options on search models; ``{}``
            enables defaults.
        image_detail: Image input resolution (``"low"``, ``"high"``,
            ``"original"``, or ``"auto"``).
        service_tier: Processing tier (``"auto"``, ``"default"``, ``"flex"``,
            ``"scale"``, ``"priority"``, or ``"fast"``).
        prompt_cache_key: Routing key aligning requests with a shared prefix to
            the same cache.
        prompt_cache_options: Cache mode and TTL configuration (e.g.,
            ``{"mode": "implicit" | "explicit", "ttl": "30m"}``) for gpt-5.6+.
        safety_identifier: Stable hashed end-user ID, up to 128 characters.
        store: Whether to retain the completion on OpenAI servers.
        metadata: Up to 16 key-value pairs attached to a stored completion.
    """

    type: str = "openai"
    base_url: str = "https://api.openai.com/v1"
    # None sends no API key.
    api_key_env: str | None = "OPENAI_API_KEY"
    # None falls back to OPENAI_ORG_ID and OPENAI_PROJECT_ID.
    organization: str | None = None
    project: str | None = None

    # Length and sampling controls.
    # Output tokens including reasoning; replaces max_tokens on reasoning models.
    max_completion_tokens: int | None = None
    # Up to 4 strings that stop generation; some reasoning models reject this.
    stop: str | list[str] | None = None
    # Best-effort seed for repeatable sampling.
    seed: int | None = None
    # -2 to 2; positive values penalize tokens by occurrence count.
    frequency_penalty: float | None = None
    # -2 to 2; positive values penalize any token that has already appeared.
    presence_penalty: float | None = None
    # Token ID to additive bias, from -100 (banned) to 100 (forced).
    logit_bias: dict[str, float] | None = None

    # Reasoning and output style.
    # "none", "minimal", "low", "medium", "high", "xhigh", or "max", by model.
    effort: str | None = None
    # Target answer length: "low", "medium", or "high".
    verbosity: str | None = None

    # Output format and tool controls.
    # {"type": "text"}, {"type": "json_object"}, or
    # {"type": "json_schema", "json_schema": {"name": ..., "schema": ..., "strict": ...}}.
    response_format: dict[str, Any] | None = None
    # Expected reply text to accelerate generation: {"type": "content", "content": ...}.
    prediction: dict[str, Any] | None = None
    # "auto", "none", "required", or {"type": "function", "function": {"name": ...}}.
    # Sent only with tools; forced calls prevent a tool-free stop turn, so pair with a budget hook.
    tool_choice: str | dict[str, Any] | None = None
    # False limits replies to at most one tool call; sent only with tools.
    parallel_tool_calls: bool | None = None
    # Built-in web search on search-enabled models; {} enables defaults.
    web_search_options: dict[str, Any] | None = None

    # Input media controls.
    # Resolution used to inspect images: "low", "high", "original", or "auto".
    image_detail: str | None = None

    # Service, caching, and storage options.
    # "auto", "default", "flex", "scale", "priority", or "fast".
    service_tier: str | None = None
    # Routes requests sharing a prefix to the same prompt cache.
    prompt_cache_key: str | None = None
    # {"mode": "implicit" | "explicit", "ttl": "30m"}; supported on gpt-5.6+.
    prompt_cache_options: dict[str, Any] | None = None
    # Stable, hashed end-user identifier, up to 128 characters.
    safety_identifier: str | None = None
    # Whether OpenAI retains the completion on its servers.
    store: bool | None = None
    # Up to 16 metadata pairs attached to stored completions.
    metadata: dict[str, str] | None = None


@dataclass(kw_only=True)
class CompatModelConfig(ChatModelConfig):
    """Shared base configuration for non-OpenAI OpenAI-compatible backends.

    Inherits transport, retry, and base sampling fields from
    ``ChatModelConfig`` while relaxing ``base_url`` and ``api_key_env`` to
    default to ``None`` (letting each backend select its own defaults).

    Attributes:
        base_url: Optional endpoint URL override; ``None`` uses the backend's
            default address.
        api_key_env: Optional API key environment variable override; ``None``
            uses the backend's default (vLLM and SGLang send no key).
        thinking: Binary reasoning toggle; backends without a switch raise an
            error if set.
        effort: Value sent as ``reasoning_effort`` in the request body.
    """

    # None selects the backend's default endpoint address.
    base_url: str | None = None
    # None selects the backend's default env var; vLLM and SGLang send no key.
    api_key_env: str | None = None
    # Reasoning toggle; backends lacking a switch reject non-None values.
    thinking: bool | None = None
    # Forwarded as the ``reasoning_effort`` request field.
    effort: str | None = None


@dataclass(kw_only=True)
class DeepSeekModelConfig(CompatModelConfig):
    """Configuration for DeepSeek chat models.

    ``thinking`` is enabled by default on DeepSeek models. ``effort`` accepts
    ``"none"``, ``"low"``, ``"high"`` (default), or ``"max"``. ``temperature``
    has no effect while thinking is active, and ``max_tokens`` supports up to
    393216 tokens.

    Attributes:
        type: Registry key identifying the DeepSeek backend (``"deepseek"``).
        model: Default model identifier (``"deepseek-v4-flash"``).
        stop: Up to 16 stop strings of at most 512 bytes each.
        response_format: Output format (``{"type": "text"}`` or
            ``{"type": "json_object"}``); JSON mode also requires JSON mention
            in the prompt.
        tool_choice: Tool policy (``"auto"``, ``"none"``, ``"required"``, or
            forced function dict), sent only with tools; forced modes are
            rejected while thinking.
        image_detail: Image resolution (``"low"``, ``"high"``, ``"original"``,
            or ``"auto"``).
        user_id: Pseudonymous user identifier (up to 512 bytes, no personal
            data) for moderation, caching, and scheduling.
        safety_check: Moderation sensitivity dictionary
            (``{"level": "low" | "high"}``); ``"high"`` inspects both input and
            output.
    """

    type: str = "deepseek"
    model: str = "deepseek-v4-flash"

    # Output format and stopping.
    # Up to 16 stop strings, each at most 512 bytes.
    stop: str | list[str] | None = None
    # {"type": "text"} or {"type": "json_object"}; prompt must also ask for JSON.
    response_format: dict[str, Any] | None = None
    # Tool controls.
    # "auto", "none", "required", or {"type": "function", "function": {"name": ...}};
    # "required" and forced functions are rejected while thinking. Sent only with tools.
    tool_choice: str | dict[str, Any] | None = None
    # Input media controls.
    # "low", "high", "original", or "auto".
    image_detail: str | None = None
    # Service and safety options.
    # Isolates users for review, caching, and scheduling; <= 512 bytes, no PII.
    user_id: str | None = None
    # {"level": "low" | "high"}; "high" checks both input and output.
    safety_check: dict[str, Any] | None = None


@dataclass(kw_only=True)
class DoubaoModelConfig(CompatModelConfig):
    """Configuration for ByteDance Doubao (Volcano Ark) models.

    ``effort`` accepts ``"none"`` through ``"max"`` depending on the model.
    ``max_tokens`` excludes reasoning tokens on most models and cannot be set
    together with ``max_completion_tokens``.

    Attributes:
        type: Registry key identifying the Doubao backend (``"doubao"``).
        max_completion_tokens: Output token budget including reasoning tokens.
        stop: Stop strings (up to 4 on Doubao, 16 on DeepSeek V4, 5 on Kimi);
            Doubao models accept it only when not thinking.
        frequency_penalty: Token repetition penalty in ``[-2, 2]``; unsupported
            on doubao-seed-2.0 and later.
        presence_penalty: Token presence penalty in ``[-2, 2]``; unsupported on
            doubao-seed-2.0 and later.
        logit_bias: Token ID biases in ``[-100, 100]``; unsupported on
            reasoning models.
        response_format: Structured output format dictionary (beta).
        tool_choice: Tool selection policy sent only with tools.
        parallel_tool_calls: Whether multiple tool calls may be emitted per
            reply, sent only with tools.
        web_search_options: Built-in web search configuration; ``{}`` enables
            it, though it has no effect when tools are present.
        service_tier: Processing tier (``"auto"``, ``"default"``, ``"fast"``, or
            ``"flex"``).
        prompt_cache_key: Prefix cache routing key.
    """

    type: str = "doubao"

    # Length and sampling controls.
    # Output tokens including reasoning.
    max_completion_tokens: int | None = None
    # Up to 4 strings (16 on DeepSeek V4, 5 on Kimi); Doubao rejects while thinking.
    stop: str | list[str] | None = None
    # -2 to 2; unsupported on doubao-seed-2.0 and later.
    frequency_penalty: float | None = None
    presence_penalty: float | None = None
    # Token ID bias from -100 to 100; unsupported on reasoning models.
    logit_bias: dict[str, float] | None = None
    # Output format and tool controls.
    # {"type": "text" | "json_object" | "json_schema", ...}; beta feature.
    response_format: dict[str, Any] | None = None
    # "auto", "none", "required", or {"type": "function", "function": {"name": ...}}.
    # Sent only together with tools.
    tool_choice: str | dict[str, Any] | None = None
    parallel_tool_calls: bool | None = None
    # Built-in web search; {} enables it, ignored if request carries tools.
    web_search_options: dict[str, Any] | None = None
    # Service and caching options.
    # "auto", "default", "fast", or "flex".
    service_tier: str | None = None
    prompt_cache_key: str | None = None


@dataclass(kw_only=True)
class GeminiModelConfig(CompatModelConfig):
    """Configuration for Google Gemini and Vertex AI OpenAI-compatible APIs.

    ``effort`` accepts ``"minimal"``, ``"low"``, ``"medium"``, or ``"high"``
    (plus ``"xhigh"`` on some models); ``"none"`` applies only to 2.5 models
    other than Pro. Fields cover both Gemini API and Vertex AI surfaces;
    unsupported parameters are ignored on the endpoint that lacks them.

    Attributes:
        type: Registry key identifying the Gemini backend (``"gemini"``).
        max_completion_tokens: Equivalent to ``max_tokens`` on Gemini.
        stop: Stop string or list of stop strings.
        seed: Sampling seed for reproducibility.
        frequency_penalty: Token frequency repetition penalty.
        presence_penalty: Token presence penalty.
        response_format: Structured output constraint dictionary; recursive
            schemas are disallowed.
        tool_choice: Tool policy (``"auto"``, ``"none"``, ``"required"``, or
            ``"validated"``), sent only with tools.
        web_search_options: Enables Google Search grounding when set to ``{}``.
        image_detail: Shared media resolution applied across the request.
        service_tier: Processing tier (``"standard"``, ``"flex"``, or
            ``"priority"``).
        thinking_config: Gemini-specific reasoning configuration
            (``thinking_level`` or ``thinking_budget``, mutually exclusive with
            ``effort``; ``{"include_thoughts": True}`` returns thoughts in text).
        safety_settings: List of safety category/threshold dictionaries.
        cached_content: Context cache resource name (``"cachedContents/..."``).
    """

    type: str = "gemini"

    # Length and sampling controls.
    # Alias of max_tokens on Gemini.
    max_completion_tokens: int | None = None
    stop: str | list[str] | None = None
    seed: int | None = None
    frequency_penalty: float | None = None
    presence_penalty: float | None = None
    # Output format and tool controls.
    # {"type": "text" | "json_object" | "json_schema", ...}; recursive schemas forbidden.
    response_format: dict[str, Any] | None = None
    # "auto", "none", "required", or "validated"; sent only with tools.
    tool_choice: str | dict[str, Any] | None = None
    # Google Search grounding; {} turns it on with no sub-options.
    web_search_options: dict[str, Any] | None = None
    # Input media controls.
    # Media resolution applied uniformly across the whole request.
    image_detail: str | None = None
    # Service tier.
    # "standard", "flex", or "priority".
    service_tier: str | None = None
    # Gemini-native features.
    # {"thinking_level": ...} or {"thinking_budget": ...}; do not combine with effort.
    # {"include_thoughts": True} includes reasoning text in the reply.
    thinking_config: dict[str, Any] | None = None
    # [{"category": ..., "threshold": ...}].
    safety_settings: list[dict[str, Any]] | None = None
    # Context cache resource name, "cachedContents/...".
    cached_content: str | None = None


@dataclass(kw_only=True)
class GLMModelConfig(CompatModelConfig):
    """Configuration for Zhipu GLM models.

    ``effort`` accepts ``"low"``, ``"high"``, or ``"max"`` on GLM-5.3 and
    ``"none"`` to ``"max"`` on GLM-5.2 (default ``"max"``). ``temperature``
    spans 0 to 1, ``top_p`` spans 0.01 to 1, and ``max_tokens`` supports up to
    128K tokens.

    Attributes:
        type: Registry key identifying the GLM backend (``"glm"``).
        clear_thinking: Whether prior turns' reasoning is dropped from input;
            default depends on the model.
        do_sample: When ``False``, forces greedy decoding and ignores
            ``temperature`` and ``top_p``.
        stop: Single-element stop string list.
        response_format: Output format (``{"type": "text"}`` or
            ``{"type": "json_object"}``).
        tool_choice: Tool policy (only ``"auto"`` supported), sent only with
            tools.
        tool_stream: Whether tool call arguments are streamed incrementally;
            sent only with tools.
        user_id: End-user identifier of 6 to 128 characters.
    """

    type: str = "glm"

    # Reasoning history handling.
    # Whether earlier-turn reasoning is stripped; default varies by model.
    clear_thinking: bool | None = None
    # Sampling and stopping controls.
    # False uses greedy decoding and ignores temperature and top_p.
    do_sample: bool | None = None
    # List containing a single stop string.
    stop: list[str] | None = None
    # Output format and tool controls.
    # {"type": "text"} or {"type": "json_object"}.
    response_format: dict[str, Any] | None = None
    # Supports only "auto"; sent only together with tools.
    tool_choice: str | None = None
    # Streams tool call argument deltas; sent only together with tools.
    tool_stream: bool | None = None
    # Service identifier.
    # End-user ID, 6 to 128 characters.
    user_id: str | None = None


@dataclass(kw_only=True)
class HunyuanModelConfig(CompatModelConfig):
    """Configuration for Tencent Hunyuan models.

    ``temperature`` spans 0 to 2, and ``max_tokens`` defaults to 4096. The
    Hunyuan API documentation does not expose ``effort``.

    Attributes:
        type: Registry key identifying the Hunyuan backend (``"hunyuan"``).
        seed: Sampling seed in ``[1, 10000]``.
        stop: Stop strings; unlike OpenAI, the reply retains the matched stop
            string.
        tool_choice: Tool policy (``"auto"``, ``"none"``, or forced tool dict)
            on ``hunyuan-turbos`` and ``hunyuan-functioncall``, sent only with
            tools.
        enable_enhancement: Allows the model to invoke built-in search.
        force_search_enhancement: Forces built-in search on every request.
    """

    type: str = "hunyuan"

    # Sampling and stopping controls.
    # Integer from 1 to 10000.
    seed: int | None = None
    # Matched stop string is preserved in the generated reply, unlike OpenAI.
    stop: list[str] | None = None
    # Tool controls.
    # "auto", "none", or forced tool on hunyuan-turbos / hunyuan-functioncall;
    # sent only together with tools.
    tool_choice: str | dict[str, Any] | None = None
    # Built-in search controls.
    # Enables optional search augmentation.
    enable_enhancement: bool | None = None
    # Forces search augmentation on every turn.
    force_search_enhancement: bool | None = None


@dataclass(kw_only=True)
class KimiModelConfig(CompatModelConfig):
    """Configuration for Moonshot Kimi models.

    ``effort`` accepts ``"low"``, ``"high"``, or ``"max"`` (default) on K3
    models. K3 always reasons with fixed sampling parameters, so leave
    ``temperature`` and ``top_p`` unset.

    Attributes:
        type: Registry key identifying the Kimi backend (``"kimi"``).
        max_completion_tokens: Output token budget including reasoning (131072
            by default, up to 1048576 on K3); preferred over deprecated
            ``max_tokens``.
        stop: Up to 5 stop strings of at most 32 bytes each.
        response_format: Structured output format dictionary.
        prediction: Predicted output payload
            (``{"type": "content", "content": ...}``).
        tool_choice: Tool policy sent only with tools.
        prompt_cache_key: Prefix cache routing key.
        prompt_cache_options: Cache mode and TTL
            (``{"mode": "implicit", "ttl": "5m" | "1h"}``).
        safety_identifier: Stable hashed end-user ID.
    """

    type: str = "kimi"

    # Length and stopping controls.
    # Output tokens including reasoning: default 131072, max 1048576 on K3;
    # replaces deprecated max_tokens.
    max_completion_tokens: int | None = None
    # Up to 5 stop strings, each at most 32 bytes.
    stop: str | list[str] | None = None
    # Output format and tool controls.
    # {"type": "text" | "json_object" | "json_schema", ...}.
    response_format: dict[str, Any] | None = None
    # Expected reply text: {"type": "content", "content": ...}.
    prediction: dict[str, Any] | None = None
    # "auto", "none", "required", or {"type": "function", "function": {"name": ...}}.
    # Sent only together with tools.
    tool_choice: str | dict[str, Any] | None = None
    # Service and caching options.
    prompt_cache_key: str | None = None
    # {"mode": "implicit", "ttl": "5m" | "1h"}.
    prompt_cache_options: dict[str, Any] | None = None
    # Stable, hashed end-user identifier.
    safety_identifier: str | None = None


@dataclass(kw_only=True)
class MiniMaxModelConfig(CompatModelConfig):
    """Configuration for MiniMax chat models.

    ``effort`` accepts ``"low"`` through ``"max"`` on M3.1-Flash only.
    ``temperature`` and ``top_p`` have no effect.

    Attributes:
        type: Registry key identifying the MiniMax backend (``"minimax"``).
        max_completion_tokens: Output token budget up to 524288 (131072
            recommended); preferred over deprecated ``max_tokens``.
        service_tier: Processing tier (``"standard"`` or ``"priority"``).
    """

    type: str = "minimax"

    # Length controls.
    # Up to 524288 (131072 recommended); replaces deprecated max_tokens.
    max_completion_tokens: int | None = None
    # Service options.
    # "standard" or "priority".
    service_tier: str | None = None


@dataclass(kw_only=True)
class MistralModelConfig(CompatModelConfig):
    """Configuration for Mistral AI chat models.

    ``effort`` accepts ``"none"`` through ``"max"``, and ``temperature`` spans
    0 to 1.5. Mistral rejects any unknown request field, including unrecognized
    keys passed through ``extra_body``.

    Attributes:
        type: Registry key identifying the Mistral backend (``"mistral"``).
        min_tokens: Minimum generated tokens before stopping.
        stop: Stop string or list of stop strings.
        random_seed: Seed for deterministic sampling.
        top_k: Top-k cutoff (``-1`` or greater).
        frequency_penalty: Token frequency penalty in ``[-2, 2]``.
        presence_penalty: Token presence penalty in ``[-2, 2]``.
        repetition_penalty: Multiplicative repetition penalty (above 0 up to 2).
        prompt_mode: System prompt mode (e.g., ``"reasoning"`` for reasoning
            models).
        response_format: Structured output format dictionary.
        tool_choice: Tool policy (``"auto"``, ``"none"``, ``"any"``,
            ``"required"``, or forced function dict), sent only with tools.
        parallel_tool_calls: Whether multiple tool calls may be emitted per
            reply, sent only with tools.
        service_tier: Capacity tier (priority or standard).
        prompt_cache_key: Prefix cache routing key.
        metadata: Arbitrary request metadata dictionary.
        safe_prompt: Prepends Mistral's safety prompt when ``True``.
        guardrails: List of guardrail policy dictionaries.
    """

    type: str = "mistral"

    # Length and stopping controls.
    min_tokens: int | None = None
    stop: str | list[str] | None = None
    # Sampling controls.
    random_seed: int | None = None
    # -1 or greater.
    top_k: int | None = None
    # -2 to 2.
    frequency_penalty: float | None = None
    presence_penalty: float | None = None
    # Strictly above 0, up to 2.
    repetition_penalty: float | None = None
    # Reasoning controls.
    # "reasoning" activates the reasoning system prompt on reasoning models.
    prompt_mode: str | None = None
    # Output format and tool controls.
    # {"type": "text" | "json_object" | "json_schema", ...}.
    response_format: dict[str, Any] | None = None
    # "auto", "none", "any", "required", or {"type": "function", "function": {"name": ...}}.
    # Sent only together with tools.
    tool_choice: str | dict[str, Any] | None = None
    parallel_tool_calls: bool | None = None
    # Service and safety options.
    # Priority or standard capacity tier.
    service_tier: str | None = None
    prompt_cache_key: str | None = None
    metadata: dict[str, Any] | None = None
    # Prepends a safety prompt before the conversation.
    safe_prompt: bool | None = None
    # [{"block_on_error": ..., "moderation_llm_v2": {...}}].
    guardrails: list[dict[str, Any]] | None = None


@dataclass(kw_only=True)
class QwenModelConfig(CompatModelConfig):
    """Configuration for Alibaba DashScope Qwen models.

    Supported ``effort`` values depend on the model, and some models reject
    ``effort`` when combined with ``thinking_budget``. ``temperature`` spans
    ``[0, 2)``.

    Attributes:
        type: Registry key identifying the Qwen backend (``"qwen"``).
        thinking_budget: Maximum reasoning tokens per call.
        preserve_thinking: Whether reasoning from earlier turns stays in the
            input; enabled by default on ``qwen4-max``, ``qwen3.8-max``, and
            ``qwen3.8-flash``.
        clear_thinking: Inverse reasoning-history flag for GLM models hosted on
            Alibaba DashScope.
        max_completion_tokens: Output token budget including reasoning (newer
            models only).
        stop: Stop string or list of stop strings.
        seed: Sampling seed in ``[0, 2147483647]``.
        top_k: Top-k cutoff (0 or greater; values above 100 disable it).
        frequency_penalty: Frequency penalty (``qwen4-max`` only).
        presence_penalty: Presence penalty in ``[-2, 2]``.
        repetition_penalty: Multiplicative repetition penalty (above 0; 1 is
            neutral).
        response_format: Structured output format dictionary; ``json_object``
            requires mentioning JSON in the prompt.
        tool_choice: Tool policy (``"auto"``, ``"none"``, or forced function
            dict), sent only with tools; forced calls are rejected while
            thinking.
        parallel_tool_calls: Whether multiple tool calls are allowed per reply.
        tool_stream: Whether array and object tool arguments are streamed.
        enable_search: Enables built-in web search.
        search_options: Search configuration dictionary (``forced_search``,
            ``search_strategy``, ``enable_search_extension``).
        enable_code_interpreter: Enables built-in code interpreter.
        image_detail: Image resolution setting.
        vl_high_resolution_images: Raises per-image pixel token limit to 16384.
        prompt_cache_options: Cache mode and TTL (``qwen4-max`` only).
    """

    type: str = "qwen"

    # Reasoning controls.
    # Maximum number of reasoning tokens.
    thinking_budget: int | None = None
    # Whether prior turns' reasoning remains in input; default on for qwen4-max,
    # qwen3.8-max, and qwen3.8-flash.
    preserve_thinking: bool | None = None
    # Inverse reasoning toggle used by GLM models hosted on Alibaba.
    clear_thinking: bool | None = None
    # Length and sampling controls.
    # Output tokens including reasoning; newer models only.
    max_completion_tokens: int | None = None
    stop: str | list[str] | None = None
    # Integer in [0, 2147483647].
    seed: int | None = None
    # 0 or greater; values above 100 disable top-k filtering.
    top_k: int | None = None
    # Supported on qwen4-max only.
    frequency_penalty: float | None = None
    # -2 to 2.
    presence_penalty: float | None = None
    # Strictly above 0; 1 applies no penalty.
    repetition_penalty: float | None = None
    # Output format and tool controls.
    # {"type": "text" | "json_object" | "json_schema", ...}; json_object requires
    # mentioning JSON in the prompt.
    response_format: dict[str, Any] | None = None
    # "auto", "none", or {"type": "function", "function": {"name": ...}}; forced
    # calls are rejected while thinking. Sent only together with tools.
    tool_choice: str | dict[str, Any] | None = None
    parallel_tool_calls: bool | None = None
    # Streams array and object tool-call arguments.
    tool_stream: bool | None = None
    # Built-in search and code execution.
    enable_search: bool | None = None
    # {"forced_search": ..., "search_strategy": "turbo" | "max" | "agent",
    #  "enable_search_extension": ...}.
    search_options: dict[str, Any] | None = None
    # Enables built-in code interpreter tool.
    enable_code_interpreter: bool | None = None
    # Input media controls.
    image_detail: str | None = None
    # Raises image token ceiling to 16384 tokens.
    vl_high_resolution_images: bool | None = None
    # Service and caching options.
    # {"mode": "implicit" | "explicit", "ttl": "5m" | "1h"}; qwen4-max only.
    prompt_cache_options: dict[str, Any] | None = None


@dataclass(kw_only=True)
class ResponsesModelConfig(CompatModelConfig):
    """Configuration for the OpenAI Responses API.

    ``effort`` accepts ``"none"`` through ``"max"`` depending on the model.
    The Responses API has no binary ``thinking`` toggle.

    Attributes:
        type: Registry key identifying the Responses backend (``"responses"``).
        truncation: Context overflow policy (``"auto"`` drops oldest items;
            ``"disabled"`` fails).
        summary: Reasoning summary verbosity (``"auto"``, ``"concise"``, or
            ``"detailed"``).
        reasoning_context: Which turns' reasoning the model sees (``"auto"``,
            ``"current_turn"``, or ``"all_turns"``).
        reasoning_mode: Reasoning compute mode (``"standard"`` or ``"pro"``).
        verbosity: Answer verbosity (``"low"``, ``"medium"``, or ``"high"``).
        text_format: Flat structured output schema dictionary, unlike chat
            completions' nested ``response_format``.
        tool_choice: Tool policy (``"auto"``, ``"none"``, ``"required"``, or
            ``{"type": "function", "name": ...}``), sent only with tools.
        parallel_tool_calls: Whether multiple tool calls may be emitted per
            reply.
        image_detail: Image input resolution (``"low"``, ``"high"``,
            ``"auto"``, or ``"original"``), defaulting to ``"auto"``.
        service_tier: Processing tier (``"auto"``, ``"default"``, ``"flex"``,
            ``"scale"``, ``"priority"``, or ``"fast"``).
        prompt_cache_key: Prefix cache routing key.
        prompt_cache_options: Cache mode and TTL configuration.
        safety_identifier: Stable hashed end-user ID.
        metadata: Arbitrary key-value string metadata.
    """

    type: str = "responses"

    # Input length truncation.
    # "auto" drops oldest items on overflow; "disabled" raises an error.
    truncation: str | None = None
    # Reasoning and output style.
    # Human-readable reasoning summary: "auto", "concise", or "detailed".
    summary: str | None = None
    # Reasoning history visible to the model: "auto", "current_turn", or "all_turns".
    reasoning_context: str | None = None
    # "standard" or "pro".
    reasoning_mode: str | None = None
    # Target answer length: "low", "medium", or "high".
    verbosity: str | None = None
    # Output format and tool controls.
    # {"type": "text"}, {"type": "json_object"}, or
    # {"type": "json_schema", "name": ..., "schema": ..., "strict": ...}; flat shape
    # unlike chat completions' response_format.
    text_format: dict[str, Any] | None = None
    # "auto", "none", "required", or {"type": "function", "name": ...}; sent only with
    # tools. Forced calls leave no tool-free reply for the ReAct loop to stop on.
    tool_choice: str | dict[str, Any] | None = None
    parallel_tool_calls: bool | None = None
    # Input media controls.
    # "low", "high", "auto", or "original".
    image_detail: str = "auto"
    # Service and caching options.
    # "auto", "default", "flex", "scale", "priority", or "fast".
    service_tier: str | None = None
    prompt_cache_key: str | None = None
    # {"mode": "implicit" | "explicit", "ttl": "30m" | "12h", ...}.
    prompt_cache_options: dict[str, Any] | None = None
    # Stable, hashed end-user identifier.
    safety_identifier: str | None = None
    metadata: dict[str, str] | None = None


@dataclass(kw_only=True)
class GrokModelConfig(Config):
    """Configuration for the xAI Grok Responses API.

    Inherits directly from ``Config`` rather than ``ResponsesModelConfig``
    because xAI's Responses surface supports a distinct, smaller parameter set.

    Attributes:
        type: Registry key identifying the Grok backend (``"grok"``).
        model: Grok model identifier.
        base_url: Optional endpoint URL; ``None`` defaults to
            ``"https://api.x.ai/v1"``.
        api_key_env: Optional API key env var; ``None`` defaults to
            ``"XAI_API_KEY"``.
        timeout: Per-attempt HTTP request timeout in seconds.
        max_retries: Maximum SDK retry attempts.
        extra_headers: Extra HTTP headers sent on every request.
        extra_query: Extra query parameters sent on every request.
        extra_body: Extra JSON fields merged into the request body.
        max_tokens: Visible output token limit (128000 by default on server).
        temperature: Sampling temperature in ``[0, 2]`` (values above 1 sample
            at 1).
        top_p: Nucleus sampling threshold up to the model's 0.95 default.
        top_k: Top-k token filtering cutoff.
        min_p: Minimum probability cutoff relative to the top token.
        effort: Reasoning effort level; valid values and default depend on the
            model.
        text_format: Flat structured output schema dictionary matching
            ``ResponsesModelConfig.text_format``.
        tool_choice: Tool policy sent only with tools.
        parallel_tool_calls: Whether multiple tool calls may be emitted per
            reply.
        search_parameters: Live search configuration dictionary.
        image_detail: Image resolution setting, defaulting to ``"auto"``.
        service_tier: Processing tier (``"default"``, ``"priority"``, or
            ``"fast"``).
        prompt_cache_key: Prefix cache routing key.
        safety_identifier: Stable hashed end-user ID.
        guidelines: Per-category output instruction dictionaries.
    """

    type: str = "grok"
    model: str
    # None defaults to https://api.x.ai/v1.
    base_url: str | None = None
    # None defaults to XAI_API_KEY.
    api_key_env: str | None = None
    # Client transport settings; see ChatModelConfig for semantics.
    timeout: float = 600.0
    max_retries: int = 2
    extra_headers: dict[str, str] | None = None
    extra_query: dict[str, Any] | None = None
    extra_body: dict[str, Any] | None = None
    # Length and sampling controls.
    # Visible output tokens; server defaults to 128000.
    max_tokens: int | None = None
    # 0 to 2; values above 1 are clamped/sampled at 1.
    temperature: float | None = None
    # Up to the model default of 0.95.
    top_p: float | None = None
    top_k: int | None = None
    min_p: float | None = None
    # Reasoning controls.
    # Supported values and default depend on the model.
    effort: str | None = None
    # Output format and tool controls.
    # Same flat schema shape as ResponsesModelConfig.text_format.
    text_format: dict[str, Any] | None = None
    # "auto", "none", "required", or {"type": "function", "name": ...}; sent only with tools.
    tool_choice: str | dict[str, Any] | None = None
    parallel_tool_calls: bool | None = None
    # Live search: {"mode": "off" | "on" | "auto", "sources": [...], "from_date": ...,
    # "to_date": ..., "max_search_results": ...}.
    search_parameters: dict[str, Any] | None = None
    # Input media controls.
    image_detail: str = "auto"
    # Service and safety options.
    # "default", "priority", or "fast".
    service_tier: str | None = None
    prompt_cache_key: str | None = None
    # Stable, hashed end-user identifier.
    safety_identifier: str | None = None
    # Categorized output guidelines.
    guidelines: list[dict[str, Any]] | None = None


@dataclass(kw_only=True)
class ClaudeModelConfig(Config):
    """Configuration for the Anthropic Messages API.

    Omits ``temperature``, which Anthropic's current Messages API no longer
    accepts alongside adaptive reasoning controls.

    Attributes:
        type: Registry key identifying the Claude backend (``"claude"``).
        model: Default Anthropic model identifier (``"claude-opus-5-5"``).
        base_url: API base URL, defaulting to ``"https://api.anthropic.com"``.
        api_key_env: Environment variable holding the API key, defaulting to
            ``"ANTHROPIC_API_KEY"``.
        timeout: Per-attempt HTTP request timeout in seconds.
        max_retries: Maximum SDK retry attempts.
        extra_headers: Additional HTTP headers (including ``anthropic-beta``).
        extra_query: Additional URL query parameters.
        extra_body: Additional JSON fields merged into the request body.
        max_tokens: Maximum output tokens per call including thinking; required
            by the Anthropic API and defaulting to 64000.
        stop_sequences: Optional list of custom stop strings.
        thinking: Explicit thinking toggle (``True``/``False``); ``None``
            defers to the model default (some models forbid disabling it).
        thinking_budget: Fixed thinking token budget (at least 1024 and less
            than ``max_tokens``) on models without adaptive thinking when
            ``thinking=True``; ``None`` selects adaptive thinking.
        thinking_display: Controls returned thinking blocks
            (``"summarized"`` or ``"omitted"``).
        effort: Reasoning effort level (``"low"``, ``"medium"``, ``"high"``,
            ``"xhigh"``, or ``"max"``).
        output_format: Structured output format dictionary
            (``{"type": "json_schema", "schema": ...}``).
        tool_choice: Anthropic tool selection policy dict, sent only with tools.
        cache_control: Prompt caching directive
            (``{"type": "ephemeral", "ttl": "5m" | "1h"}``).
        service_tier: Capacity tier (``"auto"`` or ``"standard_only"``).
        speed: Execution speed mode (``"standard"`` or ``"fast"``; some models
            require a beta header).
        inference_geo: Inference geography constraint; ``None`` uses the
            workspace default.
        metadata: Request metadata such as ``{"user_id": ...}``.
        user_profile_id: End-customer profile identifier when acting on behalf
            of another party.
        workspace_id: Workspace identifier for multi-workspace API keys.
    """

    type: str = "claude"
    model: str = "claude-opus-5-5"
    base_url: str = "https://api.anthropic.com"
    # Environment variable holding the Anthropic API key.
    api_key_env: str = "ANTHROPIC_API_KEY"

    # Client transport settings; see ChatModelConfig for semantics.
    timeout: float = 600.0
    max_retries: int = 2
    # Also used to opt into beta features: {"anthropic-beta": ...}.
    extra_headers: dict[str, str] | None = None
    extra_query: dict[str, Any] | None = None
    extra_body: dict[str, Any] | None = None

    # Length and stopping controls.
    # Output tokens per call including thinking; required by Anthropic API.
    max_tokens: int = 64000
    stop_sequences: list[str] | None = None

    # Reasoning controls.
    # True enables thinking, False disables it, None leaves the choice to the model;
    # some models cannot disable thinking.
    thinking: bool | None = None
    # With thinking=True: None uses adaptive thinking; >= 1024 and < max_tokens
    # sets a fixed budget on models lacking adaptive thinking.
    thinking_budget: int | None = None
    # "summarized" returns a readable summary; "omitted" suppresses it.
    thinking_display: str = "summarized"
    # "low", "medium", "high", "xhigh", or "max".
    effort: str | None = None

    # Output format and tool controls.
    # {"type": "json_schema", "schema": ...}.
    output_format: dict[str, Any] | None = None
    # {"type": "auto" | "any" | "none"} or {"type": "tool", "name": ...}; all except
    # "none" also accept "disable_parallel_tool_use". Sent only with tools.
    tool_choice: dict[str, Any] | None = None

    # Service, caching, and tenancy options.
    # Caches prompt up to its last block: {"type": "ephemeral", "ttl": "5m" | "1h"}.
    cache_control: dict[str, Any] | None = None
    # "auto" or "standard_only".
    service_tier: str | None = None
    # "standard" or "fast"; some models require an anthropic-beta header.
    speed: str | None = None
    # Inference region; None uses the workspace default.
    inference_geo: str | None = None
    # {"user_id": ...}, an opaque end-user identifier.
    metadata: dict[str, Any] | None = None
    # Party on whose behalf the request is issued outside your organization.
    user_profile_id: str | None = None
    # Target workspace when an API key spans multiple workspaces.
    workspace_id: str | None = None


@dataclass(kw_only=True)
class ServedModelConfig(CompatModelConfig):
    """Shared base configuration for locally served vLLM and SGLang backends.

    ``type`` may include a model-family suffix such as ``vllm/qwen`` across
    ``qwen``, ``deepseek``, ``llama``, ``glm``, ``kimi``, ``gpt_oss``,
    ``mistral``, ``gemma``, and ``minimax``. Only ``qwen``, ``deepseek``,
    ``glm``, ``kimi``, ``gemma``, and ``minimax`` expose a reasoning switch;
    all family variants accept the same configuration fields. When a default is
    unspecified, the server uses the checkpoint's generation configuration.

    Attributes:
        max_completion_tokens: Output token budget including reasoning; replaces
            ``max_tokens``.
        min_tokens: Minimum tokens generated before EOS is allowed.
        stop: Stop string or list of stop strings.
        stop_token_ids: Token IDs terminating generation when emitted.
        ignore_eos: Continues past EOS tokens when ``True`` (for benchmarks).
        seed: Random sampling seed.
        top_k: Top-k cutoff (``-1`` or ``0`` disables in vLLM; ``-1`` in
            SGLang).
        min_p: Relative probability threshold in ``[0, 1]``.
        frequency_penalty: Token frequency penalty in ``[-2, 2]`` (default 0).
        presence_penalty: Token presence penalty in ``[-2, 2]`` (default 0).
        repetition_penalty: Multiplicative repetition penalty (above 0; 1 is
            neutral).
        logit_bias: Token ID to additive logit bias mapping.
        response_format: Structured output format dictionary.
        skip_special_tokens: Whether special tokens are stripped from decoded
            output (default ``True``).
        tool_choice: Tool policy sent only with tools.
        parallel_tool_calls: Whether multiple tool calls are allowed per reply.
        chat_template_kwargs: Extra Jinja chat-template variables; ``thinking``
            injects its own key here.
        mm_processor_kwargs: Multimodal processor arguments such as
            ``{"max_pixels": 1003520}``.
        priority: Request scheduling priority (lower runs first in vLLM).
        cache_salt: Prefix-cache tenant isolation salt.
    """

    # Length and stopping controls.
    # Output tokens including reasoning; supersedes max_tokens.
    max_completion_tokens: int | None = None
    # Disallows EOS before this many tokens are generated.
    min_tokens: int | None = None
    stop: str | list[str] | None = None
    # Token IDs that terminate generation upon emission.
    stop_token_ids: list[int] | None = None
    # Continues generating past EOS; primarily for benchmarking.
    ignore_eos: bool | None = None

    # Sampling controls.
    seed: int | None = None
    # -1 or 0 disables top-k in vLLM; -1 disables it in SGLang.
    top_k: int | None = None
    # 0 to 1; drops tokens below min_p * max_prob.
    min_p: float | None = None
    # -2 to 2; defaults to 0.
    frequency_penalty: float | None = None
    presence_penalty: float | None = None
    # Strictly above 0; 1 applies no penalty.
    repetition_penalty: float | None = None
    # Token ID to additive logit bias.
    logit_bias: dict[str, float] | None = None

    # Output format and tool controls.
    # {"type": "text" | "json_object" | "json_schema" | "structural_tag", ...}.
    response_format: dict[str, Any] | None = None
    # False preserves special tokens in decoded text; defaults to True.
    skip_special_tokens: bool | None = None
    # "auto", "none", "required", or {"type": "function", "function": {"name": ...}}.
    # Sent only with tools; forced calls prevent a tool-free stop turn, so pair with a budget hook.
    tool_choice: str | dict[str, Any] | None = None
    parallel_tool_calls: bool | None = None

    # Input template and multimodal processor controls.
    # Chat template variables; the thinking toggle merges its own entry here.
    chat_template_kwargs: dict[str, Any] | None = None
    # Multimodal processor kwargs, e.g. {"max_pixels": 1003520}.
    mm_processor_kwargs: dict[str, Any] | None = None

    # Scheduling and prefix-cache isolation.
    # Requires priority scheduling on the server; lower values run first in vLLM.
    priority: int | None = None
    # Separates prefix-cache entries across tenants.
    cache_salt: str | None = None


@dataclass(kw_only=True)
class VLLMModelConfig(ServedModelConfig):
    """Configuration for vLLM 0.32 OpenAI-compatible servers.

    Default endpoint address is ``http://127.0.0.1:8000/v1``.

    Attributes:
        type: Registry key identifying the vLLM backend (``"vllm"`` or
            ``"vllm/<family>"``).
        include_stop_str_in_output: Keeps the matched stop string in output
            text when ``True``.
        repetition_detection: Degenerate repetition termination settings.
        thinking_token_budget: Reasoning token ceiling (requires a server
            reasoning parser).
        truncate_prompt_tokens: Maximum prompt tokens retained (``-1`` uses the
            model limit).
        truncation_side: Side retained when truncating prompts (``"left"``
            keeps the end; ``"right"`` keeps the beginning).
        allowed_token_ids: Whitelist of token IDs permitted during generation.
        bad_words: Substrings forbidden from generation.
        watermarking: Set ``False`` to disable server-configured watermarking.
        structured_outputs: vLLM structured output constraint dictionary.
        spaces_between_special_tokens: Inserts spaces between special tokens
            (default ``True``).
        include_reasoning: Includes parsed reasoning in replies (default
            ``True``).
        stream_interval: Minimum tokens batched per streamed SSE chunk (at
            least the server's ``--stream-interval``).
        chat_template: Per-request Jinja chat template override (requires server
            trust for request templates).
        add_special_tokens: Appends special tokens beyond those in the chat
            template (default ``False``).
        documents: Grounding documents (``[{"title": ..., "text": ...}]``) for
            supporting chat templates.
        media_io_kwargs: Per-media decoding options (e.g.,
            ``{"video": {"num_frames": 32}}``).
        vllm_xargs: Arbitrary arguments forwarded to server-installed vLLM
            extensions.
    """

    type: str = "vllm"

    # Length, truncation, and stopping controls.
    # Preserves the matched stop string in generated text.
    include_stop_str_in_output: bool | None = None
    # Terminates looping replies:
    # {"max_pattern_size": ..., "min_pattern_size": ..., "min_count": ...}.
    repetition_detection: dict[str, Any] | None = None
    # Maximum reasoning tokens; requires a server-side reasoning parser.
    thinking_token_budget: int | None = None
    # Maximum prompt tokens kept; -1 uses the model's context limit.
    truncate_prompt_tokens: int | None = None
    # "left" keeps the prompt suffix; "right" keeps the prompt prefix.
    truncation_side: str | None = None

    # Sampling constraints.
    # Exclusive list of token IDs allowed during decoding.
    allowed_token_ids: list[int] | None = None
    # Strings forbidden from appearing in generated output.
    bad_words: list[str] | None = None
    # False disables watermarking on servers with watermarking enabled.
    watermarking: bool | None = None

    # Output format and streaming controls.
    # One of {"json": ...}, {"regex": ...}, {"choice": [...]}, {"grammar": ...},
    # {"json_object": True}, {"structural_tag": ...}, plus options like
    # "whitespace_pattern" and "disable_any_whitespace".
    structured_outputs: dict[str, Any] | None = None
    # Defaults to True.
    spaces_between_special_tokens: bool | None = None
    # False omits reasoning from the reply; defaults to True.
    include_reasoning: bool | None = None
    # Tokens per streamed chunk, floored by the server's --stream-interval.
    stream_interval: int | None = None

    # Input template and media decoding options.
    # Jinja template overriding the model's; server must allow request templates.
    chat_template: str | None = None
    # Appends extra special tokens atop the template's; defaults to False.
    add_special_tokens: bool | None = None
    # [{"title": ..., "text": ...}] for templates supporting document grounding.
    documents: list[dict[str, Any]] | None = None
    # Media decoding options by kind, e.g. {"video": {"num_frames": 32}}.
    media_io_kwargs: dict[str, Any] | None = None

    # Extension hook parameters for custom server plugins.
    vllm_xargs: dict[str, Any] | None = None


@dataclass(kw_only=True)
class SGLangModelConfig(ServedModelConfig):
    """Configuration for SGLang (main branch) OpenAI-compatible servers.

    Default endpoint address is ``http://127.0.0.1:30000/v1``.

    Attributes:
        type: Registry key identifying the SGLang backend (``"sglang"`` or
            ``"sglang/<family>"``).
        stop_regex: Regular expression or list of regexes that stop generation.
        no_stop_trim: Keeps the matched stop string in output when ``True``.
        custom_logit_processor: Serialized custom logit processor definition.
        custom_params: Parameter dictionary passed to ``custom_logit_processor``.
        watermark: Watermarking settings dictionary.
        regex: Regular expression grammar constraint (mutually exclusive with
            ``ebnf`` and ``response_format``).
        ebnf: EBNF grammar constraint (mutually exclusive with ``regex`` and
            ``response_format``).
        separate_reasoning: Separates reasoning from main text (default
            ``True``).
        stream_reasoning: Streams reasoning chunks incrementally (default
            ``True``).
        lora_path: Name or path of a server-loaded LoRA adapter.
        images_config: Image preprocessing configuration dictionary.
        video_config: Video preprocessing configuration dictionary.
        min_dynamic_patch: Minimum dynamic image tiles for vision models.
        max_dynamic_patch: Maximum dynamic image tiles for vision models.
        use_audio_in_video: Extracts audio tracks from video inputs when
            ``True``.
        extra_key: Caller request class key for SGLang scheduling and caching.
    """

    type: str = "sglang"

    # Length and regex stopping controls.
    # Regex pattern(s) that terminate generation.
    stop_regex: str | list[str] | None = None
    # Preserves matched stop strings in generated output.
    no_stop_trim: bool | None = None

    # Sampling extensions and watermarking.
    # Serialized logit processor and its accompanying parameter dictionary.
    custom_logit_processor: str | None = None
    custom_params: dict[str, Any] | None = None
    # {"enabled": ..., "key": ..., "context_window": ...}.
    watermark: dict[str, Any] | None = None

    # Output constraints and reasoning stream controls.
    # Use at most one of regex, ebnf, or response_format.
    regex: str | None = None
    ebnf: str | None = None
    # False keeps reasoning inline in text; defaults to True.
    separate_reasoning: bool | None = None
    # False emits reasoning in one chunk when streaming; defaults to True.
    stream_reasoning: bool | None = None

    # Adapter and multimodal input controls.
    # LoRA adapter identifier loaded by the SGLang server.
    lora_path: str | None = None
    # Image and video preprocessing options.
    images_config: dict[str, Any] | None = None
    video_config: dict[str, Any] | None = None
    # Tile count bounds for dynamic image-splitting vision models.
    min_dynamic_patch: int | None = None
    max_dynamic_patch: int | None = None
    # Enables audio track ingestion from video inputs.
    use_audio_in_video: bool | None = None

    # Scheduling and cache routing.
    # Caller-supplied request class identifier.
    extra_key: str | None = None


@dataclass(kw_only=True)
class MockModelConfig(Config):
    """Configuration for the deterministic offline mock model used in tests.

    Attributes:
        type: Registry key identifying the mock backend (``"mock"``).
        replies: Scripted responses returned sequentially; once exhausted, the
            mock echoes the last user message.
    """

    type: str = "mock"
    # Returned sequentially; falls back to echoing the last user message when exhausted.
    replies: tuple[str, ...] = ()
