"""Command-line interface and terminal plugin configurations.

Defines ``CLIPluginConfig`` for attaching interactive approval and slash-command
handling to an agent session, and ``CLIConfig`` for configuring the terminal
application entry point that hosts that agent.
"""

from __future__ import annotations

from dataclasses import dataclass

from agert.core.config import AgentConfig, Config


@dataclass(kw_only=True)
class CLIPluginConfig(Config):
    """Plugin configuration enabling tool-call approval and interactive commands.

    Attributes:
        type: Registry key identifying the CLI plugin (``"cli"``).
        mode: Initial tool approval policy: ``"ask"`` auto-approves only tools
            listed in ``allow``, ``"edits"`` additionally auto-approves file
            edits, and ``"auto"`` approves all tool calls.
        allow: Tuple of tool names exempt from interactive confirmation under
            ``"ask"`` mode.
    """

    type: str = "cli"
    # Which tool calls run without asking at start: "ask" allows only ``allow``,
    # "edits" adds file edits, and "auto" approves all tools.
    mode: str = "ask"
    # Tool names that never prompt for user confirmation.
    allow: tuple[str, ...] = ("read_file", "read_document", "read_image", "read_video")


@dataclass(kw_only=True)
class CLIConfig(Config):
    """Top-level configuration for the terminal interface and its backing agent.

    Attributes:
        type: Component identifier for the CLI application (``"cli"``).
        agent: ``AgentConfig`` instance whose plugins must include the
            ``"cli"`` plugin.
        history: Filesystem path used to persist typed prompts across runs, or
            ``None`` to retain prompt history in memory for the current run only.
    """

    type: str = "cli"
    # Agent plugins must include ``cli`` so the terminal can attach its UI hooks.
    agent: AgentConfig
    # Path keeping prompt history across runs; None keeps history for this run only.
    history: str | None = None
