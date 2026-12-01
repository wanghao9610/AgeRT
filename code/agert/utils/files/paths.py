"""Workspace path completion, ``@path`` extraction, and display formatting."""

from __future__ import annotations

import os
import re
from pathlib import Path

from agert.utils.network.urls import is_remote_url

PATHS: int = 50
# Matches @path or @"path with spaces" without matching email addresses; stops
# unquoted tokens at whitespace or CJK/fullwidth sentence punctuation.
_AT_MENTION = re.compile(
    r'(?<![A-Za-z0-9._%+/@-])@(?:"([^"]+)"|([^\s，。；：！？（）【】《》〈〉「」『』、]+))'
)
# Punctuation stripped on a fallback pass when an @path sits at sentence end.
TRAILING_PUNCT: str = ".,;:!?)]}>\"'，。；：！？）】》〉」』、"
# Characters disallowed in sanitized ASCII download filenames.
_SAFE_NAME = re.compile(r"[^A-Za-z0-9._-]+")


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


def extract_at_mentions(text: str) -> list[str]:
    """Extract unique ``@path`` tokens from prompt text, ignoring emails.

    Supports both unquoted tokens (``@path/to/file.pdf``) and double-quoted
    paths containing spaces (``@"path with spaces.png"``), preserving first-seen
    order.

    Args:
        text: Raw user prompt text to scan.

    Returns:
        Deduplicated list of extracted path strings without the leading ``@``.
    """
    seen: set[str] = set()
    mentions: list[str] = []
    for match in _AT_MENTION.finditer(text):
        raw = match.group(1) or match.group(2) or ""
        if not raw or raw in seen:
            continue
        seen.add(raw)
        mentions.append(raw)
    return mentions


def resolve_workspace_path(raw: str, root: Path) -> Path | None:
    """Resolve a relative workspace ``@path`` token safely within ``root``.

    Tries ``raw`` verbatim first, then retries after stripping trailing sentence
    punctuation so prompts like ``"Check @report.pdf."`` resolve cleanly while
    still rejecting remote URLs, directories, and traversal outside ``root``.

    Args:
        raw: Candidate path extracted from an ``@`` mention.
        root: Resolved workspace root directory that must contain the file.

    Returns:
        Resolved ``Path`` to an existing file inside ``root``, or ``None``.
    """
    if not raw or is_remote_url(raw):
        return None
    try:
        resolved_root = Path(root).resolve()
    except (OSError, ValueError):
        return None
    for candidate in (raw, raw.rstrip(TRAILING_PUNCT)):
        if not candidate or candidate.startswith("/"):
            continue
        try:
            if Path(candidate).is_absolute():
                continue
            target = (resolved_root / candidate).resolve()
            if target.is_relative_to(resolved_root) and target.is_file():
                return target
        except (OSError, ValueError):
            continue
    return None


def safe_filename(name: str, fallback: str = "file") -> str:
    """Sanitize ``name`` into an ASCII download filename without path segments.

    Args:
        name: Raw filename or path string (POSIX or Windows separators).
        fallback: Default filename returned when sanitization yields an empty
            or dot-only string.

    Returns:
        Safe single-component ASCII filename suitable for ``Content-Disposition``.
    """
    base = (name or "").replace("\\", "/").rsplit("/", 1)[-1]
    return _SAFE_NAME.sub("_", Path(base).name).strip(".") or fallback
