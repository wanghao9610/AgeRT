"""Hook base contract and priority-ordered session dispatcher."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from .schema import REPLACEABLE, HookPoint

if TYPE_CHECKING:
    from agert.core.session.base import Session


class Hook:
    """Base class for session lifecycle hooks.

    Subclasses typically override ``points`` to restrict subscriptions to the
    events they handle and implement ``on`` to observe or transform payloads.

    Attributes:
        points: Tuple of ``HookPoint`` values at which ``on`` is invoked.
            Defaults to all hook points.
    """

    # Hook points this hook is called at.
    points: tuple[HookPoint, ...] = tuple(HookPoint)

    async def on(self, point: HookPoint, session: Session, data: Any) -> Any:
        """Handle a lifecycle hook event.

        Args:
            point: Lifecycle point currently being emitted.
            session: Active session emitting the event.
            data: Event-specific payload (e.g., ``ModelRequest``,
                ``ModelResponse``, ``ToolCallBlock``, ``ToolResultBlock``,
                ``Message``, ``Exception``, or ``None``).

        Returns:
            ``None`` to leave the payload unchanged, or a replacement payload
            when ``point`` is in ``REPLACEABLE``.
        """
        return None


class Hooks:
    """Priority-ordered registry and emitter for session ``Hook`` instances."""

    def __init__(self) -> None:
        """Initialize an empty hook dispatcher."""
        self._items: list[tuple[int, Hook]] = []

    def add(self, hook: Hook, priority: int = 100) -> None:
        """Register a hook with an execution priority.

        Args:
            hook: ``Hook`` instance to invoke on matching lifecycle points.
            priority: Numeric sort key where smaller values run earlier; hooks
                sharing a priority preserve insertion order (Timsort stability).
        """
        self._items.append((priority, hook))
        self._items.sort(key=lambda item: item[0])

    async def emit(self, point: HookPoint, session: Session, data: Any = None) -> Any:
        """Invoke all subscribed hooks for ``point`` in priority order.

        Args:
            point: Lifecycle event to dispatch.
            session: Active session passed to each hook.
            data: Initial event payload passed to the first hook.

        Returns:
            Final payload after any replacements by hooks when ``point`` is in
            ``REPLACEABLE``, otherwise the original ``data``.
        """
        # Snapshot the list so hooks registering additional hooks mid-emit do
        # not mutate the sequence currently being iterated.
        for _, hook in list(self._items):
            if point in hook.points:
                result = await hook.on(point, session, data)
                if result is not None and point in REPLACEABLE:
                    data = result
        return data
