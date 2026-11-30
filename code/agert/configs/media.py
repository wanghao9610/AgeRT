"""Media storage and inline encoding plugin configuration.

Defines ``MediaPluginConfig`` for offloading binary media blocks from session
history into a content-addressed store and re-attaching them as data URLs on
model requests.
"""

from __future__ import annotations

from dataclasses import dataclass

from agert.core.config import Config


@dataclass(kw_only=True)
class MediaPluginConfig(Config):
    """Plugin configuration for content-addressed media storage and delivery.

    Attributes:
        type: Registry key identifying the media plugin (``"media"``).
        root: Directory path where stored media blobs are persisted under
            content-hash filenames.
    """

    type: str = "media"
    # Directory storing media blobs named by the hash of their contents.
    root: str
