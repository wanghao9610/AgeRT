"""Extensible plugin packages for ``agert``.

Houses built-in plugin implementations (CLI, tools, parsers, sandboxes, search,
skills, memory, media, MCP, subagents, and replay) registered lazily into
``agert.core.registry.PLUGINS``. Subpackages are intentionally not imported
here so optional runtime dependencies are loaded only when requested.
"""
