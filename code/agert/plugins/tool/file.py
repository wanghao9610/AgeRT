"""File-system tools for reading, writing, and editing text files.

Defines ``ReadFileTool``, ``WriteFileTool``, and ``EditFileTool`` (registered
under ``TOOLS``) along with sandbox-aware ``read_text`` and ``write_text``
helpers. When ``session.resources["sandbox"]`` is set, all file operations go
through the sandbox; otherwise they operate directly on the local filesystem.
"""

from __future__ import annotations

import asyncio
from pathlib import Path
import stat
from typing import TYPE_CHECKING, Any

from agert.core.registry import TOOLS

from .base import Tool
from .schema import ToolResult

if TYPE_CHECKING:
    from agert.core.session.base import Session


async def read_text(session: Session, path: str, encoding: str) -> str:
    """Read a text file via the session sandbox or directly from disk.

    Args:
        session: Active ``Session`` checked for a ``"sandbox"`` resource.
        path: Target file path (relative to the sandbox root when sandboxed).
        encoding: Text encoding used to decode the file contents.

    Returns:
        Decoded file contents as a string.
    """
    sandbox = session.resources.get("sandbox")
    if sandbox is not None:
        return (await sandbox.read(path)).decode(encoding)
    target = Path(path)

    def read_regular() -> bytes:
        """Verify ``target`` is a regular file before reading bytes."""
        mode = target.stat().st_mode
        if stat.S_ISDIR(mode):
            raise IsADirectoryError(f"path is a directory: {path}")
        if not stat.S_ISREG(mode):
            raise ValueError(f"not a regular file: {path}")
        return target.read_bytes()

    return (await asyncio.to_thread(read_regular)).decode(encoding)


async def write_text(session: Session, path: str, text: str, encoding: str) -> None:
    """Write a text file via the session sandbox or directly to disk.

    Args:
        session: Active ``Session`` checked for a ``"sandbox"`` resource.
        path: Destination file path; missing parent directories are created.
        text: Complete text content to write.
        encoding: Text encoding used to encode ``text`` into bytes.
    """
    sandbox = session.resources.get("sandbox")
    if sandbox is not None:
        await sandbox.write(path, text.encode(encoding))
        return
    target = Path(path)

    def write() -> None:
        """Create parent directories and write ``text`` synchronously."""
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(text.encode(encoding))

    await asyncio.to_thread(write)


class FileTool(Tool):
    """Base class for text file tools sharing a configurable ``encoding``.

    Attributes:
        encoding: Character encoding used for reading and writing files.
    """

    def __init__(self, encoding: str = "utf-8") -> None:
        """Initialize the file tool with a character encoding.

        Args:
            encoding: Text encoding name passed to read/write helpers.
        """
        self.encoding: str = encoding


@TOOLS.register("read_file")
class ReadFileTool(FileTool):
    """Read an entire text file or an inclusive 1-based line slice.

    Attributes:
        name: Registered tool name ``"read_file"``.
        description: Model-facing tool description.
        parameters: JSON Schema accepting ``path`` and optional 1-based
            ``start`` and ``end`` line numbers.
    """

    name: str = "read_file"
    description: str = "Read a text file, or the given range of lines (1-based, inclusive)."
    parameters: dict[str, Any] = {
        "type": "object",
        "properties": {
            "path": {"type": "string"},
            "start": {"type": "integer", "minimum": 1},
            "end": {"type": "integer", "minimum": 1},
        },
        "required": ["path"],
    }

    async def execute(self, args: dict[str, Any], session: Session) -> ToolResult:
        """Read ``args["path"]``, optionally slicing lines ``start``..``end``.

        Args:
            args: Tool arguments with required ``"path"`` and optional 1-based
                inclusive ``"start"`` and ``"end"`` line indices.
            session: Active ``Session`` providing optional sandbox access.

        Returns:
            ``ToolResult`` containing the full file or requested line slice.
        """
        start, end = args.get("start"), args.get("end")
        if start is not None and (isinstance(start, bool) or not isinstance(start, int) or start < 1):
            return ToolResult.of("start and end must be integers >= 1", is_error=True)
        if end is not None and (isinstance(end, bool) or not isinstance(end, int) or end < 1):
            return ToolResult.of("start and end must be integers >= 1", is_error=True)
        if start is not None and end is not None and end < start:
            return ToolResult.of("end must be >= start", is_error=True)
        text = await read_text(session, args["path"], self.encoding)
        if start is not None or end is not None:
            # Convert 1-based inclusive [start, end] bounds to 0-based slice;
            # Python's exclusive stop index equals the 1-based inclusive end.
            text = "\n".join(text.split("\n")[(start or 1) - 1 : end])
        return ToolResult.of(text)


@TOOLS.register("write_file")
class WriteFileTool(FileTool):
    """Write or overwrite a complete text file.

    Attributes:
        name: Registered tool name ``"write_file"``.
        description: Model-facing tool description.
        parameters: JSON Schema requiring ``path`` and ``content``.
    """

    name: str = "write_file"
    description: str = "Write a complete text file, replacing it if it exists."
    parameters: dict[str, Any] = {
        "type": "object",
        "properties": {"path": {"type": "string"}, "content": {"type": "string"}},
        "required": ["path", "content"],
    }

    async def execute(self, args: dict[str, Any], session: Session) -> ToolResult:
        """Write ``args["content"]`` to ``args["path"]``.

        Args:
            args: Tool arguments containing ``"path"`` and ``"content"``.
            session: Active ``Session`` providing optional sandbox access.

        Returns:
            ``ToolResult`` confirming the written file path.
        """
        await write_text(session, args["path"], args["content"], self.encoding)
        return ToolResult.of(f"wrote {args['path']}")


@TOOLS.register("edit_file")
class EditFileTool(FileTool):
    """Perform a single unambiguous exact-string replacement in a text file.

    Attributes:
        name: Registered tool name ``"edit_file"``.
        description: Model-facing tool description.
        parameters: JSON Schema requiring ``path``, ``old``, and ``new``.
    """

    name: str = "edit_file"
    description: str = "Replace one exact occurrence of a string in a text file."
    parameters: dict[str, Any] = {
        "type": "object",
        "properties": {
            "path": {"type": "string"},
            "old": {"type": "string"},
            "new": {"type": "string"},
        },
        "required": ["path", "old", "new"],
    }

    async def execute(self, args: dict[str, Any], session: Session) -> ToolResult:
        """Replace exactly one occurrence of ``args["old"]`` with ``args["new"]``.

        Args:
            args: Tool arguments containing ``"path"``, ``"old"``, and ``"new"``.
            session: Active ``Session`` providing optional sandbox access.

        Returns:
            ``ToolResult`` confirming the edit, or an error ``ToolResult`` if
            ``args["old"]`` is empty or does not appear exactly once.
        """
        text = await read_text(session, args["path"], self.encoding)
        # Guard empty strings explicitly because str.count("") returns len + 1.
        count = text.count(args["old"]) if args["old"] else 0
        if count != 1:
            return ToolResult.of(
                f"the old string must occur exactly once, found {count}", is_error=True
            )
        text = text.replace(args["old"], args["new"], 1)
        await write_text(session, args["path"], text, self.encoding)
        return ToolResult.of(f"edited {args['path']}")
