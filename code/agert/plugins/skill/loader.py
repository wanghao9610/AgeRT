"""Filesystem-backed skill loader reading ``SKILL.md`` directories.

This module implements ``DirectoryLoader``, which scans configured root
directories for ``*/SKILL.md`` files with YAML frontmatter (``name`` and
``description``) and extracts their instruction bodies on demand.
"""

from __future__ import annotations

from pathlib import Path
import re
from typing import TYPE_CHECKING

import yaml

from .base import Loader
from .schema import Skill

if TYPE_CHECKING:
    from collections.abc import Sequence

# Matches a leading YAML frontmatter block fenced by triple-dash lines.
_HEADER: re.Pattern[str] = re.compile(
    r"^---[ \t]*\r?\n(.*?)\r?\n---[ \t]*(?:\r?\n|$)", re.DOTALL
)


class DirectoryLoader(Loader):
    """Load skills from subdirectories of ``paths`` containing ``SKILL.md``.

    Attributes:
        paths: Ordered root directories whose immediate subdirectories are
            searched for ``SKILL.md`` definitions.
    """

    def __init__(self, paths: Sequence[str | Path]) -> None:
        """Initialize the loader with skill root directories.

        Args:
            paths: Root directory paths searched on each ``scan`` call.
        """
        self.paths: Sequence[str | Path] = paths

    def scan(self) -> list[Skill]:
        """Scan configured root directories and parse each skill's frontmatter.

        Returns:
            List of ``Skill`` descriptors ordered per root by sorted
            subdirectory path.

        Raises:
            ValueError: If a ``SKILL.md`` file lacks a valid YAML frontmatter
                header.
        """
        skills: list[Skill] = []
        seen: set[str] = set()
        for root in self.paths:
            # Sort glob matches per root so prompt ordering stays deterministic.
            for path in sorted(p for p in Path(root).expanduser().glob("*/SKILL.md") if p.is_file()):
                text = path.read_text(encoding="utf-8")
                try:
                    fields = yaml.safe_load(_header_text(text, path).group(1))
                except yaml.YAMLError as error:
                    raise ValueError(f"invalid skill header in {path}: {error}") from error
                if not isinstance(fields, dict):
                    raise ValueError(f"skill header must be a mapping in {path}")
                name = fields.get("name")
                description = fields.get("description")
                if (
                    not isinstance(name, str)
                    or not name.strip()
                    or not isinstance(description, str)
                    or not description.strip()
                ):
                    raise ValueError(
                        f"skill header requires non-empty string name and description in {path}"
                    )
                name = name.strip()
                description = " ".join(line.strip() for line in description.splitlines() if line.strip())
                if name in seen:
                    continue
                seen.add(name)
                skills.append(Skill(name, description, path))
        return skills

    def load(self, name: str) -> str:
        """Read and return the instruction body of the skill named ``name``.

        Args:
            name: Skill identifier matching ``Skill.name`` in frontmatter.

        Returns:
            Stripped markdown body following the ``SKILL.md`` frontmatter block.

        Raises:
            ValueError: If ``name`` does not match any scanned skill or if the
                file's frontmatter header is missing.
        """
        # Re-scan on load so newly added or updated skills are picked up cleanly.
        skill = next((skill for skill in self.scan() if skill.name == name), None)
        if skill is None:
            raise ValueError(f"unknown skill: {name!r}")
        text = skill.path.read_text(encoding="utf-8")
        # Slice strictly past the frontmatter delimiter to return only the body.
        return text[_header_text(text, skill.path).end() :].strip()


def _header(path: Path) -> re.Match[str]:
    """Extract the leading YAML frontmatter match from a ``SKILL.md`` file.

    Args:
        path: Path to the ``SKILL.md`` file to inspect.

    Returns:
        Regex match object whose group ``1`` is the raw YAML frontmatter text.

    Raises:
        ValueError: If the file does not begin with a valid ``---`` frontmatter
            block.
    """
    return _header_text(path.read_text(encoding="utf-8"), path)


def _header_text(text: str, path: Path) -> re.Match[str]:
    """Extract the leading YAML frontmatter match from decoded ``SKILL.md`` text."""
    header = _HEADER.match(text)
    if header is None:
        raise ValueError(f"missing skill header in {path}")
    return header
