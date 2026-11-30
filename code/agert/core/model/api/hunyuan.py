"""Tencent Hunyuan OpenAI-compatible Chat Completions API backend.

Exposes ``HunyuanModel`` registered under ``"hunyuan"`` in
``agert.core.registry.MODELS``, configuring Tencent Cloud Hunyuan defaults and
search enhancement options.
"""

from __future__ import annotations

from typing import Any, ClassVar

from agert.core.model.compat import CompatModel
from agert.core.registry import MODELS


@MODELS.register("hunyuan")
class HunyuanModel(CompatModel):
    """Tencent Hunyuan Chat Completions backend.

    Attributes:
        default_url: Default Tencent Hunyuan OpenAI-compatible endpoint URL.
        default_key_env: Default environment variable holding the Hunyuan key.
    """

    default_url: ClassVar[str] = "https://api.hunyuan.cloud.tencent.com/v1"
    default_key_env: ClassVar[str] = "HUNYUAN_API_KEY"

    def __init__(
        self,
        model: str,
        *,
        # Sampling and stopping.
        seed: int | None = None,
        stop: list[str] | None = None,
        # Tools.
        tool_choice: str | dict[str, Any] | None = None,
        # Search.
        enable_enhancement: bool | None = None,
        force_search_enhancement: bool | None = None,
        **kwargs: Any,
    ) -> None:
        """Initialize the Tencent Hunyuan backend.

        Args:
            model: Hunyuan model identifier.
            seed: Deterministic sampling seed in ``[1, 10000]``.
            stop: Stop string list (note Hunyuan retains matched stop strings).
            tool_choice: Tool selection policy; only sent together with tools.
            enable_enhancement: Whether to allow built-in web search
                enhancement.
            force_search_enhancement: Whether to force web search enhancement
                on every request.
            **kwargs: Base ``CompatModel`` / ``ChatModel`` arguments (such as
                ``base_url``, ``api_key_env``, ``temperature``, ``top_p``,
                ``max_tokens``).
        """
        super().__init__(model, **kwargs)
        self.fields.update(
            seed=seed,
            stop=stop,
            tool_choice=tool_choice,
        )
        # Search enhancement flags are Hunyuan-specific extensions outside OpenAI's SDK.
        self.extra.update(
            enable_enhancement=enable_enhancement,
            force_search_enhancement=force_search_enhancement,
        )
