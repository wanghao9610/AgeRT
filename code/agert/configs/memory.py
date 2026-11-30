"""Memory backend and plugin configurations.

Defines configurations for in-process memory stores (keyword-based
``DictMemoryConfig`` and embedding-based ``VectorMemoryConfig``) as well as
``MemoryPluginConfig``, which exposes ``remember``/``recall`` tools and injects
relevant memories into the system prompt.
"""

from __future__ import annotations

# Keep collections.abc and Any at runtime because agert.utils.serialization.convert.from_dict
# evaluates dataclass field hints via typing.get_type_hints(cls).
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from typing import Any

from agert.core.config import Config


@dataclass(kw_only=True)
class DictMemoryConfig(Config):
    """In-process memory store using keyword search for the current session.

    Attributes:
        type: Registry key identifying the dictionary memory store (``"dict"``).
    """

    type: str = "dict"


@dataclass(kw_only=True)
class VectorMemoryConfig(Config):
    """In-process memory store using cosine similarity over text embeddings.

    Attributes:
        type: Registry key identifying the vector memory store (``"vector"``).
        embed: Synchronous or asynchronous callable taking text and returning an
            embedding vector. Because this field holds a Python callable, the
            configuration cannot be serialized to plain JSON/YAML files.
    """

    type: str = "vector"
    # Sync or async embedding function mapping text to a numeric vector; not file-serializable.
    embed: Callable[[str], Sequence[float] | Awaitable[Sequence[float]]]


@dataclass(kw_only=True)
class MemoryPluginConfig(Config):
    """Plugin configuration providing ``remember``/``recall`` tools and prompt injection.

    Attributes:
        type: Registry key identifying the memory plugin (``"memory"``).
        store: Memory store configuration dictionary resolved through
            ``MEMORIES``.
        k: Maximum number of entries returned by ``recall`` and injected into the
            system prompt on each model call.
    """

    type: str = "memory"
    # Memory store configuration dictionary resolved via the MEMORIES registry.
    store: dict[str, Any]
    # Maximum entries returned by ``recall`` and appended to the system prompt.
    k: int = 5
