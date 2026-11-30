"""Abstract contract for skill discovery and instruction loading.

Defines ``Loader``, decoupling ``SkillPlugin`` from how skills are stored and
parsed (for example, local ``SKILL.md`` directories via ``DirectoryLoader``).
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .schema import Skill


class Loader(ABC):
    """Abstract base class for discovering skills and loading their bodies."""

    @abstractmethod
    def scan(self) -> list[Skill]:
        """Discover all available skills from the backing source.

        Returns:
            List of ``Skill`` descriptors containing metadata for each valid
            skill entry found.
        """
        ...

    @abstractmethod
    def load(self, name: str) -> str:
        """Load the full instruction body for the named skill.

        Args:
            name: Unique skill identifier matching a discovered ``Skill.name``.

        Returns:
            Markdown/plain-text instructions for the requested skill.

        Raises:
            ValueError: If no skill with ``name`` exists in the source.
        """
        ...
