"""Compacting context strategy that summarizes older history once oversized."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from agert.core.hook.schema import HookPoint
from agert.core.message import MediaBlock, Message, TextBlock, ToolResultBlock
from agert.core.model.schema import ModelRequest
from agert.core.registry import CONTEXTS

from .base import Context

if TYPE_CHECKING:
    from collections.abc import Sequence

    from agert.core.message import Block
    from agert.core.session.base import Session

    from .schema import ContextView

_INSTRUCTION = (
    "Summarise the conversation below for an assistant that continues it. Keep the "
    "user's request, decisions, facts found (including evidence from attachments) "
    "and work that remains. Reply with the summary only."
)


@CONTEXTS.register("compact")
class CompactContext(Context):
    """Summarise messages older than the last ``keep`` once the estimate exceeds ``max_tokens``.

    The summary and the number of messages it covers are cached in
    ``session.resources["compact"]``.

    Attributes:
        max_tokens: Estimated token threshold on visible messages that triggers
            automatic compaction during ``compile``.
        keep: Number of trailing messages to retain verbatim after compaction.
        instruction: System prompt passed to the model when summarizing history.
        bytes_per_token: Heuristic divisor converting serialized UTF-8 message
            bytes into an approximate token count.
    """

    def __init__(
        self,
        max_tokens: int,
        keep: int,
        instruction: str | None = None,
        bytes_per_token: float = 3.0,
    ) -> None:
        """Initialize the compacting context strategy.

        Args:
            max_tokens: Estimated visible-history token limit above which older
                turns are summarized.
            keep: Minimum number of trailing messages kept uncompacted.
            instruction: Optional custom summarization prompt; defaults to the
                built-in summary instruction when ``None`` or empty.
            bytes_per_token: Approximate UTF-8 bytes per token used for fast
                length estimation without a tokenizer.
        """
        self.max_tokens: int = max_tokens
        self.keep: int = keep
        self.instruction: str = instruction or _INSTRUCTION
        self.bytes_per_token: float = bytes_per_token

    async def compile(self, session: Session) -> ContextView:
        """Compile the context view, compacting older history when over budget.

        Args:
            session: Active session providing history, model, hooks, and cache.

        Returns:
            ``ContextView`` built from the currently visible messages.
        """
        messages = self.visible(session)
        if estimate_tokens(messages, self.bytes_per_token) > self.max_tokens:
            if await self.compact(session, self.keep):
                messages = self.visible(session)
        return await self.view(session, messages)

    async def compact(self, session: Session, keep: int, focus: str = "") -> bool:
        """Summarise messages older than the last ``keep``; False if there are none.

        ``focus`` tells what the summary should dwell on.

        Args:
            session: Active session whose history and ``resources["compact"]``
                cache are read and updated.
            keep: Number of trailing messages to keep verbatim.
            focus: Optional topical emphasis appended to the summary prompt.

        Returns:
            ``True`` if new messages were folded into the summary, ``False`` if
            all eligible messages are already covered.
        """
        covered, summary = session.resources.get("compact", (0, None))
        split = self._split(session.messages, keep)
        if split <= covered:
            return False
        summary = await self._summarise(session, covered, split, summary, focus)
        session.resources["compact"] = (split, summary)
        return True

    def visible(self, session: Session) -> list[Message]:
        """Return the messages sent to the model: summary plus uncovered tail.

        Args:
            session: Active session holding full history and any cached summary.

        Returns:
            Full ``session.messages`` if no summary exists yet, otherwise a
            synthetic user summary message followed by messages from ``covered``
            onward.
        """
        covered, summary = session.resources.get("compact", (0, None))
        if summary is None:
            return session.messages
        head = Message.of("user", f"Summary of the conversation so far:\n{summary}")
        return [head, *session.messages[covered:]]

    @staticmethod
    def _split(messages: Sequence[Message], keep: int) -> int:
        """Return index of the first kept message, never inside a tool exchange.

        Args:
            messages: Chronological conversation history.
            keep: Desired number of trailing messages to preserve verbatim.

        Returns:
            Split index into ``messages`` aligned before any leading ``"tool"``
            result messages so tool calls and their results stay paired.
        """
        split = max(0, len(messages) - keep)
        # Walk back past tool-result messages so the kept suffix never starts
        # with an orphaned tool result whose assistant call was summarized away.
        while split > 0 and split < len(messages) and messages[split].role == "tool":
            split -= 1
        return split

    async def _summarise(
        self,
        session: Session,
        covered: int,
        split: int,
        summary: str | None,
        focus: str,
    ) -> str:
        """Generate an updated summary covering ``session.messages[covered:split]``.

        Forwards any attached ``MediaBlock`` payloads (including those nested
        inside ``ToolResultBlock`` entries) so visual/audio evidence remains
        available to the summarizer, emits ``HookPoint.BEFORE_SUMMARY``, and
        adds summarization token usage to ``session.usage``.

        Args:
            session: Active session providing messages, hooks, model, and usage.
            covered: Index already incorporated into ``summary``.
            split: Exclusive end index of messages to fold into the summary.
            summary: Previously cached summary text, if any.
            focus: Optional emphasis string appended to the summary instruction.

        Returns:
            Newly generated summary text from the model response.
        """
        instruction = self.instruction
        if focus:
            instruction += f"\n\nDwell on: {focus}"
        blocks: list[Block] = (
            [] if summary is None else [TextBlock(f"Earlier summary: {summary}\n")]
        )
        for message in session.messages[covered:split]:
            blocks.append(TextBlock(f"{_render(message)}\n"))
            # Preserve media blocks inline so attachment evidence can be summarized.
            for block in message.blocks:
                if isinstance(block, MediaBlock):
                    blocks.append(block)
                elif isinstance(block, ToolResultBlock):
                    blocks.extend(part for part in block.blocks if isinstance(part, MediaBlock))
        request = ModelRequest(instruction, (Message("user", blocks),), ())
        request = await session.hooks.emit(HookPoint.BEFORE_SUMMARY, session, request)
        response = await session.model.generate(request)
        session.usage += response.usage
        return response.message.text


def estimate_tokens(messages: Sequence[Message], bytes_per_token: float) -> float:
    """Estimate token count from the UTF-8 byte length of serialized messages.

    Args:
        messages: Messages whose serialized JSON representation is measured.
        bytes_per_token: Assumed number of UTF-8 bytes per token.

    Returns:
        Estimated token count obtained via floor division by ``bytes_per_token``.
    """
    return sum(
        len(json.dumps(m.to_dict(), ensure_ascii=False).encode()) for m in messages
    ) // bytes_per_token


def _render(message: Message) -> str:
    """Format a single message as a plain-text transcript line for summarization.

    Args:
        message: Message whose visible text and tool calls are serialized.

    Returns:
        Single ``"<role>: <text>"`` representation including inline call tags.
    """
    text = message.text
    for call in message.calls:
        text += f" [call {call.name} {json.dumps(call.args, ensure_ascii=False)}]"
    return f"{message.role}: {text.strip()}"
