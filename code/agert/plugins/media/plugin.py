"""Session plugin and hook that inline stored media into model requests."""

from __future__ import annotations

import base64
from dataclasses import replace
from typing import TYPE_CHECKING

from agert.core.hook import Hook, HookPoint
from agert.core.message import MediaBlock, Message, ToolResultBlock
from agert.core.plugin import Plugin
from agert.core.registry import HOOKS, PLUGINS

from .store import SCHEME, MediaStore

if TYPE_CHECKING:
    import os

    from agert.core.message.base import Block
    from agert.core.model.schema import ModelRequest
    from agert.core.session.base import Session

    from .base import Media


@PLUGINS.register("media")
class MediaPlugin(Plugin):
    """Plugin that provisions a ``MediaStore`` and request-time ``MediaHook``.

    During ``setup``, the store is registered at ``session.resources["media"]``
    so tools (such as ``MCPTool``) can offload binary blobs out of conversation
    history.

    Attributes:
        root: Filesystem directory backing the session's ``MediaStore``.
    """

    def __init__(self, root: str | os.PathLike[str]) -> None:
        """Configure the media plugin with its storage root directory.

        Args:
            root: Directory path passed to ``MediaStore`` during ``setup``.
        """
        self.root: str | os.PathLike[str] = root

    async def setup(self, session: Session) -> None:
        """Create the session ``MediaStore``, expose it, and attach ``MediaHook``.

        Args:
            session: Active ``Session`` receiving the ``"media"`` resource and
                hook.
        """
        store = MediaStore(self.root)
        session.resources["media"] = store
        session.hooks.add(MediaHook(store))


@HOOKS.register("media")
class MediaHook(Hook):
    """Hook that replaces ``media://`` URIs with inline base64 ``data:`` URLs.

    Rewrites occur ephemerally on the outgoing ``ModelRequest`` at
    ``BEFORE_SUMMARY`` and ``BEFORE_MODEL`` so persisted session messages retain
    lightweight ``media://`` references.

    Attributes:
        points: Lifecycle points at which stored media references are expanded.
        store: Backing ``Media`` store used to fetch raw attachment bytes.
    """

    points: tuple[HookPoint, ...] = (HookPoint.BEFORE_SUMMARY, HookPoint.BEFORE_MODEL)

    def __init__(self, store: Media) -> None:
        """Initialize the hook with the ``Media`` store to resolve references.

        Args:
            store: Store providing ``get(media_id)`` for ``media://`` blocks.
        """
        self.store: Media = store

    async def on(
        self, point: HookPoint, session: Session, request: ModelRequest
    ) -> ModelRequest:
        """Expand stored media blocks across all messages in ``request``.

        Args:
            point: Current lifecycle point (``BEFORE_SUMMARY`` or
                ``BEFORE_MODEL``).
            session: Active ``Session`` issuing the model request.
            request: Outgoing ``ModelRequest`` whose messages may reference
                stored media.

        Returns:
            Copy of ``request`` with ``media://`` URIs replaced by base64
            ``data:`` URLs.
        """
        messages = tuple(
            Message(m.role, [self._load(block) for block in m.blocks])
            for m in request.messages
        )
        return replace(request, messages=messages)

    def _load(self, block: Block) -> Block:
        """Recursively resolve any ``media://`` URI inside a content block.

        Args:
            block: Content block to inspect and possibly rewrite.

        Returns:
            Block with stored media references expanded into ``data:`` URLs, or
            the original block when no stored reference is present.
        """
        if isinstance(block, ToolResultBlock):
            return replace(block, blocks=[self._load(part) for part in block.blocks])
        # Only inline store-managed media:// URIs; external URLs and pre-encoded
        # data URLs are left untouched.
        if isinstance(block, MediaBlock) and block.uri.startswith(SCHEME):
            data = base64.b64encode(self.store.get(block.id)).decode("ascii")
            return replace(block, uri=f"data:{block.mime};base64,{data}")
        return block
