"""Similarity measures for numeric vectors."""

from __future__ import annotations

import math
from collections.abc import Sequence


def cosine_similarity(a: Sequence[float], b: Sequence[float]) -> float:
    """Compute cosine similarity between two numeric vectors.

    Args:
        a: First embedding vector.
        b: Second embedding vector.

    Returns:
        Cosine similarity in ``[-1.0, 1.0]``, or ``0.0`` if either vector has
        zero Euclidean norm.

    Raises:
        ValueError: If ``a`` and ``b`` have different lengths.
    """
    if len(a) != len(b):
        raise ValueError(f"vector length mismatch: {len(a)} != {len(b)}")
    norm = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(x * x for x in b))
    if not norm:
        return 0.0
    score = sum(x * y for x, y in zip(a, b, strict=True)) / norm
    return max(-1.0, min(1.0, score))
