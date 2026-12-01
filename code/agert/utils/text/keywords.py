"""Lightweight multilingual keyword tokenization utilities.

This module provides ``terms`` for dependency-free keyword counting used by
local memory lookup (``agert.plugins.memory.dict``) and local paragraph search
(``agert.plugins.search.local``).
"""

from __future__ import annotations

import re
from collections import Counter


def terms(text: str) -> Counter[str]:
    """Tokenize ``text`` into case-folded keyword frequencies.

    Args:
        text: Input string to split into searchable terms.

    Returns:
        Frequency counter mapping each normalized token to its occurrence count.
    """
    # Match each CJK Unified Ideograph individually (avoiding word segmentation
    # dependencies) while matching non-CJK alphanumeric sequences as whole words.
    return Counter(re.findall(r"[一-鿿]|[^\W_一-鿿]+", text.casefold()))
