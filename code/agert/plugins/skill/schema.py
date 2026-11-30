"""Immutable skill metadata schema.

Defines ``Skill``, the lightweight descriptor produced when scanning skill
directories before loading full instruction bodies on demand.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Skill:
    """Descriptor for a discovered skill definition on disk.

    Attributes:
        name: Unique skill identifier declared in the ``SKILL.md`` frontmatter.
        description: Short summary advertised in the system prompt so the model
            can decide when to load the skill.
        path: Filesystem path to the ``SKILL.md`` file containing the skill's
            frontmatter and markdown instructions.
    """

    name: str
    description: str
    # The SKILL.md file.
    path: Path
