"""MCP server interface package for exposing an AgeRT agent over stdio.

Re-exports ``MCP``, which manages pooled agent sessions and serves the
``agert`` and ``agert_reply`` Model Context Protocol tools.
"""

from __future__ import annotations

from .app import MCP

__all__ = ["MCP"]
