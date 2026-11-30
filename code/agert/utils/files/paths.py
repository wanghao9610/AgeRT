"""Workspace path completion and display formatting."""

from __future__ import annotations

import os
from pathlib import Path

PATHS: int = 50


def find_paths(prefix: str) -> list[str]:
    """List workspace paths matching ``prefix`` for ``@`` completion.

    Directories include a trailing slash. Hidden entries are omitted unless the
    basename portion of ``prefix`` explicitly begins with a dot.

    Args:
        prefix: Relative path prefix typed after ``@``.

    Returns:
        Up to ``PATHS`` sorted matching paths relative to the current directory.
    """
    if prefix.startswith("/"):
        return []
    head, slash, name = prefix.rpartition("/")
    head += slash
    try:
        root = Path.cwd().resolve()
        target = (root / (head or ".")).resolve()
        if not target.is_relative_to(root):
            return []
        with os.scandir(target) as it:
            entries = sorted(it, key=lambda entry: entry.name)
    except (OSError, ValueError):
        return []
    paths: list[str] = []
    for entry in entries:
        if not (entry.name.startswith(name) and (name or not entry.name.startswith("."))):
            continue
        try:
            suffix = "/" if entry.is_dir() else ""
        except OSError:
            suffix = ""
        paths.append(head + entry.name + suffix)
        if len(paths) >= PATHS:
            break
    return paths


def short_path(path: str | Path) -> str:
    """Format ``path`` relative to the user's home directory with ``~/`` when possible.

    Args:
        path: Filesystem path to abbreviate.

    Returns:
        Home-relative ``~/...`` string if inside ``Path.home()``, otherwise the
        stringified path.
    """
    path, home = Path(path), Path.home()
    if not path.is_relative_to(home):
        return str(path)
    rel = path.relative_to(home)
    return "~" if rel == Path(".") else f"~/{rel}"
