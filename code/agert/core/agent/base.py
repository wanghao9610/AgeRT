"""Assembled stateless agent facade and single-prompt run entry point.

This module defines ``Agent``, which bundles resolved runtime components into an
immutable ``Spec``, builds instances declaratively from ``AgentConfig`` via the
global component registries, spawns ``Session`` objects, and executes prompts
end to end while translating ``Stop`` signals into ``RunResult`` metadata.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import TYPE_CHECKING, Any

from agert.core.config import AgentConfig
from agert.core.hook.schema import Stop
from agert.core.message import Block, Message, TextBlock
from agert.core.registry import CONTEXTS, HOOKS, LOOPS, MODELS, PLUGINS
from agert.core.session import RunResult, Session

from .schema import Spec

if TYPE_CHECKING:
    from agert.core.context.base import Context
    from agert.core.hook.base import Hook
    from agert.core.loop.base import Loop
    from agert.core.model.base import Model
    from agert.core.plugin.base import Plugin


class Agent:
    """Stateless agent recipe that builds sessions and executes user prompts.

    An ``Agent`` owns no mutable conversation or token state; instead it stores
    resolved components inside an immutable ``Spec`` so a single ``Agent``
    instance can safely drive multiple concurrent ``Session`` runs.

    Attributes:
        spec: Frozen ``Spec`` holding the resolved model, loop, context, hooks,
            plugins, and base system prompt.
    """

    def __init__(
        self,
        model: Model,
        loop: Loop,
        context: Context,
        hooks: Iterable[Hook] = (),
        plugins: Iterable[Plugin] = (),
        system: str = "",
    ) -> None:
        """Initialize an agent from already-instantiated runtime components.

        Args:
            model: Model backend used to generate assistant responses.
            loop: Loop driver controlling how turns progress within a session.
            context: Context compiler preparing model requests at each step.
            hooks: Lifecycle hooks applied to every session in order.
            plugins: Plugins set up per session in order and closed in reverse.
            system: Base system prompt prepended before plugin contributions.
        """
        # Materialize hooks and plugins as tuples to keep the recipe immutable.
        self.spec: Spec = Spec(
            model, loop, context, tuple(hooks), tuple(plugins), system
        )

    @property
    def model(self) -> Model:
        """Return the resolved model backend configured on this agent."""
        return self.spec.model

    @property
    def loop(self) -> Loop:
        """Return the resolved loop driver configured on this agent."""
        return self.spec.loop

    @property
    def context(self) -> Context:
        """Return the resolved context compiler configured on this agent."""
        return self.spec.context

    @property
    def hooks(self) -> tuple[Hook, ...]:
        """Return the ordered tuple of lifecycle hooks for this agent."""
        return self.spec.hooks

    @property
    def plugins(self) -> tuple[Plugin, ...]:
        """Return the ordered tuple of plugins for this agent."""
        return self.spec.plugins

    @property
    def system(self) -> str:
        """Return the base system prompt string for this agent."""
        return self.spec.system

    @classmethod
    def build(cls, cfg: AgentConfig | dict[str, Any]) -> Agent:
        """Build an agent from an ``AgentConfig`` or an equivalent mapping.

        Args:
            cfg: Declarative ``AgentConfig`` instance or plain configuration
                dictionary convertible via ``AgentConfig.from_dict``.

        Returns:
            A fully assembled ``Agent`` with all component registries resolved.
        """
        if not isinstance(cfg, AgentConfig):
            cfg = AgentConfig.from_dict(cfg)
        return cls(
            model=MODELS.build(cfg.model),
            loop=LOOPS.build(cfg.loop),
            context=CONTEXTS.build(cfg.context),
            hooks=[HOOKS.build(item) for item in cfg.hooks],
            plugins=[PLUGINS.build(item) for item in cfg.plugins],
            system=cfg.system,
        )

    def session(self) -> Session:
        """Create a fresh, unopened ``Session`` bound to this agent.

        Returns:
            A new ``Session`` ready to be entered via ``async with`` or passed
            to ``run``.
        """
        return Session(self)

    async def run(
        self,
        prompt: str | Sequence[Block],
        session: Session | None = None,
        *,
        attachments: Sequence[Any] = (),
    ) -> RunResult:
        """Run one prompt in a new session, or in an unopened ``session``.

        Args:
            prompt: Initial user text or explicit ``Sequence[Block]`` appended
                to the session before starting the loop.
            session: Optional unopened ``Session`` to execute in; when omitted,
                a new session is created from ``self.session()``.
            attachments: Optional sequence of attachments (local file paths,
                ``MediaBlock`` objects, ``Attachment`` payloads, or
                ``(bytes, mime[, name])`` tuples) staged through the media
                ingestion pipeline.

        Returns:
            ``RunResult`` summarizing the final assistant reply (if any), full
            message transcript, accumulated usage, turn count, and stop reason.
        """
        session = session or self.session()
        user: Message | None = None
        message, stop = None, ""
        try:
            async with session:
                if attachments:
                    # Lazy import keeps agert.core decoupled from agert.plugins.
                    from agert.plugins.media.ingest import build_user_message

                    user = await build_user_message(prompt, session, attachments)
                else:
                    user = _prompt_message(prompt)
                session.add(user)
                message = await self.loop.run(session)
        except Stop as signal:
            # Hooks raise Stop to terminate the run cleanly; capture the reason
            # rather than propagating an exception to callers.
            stop = signal.reason
        if message is None and user is not None:
            # When Stop aborted the loop before returning, recover the latest
            # assistant message produced after this run's prompt.
            for item in reversed(session.messages):
                if item is user:
                    break
                if item.role == "assistant":
                    message = item
                    break
        return RunResult(
            message, tuple(session.messages), session.usage, session.turn, stop
        )


def _prompt_message(prompt: str | Sequence[Block]) -> Message:
    """Convert a string or ``Sequence[Block]`` prompt into a user ``Message``.

    Args:
        prompt: Plain user text or an explicit sequence of ``Block`` objects.

    Returns:
        ``Message`` with role ``"user"`` wrapping ``prompt``.

    Raises:
        TypeError: If ``prompt`` is raw bytes or contains a non-``Block`` item.
    """
    if isinstance(prompt, str):
        return Message.of("user", prompt)
    if isinstance(prompt, (bytes, bytearray, memoryview)):
        raise TypeError("prompt must be str or Sequence[Block], not bytes")
    blocks = tuple(prompt)
    for block in blocks:
        if not isinstance(block, Block):
            raise TypeError(f"prompt blocks must be Block instances, got {type(block).__name__}")
    if not blocks:
        blocks = (TextBlock(""),)
    return Message("user", blocks)
