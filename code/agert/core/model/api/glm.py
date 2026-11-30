"""Zhipu GLM OpenAI-compatible Chat Completions API backend.

Exposes ``GLMModel`` registered under ``"glm"`` in
``agert.core.registry.MODELS``, supporting Z.ai / BigModel endpoints,
configurable thinking/clear-thinking switches, and GLM-specific sampling and
tool streaming options.
"""

from __future__ import annotations

from typing import Any, ClassVar

from agert.core.model.compat import CompatModel
from agert.core.registry import MODELS


@MODELS.register("glm")
class GLMModel(CompatModel):
    """Zhipu GLM Chat Completions backend.

    The default address targets the international Z.ai endpoint; in mainland
    China, set ``base_url`` to ``"https://open.bigmodel.cn/api/paas/v4"``.
    Leave ``thinking`` unset for GLM-5.3, which always reasons.

    Attributes:
        default_url: Default international Z.ai API base URL.
        default_key_env: Default environment variable holding the Z.ai API key.
        thinking_key: Request field name toggling reasoning mode.
        thinking_values: Pair of ``(off, on)`` payloads for ``thinking_key``.
        reasoning_field: Response/request message field carrying reasoning text.
    """

    default_url: ClassVar[str] = "https://api.z.ai/api/paas/v4"
    default_key_env: ClassVar[str] = "ZAI_API_KEY"
    thinking_key: ClassVar[str] = "thinking"
    thinking_values: ClassVar[tuple[dict[str, str], dict[str, str]]] = (
        {"type": "disabled"},
        {"type": "enabled"},
    )
    reasoning_field: ClassVar[str] = "reasoning_content"

    def __init__(
        self,
        model: str,
        *,
        # Reasoning.
        clear_thinking: bool | None = None,
        # Sampling and stopping.
        do_sample: bool | None = None,
        stop: list[str] | None = None,
        # Output format and tools.
        response_format: dict[str, Any] | None = None,
        tool_choice: str | None = None,
        tool_stream: bool | None = None,
        # Service.
        user_id: str | None = None,
        **kwargs: Any,
    ) -> None:
        """Initialize the Zhipu GLM backend.

        Args:
            model: GLM model identifier.
            clear_thinking: Whether reasoning from earlier turns is dropped
                from context; merged into ``extra["thinking"]`` when set.
            do_sample: Sampling toggle; ``False`` forces greedy decoding and
                ignores ``temperature`` and ``top_p``.
            stop: Single-element stop string list halting generation.
            response_format: Structured output format (``text`` or
                ``json_object``).
            tool_choice: Tool selection mode (only ``"auto"`` supported); only
                sent together with tools.
            tool_stream: Whether to stream tool call arguments incrementally;
                only sent together with tools.
            user_id: End-user identifier (6 to 128 characters).
            **kwargs: Base ``CompatModel`` / ``ChatModel`` arguments (such as
                ``base_url``, ``api_key_env``, ``thinking``, ``effort``,
                ``temperature``, ``top_p``, ``max_tokens``).
        """
        super().__init__(model, **kwargs)
        self.fields.update(
            stop=stop,
            response_format=response_format,
            tool_choice=tool_choice,
        )
        self.extra.update(
            do_sample=do_sample,
            tool_stream=tool_stream,
            user_id=user_id,
        )
        if clear_thinking is not None:
            # Merge clear_thinking into the thinking dict populated by CompatModel if thinking was set.
            thinking = self.extra.get("thinking", {})
            self.extra["thinking"] = {**thinking, "clear_thinking": clear_thinking}
