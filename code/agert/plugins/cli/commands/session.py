"""Slash commands for session status, help, config inspection, export, and exit."""

from __future__ import annotations

from datetime import datetime
import json
from pathlib import Path
from typing import TYPE_CHECKING, Any

from agert.core.message import MediaBlock, TextBlock, ThinkBlock, ToolCallBlock, ToolResultBlock
from agert.core.registry import COMMANDS
from agert.plugins.cli.base import Command
from agert.utils.network.urls import url_origin as mcp_origin
from agert.utils.text.markdown import code_fence

if TYPE_CHECKING:
    from collections.abc import Sequence

    from agert.core.message import Message
    from agert.plugins.cli.plugin import CLIPlugin

# Configuration fields whose values may contain credentials or API secrets.
_HIDDEN: set[str] = {"env", "headers", "extra_headers", "extra_query", "extra_body"}


@COMMANDS.register("help")
class HelpCommand(Command):
    """Display available slash commands and interface keyboard shortcuts.

    Attributes:
        description: One-line summary shown in ``/help``.
    """

    description: str = "Show commands and keys"

    async def run(self, plugin: CLIPlugin, args: str) -> None:
        """Render the command table followed by the terminal's shortcut table.

        Args:
            plugin: Owning ``CLIPlugin`` holding registered commands and terminal.
            args: Unused command argument string.
        """
        commands = plugin.commands.items()
        plugin.terminal.show([(f"/{n} {c.usage}".rstrip(), c.description) for n, c in commands])
        plugin.terminal.show(plugin.terminal.shortcuts)


@COMMANDS.register("clear")
class ClearCommand(Command):
    """Restart the interface with a fresh empty session.

    Attributes:
        description: One-line summary shown in ``/help``.
    """

    description: str = "Start a new session"

    async def run(self, plugin: CLIPlugin, args: str) -> None:
        """Exit the current session and instruct the frontend to start a new one.

        Args:
            plugin: Owning ``CLIPlugin`` with an attached ``terminal``.
            args: Unused command argument string.
        """
        plugin.terminal.exit(restart=True)


@COMMANDS.register("status")
class StatusCommand(Command):
    """Display active model, endpoint, directory, permissions, and usage stats.

    Attributes:
        description: One-line summary shown in ``/help``.
    """

    description: str = "Show the model, the session and its token usage"

    async def run(self, plugin: CLIPlugin, args: str) -> None:
        """Render a key-value summary of the active session and token counters.

        Args:
            plugin: Owning ``CLIPlugin`` with an attached ``terminal``.
            args: Unused command argument string.
        """
        session = plugin.terminal.session
        model, usage = session.model, session.usage
        plugin.terminal.show(
            [
                ("model", getattr(model, "model", type(model).__name__)),
                ("endpoint", getattr(model, "base_url", None) or "-"),
                ("directory", str(Path.cwd())),
                ("session", session.id),
                ("permissions", plugin.permission.effective_mode),
                ("turns", str(session.turn)),
                ("tool calls", str(session.tool_calls)),
                ("tokens", f"{usage.input:,} in, {usage.output:,} out"),
            ]
        )


@COMMANDS.register("config")
class ConfigCommand(Command):
    """Render the active configuration as JSON with sensitive fields redacted.

    Attributes:
        description: One-line summary shown in ``/help``.
    """

    description: str = "Show the configuration in use"

    async def run(self, plugin: CLIPlugin, args: str) -> None:
        """Redact secrets in ``terminal.config`` and display formatted JSON.

        Args:
            plugin: Owning ``CLIPlugin`` with an attached ``terminal``.
            args: Unused command argument string.
        """
        data = _hide(plugin.terminal.config.to_dict())
        plugin.terminal.code(json.dumps(data, ensure_ascii=False, indent=2), "json")


def _hide(value: Any, *, mcp_server: bool = False) -> Any:
    """Recursively sanitize sensitive fields from a serialized config structure.

    Args:
        value: Arbitrary config value (mapping, list, primitive, or object).
        mcp_server: Whether the current subtree represents MCP ``servers``
            entries whose ``args`` and ``url`` fields may contain tokens.

    Returns:
        JSON-safe copy with secret fields replaced by ``"***"`` and MCP URLs
        stripped to scheme and host via ``mcp_origin``.
    """
    if isinstance(value, dict):
        shown: dict[Any, Any] = {}
        for key, item in value.items():
            if item and (key in _HIDDEN or (mcp_server and key == "args")):
                shown[key] = "***"
            elif item and mcp_server and key == "url":
                shown[key] = mcp_origin(item)
            else:
                # Only entries directly under "servers" carry MCP server fields.
                shown[key] = _hide(item, mcp_server=key == "servers")
        return shown
    if isinstance(value, list):
        return [_hide(item, mcp_server=mcp_server) for item in value]
    return value if isinstance(value, (str, int, float, type(None))) else repr(value)


@COMMANDS.register("export")
class ExportCommand(Command):
    """Write the current conversation transcript to a Markdown file.

    Attributes:
        description: One-line summary shown in ``/help``.
        usage: Optional destination file path synopsis.
    """

    description: str = "Write the conversation to a Markdown file"
    usage: str = "[path]"

    async def run(self, plugin: CLIPlugin, args: str) -> None:
        """Export session messages to ``args`` or a timestamped Markdown filename.

        Args:
            plugin: Owning ``CLIPlugin`` with an attached ``terminal``.
            args: Optional target file path; defaults to
                ``agert-YYYYMMDD-HHMMSS.md`` in the working directory.
        """
        terminal = plugin.terminal
        path = Path(args or f"agert-{datetime.now():%Y%m%d-%H%M%S}.md").expanduser()
        if not terminal.session.messages:
            terminal.say("there is no conversation to export")
        elif path.exists():
            terminal.say(f"{path} exists; give another path", error=True)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(to_markdown(terminal.session.messages), encoding="utf-8")
            terminal.say(f"wrote {path}")


def to_markdown(messages: Sequence[Message]) -> str:
    """Format a chronological sequence of session messages as Markdown.

    Args:
        messages: Conversation ``Message`` objects to render.

    Returns:
        Markdown document string ending with a trailing newline.
    """
    parts: list[str] = []
    for message in messages:
        # Tool result messages attach directly beneath the preceding assistant
        # tool-call block without starting a separate role heading.
        if message.role != "tool":
            parts.append("## User" if message.role == "user" else "## Assistant")
        for block in message.blocks:
            if isinstance(block, TextBlock) and block.text.strip():
                parts.append(block.text.strip())
            elif isinstance(block, ThinkBlock) and block.text.strip():
                parts.append("\n".join(f"> {line}" for line in block.text.strip().split("\n")))
            elif isinstance(block, ToolCallBlock):
                args = json.dumps(block.args, ensure_ascii=False, indent=2)
                parts.append(f"**{block.name}**\n\n{code_fence(args, 'json')}")
            elif isinstance(block, MediaBlock):
                label = block.meta.get("name") or block.uri
                parts.append(f"[{block.mime}: {label}]")
            elif isinstance(block, ToolResultBlock):
                text = "".join(
                    b.text
                    if isinstance(b, TextBlock)
                    else f"[{b.mime}: {b.meta.get('name') or b.uri}]"
                    if isinstance(b, MediaBlock)
                    else f"[{b.kind}]"
                    for b in block.blocks
                )
                parts.append(code_fence(text))
    return "\n\n".join(parts) + "\n"


@COMMANDS.register("exit")
class ExitCommand(Command):
    """Leave the interactive session without restarting.

    Attributes:
        description: One-line summary shown in ``/help``.
    """

    description: str = "Leave"

    async def run(self, plugin: CLIPlugin, args: str) -> None:
        """Close the active interface session.

        Args:
            plugin: Owning ``CLIPlugin`` with an attached ``terminal``.
            args: Unused command argument string.
        """
        plugin.terminal.exit()
