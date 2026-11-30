"""Tool abstractions, built-in execution tools, and session plugin package.

Re-exports the ``Tool`` base contract, ``ToolCall`` and ``ToolResult`` schemas,
the ``FuncTool`` / ``@tool`` function wrapper, built-in shell/Python/file/media
tools (``BashTool``, ``PythonTool``, ``ReadFileTool``, ``WriteFileTool``,
``EditFileTool``, ``ReadDocumentTool``, ``ReadImageTool``, ``ReadVideoTool``),
and ``ToolPlugin`` for attaching tools to a session.
"""

from .base import Tool
from .bash import BashTool
from .file import EditFileTool, ReadFileTool, WriteFileTool
from .func import FuncTool, tool
from .media import ReadDocumentTool, ReadImageTool, ReadVideoTool
from .plugin import ToolPlugin
from .python import PythonTool
from .schema import ToolCall, ToolResult

__all__ = [
    "BashTool",
    "EditFileTool",
    "FuncTool",
    "PythonTool",
    "ReadDocumentTool",
    "ReadFileTool",
    "ReadImageTool",
    "ReadVideoTool",
    "Tool",
    "ToolCall",
    "ToolPlugin",
    "ToolResult",
    "WriteFileTool",
    "tool",
]
