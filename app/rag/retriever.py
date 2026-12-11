"""Hybrid retrieval: BM25 + dense cosine, fused with reciprocal rank fusion.

The corpus is small (a local regulatory library), so scoring in Python is
simple, transparent and fast enough. The public API is intentionally narrow so
a Chroma/Qdrant adapter can replace the internals later without touching the
rest of the application.
"""

from __future__ import annotations

import math
import re
from collections import Counter

from ..db import Database
from ..models import RetrievedChunk
from .embeddings import from_blob, get_embedder

TOKEN_RE = re.compile(r"[a-z0-9]+")
STOPWORDS = {
    "the", "a", "an", "and", "or", "of", "to", "in", "on", "for", "by", "with",
    "shall", "may", "be", "is", "are", "as", "at", "from", "that", "this",
    "which", "such", "any", "all", "not", "no", "it", "its", "under", "per",
}


def tokenize(text: str) -> list[str]:
    return [t for t in TOKEN_RE.findall((text or "").lower()) if t not in STOPWORDS and len(t) > 1]


class BM25:
    def __init__(self, docs: list[list[str]], k1: float = 1.5, b: float = 0.75):
        self.docs = docs
        self.k1 = k1
        self.b = b
        self.n = len(docs)
        self.avgdl = sum(len(d) for d in docs) / max(self.n, 1)
        self.freqs = [Counter(d) for d in docs]
        self.df: Counter = Counter()
        for doc in docs:
            self.df.update(set(doc))
        self.idf = {
            term: math.log(1 + (self.n - df + 0.5) / (df + 0.5))
            for term, df in self.df.items()
        }

    def score(self, query: list[str], idx: int) -> float:
        freq = self.freqs[idx]
        dl = len(self.docs[idx]) or 1
        total = 0.0
        for term in query:
            if term not in freq:
                continue
            idf = self.idf.get(term, 0.0)
            tf = freq[term]
            total += idf * (tf * (self.k1 + 1)) / (
                tf + self.k1 * (1 - self.b + self.b * dl / max(self.avgdl, 1))
            )
        return total


class Retriever:
    def __init__(self, db: Database):
        self.db = db
        self.embedder = get_embedder()

    def _load(self, document_ids: list[int] | None, active_only: bool,
              statuses: list[str] | None) -> list[dict]:
        chunks = self.db.list_chunks(active_only=active_only)
        if document_ids:
            allowed = set(document_ids)
            chunks = [c for c in chunks if c["document_id"] in allowed]
        if statuses:
            allowed = {s.lower() for s in statuses}
            chunks = [c for c in chunks if (c.get("document_status") or "").lower() in allowed]
        return chunks

    def search(self, query: str, top_k: int = 6, document_ids: list[int] | None = None,
               active_only: bool = True, statuses: list[str] | None = None,
               min_score: float = 0.0) -> list[RetrievedChunk]:
        query = (query or "").strip()
        if not query:
            return []
        chunks = self._load(document_ids, active_only, statuses)
        if not chunks:
            return []

        tokens = tokenize(query)
        bm25 = BM25([tokenize(c["text"]) for c in chunks])
        keyword_scores = [bm25.score(tokens, i) for i in range(len(chunks))]

        qvec = self.embedder.embed(query)
        vector_scores: list[float] = []
        for chunk in chunks:
            vec = from_blob(chunk.get("embedding"))
            if vec is None or vec.shape != qvec.shape:
                vector_scores.append(0.0)
            else:
                vector_scores.append(float(qvec @ vec))

        # Reciprocal rank fusion (k=60), plus a small raw-score tiebreaker.
        def ranks(scores: list[float]) -> dict[int, int]:
            order = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)
            return {idx: rank for rank, idx in enumerate(order)}

        kw_rank = ranks(keyword_scores)
        vec_rank = ranks(vector_scores)
        fused: list[tuple[int, float]] = []
        for i in range(len(chunks)):
            score = 1.0 / (60 + kw_rank[i] + 1) + 1.0 / (60 + vec_rank[i] + 1)
            score += 0.001 * keyword_scores[i] + 0.001 * max(vector_scores[i], 0.0)
            fused.append((i, score))
        fused.sort(key=lambda item: item[1], reverse=True)

        results: list[RetrievedChunk] = []
        for i, score in fused[:top_k]:
            if score < min_score:
                continue
            chunk = chunks[i]
            results.append(RetrievedChunk(
                chunk_id=int(chunk["id"]),
                document_id=int(chunk["document_id"]),
                document_title=chunk.get("document_title") or "Untitled document",
                document_status=chunk.get("document_status") or "indexed",
                page=chunk.get("page"),
                clause=chunk.get("clause"),
                text=chunk["text"],
                score=round(float(score), 6),
                vector_score=round(float(vector_scores[i]), 6),
                keyword_score=round(float(keyword_scores[i]), 6),
            ))
        return results

    def multi_query(self, queries: list[str], top_k: int = 6, **kwargs) -> list[RetrievedChunk]:
        """Run several topic queries and de-duplicate by chunk id."""
        seen: dict[int, RetrievedChunk] = {}
        for query in queries:
            for result in self.search(query, top_k=top_k, **kwargs):
                existing = seen.get(result.chunk_id)
                if existing is None or result.score > existing.score:
                    seen[result.chunk_id] = result
        return sorted(seen.values(), key=lambda r: r.score, reverse=True)[:top_k]
