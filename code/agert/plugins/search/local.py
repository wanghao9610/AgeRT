"""Keyword-overlap search backend indexing local text files into paragraphs."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from agert.core.registry import SEARCHES
from agert.utils.media.documents import extract_document_text
from agert.utils.media.mime import is_document_suffix
from agert.utils.text.keywords import terms

from .base import Search
from .schema import SearchHit

if TYPE_CHECKING:
    from collections import Counter
    from collections.abc import Collection, Iterable
    import os


@SEARCHES.register("local")
class LocalSearch(Search):
    """In-memory keyword search over local files or recursively scanned directories.

    Registered under ``"local"`` in ``SEARCHES``. ``paths`` may mix files and
    directories; each file is split on ``separator`` into candidate ``SearchHit``
    passages indexed by term frequency.

    Attributes:
        paragraphs: Pre-tokenized ``(SearchHit, Counter)`` pairs indexed eagerly
            at initialization.
    """

    def __init__(
        self,
        paths: Iterable[str | os.PathLike[str]],
        suffixes: Collection[str] = (".txt", ".md", ".jsonl"),
        separator: str = "\n\n",
        encoding: str = "utf-8",
    ) -> None:
        """Load and tokenize text passages from the given files or directories.

        Args:
            paths: File or directory paths to index; directories are walked
                recursively and filtered by ``suffixes``, while explicit file
                paths are always read.
            suffixes: Filename extensions included when walking directories.
            separator: Delimiter splitting each file into searchable chunks.
            encoding: Text encoding used to decode indexed files.
        """
        self.paragraphs: list[tuple[SearchHit, Counter[str]]] = []
        allowed = {s.lower() if s.startswith(".") else f".{s.lower()}" for s in suffixes if s}
        for root in (Path(p).expanduser() for p in paths):
            files = [root]
            if root.is_dir():
                files = sorted(
                    p for p in root.rglob("*") if p.suffix.lower() in allowed and p.is_file()
                )
            for path in files:
                # Parse rich document formats into labeled units; read other files as plain text.
                sections = (
                    extract_document_text(path, encoding=encoding)
                    if is_document_suffix(path.suffix)
                    else [("", path.read_text(encoding=encoding))]
                )
                for label, body in sections:
                    source = f"{path} ({label})" if label else str(path)
                    chunks = body.split(separator) if separator else [body]
                    for text in chunks:
                        if text.strip():
                            self.paragraphs.append((SearchHit(source, text), terms(text)))

    async def search(self, query: str, k: int) -> list[SearchHit]:
        """Rank indexed passages by term-overlap frequency with ``query``.

        Args:
            query: Search query string tokenized with ``terms``.
            k: Maximum number of positive-scoring hits to return.

        Returns:
            Up to ``k`` matching ``SearchHit`` passages ordered by descending
            term-overlap score, excluding zero-overlap passages.
        """
        if k <= 0:
            return []
        wanted = terms(query)
        # Counter intersection sums min(query_tf, doc_tf) across shared terms.
        scored = [(sum((wanted & found).values()), hit) for hit, found in self.paragraphs]
        scored.sort(key=lambda item: -item[0])
        return [hit for score, hit in scored[:k] if score > 0]
