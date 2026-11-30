"""Search backend and search tool plugin configurations.

Defines ``LocalSearchConfig`` for indexing local text and document files on
session startup and ``SearchPluginConfig`` for exposing the ``search`` tool to
the agent.
"""

from __future__ import annotations

from dataclasses import dataclass
# Keep Any at runtime because agert.utils.serialization.convert.from_dict evaluates dataclass
# field hints via typing.get_type_hints(cls).
from typing import Any

from agert.core.config import Config


@dataclass(kw_only=True)
class LocalSearchConfig(Config):
    """Keyword search backend indexing local text and document files on startup.

    Attributes:
        type: Registry key identifying the local search backend (``"local"``).
        paths: List of file paths or directory paths (searched recursively) to
            index.
        suffixes: Filename extensions included when scanning directories; paths
            pointing directly to a file are always indexed regardless of suffix.
            Document formats (``.pdf``, ``.docx``, ``.pptx``, ``.xlsx``) are
            parsed automatically when explicitly passed or added to ``suffixes``.
        separator: Delimiter used to split file contents into searchable hit
            chunks (for example ``"\\n"`` indexes individual lines).
        encoding: Text encoding used when reading indexed files.
    """

    type: str = "local"
    # Explicit file paths or directories traversed recursively on startup.
    paths: list[str]
    # Suffix filter applied only to directory traversal; direct file paths ignore it.
    suffixes: tuple[str, ...] = (".txt", ".md", ".jsonl")
    # Chunk boundary delimiter; "\n" treats each line as an individual hit.
    separator: str = "\n\n"
    # Character encoding used to decode indexed files.
    encoding: str = "utf-8"


@dataclass(kw_only=True)
class SearchPluginConfig(Config):
    """Plugin configuration exposing a ``search`` tool backed by ``SEARCHES``.

    Attributes:
        type: Registry key identifying the search plugin (``"search"``).
        search: Search backend configuration dictionary resolved through
            ``SEARCHES``.
        k: Maximum number of matching chunks returned per search query.
    """

    type: str = "search"
    # Search backend configuration dictionary resolved via the SEARCHES registry.
    search: dict[str, Any]
    # Maximum hits returned per query.
    k: int = 5
