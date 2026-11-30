"""Session plugin that advertises available skills and exposes the ``skill`` tool.

Registers ``SkillPlugin`` under ``PLUGINS["skill"]``. During session setup, it
scans configured directories via ``DirectoryLoader``, registers a system-prompt
contributor listing discovered skill names and descriptions, and attaches the
``skill`` tool for loading full instructions on demand.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from agert.core.plugin import Plugin
from agert.core.registry import PLUGINS
from agert.plugins.tool import tool

from .loader import DirectoryLoader

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from agert.core.session.base import Session


@PLUGINS.register("skill")
class SkillPlugin(Plugin):
    """Plugin listing local skills in the system prompt with on-demand loading.

    Attributes:
        paths: Root directories scanned for ``*/SKILL.md`` subdirectories.
    """

    def __init__(self, paths: Sequence[str | Path]) -> None:
        """Configure the skill plugin with directories to scan per session.

        Args:
            paths: Root directory paths passed to ``DirectoryLoader``.
        """
        self.paths: Sequence[str | Path] = paths

    async def setup(self, session: Session) -> None:
        """Scan skills, register the prompt contributor, and attach ``skill``.

        Args:
            session: Active ``Session`` being initialized.
        """
        loader = DirectoryLoader(self.paths)
        # Snapshot available skill summaries once per session for prompt stability.
        skills = loader.scan()

        async def contribute(session: Session) -> str:
            """Format discovered skill names and descriptions for the system prompt."""
            if not skills:
                return ""
            lines = [f"- {skill.name}: {skill.description}" for skill in skills]
            return "Available skills (use the skill tool to read one):\n" + "\n".join(lines)

        # Keep the docstring concise: @tool exports inspect.getdoc(fn) directly as
        # the model-facing tool description.
        @tool
        def skill(name: str) -> str:
            """Read the instructions of a skill by name."""
            return loader.load(name)

        session.add_contributor(contribute)
        session.add_tool(skill)
