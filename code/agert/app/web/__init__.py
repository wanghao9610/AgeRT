"""Browser-based interactive web interface for AgeRT.

Provides the ``Web`` application coordinator built on ``agert.app.base.Interface``
and an ``aiohttp`` HTTP/WebSocket server, serving as the browser sibling to
``agert.app.cli``. Re-exports ``Web`` as the package's public entry point.
"""

from .app import Web

__all__ = ["Web"]
