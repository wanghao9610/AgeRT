"""Built-in tool and tool-bundle plugin configurations.

Defines configuration dataclasses for shell, Python, file, document, image, and
video tools as well as ``ToolPluginConfig``. When paired with
``SandboxPluginConfig``, tools execute inside the configured sandbox; otherwise
they operate directly on the host without isolation.
"""

from __future__ import annotations

from dataclasses import dataclass
# Keep Any at runtime because agert.utils.serialization.convert.from_dict evaluates dataclass
# field hints via typing.get_type_hints(cls).
from typing import Any

from agert.core.config import Config


@dataclass(kw_only=True)
class BashToolConfig(Config):
    """Tool configuration for executing shell commands.

    Attributes:
        type: Registry key identifying the bash tool (``"bash"``).
        timeout: Default execution timeout in seconds when the model does not
            specify one; model calls may request a longer timeout.
        max_chars: Maximum characters retained separately from stdout and stderr
            before truncation with a notice.
    """

    type: str = "bash"
    # Default timeout in seconds when omitted by the caller; calls may override upward.
    timeout: float = 60.0
    # Per-stream (stdout/stderr) character cap; excess output is truncated with a note.
    max_chars: int = 30000


@dataclass(kw_only=True)
class PythonToolConfig(Config):
    """Tool configuration for executing Python snippets in a fresh subprocess.

    Attributes:
        type: Registry key identifying the Python tool (``"python"``).
        timeout: Default execution timeout in seconds when omitted by the model.
        max_chars: Maximum characters retained separately from stdout and stderr.
        executable: Python interpreter path or command; ``None`` uses the
            agent's interpreter locally or ``"python3"`` inside a container.
    """

    type: str = "python"
    # Default timeout and output truncation limits match ``BashToolConfig``.
    timeout: float = 60.0
    max_chars: int = 30000
    # Interpreter binary; None resolves to sys.executable locally or "python3" in Docker.
    executable: str | None = None


@dataclass(kw_only=True)
class ReadFileToolConfig(Config):
    """Tool configuration for reading whole text files or line ranges.

    Attributes:
        type: Registry key identifying the file-read tool (``"read_file"``).
        encoding: Text encoding used to decode file contents.
    """

    type: str = "read_file"
    # Character encoding used when reading files.
    encoding: str = "utf-8"


@dataclass(kw_only=True)
class WriteFileToolConfig(Config):
    """Tool configuration for writing entire text files.

    Attributes:
        type: Registry key identifying the file-write tool (``"write_file"``).
        encoding: Text encoding used to encode written file contents.
    """

    type: str = "write_file"
    # Character encoding used when writing files.
    encoding: str = "utf-8"


@dataclass(kw_only=True)
class EditFileToolConfig(Config):
    """Tool configuration for replacing a single exact string match in a file.

    Attributes:
        type: Registry key identifying the file-edit tool (``"edit_file"``).
        encoding: Text encoding used when reading and rewriting edited files.
    """

    type: str = "edit_file"
    # Character encoding used when reading and writing target files.
    encoding: str = "utf-8"


@dataclass(kw_only=True)
class ReadDocumentToolConfig(Config):
    """Tool configuration for reading PDF, Office, and plain-text documents.

    Attributes:
        type: Registry key identifying the document tool (``"read_document"``).
        max_chars: Character cap per tool call when returning extracted text.
        max_render_pages: Maximum PDF pages rendered per ``mode="images"`` call.
        encoding: Fallback character encoding for plain-text documents.
    """

    type: str = "read_document"
    # Extracted text character cap per tool call before truncation.
    max_chars: int = 24000
    # Maximum PDF pages rendered as images in one ``mode="images"`` call.
    max_render_pages: int = 5
    # Fallback character encoding when decoding plain-text documents.
    encoding: str = "utf-8"


@dataclass(kw_only=True)
class ReadImageToolConfig(Config):
    """Tool configuration for reading and optionally cropping images.

    Attributes:
        type: Registry key identifying the image tool (``"read_image"``).
    """

    type: str = "read_image"


@dataclass(kw_only=True)
class ReadVideoToolConfig(Config):
    """Tool configuration for inspecting videos and sampling frames.

    Attributes:
        type: Registry key identifying the video tool (``"read_video"``).
        max_frames: Upper bound on frames extracted in a single tool call.
    """

    type: str = "read_video"
    # Hard upper bound on sampled frames returned by a single ``read_video`` call.
    max_frames: int = 24


@dataclass(kw_only=True)
class ToolPluginConfig(Config):
    """Plugin configuration registering a list of tools on the session.

    Attributes:
        type: Registry key identifying the tool plugin (``"tool"``).
        tools: List of tool configuration dictionaries (resolved through
            ``TOOLS``) or concrete ``Tool`` instances (such as ``@tool``
            decorated functions). Registered tool names must be unique.
    """

    type: str = "tool"
    # Accepts tool config dicts or live Tool objects (e.g. ``@tool``); names must be unique.
    tools: list[Any]
