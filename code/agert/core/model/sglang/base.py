"""Base adapter for models served by SGLang (``python -m sglang.launch_server``).

Maps SGLang-specific generation, grammar, multimodal, and caching options
into ``extra_body`` on top of :class:`~agert.core.model.served.ServedModel` and
registers the ``"sglang"`` backend in ``MODELS``.
"""

from __future__ import annotations

from typing import Any, ClassVar

from agert.core.model.served import ServedModel
from agert.core.registry import MODELS


@MODELS.register("sglang")
class SGLangModel(ServedModel):
    """OpenAI-compatible client adapter for an SGLang inference server.

    The server needs a ``--tool-call-parser`` for native tool calls and a
    ``--reasoning-parser`` to separate the reasoning.

    Parser names and parameters in this package are those of SGLang's main branch,
    November 2026.

    Attributes:
        default_url: Default local SGLang OpenAI-compatible API endpoint.
        reasoning_field: Response message and stream delta field carrying
            separated reasoning text from SGLang.
    """

    default_url: ClassVar[str] = "http://127.0.0.1:30000/v1"
    reasoning_field: ClassVar[str] = "reasoning_content"

    def __init__(
        self,
        model: str,
        *,
        # Length and stopping.
        stop_regex: str | list[str] | None = None,
        no_stop_trim: bool | None = None,
        # Sampling.
        custom_logit_processor: str | None = None,
        custom_params: dict[str, Any] | None = None,
        watermark: dict[str, Any] | None = None,
        # Output format.
        regex: str | None = None,
        ebnf: str | None = None,
        separate_reasoning: bool | None = None,
        stream_reasoning: bool | None = None,
        # Model and input.
        lora_path: str | None = None,
        images_config: dict[str, Any] | None = None,
        video_config: dict[str, Any] | None = None,
        min_dynamic_patch: int | None = None,
        max_dynamic_patch: int | None = None,
        use_audio_in_video: bool | None = None,
        # Scheduling and cache.
        extra_key: str | None = None,
        **kwargs: Any,
    ) -> None:
        """Initialize an SGLang-served model adapter.

        Any parameter left as ``None`` is omitted from the outgoing request so
        the SGLang server uses its own default or checkpoint configuration.

        Args:
            model: Model identifier expected by the SGLang server.
            stop_regex: Regular expression or list of expressions that stop
                generation when matched.
            no_stop_trim: Whether to retain the matched stop string or regex
                in the generated output.
            custom_logit_processor: Serialized custom logit processor payload
                forwarded to the server.
            custom_params: Custom parameter mapping passed to the server-side
                logit processor or extension.
            watermark: Server watermarking configuration mapping such as
                ``{"enabled": ..., "key": ..., "context_window": ...}``.
            regex: Regular-expression constraint applied to generated output.
            ebnf: EBNF grammar constraint applied to generated output.
            separate_reasoning: Whether SGLang should split reasoning tokens
                into ``reasoning_content`` instead of leaving them in ``content``.
            stream_reasoning: Whether to stream reasoning incrementally rather
                than buffering it into a single chunk.
            lora_path: Identifier or path of a server-loaded LoRA adapter.
            images_config: Image preprocessing options forwarded to SGLang.
            video_config: Video preprocessing options forwarded to SGLang.
            min_dynamic_patch: Minimum dynamic tile count per image for models
                using dynamic high-resolution patching.
            max_dynamic_patch: Maximum dynamic tile count per image for models
                using dynamic high-resolution patching.
            use_audio_in_video: Whether multimodal video inputs also include
                their audio track.
            extra_key: Caller-provided request classification key used by the
                server scheduler or cache.
            **kwargs: Shared ``ServedModel``, ``CompatModel``, and
                ``ChatModel`` options such as ``base_url``, ``thinking``,
                ``effort``, and sampling parameters.
        """
        super().__init__(model, **kwargs)
        # SGLang extensions are not part of the standard OpenAI SDK schema, so
        # store them in ``self.extra`` (sent under ``extra_body``; ``None``
        # entries are filtered out at request-build time).
        self.extra.update(
            stop_regex=stop_regex,
            no_stop_trim=no_stop_trim,
            custom_logit_processor=custom_logit_processor,
            custom_params=custom_params,
            watermark=watermark,
            regex=regex,
            ebnf=ebnf,
            separate_reasoning=separate_reasoning,
            stream_reasoning=stream_reasoning,
            lora_path=lora_path,
            images_config=images_config,
            video_config=video_config,
            min_dynamic_patch=min_dynamic_patch,
            max_dynamic_patch=max_dynamic_patch,
            use_audio_in_video=use_audio_in_video,
            extra_key=extra_key,
        )
