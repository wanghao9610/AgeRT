"""Interactive CLI/web interface plugin, contracts, permissions, and commands.

Re-exports the ``CLIPlugin`` lifecycle entry point, ``Terminal`` and
``Follower`` interface contracts, ``Command`` base class, ``TerminalHook``
event bridge, ``GuardedTool`` approval wrapper, ``Permission`` state machine
with ``EDITS``, schema types (``Answer``, ``Approval``, ``Mode``, ``Share``),
and the built-in slash ``commands`` package.
"""

from . import commands
from .base import Command, Follower, Terminal
from .guard import GuardedTool
from .hook import TerminalHook
from .permission import EDITS, Permission
from .plugin import CLIPlugin
from .schema import Answer, Approval, Mode, Share

__all__ = [
    "EDITS",
    "Answer",
    "Approval",
    "CLIPlugin",
    "Command",
    "Follower",
    "GuardedTool",
    "Mode",
    "Permission",
    "Share",
    "Terminal",
    "TerminalHook",
    "commands",
]
