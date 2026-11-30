"""``CLIPlugin`` connecting interactive sessions with approvals, UI hooks, and commands."""

from __future__ import annotations

from datetime import date
from pathlib import Path
import platform
from typing import TYPE_CHECKING

from agert.core.plugin import Plugin
from agert.core.registry import COMMANDS, PLUGINS
from agert.plugins.subagent import DEPTH

from .hook import TerminalHook
from .permission import Permission

if TYPE_CHECKING:
    from collections.abc import Iterable

    from agert.core.session.base import Session
    from agert.plugins.cli.base import Command, Follower, Terminal
    from agert.plugins.cli.schema import Mode


@PLUGINS.register("cli")
class CLIPlugin(Plugin):
    """Plugin bridging an agent session with an interactive frontend and permissions.

    An interface attaches itself via ``attach`` before a session opens. The main
    session and any nested subagent sessions share the same ``Permission``
    instance so approvals granted in one propagate across the run.

    Attributes:
        permission: Shared ``Permission`` state governing tool approvals.
        commands: Mapping from slash-command name to instantiated ``Command``
            objects, populated by ``attach`` with ``"help"`` ordered first.
        terminal: Attached ``Terminal`` (or ``Follower`` when driven by
            ``agert.Client``) receiving events and approval prompts, or
            ``None`` before attachment.
    """

    def __init__(
        self,
        mode: Mode | str = "ask",
        allow: Iterable[str] = ("read_file", "read_document", "read_image", "read_video"),
    ) -> None:
        """Initialize the CLI plugin with default permission policy and allowed tools.

        Args:
            mode: Initial permission mode (``"ask"``, ``"edits"``, or ``"auto"``).
            allow: Baseline tool names permitted without user confirmation.
        """
        self.permission: Permission = Permission(mode, allow)
        self.commands: dict[str, Command] = {}
        self.terminal: Terminal | Follower | None = None

    def attach(self, terminal: Terminal | Follower) -> None:
        """Bind an interactive ``Terminal`` or ``Follower`` and instantiate commands.

        Args:
            terminal: Active frontend or SDK observer implementing ``Terminal``
                or ``Follower``.
        """
        self.terminal = terminal
        # Keep "help" at the top of /help output, followed alphabetically by others.
        names = sorted(COMMANDS.keys(), key=lambda name: (name != "help", name))
        self.commands = {name: COMMANDS.new(name) for name in names}

    async def setup(self, session: Session) -> None:
        """Attach ``TerminalHook`` and environment contributor to ``session``.

        Args:
            session: Newly entered root or subagent ``Session``.

        Raises:
            RuntimeError: If no interface has been attached before opening the
                session.
        """
        if self.terminal is None:
            raise RuntimeError(
                "the cli plugin has no interface; use agert.app or agert.Client"
            )
        # Only reset per-session permission overrides on the root session so
        # nested subagents inherit approvals granted by the user mid-run.
        if not session.resources.get(DEPTH):
            self.permission.reset()
        # Register after other hooks so the UI observes the final transformed data.
        session.hooks.add(TerminalHook(self), priority=1000)
        session.add_contributor(environment)


async def environment(session: Session) -> str:
    """Contribute current working directory, OS platform, and date to the prompt.

    Args:
        session: Active ``Session`` whose system prompt is being assembled.

    Returns:
        Multi-line environment summary string appended to the system prompt.
    """
    return (
        f"Working directory: {Path.cwd()}\n"
        f"Platform: {platform.system()}\n"
        f"Date: {date.today()}"
    )
