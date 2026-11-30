"""Mistral Chat Completions API backend.

Implements ``MistralModel`` registered under ``"mistral"`` in
``agert.core.registry.MODELS``. Unlike standard OpenAI-compatible reasoning
endpoints that place reasoning in a top-level field, Mistral emits and
expects structured ``"thinking"`` chunks inside the message ``content`` list
alongside optional cryptographic signatures.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, ClassVar

from agert.core.message import Message, TextBlock, ThinkBlock
from agert.core.model.compat import CompatModel
from agert.core.registry import MODELS

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

# Metadata key preserving Mistral's thinking chunk signature across turns.
SIGNATURE: str = "mistral_signature"


@MODELS.register("mistral")
class MistralModel(CompatModel):
    """Mistral API backend with structured content-chunk reasoning support.

    Reasoning is controlled via ``effort`` rather than a boolean switch.
    Mistral returns thinking traces as chunks inside ``message["content"]`` and
    requires them to be re-encoded the same way. Because Mistral rejects unknown
    request fields (including ``stream_options``), ``stream_options`` is
    disabled on this subclass.

    Attributes:
        default_url: Default Mistral OpenAI-compatible API endpoint.
        default_key_env: Default environment variable holding the Mistral key.
        stream_options: Disabled (``None``) because Mistral rejects
            ``stream_options`` in streaming chat completion payloads.
    """

    default_url: ClassVar[str] = "https://api.mistral.ai/v1"
    default_key_env: ClassVar[str] = "MISTRAL_API_KEY"
    stream_options: ClassVar[dict[str, Any] | None] = None

    def __init__(
        self,
        model: str,
        *,
        # Length and stopping.
        min_tokens: int | None = None,
        stop: str | list[str] | None = None,
        # Sampling.
        random_seed: int | None = None,
        top_k: int | None = None,
        frequency_penalty: float | None = None,
        presence_penalty: float | None = None,
        repetition_penalty: float | None = None,
        # Reasoning.
        prompt_mode: str | None = None,
        # Output format and tools.
        response_format: dict[str, Any] | None = None,
        tool_choice: str | dict[str, Any] | None = None,
        parallel_tool_calls: bool | None = None,
        # Service.
        service_tier: str | None = None,
        prompt_cache_key: str | None = None,
        metadata: dict[str, Any] | None = None,
        safe_prompt: bool | None = None,
        guardrails: list[dict[str, Any]] | None = None,
        **kwargs: Any,
    ) -> None:
        """Initialize the Mistral Chat Completions backend.

        Args:
            model: Mistral model identifier.
            min_tokens: Minimum number of tokens to generate before EOS.
            stop: Stop string or list of stop strings that halt generation.
            random_seed: Deterministic sampling seed.
            top_k: Top-k sampling cutoff (``-1`` or greater).
            frequency_penalty: Token frequency penalty in ``[-2.0, 2.0]``.
            presence_penalty: Token presence penalty in ``[-2.0, 2.0]``.
            repetition_penalty: Repetition penalty factor in ``(0.0, 2.0]``.
            prompt_mode: Prompt handling mode (e.g., ``"reasoning"`` to use the
                system prompt for reasoning models).
            response_format: Structured output format specification.
            tool_choice: Tool selection policy; only sent together with tools.
            parallel_tool_calls: Whether multiple tool calls may be emitted per
                turn; only sent together with tools.
            service_tier: Capacity tier selector (priority or standard).
            prompt_cache_key: Routing key for prompt prefix caching.
            metadata: Arbitrary metadata dictionary attached to the request.
            safe_prompt: Whether to prepend Mistral's safety system prompt.
            guardrails: Moderation guardrail configuration list.
            **kwargs: Base ``CompatModel`` / ``ChatModel`` arguments (e.g.,
                ``base_url``, ``api_key_env``, ``effort``, ``temperature``,
                ``top_p``, ``max_tokens``).
        """
        super().__init__(model, **kwargs)
        self.fields.update(
            stop=stop,
            frequency_penalty=frequency_penalty,
            presence_penalty=presence_penalty,
            response_format=response_format,
            tool_choice=tool_choice,
            parallel_tool_calls=parallel_tool_calls,
            service_tier=service_tier,
            prompt_cache_key=prompt_cache_key,
            metadata=metadata,
        )
        # Mistral-specific parameters unsupported by the OpenAI SDK go into extra_body.
        self.extra.update(
            min_tokens=min_tokens,
            random_seed=random_seed,
            top_k=top_k,
            repetition_penalty=repetition_penalty,
            prompt_mode=prompt_mode,
            safe_prompt=safe_prompt,
            guardrails=guardrails,
        )

    def think_delta(self, delta: Mapping[str, Any]) -> str:
        """Extract streamed reasoning text from Mistral content-chunk deltas.

        Args:
            delta: Single streamed choice ``delta`` dictionary.

        Returns:
            Concatenated thinking text across ``"thinking"`` chunks in this
            increment.
        """
        return "".join(
            _thinking_text(chunk)
            for chunk in _chunks(delta.get("content"))
            if chunk["type"] == "thinking"
        )

    def add_delta(self, message: dict[str, Any], delta: Mapping[str, Any]) -> str:
        """Accumulate streamed Mistral chunks onto ``message`` and return text.

        Args:
            message: Mutable accumulated OpenAI-style response message dict.
            delta: Streamed choice ``delta`` dictionary.

        Returns:
            Visible text increment extracted from ``"text"`` chunks and any
            refusal text handled by ``super().add_delta``.
        """
        chunks = _chunks(delta.get("content"))
        text = "".join(c["text"] for c in chunks if c["type"] == "text")
        # Preserve raw content chunks so decode_message sees structured thinking/text parts.
        message.setdefault("content", []).extend(chunks)
        return text + super().add_delta(message, {**delta, "content": None})

    def encode_assistant(self, message: Message) -> dict[str, Any]:
        """Encode an assistant ``Message`` using Mistral content-chunk lists.

        Args:
            message: Assistant message potentially containing ``ThinkBlock``,
                ``TextBlock``, and ``ToolCallBlock`` entries.

        Returns:
            Mistral-formatted assistant message dictionary preserving thinking
            chunks and signatures when present.
        """
        data = super().encode_assistant(message)
        chunks: list[dict[str, Any]] = [
            {
                "type": "thinking",
                "thinking": [{"type": "text", "text": block.text}],
                **({"signature": block.meta[SIGNATURE]} if SIGNATURE in block.meta else {}),
            }
            for block in message.blocks
            if isinstance(block, ThinkBlock)
        ]
        if chunks:
            if message.text:
                chunks.append({"type": "text", "text": message.text})
            data["content"] = chunks
        return data

    def decode_message(self, message: Mapping[str, Any]) -> Message:
        """Decode a Mistral response message dictionary into an AgeRT ``Message``.

        Args:
            message: Finalized response message dictionary containing string or
                chunked ``content`` plus optional ``tool_calls`` and ``refusal``.

        Returns:
            Assistant ``Message`` ordering ``ThinkBlock``, ``TextBlock``, and
            any decoded refusal/tool-call blocks.
        """
        think, text, meta = "", "", {}
        for chunk in _chunks(message.get("content")):
            if chunk["type"] == "thinking":
                think += _thinking_text(chunk)
                if chunk.get("signature"):
                    meta = {SIGNATURE: chunk["signature"]}
            elif chunk["type"] == "text":
                text += chunk["text"]
        # Delegate refusal and tool_calls decoding to ChatModel while avoiding duplicate text.
        decoded = super().decode_message({**message, "content": None})
        blocks: list[ThinkBlock | TextBlock] = []
        if think or meta:
            blocks.append(ThinkBlock(think, meta))
        if text:
            blocks.append(TextBlock(text))
        return Message("assistant", (*blocks, *decoded.blocks))


def _chunks(content: str | Sequence[Mapping[str, Any]] | None) -> Sequence[Mapping[str, Any]]:
    """Normalize Mistral ``content`` payloads into a list of typed chunk dicts.

    Args:
        content: Plain string, list of Mistral content chunks, or ``None``.

    Returns:
        List of content chunk dictionaries.
    """
    if isinstance(content, str):
        return [{"type": "text", "text": content}]
    return content or []


def _thinking_text(chunk: Mapping[str, Any]) -> str:
    """Concatenate text segments nested inside a Mistral ``"thinking"`` chunk.

    Args:
        chunk: Mistral thinking chunk containing a ``"thinking"`` part list.

    Returns:
        Combined reasoning text from the chunk.
    """
    thinking = chunk.get("thinking") or ()
    if isinstance(thinking, str):
        return thinking
    return "".join(part.get("text", "") for part in thinking)
