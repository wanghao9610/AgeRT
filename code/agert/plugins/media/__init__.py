"""Content-addressed media storage and request-time inlining package.

Provides ``MediaPlugin`` and ``MediaHook`` to store binary attachments
out-of-band in ``MediaStore`` (under ``media://`` URIs) during tool execution
and expand them into inline ``data:`` URLs only when sending requests to the
model.

Re-exports ``Media``, ``MediaHook``, ``MediaPlugin``, ``MediaRef``, and
``MediaStore``.
"""

from .base import Media
from .plugin import MediaHook, MediaPlugin
from .schema import MediaRef
from .store import MediaStore

__all__ = ["Media", "MediaHook", "MediaPlugin", "MediaRef", "MediaStore"]
