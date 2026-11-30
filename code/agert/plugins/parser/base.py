"""Abstract hook base for plain-text tool-call rendering and parsing."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import replace
from html import escape
from itertools import groupby
from typing import TYPE_CHECKING, Any

from agert.core.hook import Hook, HookPoint
from agert.core.message import Message, TextBlock, ToolCallBlock, ToolResultBlock
from agert.utils.serialization.json import tagged_json

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator, Sequence

    from agert.core.message.base import Block
    from agert.core.model.schema import ModelRequest, ModelResponse
    from agert.core.session.base import Session

    from .schema import ParseResult

# Model stop reasons indicating the generation completed cleanly and may
# contain complete tool-call tags worth parsing.
_COMPLETE: set[str] = {
    "stop",
    "tool_calls",
    "function_call",
    "end_turn",
    "tool_use",
    "stop_sequence",
    "completed",
}


class Parser(Hook, ABC):
    """Hook that injects tool instructions before model calls and parses replies.

    At ``HookPoint.BEFORE_MODEL``, tool schemas are rendered into ``system``,
    structured ``ToolCallBlock`` and ``ToolResultBlock`` entries in the message
    history are flattened into plain text, and ``tools`` is cleared so the
    backend model does not attempt native tool calling. At
    ``HookPoint.AFTER_MODEL``, completed assistant text is parsed into
    ``ToolCallBlock`` objects.

    Attributes:
        points: Lifecycle hook points handled by all ``Parser`` subclasses
            (``BEFORE_MODEL`` and ``AFTER_MODEL``).
    """

    points: tuple[HookPoint, ...] = (HookPoint.BEFORE_MODEL, HookPoint.AFTER_MODEL)

    @abstractmethod
    def render(self, tools: Sequence[dict[str, Any]]) -> str:
        """Render tool schemas as system-prompt instructions for the model.

        Args:
            tools: Sequence of OpenAI-format tool schema dictionaries.

        Returns:
            Prompt text instructing the model how to format calls to ``tools``.
        """

    @abstractmethod
    def parse(self, text: str) -> ParseResult:
        """Extract tool calls and remaining prose from generated assistant text.

        Args:
            text: Raw visible text emitted by the model.

        Returns:
            ``ParseResult`` containing stripped prose text and parsed calls.
        """

    def format_call(self, block: ToolCallBlock) -> str:
        """Serialize a historical ``ToolCallBlock`` into this parser's text format.

        Args:
            block: Previously recorded assistant tool-call block.

        Returns:
            Plain-text representation inserted into assistant history messages.
        """
        call = {"id": block.id, "name": block.name, "arguments": block.args}
        return f"<tool_call>\n{tagged_json(call)}\n</tool_call>"

    async def on(
        self, point: HookPoint, session: Session, data: Any
    ) -> ModelRequest | ModelResponse | None:
        """Transform outgoing requests or incoming responses for text tool calls.

        Args:
            point: Current lifecycle point (``BEFORE_MODEL`` or
                ``AFTER_MODEL``).
            session: Active ``Session`` running the turn.
            data: ``ModelRequest`` on ``BEFORE_MODEL`` or ``ModelResponse`` on
                ``AFTER_MODEL``.

        Returns:
            Updated ``ModelRequest`` with rendered tool instructions and
            text-flattened history on ``BEFORE_MODEL``; updated ``ModelResponse``
            containing extracted ``ToolCallBlock`` entries on ``AFTER_MODEL``;
            or ``None`` when the response is incomplete or contains no calls.
        """
        if point is HookPoint.BEFORE_MODEL:
            system = data.system
            if data.tools:
                instructions = self.render(data.tools)
                system = "\n\n".join(part for part in (system, instructions) if part)
            messages = _text_history(data.messages, self.format_call)
            # Clear native tool declarations so the provider treats the call as
            # plain-text generation.
            return replace(data, system=system, messages=messages, tools=())
        # Skip parsing truncated or error-stopped outputs to avoid partial tags.
        if data.stop not in _COMPLETE:
            return None
        try:
            parsed = self.parse(data.message.text)
        except ValueError as error:
            raise RuntimeError(f"failed to parse tool call: {error}") from error
        if not parsed.calls:
            return None
        # Preserve non-text blocks (e.g., ThinkBlock) while replacing raw text
        # with parsed prose plus structured ToolCallBlock entries.
        blocks: list[Block] = [
            b for b in data.message.blocks if not isinstance(b, TextBlock)
        ]
        if parsed.text:
            blocks.append(TextBlock(parsed.text))
        blocks += [ToolCallBlock(call.id, call.name, call.args) for call in parsed.calls]
        return replace(data, message=Message(data.message.role, blocks))


def _text_history(
    messages: Sequence[Message],
    format_call: Callable[[ToolCallBlock], str],
) -> tuple[Message, ...]:
    """Convert structured tool-call and tool-result history into text messages.

    Consecutive ``"tool"`` messages are merged into a single ``"user"`` message
    because chat templates without native tool roles expect tool outputs as
    user-turn text.

    Args:
        messages: Chronological conversation messages from the request.
        format_call: Formatter converting ``ToolCallBlock`` entries to text.

    Returns:
        Tuple of messages safe to send to a text-only chat completion model.
    """
    history: list[Message] = []
    for is_tool, group in groupby(messages, key=lambda message: message.role == "tool"):
        if is_tool:
            blocks = (
                part
                for message in group
                for part in _text_blocks(message.blocks, format_call)
            )
            history.append(Message("user", blocks))
        else:
            history.extend(
                Message(message.role, _text_blocks(message.blocks, format_call))
                if message.calls
                else message
                for message in group
            )
    return tuple(history)


def _text_blocks(
    blocks: Sequence[Block],
    format_call: Callable[[ToolCallBlock], str],
) -> Iterator[Block]:
    """Rewrite tool-call and tool-result blocks into plain-text blocks.

    Args:
        blocks: Sequence of blocks belonging to a single message.
        format_call: Formatter converting ``ToolCallBlock`` entries to text.

    Yields:
        Converted ``Block`` instances, preserving non-tool blocks verbatim.
    """
    for block in blocks:
        if isinstance(block, ToolCallBlock):
            yield TextBlock(f"\n{format_call(block)}")
        elif isinstance(block, ToolResultBlock):
            result = {"id": block.id, "name": block.name, "is_error": block.is_error}
            yield TextBlock(f"<tool_response>\n{tagged_json(result)}\n")
            for part in block.blocks:
                # Escape angle brackets in literal tool output so tags inside
                # tool results cannot spoof </tool_response> or <tool_call>.
                if isinstance(part, TextBlock):
                    part = replace(part, text=escape(part.text, quote=False))
                yield part
            yield TextBlock("\n</tool_response>\n")
        else:
            yield block
