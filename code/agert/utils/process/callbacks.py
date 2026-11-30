"""Resolve values returned by synchronous or asynchronous callbacks."""

from __future__ import annotations

from collections.abc import Awaitable
import inspect
from typing import TypeVar

_T = TypeVar("_T")


async def resolve(value: _T | Awaitable[_T]) -> _T:
    """Await an awaitable once, or return a synchronous value unchanged.

    Args:
        value: Synchronous result or awaitable returned by a callback.

    Returns:
        The awaited result when ``value`` is awaitable, otherwise ``value``.
    """
    return await value if inspect.isawaitable(value) else value
