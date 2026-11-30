"""Anthropic Claude Messages API backend.

Implements ``ClaudeModel`` registered under ``"claude"`` in
``agert.core.registry.MODELS``. Requests are always streamed via
``AsyncAnthropic.messages.stream`` to avoid HTTP timeouts on long responses,
and thinking/redacted-thinking signatures are preserved across turns with
automatic fallback recovery if context mutation invalidates prior thinking
signatures.
"""

from __future__ import annotations

import os
from typing import TYPE_CHECKING, Any, ClassVar

from agert.core.message import (
    MediaBlock,
    Message,
    TextBlock,
    ThinkBlock,
    ToolCallBlock,
    ToolResultBlock,
)
from agert.core.model.base import Model
from agert.core.model.schema import ModelRequest, ModelResponse, Usage
from agert.core.registry import MODELS

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from anthropic import AsyncAnthropic

    from agert.core.message import Block

# Metadata keys stored on ThinkBlock.meta to round-trip Anthropic signatures.
SIGNATURE: str = "claude_signature"
REDACTED: str = "claude_redacted"


@MODELS.register("claude")
class ClaudeModel(Model):
    """Anthropic Messages API backend supporting adaptive and budgeted thinking.

    ``thinking`` set to ``True`` requests adaptive thinking with a readable
    summary; ``False`` disables thinking (rejected by some models). Setting
    ``thinking_budget`` configures a fixed token budget for models without
    adaptive thinking. ``effort`` ranges from ``"low"`` to ``"max"``.
    ``temperature`` is intentionally omitted because the current Messages API
    rejects it.

    Attributes:
        media_kinds: Media MIME prefixes accepted natively (``("image",)``).
        model: Anthropic model identifier.
        base_url: Base URL of the Anthropic Messages endpoint.
        api_key_env: Environment variable holding the Anthropic API key.
        timeout: Per-attempt HTTP request timeout in seconds.
        max_retries: Maximum retry attempts on transient SDK errors.
        extra_headers: Additional HTTP headers (e.g., ``anthropic-beta``).
        extra_query: Additional URL query parameters.
        extra_body: Extra JSON fields merged into the request payload.
        max_tokens: Maximum output tokens per call, including thinking tokens.
        thinking: Whether reasoning is enabled (``True``), disabled
            (``False``), or left to the model default (``None``).
        thinking_budget: Fixed thinking token budget when ``thinking`` is
            ``True``, or ``None`` for adaptive thinking.
        thinking_display: Summary mode (``"summarized"`` or ``"omitted"``).
        tool_choice: Optional Anthropic tool selection policy dictionary.
        effort: Optional reasoning effort level forwarded in ``output_config``
            and inspected by UI status displays.
        fields: Optional top-level request fields filtered for non-``None``
            values when building each request body.
    """

    media_kinds: ClassVar[tuple[str, ...]] = ("image",)
    model: str
    base_url: str
    api_key_env: str
    timeout: float
    max_retries: int
    extra_headers: dict[str, str] | None
    extra_query: dict[str, Any] | None
    extra_body: dict[str, Any] | None
    max_tokens: int
    thinking: bool | None
    thinking_budget: int | None
    thinking_display: str
    tool_choice: dict[str, Any] | None
    effort: str | None
    fields: dict[str, Any]

    def __init__(
        self,
        model: str = "claude-opus-5-5",
        *,
        base_url: str = "https://api.anthropic.com",
        api_key_env: str = "ANTHROPIC_API_KEY",
        # Client.
        timeout: float = 600.0,
        max_retries: int = 2,
        extra_headers: dict[str, str] | None = None,
        extra_query: dict[str, Any] | None = None,
        extra_body: dict[str, Any] | None = None,
        # Length and stopping.
        max_tokens: int = 64000,
        stop_sequences: list[str] | None = None,
        # Reasoning.
        thinking: bool | None = None,
        thinking_budget: int | None = None,
        thinking_display: str = "summarized",
        effort: str | None = None,
        # Output format and tools.
        output_format: dict[str, Any] | None = None,
        tool_choice: dict[str, Any] | None = None,
        # Service.
        cache_control: dict[str, Any] | None = None,
        service_tier: str | None = None,
        speed: str | None = None,
        inference_geo: str | None = None,
        metadata: dict[str, Any] | None = None,
        user_profile_id: str | None = None,
        workspace_id: str | None = None,
    ) -> None:
        """Initialize the Anthropic Claude Messages backend.

        Args:
            model: Anthropic model identifier.
            base_url: Base URL for the Anthropic API endpoint.
            api_key_env: Name of the environment variable storing the API key.
            timeout: Per-attempt request timeout in seconds.
            max_retries: Maximum SDK retry attempts on transient failures.
            extra_headers: Optional HTTP headers such as beta feature flags.
            extra_query: Optional URL query parameters added to each request.
            extra_body: Optional raw body fields merged into every request.
            max_tokens: Maximum total output tokens (including thinking tokens)
                required by the Messages API.
            stop_sequences: Custom sequences that terminate generation.
            thinking: Explicit thinking toggle; ``None`` leaves the choice to
                the model.
            thinking_budget: Fixed token budget (>= 1024 and below
                ``max_tokens``) for non-adaptive thinking models.
            thinking_display: Controls whether thinking summaries are returned
                (``"summarized"``) or withheld (``"omitted"``).
            effort: Reasoning effort level (``"low"`` through ``"max"``),
                packed into ``output_config``.
            output_format: Structured JSON schema output configuration packed
                into ``output_config``.
            tool_choice: Tool selection dictionary; sent only when tools are
                present in the request.
            cache_control: Prompt caching directive applied to the request.
            service_tier: Service tier selector (``"auto"`` or
                ``"standard_only"``).
            speed: Latency mode (``"standard"`` or ``"fast"``).
            inference_geo: Inference geography override, or ``None`` for the
                workspace default.
            metadata: Request metadata dictionary (e.g., ``{"user_id": ...}``).
            user_profile_id: End-user profile identifier for delegated calls.
            workspace_id: Target workspace identifier for multi-workspace keys.
        """
        self.model = model
        self.base_url = base_url or "https://api.anthropic.com"
        self.api_key_env = api_key_env or "ANTHROPIC_API_KEY"
        self.timeout = timeout
        self.max_retries = max_retries
        self.extra_headers = extra_headers
        self.extra_query = extra_query
        self.extra_body = extra_body
        self.max_tokens = max_tokens
        self.thinking = thinking
        self.thinking_budget = thinking_budget
        self.thinking_display = thinking_display
        self.tool_choice = tool_choice
        self.effort = effort
        output = {"effort": effort, "format": output_format}
        self.fields = {
            "stop_sequences": stop_sequences,
            "output_config": {k: v for k, v in output.items() if v is not None} or None,
            "cache_control": cache_control,
            "service_tier": service_tier,
            "speed": speed,
            "inference_geo": inference_geo,
            "metadata": metadata,
            "user_profile_id": user_profile_id,
            "workspace_id": workspace_id,
            "extra_body": extra_body,
        }

    async def generate(self, request: ModelRequest) -> ModelResponse:
        """Execute a streamed Anthropic Messages call and decode the response.

        Args:
            request: Normalized model request containing system prompt, message
                history, tool schemas, and optional streaming callbacks.

        Returns:
            Decoded ``ModelResponse`` containing assistant blocks, aggregate
            token usage (including cache creation/read tokens), and stop reason.

        Raises:
            RuntimeError: If the Anthropic SDK raises ``APIError`` (with the
                API key redacted from the message), or if the model refuses or
                truncates inside a tool call.
        """
        # Import lazily so environments without the anthropic SDK can still load agert.
        from anthropic import APIError, AsyncAnthropic, BadRequestError

        body = self.body(request)
        # As in the OpenAI backend, the SDK's error is replaced by a new one, so
        # that the key cannot leave with it.
        key = os.environ[self.api_key_env]
        data: dict[str, Any] | None = None
        failure: str | None = None
        try:
            async with AsyncAnthropic(
                api_key=key,
                base_url=self.base_url,
                timeout=self.timeout,
                max_retries=self.max_retries,
                default_headers=self.extra_headers,
                default_query=self.extra_query,
            ) as client:
                try:
                    data = await self._send(client, body, request.on_delta, request.on_think_delta)
                except BadRequestError as error:
                    # Thinking is bound to the history before it, which a context
                    # or a contributor may have changed. The documented recovery
                    # is to send the request again without it.
                    if "bound to a different conversation" not in str(error):
                        raise
                    body["messages"] = without_thinking(body["messages"])
                    data = await self._send(client, body, request.on_delta, request.on_think_delta)
        except APIError as error:
            failure = f"{type(error).__name__}: {error}"
            if key:
                failure = failure.replace(key, "***")
        if failure is not None:
            raise RuntimeError(failure)
        return self.decode(data)

    async def _send(
        self,
        client: AsyncAnthropic,
        body: dict[str, Any],
        on_delta: Callable[[str], Any] | None,
        on_think_delta: Callable[[str], Any] | None = None,
    ) -> dict[str, Any]:
        """Stream a Messages request and return the final dumped response payload.

        Args:
            client: Open ``AsyncAnthropic`` client session.
            body: Serialized request payload for ``messages.stream``.
            on_delta: Optional callback invoked with each visible text delta.
            on_think_delta: Optional callback invoked with each thinking delta.

        Returns:
            Dictionary representation of the final Anthropic message object.
        """
        # Always streamed, since a long answer would outlast a plain request.
        async with client.messages.stream(**body) as stream:
            if on_delta is not None or on_think_delta is not None:
                async for event in stream:
                    if event.type == "content_block_delta":
                        delta = event.delta
                        if delta.type == "text_delta" and on_delta is not None:
                            on_delta(delta.text)
                        elif delta.type == "thinking_delta" and on_think_delta is not None:
                            on_think_delta(delta.thinking)
            return (await stream.get_final_message()).model_dump(warnings=False)

    def body(self, request: ModelRequest) -> dict[str, Any]:
        """Build the keyword arguments dictionary for ``messages.stream``.

        Args:
            request: Normalized model request with system prompt, messages, and
                optional OpenAI-style tool schemas.

        Returns:
            Anthropic Messages API request payload dictionary.
        """
        body: dict[str, Any] = {
            "model": self.model,
            "max_tokens": self.max_tokens,
            "messages": self.encode(request.messages),
        }
        system_parts = [request.system] if request.system else []
        system_parts.extend(m.text for m in request.messages if m.role == "system" and m.text)
        if system_parts:
            body["system"] = "\n\n".join(system_parts)
        if request.tools:
            # Translate OpenAI-style function tool schemas to Anthropic's input_schema shape.
            body["tools"] = [
                {
                    "name": tool["function"]["name"],
                    **(
                        {"description": tool["function"]["description"]}
                        if "description" in tool["function"]
                        else {}
                    ),
                    "input_schema": tool["function"].get(
                        "parameters", {"type": "object", "properties": {}}
                    ),
                }
                for tool in request.tools
            ]
            if self.tool_choice is not None:
                body["tool_choice"] = self.tool_choice
        if self.thinking is not None:
            body["thinking"] = self.thinking_config()
        body.update({k: v for k, v in self.fields.items() if v is not None})
        return body

    def thinking_config(self) -> dict[str, Any]:
        """Build the Anthropic ``thinking`` payload from instance settings.

        Returns:
            Dictionary selecting ``"disabled"``, ``"adaptive"``, or fixed-budget
            ``"enabled"`` thinking mode.
        """
        if not self.thinking:
            return {"type": "disabled"}
        if self.thinking_budget is None:
            return {"type": "adaptive", "display": self.thinking_display}
        return {
            "type": "enabled",
            "budget_tokens": self.thinking_budget,
            "display": self.thinking_display,
        }

    def encode(self, messages: Sequence[Message]) -> list[dict[str, Any]]:
        """Convert AgeRT ``Message`` objects into Anthropic Messages API turns.

        Args:
            messages: Ordered conversation history.

        Returns:
            List of Anthropic message dictionaries omitting ``"system"`` turns,
            merging consecutive same-role turns, and padding leading or
            trailing assistant turns with a user prompt.
        """
        out: list[dict[str, Any]] = []
        for message in messages:
            if message.role == "system":
                continue
            content: list[dict[str, Any]] = []
            for block in message.blocks:
                # Emit optional media captions immediately before their image/media part.
                if isinstance(block, MediaBlock) and (caption := block.meta.get("caption")):
                    content.append({"type": "text", "text": str(caption)})
                if (part := _encode(block)) is not None:
                    content.append(part)
            role = "user" if message.role == "tool" else message.role
            if not content:
                continue
            # Anthropic requires strict role alternation; merge adjacent same-role turns
            # (such as multi-tool results, CompactContext summary + user prompt, or post-settle prompts).
            if out and out[-1]["role"] == role:
                out[-1]["content"].extend(content)
            else:
                out.append({"role": role, "content": content})
        if out and out[0]["role"] == "assistant":
            out.insert(0, {"role": "user", "content": [{"type": "text", "text": "Continue."}]})
        # The API rejects a history that ends with the assistant.
        if out and out[-1]["role"] == "assistant":
            out.append({"role": "user", "content": [{"type": "text", "text": "Continue."}]})
        return out

    def decode(self, data: dict[str, Any]) -> ModelResponse:
        """Decode a finalized Anthropic message dictionary into ``ModelResponse``.

        Args:
            data: Dumped Anthropic message dictionary.

        Returns:
            Normalized ``ModelResponse`` with decoded assistant blocks and token
            usage (summing uncached, cache-creation, and cache-read input
            tokens).

        Raises:
            RuntimeError: If ``stop_reason`` is ``"refusal"``, if generation
                ended with a non-terminal stop reason while emitting a tool
                call, or if tool arguments are not a JSON object.
        """
        stop = data["stop_reason"] or ""
        calls = [block for block in data["content"] if block["type"] == "tool_use"]
        if stop == "refusal":
            category = (data.get("stop_details") or {}).get("category")
            detail = f": {category}" if category else ""
            raise RuntimeError(f"the model refused the request{detail}")
        if calls and stop not in {"end_turn", "tool_use", "stop_sequence", "pause_turn"}:
            reason = stop or "missing stop reason"
            raise RuntimeError(f"the reply was cut inside a tool call: {reason}")
        usage = data["usage"]
        return ModelResponse(
            Message("assistant", [b for part in data["content"] if (b := _decode(part))]),
            Usage(
                usage["input_tokens"]
                + (usage.get("cache_creation_input_tokens") or 0)
                + (usage.get("cache_read_input_tokens") or 0),
                usage["output_tokens"],
            ),
            stop,
        )


def without_thinking(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Strip ``thinking`` and ``redacted_thinking`` parts from encoded messages.

    Args:
        messages: Encoded Anthropic message list returned by ``encode``.

    Returns:
        Copy of ``messages`` omitting thinking content parts and dropping any
        messages that become empty.
    """
    out: list[dict[str, Any]] = []
    for message in messages:
        content = [
            part
            for part in message["content"]
            if part["type"] not in ("thinking", "redacted_thinking")
        ]
        if content:
            out.append({**message, "content": content})
    return out


def _encode(block: Block) -> dict[str, Any] | None:
    """Encode a single AgeRT ``Block`` into an Anthropic content part dict.

    Args:
        block: Content block to serialize.

    Returns:
        Anthropic content part dictionary, or ``None`` if the block is empty or
        is an unsigned ``ThinkBlock`` from another provider.
    """
    if isinstance(block, TextBlock):
        return {"type": "text", "text": block.text} if block.text else None
    if isinstance(block, ThinkBlock):
        # Thinking from another provider has no signature and cannot be sent.
        if REDACTED in block.meta:
            return {"type": "redacted_thinking", "data": block.meta[REDACTED]}
        if SIGNATURE in block.meta:
            return {
                "type": "thinking",
                "thinking": block.text,
                "signature": block.meta[SIGNATURE],
            }
        return None
    if isinstance(block, ToolCallBlock):
        return {"type": "tool_use", "id": block.id, "name": block.name, "input": block.args}
    if isinstance(block, ToolResultBlock):
        content: list[dict[str, Any]] = []
        for b in block.blocks:
            # Preserve per-media labels (e.g., video frame timestamps) ahead of each media item.
            if isinstance(b, MediaBlock) and (caption := b.meta.get("caption")):
                content.append({"type": "text", "text": str(caption)})
            if (part := _encode(b)) is not None:
                content.append(part)
        return {
            "type": "tool_result",
            "tool_use_id": block.id,
            "content": content,
            "is_error": block.is_error,
        }
    if isinstance(block, MediaBlock):
        return _image(block)
    return None


def _image(block: MediaBlock) -> dict[str, Any]:
    """Encode a ``MediaBlock`` into an Anthropic ``image`` content part.

    Args:
        block: Media block carrying an image MIME type and URI or data URL.

    Returns:
        Anthropic ``image`` part dictionary with base64 or URL source.

    Raises:
        ValueError: If ``block.mime`` does not start with ``"image/"``.
    """
    if not block.mime.startswith("image/"):
        raise ValueError(f"cannot send media of type {block.mime!r}")
    if block.uri.startswith("data:"):
        header, _, data = block.uri.partition(",")
        mime = header[5:].partition(";")[0] or block.mime
        if mime == "image/jpg":
            mime = "image/jpeg"
        source = {"type": "base64", "media_type": mime, "data": data}
    else:
        source = {"type": "url", "url": block.uri}
    return {"type": "image", "source": source}


def _decode(part: dict[str, Any]) -> Block | None:
    """Decode an Anthropic response content part into an AgeRT ``Block``.

    Args:
        part: Content block dictionary from an Anthropic response payload.

    Returns:
        Corresponding ``TextBlock``, ``ThinkBlock``, or ``ToolCallBlock``, or
        ``None`` for empty text or unrecognized block types.

    Raises:
        RuntimeError: If ``tool_use`` input is not a dictionary.
    """
    kind = part["type"]
    if kind == "text":
        return TextBlock(part["text"]) if part["text"] else None
    if kind == "thinking":
        return ThinkBlock(part["thinking"], {SIGNATURE: part["signature"]})
    if kind == "redacted_thinking":
        return ThinkBlock("", {REDACTED: part["data"]})
    if kind == "tool_use":
        args = part["input"]
        if not isinstance(args, dict):
            raise RuntimeError(
                f"tool {part['name']!r} arguments must be a JSON object, got {type(args).__name__}"
            )
        return ToolCallBlock(part["id"], part["name"], args)
    return None
