"""Plugin lifecycle contract and session-contribution protocols.

This subpackage re-exports ``Plugin`` (the abstract base class that injects
capabilities into a ``Session`` and cleans them up on exit) along with the
structural protocols and type aliases (``Contributor``, ``SessionTool``,
``ToolOutput``) describing what plugins may register on a session.
"""

from .base import Plugin
from .schema import Contributor, SessionTool, ToolOutput

# Explicit public API surface exposed by ``agert.core.plugin``.
__all__ = ["Contributor", "Plugin", "SessionTool", "ToolOutput"]
