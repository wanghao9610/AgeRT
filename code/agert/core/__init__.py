"""Core runtime package for assembling and configuring AgeRT agents.

This package re-exports the primary top-level entry points (``Agent``,
``AgentConfig``, and ``Config``) while leaving specialized subpackages
(``model``, ``loop``, ``context``, ``hook``, ``message``, ``plugin``,
``registry``, and ``session``) to be imported explicitly or lazily via registries
to avoid eager heavyweight imports and circular dependencies.
"""

from .agent import Agent
from .config import AgentConfig, Config

# Explicit public API surface exposed by ``agert.core``.
__all__ = ["Agent", "AgentConfig", "Config"]
