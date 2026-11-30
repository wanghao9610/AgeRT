"""OpenAI Chat Completions API backend base and message translation helpers.

Implements ``ChatModel``, which translates provider-agnostic ``ModelRequest``
messages and blocks into OpenAI chat completions payloads, handles both
non-streaming and streaming calls, and decodes responses back into
``ModelResponse`` values.
"""

from __future__ import annotations

import json
import os
from typing import TYPE_CHECKING, Any, ClassVar
from uuid import uuid4

from agert.core.message import (
    MediaBlock,
    Message,
    TextBlock,
    ThinkBlock,
    ToolCallBlock,
    ToolResultBlock,
)

from .base import Model
from .schema import ModelRequest, ModelResponse, Usage

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

    from openai import AsyncOpenAI

    from agert.core.message import Block

# Request fields that are only accepted together with tools.
_TOOL_FIELDS: set[str] = {"tool_choice", "parallel_tool_calls", "tool_stream"}


class ChatModel(Model):
    """Base adapter for backends speaking the OpenAI Chat Completions API.

    Subclasses list the parameters of their API as constructor arguments and add
    them to ``fields``, or to ``extra`` when the OpenAI SDK does not recognize
    them as top-level keyword arguments. Any parameter whose value is ``None`` is
    omitted so the server applies its own default. ``extra_body`` accepts
    arbitrary additional request fields and overrides constructor arguments.

    Attributes:
        reasoning_field: Assistant message field carrying reasoning text on
            backends that separate reasoning from ``content``, or ``None``.
        reasoning_extra: Additional reasoning-related assistant message keys
            (such as encrypted reasoning blobs) preserved in ``ThinkBlock.meta``.
        call_extra: Additional tool-call dictionary keys preserved in
            ``ToolCallBlock.meta`` across turns.
        media_kinds: Media MIME prefixes accepted as ``<kind>_url`` content
            parts.
        image_detail: Optional image resolution setting (e.g., ``"low"``,
            ``"high"``, ``"auto"``) attached to ``image_url`` payloads.
        stream_options: Extra streaming options sent when streaming is active,
            or ``None`` for servers that reject ``stream_options``.
        model: Target model identifier sent in request bodies.
        base_url: API endpoint base URL, or ``None`` to use the SDK default.
        api_key_env: Name of the environment variable holding the API key, or
            ``None`` when authentication is not required.
        timeout: Per-attempt HTTP request timeout in seconds.
        max_retries: Maximum SDK retry attempts for transient failures.
        extra_headers: Optional HTTP headers added to every request.
        extra_query: Optional URL query parameters added to every request.
        extra_body: Optional JSON fields merged into ``extra_body`` on every
            request, taking precedence over ``self.extra``.
        fields: Standard OpenAI SDK request parameters merged into the top-level
            request body when non-``None``.
        extra: Backend-specific request parameters sent inside ``extra_body``
            when non-``None``.
    """

    # Message field that carries the reasoning, for servers that return it.
    reasoning_field: ClassVar[str | None] = None
    # More message fields, and tool call fields, to send back unchanged.
    reasoning_extra: ClassVar[tuple[str, ...]] = ()
    call_extra: ClassVar[tuple[str, ...]] = ()
    # Media the server accepts, as ``<kind>_url`` content parts.
    media_kinds: ClassVar[tuple[str, ...]] = ("image",)
    # How closely images are read; subclasses whose API has it take it as an argument.
    image_detail: str | None = None
    stream_options: ClassVar[dict[str, Any] | None] = {"include_usage": True}

    def __init__(
        self,
        model: str,
        *,
        base_url: str | None,
        api_key_env: str | None,
        # Client.
        timeout: float = 600.0,
        max_retries: int = 2,
        extra_headers: dict[str, str] | None = None,
        extra_query: dict[str, Any] | None = None,
        extra_body: dict[str, Any] | None = None,
        # Request.
        temperature: float | None = None,
        top_p: float | None = None,
        max_tokens: int | None = None,
    ) -> None:
        """Initialize the chat completions backend and HTTP client settings.

        Args:
            model: Model identifier understood by the target server.
            base_url: Base URL of the OpenAI-compatible endpoint.
            api_key_env: Environment variable holding the API key, or ``None``
                for unauthenticated servers (sending ``"EMPTY"`` to the SDK).
            timeout: Per-attempt request timeout in seconds.
            max_retries: Retry count on transient connection or 5xx/429 errors.
            extra_headers: Optional headers sent on every SDK request.
            extra_query: Optional query parameters sent on every SDK request.
            extra_body: Optional request body overrides merged into
                ``extra_body`` last so they win over ``self.extra``.
            temperature: Sampling temperature override.
            top_p: Nucleus sampling probability threshold override.
            max_tokens: Maximum completion token limit override.
        """
        self.model: str = model
        self.base_url: str | None = base_url
        self.api_key_env: str | None = api_key_env
        self.timeout: float = timeout
        self.max_retries: int = max_retries
        self.extra_headers: dict[str, str] | None = extra_headers
        self.extra_query: dict[str, Any] | None = extra_query
        self.extra_body: dict[str, Any] | None = extra_body
        self.fields: dict[str, Any] = {
            "temperature": temperature,
            "top_p": top_p,
            "max_tokens": max_tokens,
        }
        self.extra: dict[str, Any] = {}

    def client_options(self) -> dict[str, Any]:
        """Build ``AsyncOpenAI`` constructor arguments other than ``api_key``.

        Returns:
            Dictionary of client configuration options forwarded when opening
            the async SDK client.
        """
        return {
            "base_url": self.base_url,
            "timeout": self.timeout,
            "max_retries": self.max_retries,
            "default_headers": self.extra_headers,
            "default_query": self.extra_query,
        }

    async def generate(self, request: ModelRequest) -> ModelResponse:
        """Send ``request`` to the backend and decode its reply into ``ModelResponse``.

        Args:
            request: Normalized prompt, conversation messages, tool schemas, and
                optional streaming callbacks.

        Returns:
            Decoded assistant ``Message``, token ``Usage``, and stop reason.

        Raises:
            RuntimeError: If the OpenAI SDK raises ``APIError`` (sanitizing any
                leaked API key) or if a streamed/non-streamed response is cut
                off mid-tool-call.
        """
        from openai import APIError, AsyncOpenAI

        body = self.body(request)
        # The SDK's errors hold the request, whose headers carry the key, so the
        # error is replaced by a new one, raised outside the ``except`` block.
        key = os.environ[self.api_key_env] if self.api_key_env else "EMPTY"
        data = failure = None
        try:
            async with AsyncOpenAI(api_key=key, **self.client_options()) as client:
                data = await self.send(client, body, request.on_delta, request.on_think_delta)
        except APIError as error:
            failure = f"{type(error).__name__}: {error}"
            if self.api_key_env and key:
                failure = failure.replace(key, "***")
        if failure is not None:
            raise RuntimeError(failure)
        return self.decode(data)

    async def send(
        self,
        client: AsyncOpenAI,
        body: dict[str, Any],
        on_delta: Callable[[str], Any] | None,
        on_think_delta: Callable[[str], Any] | None = None,
    ) -> dict[str, Any]:
        """Execute the chat completions request and return the raw response dict.

        Args:
            client: Open ``AsyncOpenAI`` client instance.
            body: Serialized request payload built by :meth:`body`.
            on_delta: Optional callback for streamed visible text deltas.
            on_think_delta: Optional callback for streamed reasoning deltas.

        Returns:
            Raw chat completions response dictionary matching OpenAI's schema.
        """
        if on_delta is not None or on_think_delta is not None:
            return await self._stream(client, body, on_delta, on_think_delta)
        response = await client.chat.completions.create(**body)
        return response.model_dump(warnings=False)

    def decode(self, data: dict[str, Any]) -> ModelResponse:
        """Decode a chat completions response dictionary into ``ModelResponse``.

        Args:
            data: Raw or stream-assembled chat completions response payload.

        Returns:
            Normalized ``ModelResponse`` with decoded blocks, usage, and stop
            reason.

        Raises:
            RuntimeError: If ``choices`` is empty or if the response includes
                tool calls with an incomplete ``finish_reason``.
        """
        choices = data.get("choices") or ()
        if not choices:
            raise RuntimeError("the model returned no choices")
        choice = choices[0]
        message = choice["message"]
        finish = choice.get("finish_reason")
        refused = bool(message.get("refusal"))
        if refused:
            # Discard any partial tool calls when the model refused the turn.
            message = {**message, "tool_calls": None}
        elif message.get("tool_calls") and finish not in {"stop", "tool_calls", "function_call"}:
            reason = finish or "missing finish reason"
            raise RuntimeError(f"the reply was cut inside a tool call: {reason}")
        usage = data.get("usage") or {}
        return ModelResponse(
            self.decode_message(message),
            Usage(usage.get("prompt_tokens", 0), usage.get("completion_tokens", 0)),
            "refusal" if refused else finish or "",
        )

    def body(self, request: ModelRequest) -> dict[str, Any]:
        """Build the request dictionary for ``chat.completions.create``.

        Args:
            request: Normalized model request for the current turn.

        Returns:
            JSON-serializable keyword arguments ready for the OpenAI SDK.
        """
        body: dict[str, Any] = {
            "model": self.model,
            "messages": self.encode(request.system, request.messages),
        }
        if request.tools:
            body["tools"] = list(request.tools)
        return self.add_options(body, request)

    def add_options(self, body: dict[str, Any], request: ModelRequest) -> dict[str, Any]:
        """Merge configured ``fields``, ``extra``, and ``extra_body`` into ``body``.

        Args:
            body: Mutable request body dictionary being constructed.
            request: Normalized model request used to filter tool-only options.

        Returns:
            The updated ``body`` dictionary.
        """
        body.update(_given(self.fields, request))
        if extra := {**_given(self.extra, request), **(self.extra_body or {})}:
            body["extra_body"] = extra
        return body

    async def _stream(
        self,
        client: AsyncOpenAI,
        body: dict[str, Any],
        on_delta: Callable[[str], Any] | None,
        on_think_delta: Callable[[str], Any] | None = None,
    ) -> dict[str, Any]:
        """Stream a chat completions response and reassemble a full response dict.

        Args:
            client: Open ``AsyncOpenAI`` client instance.
            body: Request payload dictionary without ``stream=True``.
            on_delta: Optional callback receiving visible text chunks.
            on_think_delta: Optional callback receiving reasoning text chunks.

        Returns:
            Assembled response dictionary matching the non-streaming shape
            expected by :meth:`decode`.
        """
        message: dict[str, Any] = {}
        calls: dict[int, dict[str, Any]] = {}
        finish: str | None = None
        usage: dict[str, Any] | None = None
        if self.stream_options:
            body = {**body, "stream_options": self.stream_options}
        async with await client.chat.completions.create(**body, stream=True) as stream:
            async for chunk in stream:
                data = chunk.model_dump(warnings=False)
                usage = data.get("usage") or usage
                # Final usage-only chunks can have an empty choices list.
                for choice in data["choices"][:1]:
                    finish = choice.get("finish_reason") or finish
                    delta = choice["delta"]
                    if on_think_delta is not None and (thought := self.think_delta(delta)):
                        on_think_delta(thought)
                    text = self.add_delta(message, delta)
                    if text and on_delta is not None:
                        on_delta(text)
                    for item in delta.get("tool_calls") or ():
                        function = item.get("function") or {}
                        index = item.get("index")
                        if index is None:
                            item_id = item.get("id")
                            existing = (
                                next((k for k, v in calls.items() if v["id"] == item_id), None)
                                if item_id
                                else None
                            )
                            if existing is not None:
                                index = existing
                            elif (
                                item_id
                                or not calls
                                or (
                                    function.get("name")
                                    and calls[max(calls)]["function"]["name"]
                                )
                            ):
                                index = (max(calls) + 1) if calls else 0
                            else:
                                index = max(calls)
                        call = calls.setdefault(
                            index, {"id": None, "function": {"name": "", "arguments": ""}}
                        )
                        call["id"] = item.get("id") or call["id"]
                        for name in ("name", "arguments"):
                            call["function"][name] += function.get(name) or ""
                        call.update({k: item[k] for k in self.call_extra if item.get(k)})
        message["tool_calls"] = [calls[index] for index in sorted(calls)]
        return {
            "choices": [{"message": message, "finish_reason": finish}],
            "usage": usage,
        }

    def think_delta(self, delta: Mapping[str, Any]) -> str | None:
        """Extract the thinking text increment from a streamed delta chunk.

        Args:
            delta: Choice delta dictionary from a streamed completion chunk.

        Returns:
            Reasoning text increment if ``reasoning_field`` is configured and
            present, otherwise ``None``.
        """
        return delta.get(self.reasoning_field) if self.reasoning_field else None

    def add_delta(self, message: dict[str, Any], delta: Mapping[str, Any]) -> str:
        """Accumulate streamed text and reasoning fields into ``message``.

        Args:
            message: Mutable assistant message dictionary being assembled across
                stream chunks.
            delta: Choice delta dictionary from the current stream chunk.

        Returns:
            Visible text increment from ``content`` and ``refusal`` fields.
        """
        for name in ("content", "refusal", self.reasoning_field, *self.reasoning_extra):
            if name and delta.get(name):
                message[name] = message.get(name, "") + delta[name]
        return (delta.get("content") or "") + (delta.get("refusal") or "")

    def encode(self, system: str, messages: Sequence[Message]) -> list[dict[str, Any]]:
        """Convert system prompt and ``Message`` history to OpenAI message dicts.

        Args:
            system: System prompt string, omitted when empty.
            messages: Ordered conversation messages to encode.

        Returns:
            List of OpenAI chat message dictionaries. Media blocks returned by
            tools are flushed in a trailing ``"user"`` message immediately after
            contiguous tool results because the ``"tool"`` role is text-only.
        """
        out: list[dict[str, Any]] = []
        attachments: list[dict[str, Any]] = []

        def flush() -> None:
            """Emit queued tool media attachments as a user message."""
            # The tool role only takes text, so media returned by tools follow
            # as a user message.
            if attachments:
                out.append({"role": "user", "content": list(attachments)})
                attachments.clear()

        if system:
            out.append({"role": "system", "content": system})
        for message in messages:
            if message.role == "tool":
                for block in message.blocks:
                    if isinstance(block, ToolResultBlock):
                        out.append(
                            {
                                "role": "tool",
                                "tool_call_id": block.id,
                                "content": _text(block.blocks),
                            }
                        )
                        for part in block.blocks:
                            if isinstance(part, MediaBlock):
                                # Keep each media caption paired right ahead of its hoisted attachment.
                                if caption := part.meta.get("caption"):
                                    attachments.append({"type": "text", "text": str(caption)})
                                attachments.append(self._media(part))
                continue
            flush()
            if message.role == "assistant":
                out.append(self.encode_assistant(message))
            else:
                out.append({"role": message.role, "content": self._content(message.blocks)})
        flush()
        return out

    def encode_assistant(self, message: Message) -> dict[str, Any]:
        """Encode an assistant ``Message`` including tool calls and reasoning.

        Args:
            message: Assistant-role ``Message`` to serialize.

        Returns:
            OpenAI assistant message dictionary preserving text, tool calls,
            ``call_extra`` metadata, and configured reasoning fields.
        """
        data: dict[str, Any] = {"role": "assistant", "content": message.text or None}
        if message.calls:
            data["tool_calls"] = [
                {
                    "id": call.id,
                    "type": "function",
                    "function": {
                        "name": call.name,
                        "arguments": json.dumps(call.args, ensure_ascii=False),
                    },
                    **{k: call.meta[k] for k in self.call_extra if k in call.meta},
                }
                for call in message.calls
            ]
        else:
            data["content"] = message.text
        # Templates of reasoning models use the earlier reasoning between tool
        # calls, and some APIs require it.
        if self.reasoning_field:
            thinks = [b for b in message.blocks if isinstance(b, ThinkBlock)]
            if think := "".join(block.text for block in thinks):
                data[self.reasoning_field] = think
            for block in thinks:
                data.update({k: block.meta[k] for k in self.reasoning_extra if k in block.meta})
        return data

    def decode_message(self, message: Mapping[str, Any]) -> Message:
        """Convert an OpenAI assistant response message dict into a ``Message``.

        Args:
            message: Assistant message dictionary from a completion response.

        Returns:
            Assistant ``Message`` containing ``ThinkBlock``, ``TextBlock``, and
            ``ToolCallBlock`` instances in order.

        Raises:
            RuntimeError: If tool-call arguments are invalid JSON or do not
                decode to a dictionary.
        """
        blocks: list[Block] = []
        if self.reasoning_field:
            think = message.get(self.reasoning_field) or ""
            meta = {k: message[k] for k in self.reasoning_extra if message.get(k)}
            if think or meta:
                blocks.append(ThinkBlock(think, meta))
        for name in ("content", "refusal"):
            if text := message.get(name):
                blocks.append(TextBlock(text))
        for call in message.get("tool_calls") or ():
            function = call["function"]
            raw_args = function.get("arguments") or "{}"
            try:
                args = json.loads(raw_args)
            except json.JSONDecodeError as error:
                raise RuntimeError(
                    f"invalid JSON arguments for tool {function['name']!r}: {error}"
                ) from error
            if not isinstance(args, dict):
                raise RuntimeError(
                    f"tool {function['name']!r} arguments must be a JSON object, got {type(args).__name__}"
                )
            blocks.append(
                ToolCallBlock(
                    call.get("id") or f"call_{uuid4().hex[:24]}",
                    function["name"],
                    args,
                    {k: call[k] for k in self.call_extra if call.get(k)},
                )
            )
        return Message("assistant", blocks)

    def _media(self, block: MediaBlock) -> dict[str, Any]:
        """Encode a ``MediaBlock`` as an OpenAI ``<kind>_url`` content part.

        Args:
            block: Media attachment block to format.

        Returns:
            Dictionary formatted as ``{"type": "<kind>_url", ...}``.

        Raises:
            ValueError: If the media MIME prefix is not in ``media_kinds``.
        """
        kind = block.mime.partition("/")[0]
        if kind not in self.media_kinds:
            raise ValueError(f"cannot send media of type {block.mime!r}")
        target: dict[str, Any] = {"url": block.uri}
        if kind == "image" and self.image_detail is not None:
            target["detail"] = self.image_detail
        return {"type": f"{kind}_url", f"{kind}_url": target}

    def _content(self, blocks: Sequence[Block]) -> str | list[dict[str, Any]]:
        """Encode message blocks as plain text or multimodal content parts.

        Args:
            blocks: Sequence of blocks belonging to a non-assistant message.

        Returns:
            Concatenated string when no ``MediaBlock`` is present, or a list of
            OpenAI text and media part dictionaries otherwise.
        """
        if not any(isinstance(block, MediaBlock) for block in blocks):
            return _text(blocks)
        parts: list[dict[str, Any]] = []
        for block in blocks:
            if isinstance(block, TextBlock):
                parts.append({"type": "text", "text": block.text})
            elif isinstance(block, MediaBlock):
                # Emit optional media captions immediately before their media payload.
                if caption := block.meta.get("caption"):
                    parts.append({"type": "text", "text": str(caption)})
                parts.append(self._media(block))
        return parts


def _text(blocks: Sequence[Block]) -> str:
    """Concatenate plain text from all ``TextBlock`` entries in ``blocks``.

    Args:
        blocks: Sequence of content blocks to extract text from.

    Returns:
        Combined text string across all ``TextBlock`` elements.
    """
    return "".join(block.text for block in blocks if isinstance(block, TextBlock))


def _given(fields: Mapping[str, Any], request: ModelRequest) -> dict[str, Any]:
    """Filter configured options to non-``None`` values valid for ``request``.

    Args:
        fields: Mapping of API option names to configured values.
        request: Current turn request, checked for whether tools are attached.

    Returns:
        Dictionary excluding ``None`` entries and omitting tool-only parameters
        when ``request.tools`` is empty.
    """
    return {
        name: value
        for name, value in fields.items()
        if value is not None and (request.tools or name not in _TOOL_FIELDS)
    }
