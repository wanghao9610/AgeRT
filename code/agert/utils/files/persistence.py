"""Crash-safe file I/O, JSONL streaming, and env-interpolated config loading.

This module provides low-level persistence helpers shared across ``agert``:

- ``append_jsonl``: Process-safe JSONL appends protected by ``fcntl.flock``.
- ``read_jsonl``: JSONL reader resilient to a truncated trailing line.
- ``read_config``: JSON config loader supporting ``${VAR}`` / ``${VAR:-}``
  environment-variable interpolation.
- ``write_atomic``: Crash-safe writes via same-directory temporary file and
  ``os.replace``.
"""

from __future__ import annotations

import fcntl
import json
import os
from pathlib import Path
import re
from typing import Any
from uuid import uuid4


def append_jsonl(path: str | os.PathLike[str], row: Any) -> None:
    """Append one JSON-encoded record as a single locked line.

    Args:
        path: Destination JSONL file path; parent directories are created if
            missing.
        row: JSON-serializable object written as one UTF-8 line.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    line = (json.dumps(row, ensure_ascii=False) + "\n").encode("utf-8")
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o644)
    try:
        # Hold an exclusive advisory lock so concurrent processes never interleave bytes.
        fcntl.flock(fd, fcntl.LOCK_EX)
        view = memoryview(line)
        while view:
            view = view[os.write(fd, view) :]
    finally:
        os.close(fd)


def read_jsonl(path: str | os.PathLike[str]) -> list[Any]:
    """Read all complete JSON records from a JSONL file.

    An incomplete trailing line lacking a newline terminator (for example, from
    a crashed writer) is silently ignored, whereas a malformed line that ends
    with ``\\n`` or ``\\r`` raises a decode error.

    Args:
        path: Source JSONL file path.

    Returns:
        List of decoded JSON values, skipping blank lines and any truncated
        final line.

    Raises:
        UnicodeDecodeError: If a newline-terminated line is not valid UTF-8.
        json.JSONDecodeError: If a newline-terminated line is not valid JSON.
    """
    rows: list[Any] = []
    for line in Path(path).read_bytes().splitlines(keepends=True):
        try:
            text = line.decode("utf-8")
            if text.strip():
                rows.append(json.loads(text))
        except (UnicodeDecodeError, json.JSONDecodeError):
            # Only tolerate corruption on an unterminated final line from an interrupted write.
            if line.endswith((b"\n", b"\r")):
                raise
    return rows


def read_config(path: str | os.PathLike[str]) -> Any:
    """Load a JSON configuration file with environment-variable substitution.

    Occurrences of ``${NAME}`` are replaced with the value of ``os.environ[NAME]``,
    raising ``LookupError`` if unset. Occurrences of ``${NAME:-}`` default to
    an empty string when ``NAME`` is unset. Values are JSON-escaped (without
    surrounding quotes) so substitutions inside JSON string literals remain
    syntactically valid.

    Args:
        path: Path to the JSON configuration file.

    Returns:
        Parsed JSON value (typically a configuration dictionary).

    Raises:
        LookupError: If a required ``${NAME}`` environment variable is unset.
        json.JSONDecodeError: If the substituted text is not valid JSON.
    """

    def variable(match: re.Match[str]) -> str:
        """Resolve one ``${NAME}`` or ``${NAME:-}`` regex match into JSON text.

        Args:
            match: Regex match object capturing variable name and optional
                ``:-`` empty-default marker.

        Returns:
            JSON-escaped environment value without outer quotes.
        """
        if match[1] not in os.environ and not match[2]:
            raise LookupError(f"{path}: environment variable {match[1]} is not set")
        # Strip surrounding quotes from json.dumps so special characters are escaped
        # safely for embedding inside an existing JSON string literal.
        return json.dumps(os.environ.get(match[1], ""))[1:-1]

    text = re.sub(r"\$\{(\w+)(:-)?\}", variable, Path(path).read_text(encoding="utf-8"))
    return json.loads(text)


def write_atomic(path: str | os.PathLike[str], data: bytes) -> None:
    """Write raw bytes to ``path`` via a sibling temporary file and atomic rename.

    Args:
        path: Final destination path; parent directories are created if missing.
        data: Raw byte payload to persist.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    # Create the temp file in the target directory so os.replace stays on the same filesystem.
    temporary = path.with_name(f".{path.name}.{uuid4().hex}.tmp")
    try:
        temporary.write_bytes(data)
        os.replace(temporary, path)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise
