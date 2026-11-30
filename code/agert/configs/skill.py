"""Skill discovery and loading plugin configuration.

Defines ``SkillPluginConfig``, which scans configured directories for skill
packages, advertises them in the system prompt, and provides the ``skill`` tool
to load full instructions on demand.
"""

from __future__ import annotations

from dataclasses import dataclass

from agert.core.config import Config


@dataclass(kw_only=True)
class SkillPluginConfig(Config):
    """Plugin configuration exposing discovered skills and the ``skill`` tool.

    Attributes:
        type: Registry key identifying the skill plugin (``"skill"``).
        paths: List of root directory paths whose subdirectories contain
            ``SKILL.md`` files with YAML frontmatter declaring ``name`` and
            ``description``.
    """

    type: str = "skill"
    # Root directories whose subdirectories each contain a frontmattered ``SKILL.md``.
    paths: list[str]
