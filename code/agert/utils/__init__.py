"""Shared low-level utilities for the ``agert`` package.

- ``files``: Workspace paths, atomic writes, JSONL, and config loading.
- ``math``: Numeric vector similarity.
- ``media``: MIME detection, image resizing/cropping, video frames, and document parsing.
- ``network``: URL formatting and scheme checks.
- ``process``: Subprocess execution, output limits, and sync/async callbacks.
- ``serialization``: Dataclass conversion, JSON policies, and JSON Schema.
- ``text``: Keywords, formatting, Markdown, line diffs, and terminal segments.

Utilities do not import application, core, or plugin modules. Protocol-specific
encoding, session state, and UI presentation rules stay with their owners.
"""
