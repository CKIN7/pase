"""BM25 en memoria, sin dependencias.

Con ~100 chunks corre en microsegundos por consulta. El punto de migración a sparse
vectors de Qdrant está en playbook/rag.md §3 (corpus > 5.000 chunks).
"""

from __future__ import annotations

import math
import re
import unicodedata

from app.core.rag.domain import Chunk

_TOKEN_RE = re.compile(r"\w+", re.UNICODE)

_K1 = 1.2
_B = 0.75


def tokenize(text: str) -> list[str]:
    """Minúsculas sin tildes: 'Tiramisú' y 'tiramisu' deben coincidir."""

    normalized = unicodedata.normalize("NFD", text.lower())
    without_marks = "".join(char for char in normalized if unicodedata.category(char) != "Mn")
    return _TOKEN_RE.findall(without_marks)


class BM25Index:
    def __init__(self, chunks: list[Chunk]) -> None:
        self._chunks = chunks
        self._docs: list[list[str]] = [tokenize(c.text) for c in chunks]
        self._doc_count = len(self._docs)
        self._avgdl = (
            sum(len(doc) for doc in self._docs) / self._doc_count if self._doc_count else 0.0
        )
        self._df: dict[str, int] = {}
        for doc in self._docs:
            for term in set(doc):
                self._df[term] = self._df.get(term, 0) + 1

    def search(self, query: str, limit: int) -> list[tuple[int, float]]:
        """Devuelve pares (índice de chunk, score) ordenados por score descendente."""

        if self._doc_count == 0 or limit <= 0:
            return []
        terms = tokenize(query)
        if not terms:
            return []

        scores = [0.0] * self._doc_count
        for term in terms:
            df = self._df.get(term)
            if df is None:
                continue
            idf = math.log(1 + (self._doc_count - df + 0.5) / (df + 0.5))
            for index, doc in enumerate(self._docs):
                tf = doc.count(term)
                if tf == 0:
                    continue
                denom = tf + _K1 * (1 - _B + _B * len(doc) / self._avgdl)
                scores[index] += idf * (tf * (_K1 + 1)) / denom

        ranked = sorted(
            ((index, score) for index, score in enumerate(scores) if score > 0),
            key=lambda item: item[1],
            reverse=True,
        )
        return ranked[:limit]
