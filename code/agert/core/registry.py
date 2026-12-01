"""Generic registry kernel and the project's component-family registries.

A flat mapping from keys (strings or tuples) to classes/functions, borrowing
mmengine's ``Registry`` shape while keeping this project's own pieces:

- multi-dimensional keys: a key may be any hashable, including a tuple such
  as ``("sglang", "qwen")``;
- candidate-key resolution: an optional ``key_resolver`` turns a lookup key
  into an ordered sequence of fallback candidates, so adding a dimension is a
  resolver change, not a data-structure change;
- lazy loading: ``locations`` are imported on first lookup, so heavyweight or
  optional dependencies are only paid for when actually requested;
- import diagnostics: failed lazy imports are recorded and reported in the
  lookup error instead of being swallowed;
- pluggable build: ``build`` delegates to ``build_func``; the default
  ``build_from_cfg`` consumes dict configs (``{"type": ...}``) and dataclass
  configs recursively, while ``new`` just looks up a key and forwards
  constructor arguments.

Imports that carry ordering side effects (e.g. a monkey patch that must run
before another module) must NOT go through ``locations``; import them
explicitly in this module so the order is visible.
"""

from __future__ import annotations

import importlib
import inspect
from collections.abc import Callable, Hashable, Iterable, Iterator, KeysView, Sequence
from dataclasses import fields, is_dataclass
from typing import Any


class Registry:
    """A named, flat mapping from hashable keys to classes or factory callables.

    Attributes:
        build_func: Factory callable invoked by ``build`` to construct an
            instance from a configuration object and this registry.
    """

    def __init__(
        self,
        name: str,
        build_func: Callable[..., Any] | None = None,
        locations: Iterable[str] | None = None,
        key_resolver: Callable[[Hashable], Iterable[Hashable]] | None = None,
    ) -> None:
        """Initialize an empty registry with optional lazy-import locations.

        Args:
            name: Human-readable registry name used in diagnostics and ``repr``.
            build_func: Optional builder invoked as
                ``build_func(cfg, *args, registry=self, **kwargs)``; defaults to
                :func:`build_from_cfg`.
            locations: Optional module import paths imported lazily on first
                lookup so their ``@registry.register`` decorators execute.
            key_resolver: Optional callable mapping a lookup key to an ordered
                sequence of candidate keys (most specific first); first hit wins.
        """
        self._name: str = name
        self._items: dict[Hashable, Callable[..., Any]] = {}
        # Modules imported lazily on first lookup, e.g. "agert.plugins.tool".
        self._locations: list[str] = list(locations or [])
        # Records lazy-import failures for diagnostics: module -> exception.
        self._import_errors: dict[str, Exception] = {}
        self._imported: bool = False
        # Optional callable mapping a lookup key to an ordered sequence of
        # candidate keys, most specific first; the first hit wins.
        self._key_resolver: Callable[[Hashable], Iterable[Hashable]] | None = (
            key_resolver
        )
        self.build_func: Callable[..., Any] = build_func or build_from_cfg

    @property
    def name(self) -> str:
        """Return the name of this registry."""
        return self._name

    @property
    def module_dict(self) -> dict[Hashable, Callable[..., Any]]:
        """Return the underlying mapping from registered keys to callables."""
        return self._items

    def _register(
        self,
        module: Callable[..., Any],
        keys: Sequence[Hashable],
        force: bool,
    ) -> Callable[..., Any]:
        """Validate and store a callable under one or more keys.

        Args:
            module: Class or factory callable to register.
            keys: Explicit keys to bind; when empty, defaults to
                ``(module.__name__,)``.
            force: Whether to overwrite an already-registered key.

        Returns:
            The registered ``module`` unchanged so decorators compose cleanly.

        Raises:
            TypeError: If ``module`` is not callable.
            KeyError: If any key is already registered and ``force`` is false.
        """
        if not callable(module):
            raise TypeError(f"module must be callable, got {type(module).__name__}")
        for key in keys or (module.__name__,):
            if not force and key in self._items:
                existed = self._items[key]
                raise KeyError(
                    f"{key!r} is already registered in {self._name} "
                    f"at {getattr(existed, '__module__', existed)}"
                )
            self._items[key] = module
        return module

    def register(
        self,
        *keys: Hashable | Callable[..., Any],
        name: Hashable | Sequence[Hashable] | None = None,
        force: bool = False,
        module: Callable[..., Any] | None = None,
    ) -> Callable[..., Any]:
        """Register a class or function under one or more keys.

        Usable three ways::

            @REG.register                       # key defaults to __name__
            @REG.register("a", ("x", "y"))      # string or tuple keys
            REG.register(module=Cls)            # as a normal function

        Args:
            *keys: Registry keys, or the decorated callable itself when used as
                a bare ``@REG.register`` decorator.
            name: Optional mmengine-style key or sequence of keys appended to
                ``keys``.
            force: Whether to overwrite existing entries with the same key.
            module: Explicit callable to register when called imperatively
                rather than as a decorator.

        Returns:
            The registered callable (for bare decorator or imperative ``module``
            calls), or a decorator function capturing ``keys`` and ``force``.
        """
        if name is not None:
            # Treat scalar names (including str/bytes) as a single key rather
            # than iterating their characters or elements.
            if isinstance(name, (str, bytes)) or not isinstance(name, (list, tuple)):
                keys = (*keys, name)
            else:
                keys = (*keys, *name)
        if module is not None:
            return self._register(module, keys, force)
        # Bare decorator form: @REG.register
        if name is None and len(keys) == 1 and callable(keys[0]):
            return self._register(keys[0], (), force)

        def deco(cls: Callable[..., Any]) -> Callable[..., Any]:
            """Register the decorated class or callable under the captured keys."""
            return self._register(cls, keys, force)

        return deco

    # Alias keeping mmengine-style ``register_module`` call sites working.
    register_module = register

    def _lazy_import(self) -> None:
        """Import declared ``locations`` once on first lookup, recording errors."""
        if self._imported:
            return
        # Mark imported before iterating so re-entrant lookups during module
        # initialization do not recurse infinitely.
        self._imported = True
        for location in self._locations:
            try:
                importlib.import_module(location)
            except Exception as exc:
                # Defer raising until a missing-key lookup fails so unrelated
                # providers stay usable when an optional dependency is absent.
                self._import_errors[location] = exc

    def _candidates(self, key: Hashable) -> Iterator[Hashable]:
        """Yield candidate lookup keys in priority order.

        Args:
            key: Requested lookup key.

        Yields:
            Candidate keys produced by ``_key_resolver``, or ``key`` alone when
            no resolver is configured.
        """
        if self._key_resolver is None:
            yield key
        else:
            yield from self._key_resolver(key)

    def _import_from_string(self, key: str) -> tuple[Any, Exception | None]:
        """Resolve a fully qualified dotted object path directly.

        Args:
            key: Dotted import path in ``pkg.mod.Attr`` form.

        Returns:
            ``(obj, None)`` on success, or ``(None, exc)`` if importing,
            attribute lookup, or callable validation fails.
        """
        module_name, _, attr = key.rpartition(".")
        if not module_name or not attr:
            return None, ValueError(f"invalid dotted path: {key!r}")
        try:
            obj = getattr(importlib.import_module(module_name), attr)
        except Exception as exc:
            return None, exc
        if not callable(obj):
            return None, TypeError(f"{key!r} resolved to non-callable {type(obj).__name__}")
        return obj, None

    def _diagnose(
        self,
        key: Hashable,
        tried: list[Hashable],
        dotted_error: Exception | None = None,
    ) -> KeyError:
        """Build a descriptive ``KeyError`` listing candidates, keys, and import errors.

        Args:
            key: Original lookup key that failed to resolve.
            tried: Candidate keys attempted in resolution order.
            dotted_error: Optional import or attribute error raised when
                resolving ``key`` as a dotted path.

        Returns:
            Formatted ``KeyError`` summarizing registered keys and any deferred
            lazy-import failures.
        """
        lines = [
            f"{key!r} is not registered in {self._name} "
            f"(tried: {', '.join(repr(k) for k in tried)}).",
            f"Registered keys: {sorted(repr(k) for k in self._items)}.",
        ]
        if dotted_error is not None:
            lines.append(f"Dotted-path import failed for {key!r}: {dotted_error!r}")
        if self._import_errors:
            lines.append("Lazy imports that failed:")
            for location, exc in self._import_errors.items():
                lines.append(f"  {location}: {exc!r}")
        return KeyError("\n".join(lines))

    def get(self, key: Hashable) -> Callable[..., Any]:
        """Look up a key, trying each candidate from the resolver in order.

        String keys containing dots additionally fall back to resolving the
        key as a fully qualified object path (``pkg.mod.Cls``).

        Args:
            key: Registry key or dotted ``pkg.mod.Cls`` string path.

        Returns:
            Registered class or factory callable matching the first hit.

        Raises:
            KeyError: If no candidate key or dotted path resolves, including any
                lazy-import diagnostics.
        """
        self._lazy_import()
        tried = list(self._candidates(key))
        for candidate in tried:
            if candidate in self._items:
                return self._items[candidate]
        dotted_error: Exception | None = None
        if isinstance(key, str) and "." in key:
            obj, dotted_error = self._import_from_string(key)
            if obj is not None:
                return obj
        raise self._diagnose(key, tried, dotted_error) from dotted_error

    def new(self, key: Hashable, /, *args: Any, **kwargs: Any) -> Any:
        """Instantiate by key, forwarding constructor arguments unchanged.

        Use this path when the configuration is already materialized outside
        (e.g. built by the dataclass config tree) and only the class lookup is
        left to the registry.

        Args:
            key: Registry key or dotted object path to instantiate.
            *args: Positional arguments forwarded to the target callable.
            **kwargs: Keyword arguments forwarded to the target callable.

        Returns:
            Newly constructed instance returned by the registered callable.
        """
        return self.get(key)(*args, **kwargs)

    def build(self, cfg: Any, *args: Any, **kwargs: Any) -> Any:
        """Build an instance by delegating to :attr:`build_func`.

        Args:
            cfg: Configuration dict or dataclass instance understood by
                ``build_func``.
            *args: Extra positional arguments forwarded to ``build_func``.
            **kwargs: Extra keyword arguments forwarded to ``build_func``.

        Returns:
            Constructed component instance.
        """
        return self.build_func(cfg, *args, registry=self, **kwargs)

    def __len__(self) -> int:
        """Return the number of currently registered keys without lazy importing."""
        return len(self._items)

    def __contains__(self, key: object) -> bool:
        """Trigger lazy imports and return whether ``key`` is directly registered.

        Args:
            key: Candidate registry key to check for exact membership.

        Returns:
            ``True`` if ``key`` exists in the registered items mapping.
        """
        self._lazy_import()
        return key in self._items

    def __getitem__(self, key: Hashable) -> Callable[..., Any]:
        """Look up ``key`` via :meth:`get`, supporting subscript access.

        Args:
            key: Registered component key (subject to ``key_resolver``).

        Returns:
            Registered class or factory callable for ``key``.
        """
        return self.get(key)

    def keys(self) -> KeysView[Hashable]:
        """Trigger lazy imports and return a view of all registered keys."""
        self._lazy_import()
        return self._items.keys()

    def __repr__(self) -> str:
        """Return a readable summary showing registry name and registered items."""
        body = ", ".join(
            f"{k!r}: {getattr(v, '__name__', v)}" for k, v in self._items.items()
        )
        return f"Registry(name={self._name}, items={{{body}}})"


def _build_nested(cfg: dict[str, Any], registry: Registry) -> dict[str, Any]:
    """Recursively build dict values that carry their own ``type`` key.

    Args:
        cfg: Flat copy of a component configuration dictionary (after ``"type"``
            has been popped).
        registry: Registry used to resolve nested sub-configurations.

    Returns:
        Dictionary with any nested ``{"type": ...}`` dicts (including elements
        inside lists or tuples) replaced by built instances.
    """
    built: dict[str, Any] = {}
    for name, value in cfg.items():
        if isinstance(value, dict) and "type" in value:
            value = registry.build(value)
        elif isinstance(value, (list, tuple)):
            # Preserve the original container type (list vs. tuple).
            value = type(value)(
                registry.build(v) if isinstance(v, dict) and "type" in v else v
                for v in value
            )
        built[name] = value
    return built


def build_from_cfg(
    cfg: Any, *args: Any, registry: Registry, **kwargs: Any
) -> Any:
    """Default ``build_func``: build an object from a dict or dataclass config.

    Dict form: ``{"type": <key>, ...}`` — ``type`` selects the class and the
    remaining items become keyword arguments; any nested dict that itself
    contains ``type`` (and lists/tuples thereof) is built recursively under
    the same registry.

    Dataclass form: the ``type`` field selects the class and the remaining
    fields become keyword arguments (nested dataclass instances are passed
    through as-is).

    Args:
        cfg: Configuration dictionary containing ``"type"`` or a dataclass
            instance with a ``type`` field.
        *args: Positional arguments forwarded to the resolved constructor.
        registry: Target ``Registry`` used to resolve ``type`` and nested dicts.
        **kwargs: Keyword arguments overriding or supplementing fields in ``cfg``.

    Returns:
        Instantiated component object.

    Raises:
        KeyError: If ``cfg`` is a dict without ``"type"`` or ``type`` is not
            registered.
        TypeError: If ``cfg`` is neither a dict nor a dataclass instance, or if
            the resolved class rejects an unexpected configuration field.
    """
    if isinstance(cfg, dict):
        if "type" not in cfg:
            raise KeyError(f"{registry.name}.build config dict must contain a 'type' key")
        key = cfg["type"]
        # Skip nested entries overridden by explicit caller kwargs so overridden
        # sub-configs are not eagerly instantiated.
        rest = {k: v for k, v in cfg.items() if k != "type" and k not in kwargs}
        kwargs = {**_build_nested(rest, registry), **kwargs}
    elif is_dataclass(cfg) and not isinstance(cfg, type):
        items = {f.name: getattr(cfg, f.name) for f in fields(cfg)}
        key = items.pop("type")
        kwargs = {**items, **kwargs}
    else:
        raise TypeError(
            f"{registry.name}.build expects a dict with a 'type' key or a "
            f"dataclass instance, got {type(cfg).__name__}"
        )
    obj_cls = registry.get(key)
    # Signature check borrowed from mmengine: catch the common case of an
    # unexpected config field early with a readable error, without masking
    # TypeErrors raised inside ``obj_cls.__init__`` itself.
    try:
        return obj_cls(*args, **kwargs)
    except TypeError as exc:
        if (
            inspect.isclass(obj_cls)
            and exc.__traceback__ is not None
            and exc.__traceback__.tb_next is None
        ):
            raise TypeError(
                f"{obj_cls.__name__} got an unexpected config field: {exc}"
            ) from exc
        raise


def build_flat(cfg: Any, *args: Any, registry: Registry, **kwargs: Any) -> Any:
    """Build from a config without recursively building nested dicts.

    A plugin's nested configs (a sandbox, a memory store) belong to other
    registries, and a model's nested dicts (``response_format``) are data that
    may have a ``type`` of their own, so they are passed through as they are.

    Args:
        cfg: Configuration dictionary containing ``"type"`` or a dataclass
            instance delegated to :func:`build_from_cfg`.
        *args: Positional arguments forwarded to the resolved constructor.
        registry: Target ``Registry`` used to resolve ``type``.
        **kwargs: Keyword arguments merged with ``cfg`` entries.

    Returns:
        Instantiated component object.

    Raises:
        KeyError: If ``cfg`` is a dict without ``"type"`` or ``type`` is not
            registered.
    """
    if not isinstance(cfg, dict):
        return build_from_cfg(cfg, *args, registry=registry, **kwargs)
    if "type" not in cfg:
        raise KeyError(f"{registry.name}.build config dict must contain a 'type' key")
    # Copy before popping "type" so the caller's config dict is not mutated.
    cfg = dict(cfg)
    key = cfg.pop("type")
    return registry.new(key, *args, **{**cfg, **kwargs})


# Project registries: one per component family. Families with built-in
# implementations declare them through ``locations`` so they are imported
# only on first lookup.

# Core component families.
AGENTS: Registry = Registry("agents")
MODELS: Registry = Registry("models", build_func=build_flat, locations=["agert.core.model"])
LOOPS: Registry = Registry("loops", locations=["agert.core.loop"])
CONTEXTS: Registry = Registry("contexts", locations=["agert.core.context"])
HOOKS: Registry = Registry("hooks", locations=["agert.core.hook", "agert.plugins.media"])
MESSAGES: Registry = Registry("messages")

# Plugin families: built-in providers register on import of their package.
TOOLS: Registry = Registry("tools", locations=["agert.plugins.tool"])
PARSERS: Registry = Registry("parsers", locations=["agert.plugins.parser"])
SANDBOXES: Registry = Registry("sandboxes", locations=["agert.plugins.sandbox"])
SEARCHES: Registry = Registry("searches", locations=["agert.plugins.search"])
SKILLS: Registry = Registry("skills", locations=["agert.plugins.skill"])
MEMORIES: Registry = Registry("memories", locations=["agert.plugins.memory"])
MEDIAS: Registry = Registry("medias", locations=["agert.plugins.media"])
MCPS: Registry = Registry("mcps", locations=["agert.plugins.mcp"])
COMMANDS: Registry = Registry("commands", locations=["agert.plugins.cli"])
PLUGINS: Registry = Registry(
    "plugins",
    build_func=build_flat,
    locations=[
        "agert.plugins.tool",
        "agert.plugins.parser",
        "agert.plugins.search",
        "agert.plugins.sandbox",
        "agert.plugins.memory",
        "agert.plugins.skill",
        "agert.plugins.mcp",
        "agert.plugins.media",
        "agert.plugins.subagent",
        "agert.plugins.replay",
        "agert.plugins.cli",
    ],
)
