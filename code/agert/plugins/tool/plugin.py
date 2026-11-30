"""Session plugin that registers a configured collection of tools.

Defines ``ToolPlugin`` (registered under ``PLUGINS["tool"]``), accepting a
sequence of already-built ``Tool`` instances (such as ``@tool`` functions) or
declarative tool configurations resolved via ``TOOLS.build``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from agert.core.plugin import Plugin
from agert.core.registry import PLUGINS, TOOLS

from .base import Tool

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from agert.core.config import Config
    from agert.core.session.base import Session


@PLUGINS.register("tool")
class ToolPlugin(Plugin):
    """Plugin attaching a static list of tools or tool configs to a session.

    Attributes:
        tools: Sequence of ``Tool`` instances or configuration dicts/dataclasses
            built via ``TOOLS.build`` on session setup.
    """

    def __init__(self, tools: Sequence[Tool | Mapping[str, Any] | Config]) -> None:
        """Initialize the plugin with tools or tool configurations.

        Args:
            tools: Sequence containing ``Tool`` objects (including ``@tool``
                functions) or config dicts/dataclasses understood by ``TOOLS``.
        """
        self.tools: Sequence[Tool | Mapping[str, Any] | Config] = tools

    async def setup(self, session: Session) -> None:
        """Build any declarative tool configs and register all tools on ``session``.

        Args:
            session: Active ``Session`` being initialized.
        """
        for tool in self.tools:
            # Build configs per session so stateful tool instances stay isolated.
            session.add_tool(tool if isinstance(tool, Tool) else TOOLS.build(tool))
