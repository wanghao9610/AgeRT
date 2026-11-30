"""OpenAI Responses API backend implementation.

Provides ``ResponsesModel``, registered under ``"responses"``, which operates
statelessly with ``store=False`` and round-trips raw output items (including
encrypted reasoning items) through ``Block.meta`` across turns.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any, ClassVar

from agert.core.message import (
    MediaBlock,
    Message,
    TextBlock,
    ThinkBlock,
    ToolCallBlock,
    ToolResultBlock,
)
from agert.core.model.compat import CompatModel
from agert.core.model.schema import ModelResponse, Usage
from agert.core.registry import MODELS

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from openai import AsyncOpenAI

    from agert.core.message import Block
    from agert.core.model.schema import ModelRequest


@MODELS.register("responses")
class ResponsesModel(CompatModel):
    """Stateless OpenAI Responses API adapter.

    The server stores nothing: the history is sent each time, and every output
    item goes back as it came, reasoning included. Reasoning is set with
    ``effort``.

    Attributes:
        default_url: Default OpenAI API endpoint URL.
        default_key_env: Default environment variable holding the API key.
        item_key: Key inside ``Block.meta`` storing the raw response item dict
            for verbatim round-tripping.
        tool_options: Default function-tool schema flags merged into each tool
            definition (disabling strict schema mode by default).
        effort: Optional reasoning effort level forwarded inside ``reasoning``
            and inspected by UI status displays.
        image_detail: Image detail setting forwarded on ``input_image`` items.
    """

    default_url: ClassVar[str | None] = "https://api.openai.com/v1"
    default_key_env: ClassVar[str | None] = "OPENAI_API_KEY"
    # Key in a block's ``meta`` that holds the output item it was read from.
    item_key: ClassVar[str] = "openai_item"
    # Without it, the API tries to make every tool's schema strict.
    tool_options: ClassVar[dict[str, Any]] = {"strict": False}

    effort: str | None
    image_detail: str | None

    def __init__(
        self,
        model: str,
        *,
        # Length.
        max_tokens: int | None = None,
        truncation: str | None = None,
        # Reasoning and style.
        effort: str | None = None,
        summary: str | None = None,
        reasoning_context: str | None = None,
        reasoning_mode: str | None = None,
        verbosity: str | None = None,
        # Output format and tools.
        text_format: dict[str, Any] | None = None,
        tool_choice: str | dict[str, Any] | None = None,
        parallel_tool_calls: bool | None = None,
        # Input.
        image_detail: str = "auto",
        # Service.
        service_tier: str | None = None,
        prompt_cache_key: str | None = None,
        prompt_cache_options: dict[str, Any] | None = None,
        safety_identifier: str | None = None,
        metadata: dict[str, str] | None = None,
        **kwargs: Any,
    ) -> None:
        """Initialize the OpenAI Responses API backend.

        Args:
            model: Model identifier understood by the Responses endpoint.
            max_tokens: Maximum output tokens mapped to ``max_output_tokens``.
            truncation: Context truncation policy (``"auto"`` or
                ``"disabled"``).
            effort: Reasoning effort level forwarded inside ``reasoning``.
            summary: Reasoning summary verbosity (``"auto"``, ``"concise"``,
                or ``"detailed"``).
            reasoning_context: Scope of prior reasoning visible to the model.
            reasoning_mode: Reasoning mode selector (``"standard"`` or
                ``"pro"``).
            verbosity: Output text verbosity (``"low"``, ``"medium"``, or
                ``"high"``).
            text_format: Structured text format dictionary under ``text.format``.
            tool_choice: Tool selection constraint sent when tools are present.
            parallel_tool_calls: Whether multiple tool calls may run in
                parallel; sent only when tools are present.
            image_detail: Resolution hint applied to ``input_image`` items.
            service_tier: Processing tier override.
            prompt_cache_key: Routing key for prefix prompt caching.
            prompt_cache_options: Prompt cache configuration dictionary.
            safety_identifier: Stable hashed end-user safety identifier.
            metadata: Arbitrary string key-value metadata attached to requests.
            **kwargs: Base client and endpoint arguments forwarded to
                ``CompatModel.__init__``.
        """
        super().__init__(model, **kwargs)
        self.effort: str | None = effort
        self.image_detail: str | None = image_detail
        reasoning = {
            "effort": effort,
            "summary": summary,
            "context": reasoning_context,
            "mode": reasoning_mode,
        }
        text = {"format": text_format, "verbosity": verbosity}
        self.fields.update(
            max_output_tokens=max_tokens,
            truncation=truncation,
            reasoning={k: v for k, v in reasoning.items() if v is not None} or None,
            text={k: v for k, v in text.items() if v is not None} or None,
            tool_choice=tool_choice,
            parallel_tool_calls=parallel_tool_calls,
            service_tier=service_tier,
            prompt_cache_key=prompt_cache_key,
            prompt_cache_options=prompt_cache_options,
            safety_identifier=safety_identifier,
            metadata=metadata,
        )

    def body(self, request: ModelRequest) -> dict[str, Any]:
        """Construct the request payload for ``client.responses.create``.

        Args:
            request: Normalized model request for the current turn.

        Returns:
            Request dictionary configured for stateless operation with
            encrypted reasoning items included.
        """
        body: dict[str, Any] = {
            "model": self.model,
            "input": self.items(request.messages),
            "store": False,
            "include": ["reasoning.encrypted_content"],
        }
        if request.system:
            body["instructions"] = request.system
        if request.tools:
            body["tools"] = [
                {"type": "function", **tool["function"], **self.tool_options}
                for tool in request.tools
            ]
        return self.add_options(body, request)

    async def send(
        self,
        client: AsyncOpenAI,
        body: dict[str, Any],
        on_delta: Callable[[str], Any] | None,
        on_think_delta: Callable[[str], Any] | None = None,
    ) -> dict[str, Any]:
        """Execute the Responses API call and return the serialized response dict.

        Args:
            client: Open ``AsyncOpenAI`` client instance.
            body: Request dictionary built by :meth:`body`.
            on_delta: Optional callback for streamed output text deltas.
            on_think_delta: Optional callback for streamed reasoning text or
                reasoning summary deltas.

        Returns:
            Response dictionary serialized via ``to_dict(mode="json")`` so
            absent fields are omitted for clean round-tripping.

        Raises:
            RuntimeError: If the stream emits an ``"error"`` event or ends
                without a terminal completion/incomplete/failed event.
        """
        if on_delta is None and on_think_delta is None:
            response = await client.responses.create(**body)
        else:
            response = None
            async with await client.responses.create(**body, stream=True) as stream:
                async for event in stream:
                    if on_delta is not None and event.type in (
                        "response.output_text.delta",
                        "response.refusal.delta",
                    ):
                        on_delta(event.delta)
                    elif on_think_delta is not None and event.type in (
                        "response.reasoning_summary_text.delta",
                        "response.reasoning_text.delta",
                    ):
                        on_think_delta(event.delta)
                    elif event.type in (
                        "response.completed",
                        "response.incomplete",
                        "response.failed",
                    ):
                        response = event.response
                    elif event.type == "error":
                        raise RuntimeError(f"the model stream failed: {event.message}")
            if response is None:
                raise RuntimeError("the model stream ended before completion")
        # ``to_dict`` leaves out fields the server did not send, so that items can
        # go back unchanged.
        return response.to_dict(mode="json", warnings=False)

    def decode(self, data: dict[str, Any]) -> ModelResponse:
        """Decode a Responses API payload into a normalized ``ModelResponse``.

        Args:
            data: Serialized Responses API object dictionary.

        Returns:
            Decoded assistant ``Message``, token ``Usage``, and status/reason.

        Raises:
            RuntimeError: If ``status`` is ``"failed"`` or if a non-completed
                response contains truncated function calls.
        """
        reason = data["status"]
        output = data.get("output") or ()
        if reason == "failed":
            message = (data.get("error") or {}).get("message")
            detail = f": {message}" if message else ""
            raise RuntimeError(f"the model failed{detail}")
        if reason != "completed":
            if reason == "incomplete":
                reason = (data.get("incomplete_details") or {}).get("reason") or reason
            if any(item["type"] == "function_call" for item in output):
                raise RuntimeError(f"the reply was cut inside a tool call: {reason}")
        usage = data.get("usage") or {}
        return ModelResponse(
            Message("assistant", [b for item in output if (b := self.block(item))]),
            Usage(usage.get("input_tokens", 0), usage.get("output_tokens", 0)),
            reason,
        )

    def block(self, item: dict[str, Any]) -> Block | None:
        """Convert a single Responses output item into its corresponding ``Block``.

        Args:
            item: Output item dictionary from ``response["output"]``.

        Returns:
            ``ThinkBlock``, ``TextBlock``, or ``ToolCallBlock`` carrying the raw
            item under ``meta[self.item_key]``, or ``None`` for unhandled item
            types.

        Raises:
            RuntimeError: If function-call arguments are invalid JSON or do not
                decode to a dictionary.
        """
        meta = {self.item_key: item}
        if item["type"] == "reasoning":
            parts = item.get("summary") or item.get("content") or ()
            return ThinkBlock("\n\n".join(part["text"] for part in parts), meta)
        if item["type"] == "message":
            parts = (part.get("text") or part.get("refusal") or "" for part in item["content"])
            return TextBlock("".join(parts), meta)
        if item["type"] == "function_call":
            try:
                args = json.loads(item["arguments"] or "{}")
            except json.JSONDecodeError as error:
                raise RuntimeError(
                    f"invalid JSON arguments for tool {item['name']!r}: {error}"
                ) from error
            if not isinstance(args, dict):
                raise RuntimeError(
                    f"tool {item['name']!r} arguments must be a JSON object, got {type(args).__name__}"
                )
            return ToolCallBlock(item["call_id"], item["name"], args, meta)
        return None

    def items(self, messages: Sequence[Message]) -> list[dict[str, Any]]:
        """Convert normalized conversation ``Message`` objects into input items.

        Args:
            messages: Ordered conversation messages compiled for the turn.

        Returns:
            List of Responses API input item dictionaries, flushing tool media
            attachments as a trailing user message after contiguous tool results.
        """
        out: list[dict[str, Any]] = []
        attachments: list[dict[str, Any]] = []

        def flush() -> None:
            """Emit queued tool media attachments as a user input item."""
            # Media returned by tools follow their results as a user message.
            if attachments:
                out.append({"role": "user", "content": list(attachments)})
                attachments.clear()

        for message in messages:
            if message.role == "tool":
                for block in message.blocks:
                    if isinstance(block, ToolResultBlock):
                        text = "".join(b.text for b in block.blocks if isinstance(b, TextBlock))
                        out.append(
                            {"type": "function_call_output", "call_id": block.id, "output": text}
                        )
                        for b in block.blocks:
                            if isinstance(b, MediaBlock):
                                # Keep each media caption paired right ahead of its hoisted attachment.
                                if caption := b.meta.get("caption"):
                                    attachments.append({"type": "input_text", "text": str(caption)})
                                attachments.append(self._media(b))
                continue
            flush()
            if message.role == "assistant":
                out.extend(self.assistant_items(message))
            else:
                out.append({"role": message.role, "content": self._content(message.blocks)})
        flush()
        return out

    def assistant_items(self, message: Message) -> list[dict[str, Any]]:
        """Serialize an assistant ``Message`` into Responses input items.

        Args:
            message: Assistant ``Message`` from conversation history.

        Returns:
            Encoded input items for the assistant message, with any trailing
            dangling ``"reasoning"`` items stripped because the API requires
            each reasoning item to be followed by an output item.
        """
        items = [item for block in message.blocks if (item := self.item(block))]
        # Reasoning is only accepted together with the output item that follows it.
        while items and items[-1].get("type") == "reasoning":
            items.pop()
        return items

    def item(self, block: Block) -> dict[str, Any] | None:
        """Convert an assistant ``Block`` into a Responses API input item.

        Args:
            block: Content block from an assistant ``Message``.

        Returns:
            Verbatim cached item from ``block.meta`` if unchanged since
            decoding, a reconstructed text/function-call item if modified or
            synthetic, or ``None`` for foreign reasoning blocks.
        """
        meta = getattr(block, "meta", None)
        item = meta.get(self.item_key) if isinstance(meta, dict) else None
        # A hook may have changed the block since decoding; only reuse the
        # cached raw item when it still decodes to an equal block.
        if item is not None and self.block(item) == block:
            return item
        if isinstance(block, TextBlock):
            return {"role": "assistant", "content": block.text} if block.text else None
        if isinstance(block, ToolCallBlock):
            return {
                "type": "function_call",
                "call_id": block.id,
                "name": block.name,
                "arguments": json.dumps(block.args, ensure_ascii=False),
            }
        # Reasoning of another provider cannot be sent.
        return None

    def _media(self, block: MediaBlock) -> dict[str, Any]:
        """Encode an image ``MediaBlock`` as a Responses ``input_image`` item.

        Args:
            block: Media attachment block to serialize.

        Returns:
            Input image dictionary with ``image_url`` and configured ``detail``.

        Raises:
            ValueError: If ``block.mime`` is not an ``image/*`` MIME type.
        """
        if not block.mime.startswith("image/"):
            raise ValueError(f"cannot send media of type {block.mime!r}")
        return {"type": "input_image", "image_url": block.uri, "detail": self.image_detail}

    def _content(self, blocks: Sequence[Block]) -> list[dict[str, Any]]:
        """Encode user or system message blocks into Responses content parts.

        Args:
            blocks: Sequence of text and media blocks to serialize.

        Returns:
            List of ``input_text`` and ``input_image`` dictionaries.
        """
        parts: list[dict[str, Any]] = []
        for block in blocks:
            if isinstance(block, TextBlock):
                parts.append({"type": "input_text", "text": block.text})
            elif isinstance(block, MediaBlock):
                # Emit optional media captions immediately before their media payload.
                if caption := block.meta.get("caption"):
                    parts.append({"type": "input_text", "text": str(caption)})
                parts.append(self._media(block))
        return parts
