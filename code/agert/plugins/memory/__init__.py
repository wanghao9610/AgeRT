"""In-process memory stores and session recall plugin package.

Provides the ``Memory`` contract, ``MemoryEntry`` schema, built-in
``DictMemory`` (keyword matching) and ``VectorMemory`` (cosine similarity)
backends, and ``MemoryPlugin`` for attaching ``remember``/``recall`` tools and
automatic system-prompt recall to a session.

Re-exports ``DictMemory``, ``Memory``, ``MemoryEntry``, ``MemoryPlugin``, and
``VectorMemory``.
"""

from .base import Memory
from .dict import DictMemory
from .plugin import MemoryPlugin
from .schema import MemoryEntry
from .vector import VectorMemory

__all__ = ["DictMemory", "Memory", "MemoryEntry", "MemoryPlugin", "VectorMemory"]
