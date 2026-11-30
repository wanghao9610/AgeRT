"""Skill discovery and loading plugin package for ``agert.plugins.skill``.

Re-exports the abstract ``Loader`` contract, the filesystem-backed
``DirectoryLoader``, the ``Skill`` metadata dataclass, and ``SkillPlugin``
which registers available skills in the system prompt and exposes the
``skill`` tool.
"""

from .base import Loader
from .loader import DirectoryLoader
from .plugin import SkillPlugin
from .schema import Skill

__all__ = ["DirectoryLoader", "Loader", "Skill", "SkillPlugin"]
