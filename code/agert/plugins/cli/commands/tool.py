"""Slash commands for inspecting tools, permissions, skills, MCP, memory, and diffs."""

from __future__ import annotations

from typing import TYPE_CHECKING

from agert.core.registry import COMMANDS
from agert.plugins.cli.base import Command
from agert.plugins.cli.schema import Mode
from agert.plugins.mcp import MCPPlugin
from agert.plugins.skill import DirectoryLoader, SkillPlugin
from agert.utils.network.urls import url_origin
from agert.utils.process.execution import run_process

if TYPE_CHECKING:
    from agert.plugins.cli.plugin import CLIPlugin


@COMMANDS.register("tools")
class ToolsCommand(Command):
    """List all tools registered on the active session.

    Attributes:
        description: One-line summary shown in ``/help``.
    """

    description: str = "List the agent's tools"

    async def run(self, plugin: CLIPlugin, args: str) -> None:
        """Display each session tool's name and first description line.

        Args:
            plugin: Owning ``CLIPlugin`` with an attached ``terminal``.
            args: Unused command argument string.
        """
        functions = [tool.schema()["function"] for tool in plugin.terminal.session.tools.values()]
        plugin.terminal.show([(f["name"], f["description"].partition("\n")[0]) for f in functions])


@COMMANDS.register("permissions")
class PermissionsCommand(Command):
    """Inspect or update runtime tool-approval permissions and mode.

    Attributes:
        description: One-line summary shown in ``/help``.
        usage: Subcommand syntax synopsis for ``/help`` and error notices.
    """

    description: str = "Show or change which tools run without asking"
    usage: str = "[allow <tool> | ask <tool> | mode <ask|edits|auto>]"

    async def run(self, plugin: CLIPlugin, args: str) -> None:
        """Apply an optional permission change and show current mode and tool lists.

        Args:
            plugin: Owning ``CLIPlugin`` holding ``terminal`` and ``permission``.
            args: Empty string to inspect, or ``allow <tool>``, ``ask <tool>``,
                or ``mode <ask|edits|auto>``.
        """
        terminal, permission = plugin.terminal, plugin.permission
        tools = terminal.session.tools
        if args:
            verb, _, name = args.partition(" ")
            name = name.strip()
            if verb == "allow" and name in tools:
                permission.allow_tool(name)
            elif verb == "ask" and name in tools:
                permission.ask_for_tool(name)
            elif verb == "mode" and name in list(Mode):
                permission.set_mode(name)
            else:
                terminal.say(f"usage: /permissions {self.usage}", error=True)
                return
        free = [name for name in tools if permission.allows(name)]
        asks = [name for name in tools if name not in free]
        terminal.show(
            [
                ("mode", permission.effective_mode),
                ("allowed", ", ".join(free) or "-"),
                ("asks", ", ".join(asks) or "-"),
            ]
        )


@COMMANDS.register("skills")
class SkillsCommand(Command):
    """List local skills discovered by configured ``SkillPlugin`` instances.

    Attributes:
        description: One-line summary shown in ``/help``.
    """

    description: str = "List the skills"

    async def run(self, plugin: CLIPlugin, args: str) -> None:
        """Scan configured skill directories and show name/description rows.

        Args:
            plugin: Owning ``CLIPlugin`` with an attached ``terminal``.
            args: Unused command argument string.
        """
        plugins = plugin.terminal.session.agent.plugins
        skills = [
            skill
            for item in plugins
            if isinstance(item, SkillPlugin)
            for skill in DirectoryLoader(item.paths).scan()
        ]
        if skills:
            plugin.terminal.show([(skill.name, skill.description) for skill in skills])
        else:
            plugin.terminal.say("there are no skills")


@COMMANDS.register("mcp")
class MCPCommand(Command):
    """List configured MCP servers, their origins/commands, and exposed tools.

    Attributes:
        description: One-line summary shown in ``/help``.
    """

    description: str = "List the MCP servers and their tools"

    async def run(self, plugin: CLIPlugin, args: str) -> None:
        """Display each MCP server with its sanitized endpoint and tool names.

        Args:
            plugin: Owning ``CLIPlugin`` with an attached ``terminal``.
            args: Unused command argument string.
        """
        session, rows = plugin.terminal.session, []
        for item in session.agent.plugins:
            for server in item.servers if isinstance(item, MCPPlugin) else ():
                prefix = f"{server.name}__"
                names = [n.removeprefix(prefix) for n in session.tools if n.startswith(prefix)]
                source = url_origin(server.url) if server.url else server.command
                rows.append((server.name, f"{source} · {', '.join(names) or 'no tools'}"))
        if rows:
            plugin.terminal.show(rows)
        else:
            plugin.terminal.say("there are no MCP servers")


@COMMANDS.register("memory")
class MemoryCommand(Command):
    """List stored memories or remove one by its 1-based display index.

    Attributes:
        description: One-line summary shown in ``/help``.
        usage: Optional removal subcommand synopsis.
    """

    description: str = "List the memories, or remove one"
    usage: str = "[remove <number>]"

    async def run(self, plugin: CLIPlugin, args: str) -> None:
        """Inspect or delete an entry from ``session.resources['memory']``.

        Args:
            plugin: Owning ``CLIPlugin`` with an attached ``terminal``.
            args: Empty string to list entries, or ``remove <number>`` where
                ``number`` is a 1-based index from the listing.
        """
        terminal = plugin.terminal
        store = terminal.session.resources.get("memory")
        if store is None:
            terminal.say("the agent has no memory plugin", error=True)
            return
        entries = await store.all()
        if args:
            verb, _, number = args.partition(" ")
            number = number.strip()
            if verb != "remove" or not number.isdecimal() or not 0 < int(number) <= len(entries):
                terminal.say(f"usage: /memory {self.usage}", error=True)
                return
            await store.remove(entries[int(number) - 1].id)
            entries = await store.all()
        if entries:
            terminal.show([(str(i), entry.text) for i, entry in enumerate(entries, 1)])
        else:
            terminal.say("there are no memories")


@COMMANDS.register("diff")
class DiffCommand(Command):
    """Show uncommitted git diffs and untracked files in the working directory.

    Attributes:
        description: One-line summary shown in ``/help``.
    """

    description: str = "Show the uncommitted changes in the working directory"

    async def run(self, plugin: CLIPlugin, args: str) -> None:
        """Run non-paged git commands to render diffs and new untracked files.

        Args:
            plugin: Owning ``CLIPlugin`` with an attached ``terminal``.
            args: Unused command argument string.
        """
        terminal = plugin.terminal
        # Probe with ls-files first so running outside a git repository fails
        # cleanly rather than invoking ``git diff --no-index`` behavior.
        new, error, status = await _git("ls-files", "--others", "--exclude-standard")
        changes = ""
        if not status:
            base, error, status = await _git("rev-parse", "--verify", "--quiet", "HEAD")
            if status == 1:
                # Unborn repository (no HEAD commit yet): diff against the empty
                # tree object hashed with this repository's object format.
                base, error, status = await _git("hash-object", "-t", "tree", "--stdin")
            if not status:
                changes, error, status = await _git(
                    "diff", "--no-color", "--no-ext-diff", base.strip(), "--", "."
                )
        if status:
            terminal.say((error.strip() or "git failed").split("\n")[0], error=True)
        if changes:
            terminal.code(changes.rstrip("\n"), "diff")
        if new:
            terminal.show([("new file", name) for name in new.splitlines()])
        if not status and not changes and not new:
            terminal.say("there are no changes")


async def _git(*args: str) -> tuple[str, str, int | None]:
    """Execute a non-paged ``git`` subcommand with a 60-second timeout.

    Args:
        *args: Arguments passed to ``git --no-pager``.

    Returns:
        Three-tuple of ``(stdout, stderr, returncode)`` from ``run_process``.
    """
    return await run_process(["git", "--no-pager", *args], timeout=60)
