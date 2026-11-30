"""Sandbox package for isolated command execution and filesystem access.

Re-exports the abstract ``Sandbox`` interface, ``CommandResult`` schema, local
and Docker sandbox implementations, and ``SandboxPlugin``.
"""

from __future__ import annotations

from .base import Sandbox
from .docker import DockerSandbox
from .local import LocalSandbox
from .plugin import SandboxPlugin
from .schema import CommandResult

__all__ = [
    "CommandResult",
    "DockerSandbox",
    "LocalSandbox",
    "Sandbox",
    "SandboxPlugin",
]
