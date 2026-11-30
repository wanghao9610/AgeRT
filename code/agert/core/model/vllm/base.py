"""Base adapter for models served by vLLM (``vllm serve``).

Maps vLLM-specific stopping, sampling, structured-output, template, and
extension options into ``extra_body`` on top of
:class:`~agert.core.model.served.ServedModel` and registers the ``"vllm"``
backend in ``MODELS``.
"""

from __future__ import annotations

from typing import Any, ClassVar

from agert.core.model.served import ServedModel
from agert.core.registry import MODELS


@MODELS.register("vllm")
class VLLMModel(ServedModel):
    """OpenAI-compatible client adapter for a vLLM inference server.

    The server needs ``--enable-auto-tool-choice`` and a ``--tool-call-parser`` for
    native tool calls, and a ``--reasoning-parser`` to separate the reasoning.

    Parser names and parameters in this package are those of vLLM 0.32.

    Attributes:
        default_url: Default local vLLM OpenAI-compatible API endpoint.
        reasoning_field: Response message and stream delta field carrying
            separated reasoning text from vLLM.
    """

    default_url: ClassVar[str] = "http://127.0.0.1:8000/v1"
    reasoning_field: ClassVar[str] = "reasoning"

    def __init__(
        self,
        model: str,
        *,
        # Length and stopping.
        include_stop_str_in_output: bool | None = None,
        repetition_detection: dict[str, Any] | None = None,
        thinking_token_budget: int | None = None,
        truncate_prompt_tokens: int | None = None,
        truncation_side: str | None = None,
        # Sampling.
        allowed_token_ids: list[int] | None = None,
        bad_words: list[str] | None = None,
        watermarking: bool | None = None,
        # Output format.
        structured_outputs: dict[str, Any] | None = None,
        spaces_between_special_tokens: bool | None = None,
        include_reasoning: bool | None = None,
        stream_interval: int | None = None,
        # Input.
        chat_template: str | None = None,
        add_special_tokens: bool | None = None,
        documents: list[dict[str, Any]] | None = None,
        media_io_kwargs: dict[str, Any] | None = None,
        # Extensions of the server.
        vllm_xargs: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> None:
        """Initialize a vLLM-served model adapter.

        Any parameter left as ``None`` is omitted from the outgoing request so
        the vLLM server uses its own default or checkpoint configuration.

        Args:
            model: Model identifier expected by the vLLM server.
            include_stop_str_in_output: Whether to keep matched stop strings in
                the returned completion text.
            repetition_detection: Repeated N-gram pattern early-stopping configuration,
                such as ``{"max_pattern_size": ..., "min_pattern_size": ..., "min_count": ...}``.
            thinking_token_budget: Maximum number of reasoning tokens allowed
                when a reasoning parser is active on the server.
            truncate_prompt_tokens: Number of prompt tokens retained on
                truncation, or ``-1`` to use the model's context limit.
            truncation_side: Which end of the prompt to keep when truncating
                (``"left"`` keeps the tail; ``"right"`` keeps the prefix).
            allowed_token_ids: Whitelist of token IDs permitted during decoding.
            bad_words: Strings forbidden from appearing in generated output.
            watermarking: Whether to enable or disable server-configured
                output watermarking.
            structured_outputs: vLLM structured-output constraint mapping, such
                as ``{"json": ...}``, ``{"regex": ...}``, ``{"choice": ...}``,
                or ``{"grammar": ...}``.
            spaces_between_special_tokens: Whether to insert spaces between
                decoded special tokens.
            include_reasoning: Whether to include separated reasoning content in
                server responses.
            stream_interval: Minimum number of tokens batched per streamed chunk
                (bounded below by the server's ``--stream-interval``).
            chat_template: Custom Jinja template string overriding the model's
                built-in chat template on servers that trust request templates.
            add_special_tokens: Whether to prepend or append extra special
                tokens beyond those emitted by the chat template.
            documents: Document dictionaries (for example
                ``[{"title": ..., "text": ...}]``) for templates that consume
                retrieval context.
            media_io_kwargs: Per-modality media loading options forwarded to
                vLLM, such as ``{"video": {"num_frames": 32}}``.
            vllm_xargs: Custom key-value payload forwarded to server-side vLLM
                extensions.
            **kwargs: Shared ``ServedModel``, ``CompatModel``, and
                ``ChatModel`` options such as ``base_url``, ``thinking``,
                ``effort``, and sampling parameters.
        """
        super().__init__(model, **kwargs)
        # vLLM extensions are not part of the standard OpenAI SDK schema, so
        # store them in ``self.extra`` (sent under ``extra_body``; ``None``
        # entries are filtered out at request-build time).
        self.extra.update(
            include_stop_str_in_output=include_stop_str_in_output,
            repetition_detection=repetition_detection,
            thinking_token_budget=thinking_token_budget,
            truncate_prompt_tokens=truncate_prompt_tokens,
            truncation_side=truncation_side,
            allowed_token_ids=allowed_token_ids,
            bad_words=bad_words,
            watermarking=watermarking,
            structured_outputs=structured_outputs,
            spaces_between_special_tokens=spaces_between_special_tokens,
            include_reasoning=include_reasoning,
            stream_interval=stream_interval,
            chat_template=chat_template,
            add_special_tokens=add_special_tokens,
            documents=documents,
            media_io_kwargs=media_io_kwargs,
            vllm_xargs=vllm_xargs,
        )
