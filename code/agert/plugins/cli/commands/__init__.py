"""Built-in slash commands for ``agert.plugins.cli``.

Importing this package loads all command submodules so their
``@COMMANDS.register`` decorators populate ``agert.core.registry.COMMANDS``,
and re-exports every concrete ``Command`` subclass.
"""

from .context import CompactCommand, ContextCommand, RewindCommand
from .model import EffortCommand, ModelCommand, PlanCommand, ThinkCommand
from .session import (
    ClearCommand,
    ConfigCommand,
    ExitCommand,
    ExportCommand,
    HelpCommand,
    StatusCommand,
)
from .tool import (
    DiffCommand,
    MCPCommand,
    MemoryCommand,
    PermissionsCommand,
    SkillsCommand,
    ToolsCommand,
)

__all__ = [
    "ClearCommand",
    "CompactCommand",
    "ConfigCommand",
    "ContextCommand",
    "DiffCommand",
    "EffortCommand",
    "ExitCommand",
    "ExportCommand",
    "HelpCommand",
    "MCPCommand",
    "MemoryCommand",
    "ModelCommand",
    "PermissionsCommand",
    "PlanCommand",
    "RewindCommand",
    "SkillsCommand",
    "StatusCommand",
    "ThinkCommand",
    "ToolsCommand",
]
