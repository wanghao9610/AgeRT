"""Slash commands for inspecting, compacting, and rewinding model context."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from agert.core.context import CompactContext
from agert.core.context.compact import estimate_tokens
from agert.core.hook import Stop
from agert.core.message import MediaBlock, Message, TextBlock, ThinkBlock, ToolCallBlock, ToolResultBlock
from agert.core.registry import COMMANDS
from agert.plugins.cli.base import Command
from agert.plugins.cli.schema import Share

if TYPE_CHECKING:
    from agert.core.message import Block
    from agert.plugins.cli.plugin import CLIPlugin

# Maximum number of recent user prompts offered by ``/rewind``.
_PROMPTS: int = 9


@COMMANDS.register("context")
class ContextCommand(Command):
    """Display an estimated token-budget breakdown of the next model call.

    Attributes:
        description: One-line summary shown in ``/help``.
    """

    description: str = "Show what the next call sends to the model"

    async def run(self, plugin: CLIPlugin, args: str) -> None:
        """Render a token chart grouped by prompt, tools, and block category.

        Args:
            plugin: Owning ``CLIPlugin`` with an attached ``terminal``.
            args: Unused command argument string.
        """
        terminal, session = plugin.terminal, plugin.terminal.session
        context, free, ratio = session.context, None, 3.0
        if isinstance(context, CompactContext):
            # Inspect the visible window directly so /context does not trigger
            # compaction as a side effect of calling compile().
            ratio, messages = context.bytes_per_token, context.visible(session)
            free = max(0, int(context.max_tokens - estimate_tokens(messages, ratio)))
            tools = [tool.schema() for tool in session.tools.values()]
            system = await context.system(session)
        else:
            view = await context.compile(session)
            messages, tools, system = view.messages, list(view.tools), view.system
        sizes = dict.fromkeys(("user", "replies", "thinking", "tool use", "summary"), 0)
        has_summary = (
            isinstance(context, CompactContext)
            and session.resources.get("compact", (0, None))[1] is not None
        )
        for index, message in enumerate(messages):
            for block in message.blocks:
                part = Message(message.role, (block,))
                name = _kind(message, block)
                # CompactContext.visible prepends the cached summary as message 0
                # with role "user", so attribute it to "summary" instead.
                if index == 0 and has_summary:
                    name = "summary"
                sizes[name] += int(estimate_tokens([part], ratio))
        terminal.chart(
            [
                Share("system prompt", int(len(system.encode()) // ratio)),
                Share("tools", int(len(json.dumps(tools, ensure_ascii=False).encode()) // ratio)),
                *(Share(name, size) for name, size in sizes.items()),
            ],
            free,
        )
        notes = [f"last call: {terminal.context:,} input tokens"] if terminal.context else []
        if free is not None:
            notes.append(f"the history is compacted beyond ~{context.max_tokens:,}")
        if notes:
            terminal.say(" · ".join(notes))


def _kind(message: Message, block: Block) -> str:
    """Classify a message block into a ``/context`` chart bucket name.

    Args:
        message: Parent ``Message`` providing the conversation role.
        block: Individual content ``Block`` within ``message``.

    Returns:
        Bucket label (``"thinking"``, ``"tool use"``, ``"user"``, or
        ``"replies"``).
    """
    if isinstance(block, ThinkBlock):
        return "thinking"
    if isinstance(block, (ToolCallBlock, ToolResultBlock)):
        return "tool use"
    return "user" if message.role == "user" else "replies"


@COMMANDS.register("compact")
class CompactCommand(Command):
    """Summarize all conversation history when using ``CompactContext``.

    Attributes:
        description: One-line summary shown in ``/help``.
        usage: Optional topical focus synopsis for ``/help``.
        idle: Must wait until the agent is idle because it mutates context
            resources and invokes the model.
    """

    description: str = "Replace the history sent to the model with a summary"
    usage: str = "[what to dwell on]"
    idle: bool = True

    async def run(self, plugin: CLIPlugin, args: str) -> None:
        """Compact all session messages into a summary, optionally focused on ``args``.

        Args:
            plugin: Owning ``CLIPlugin`` with an attached ``terminal``.
            args: Optional focus instructions passed to ``CompactContext.compact``.
        """
        terminal, session = plugin.terminal, plugin.terminal.session
        context = session.context
        if not isinstance(context, CompactContext):
            terminal.say("the agent's context is not compact", error=True)
            return
        before = estimate_tokens(context.visible(session), context.bytes_per_token)
        try:
            # keep=0 compacts the entire conversation up to the current end.
            done = await terminal.follow("Compacting", context.compact(session, 0, args))
        except Stop as signal:
            terminal.say(f"Stopped: {signal.reason}", error=True)
            return
        # Note: done is None when interrupted by the user; terminal.follow
        # already displays the interruption notice in that case.
        if done is False:
            terminal.say("there is nothing to compact")
        elif done:
            after = estimate_tokens(context.visible(session), context.bytes_per_token)
            terminal.say(f"compacted the history from ~{before:,.0f} to ~{after:,.0f} tokens")


@COMMANDS.register("rewind")
class RewindCommand(Command):
    """Truncate conversation history back to before a chosen earlier user prompt.

    Attributes:
        description: One-line summary shown in ``/help``.
        idle: Must wait until the agent is idle because it deletes messages.
    """

    description: str = "Go back to before an earlier prompt"
    idle: bool = True

    async def run(self, plugin: CLIPlugin, args: str) -> None:
        """Prompt the user to pick a recent turn, drop later messages, and refill input.

        Args:
            plugin: Owning ``CLIPlugin`` with an attached ``terminal``.
            args: Unused command argument string.
        """
        terminal, session = plugin.terminal, plugin.terminal.session
        messages = session.messages
        starts = [i for i, message in enumerate(messages) if message.role == "user"]
        starts = starts[::-1][:_PROMPTS]
        if not starts:
            terminal.say("there is nothing to go back to")
            return
        # What the user typed is the last non-synthetic text block; shell output or attachments may precede it.
        entries = [_rewind_entry(messages[start]) for start in starts]
        chosen = await terminal.choose(
            "Go back to before which prompt? Files stay as they are.",
            [label for label, _ in entries],
        )
        if chosen is None:
            return
        start = starts[chosen]
        del messages[start:]
        covered, _ = session.resources.get("compact", (0, None))
        if covered > start:
            # Drop the cached summary because it describes messages that were
            # just removed from history.
            del session.resources["compact"]
        terminal.fill(entries[chosen][1])
        terminal.say(f"went back; {len(messages)} messages remain")


def _rewind_entry(message: Message) -> tuple[str, str]:
    """Extract the ``(choice_label, fill_text)`` pair for a user ``message``.

    Ignores synthetic attachment and shell-output ``TextBlock``s so
    attachment-only turns show a concise attachment summary in ``/rewind`` and
    refill ``""`` into the prompt editor instead of internal staged text.

    Args:
        message: User ``Message`` candidate representing the start of a turn.

    Returns:
        Two-tuple ``(choice_label, fill_text)`` where ``choice_label`` is shown
        in the ``/rewind`` picker and ``fill_text`` is restored into the editor.
    """
    # Prefer the last user-authored text block, skipping synthetic shell/attachment blocks.
    prompt = next(
        (
            b.text
            for b in reversed(message.blocks)
            if isinstance(b, TextBlock)
            and "attachment" not in b.meta
            and "shell" not in b.meta
            and b.text.strip()
        ),
        "",
    )
    if prompt:
        return prompt.strip().split("\n")[0], prompt

    # Fall back to summarizing staged attachment names when the turn had no typed prompt.
    names: list[str] = []
    attached = False
    for block in message.blocks:
        if isinstance(block, TextBlock) and "attachment" in block.meta:
            attached = True
            name = " ".join(str(block.meta["attachment"]).split())
            if name and name not in names:
                names.append(name)
        elif isinstance(block, MediaBlock):
            attached = True
            name = " ".join(str(block.meta.get("name") or "").split())
            if name and name not in names:
                names.append(name)

    if not attached:
        return "", ""
    if not names:
        return "[attachment]", ""
    if len(names) <= 2:
        return f"[attachment: {', '.join(names)}]", ""
    return f"[attachment: {', '.join(names[:2])}, +{len(names) - 2} more]", ""
