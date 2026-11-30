"""Public re-export of ``AgentConfig`` under the ``agert.configs`` namespace.

``AgentConfig`` is defined in ``agert.core.config`` rather than here because
``Agent.build`` depends on it, and ``agert.core`` must not import
``agert.configs`` (which imports ``agert.plugins`` and would create a circular
dependency). Re-exporting it here keeps top-level configuration imports uniform
for callers.
"""

from agert.core.config import AgentConfig

# Explicit public export surface for wildcard and static analysis consumers.
__all__ = ["AgentConfig"]
