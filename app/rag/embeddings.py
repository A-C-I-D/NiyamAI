"""Embedding backends.

The default backend is a dependency-free deterministic hashing embedder so the
application works fully offline on first run. If ``sentence-transformers`` is
installed and ``NIYAMAI_EMBEDDER=sentence-transformers`` is set, a dense model
is used instead. Embeddings are stored as float32 blobs in SQLite.
"""

from __future__ import annotations

import hashlib
import os
import re

import numpy as np

DIM = 512
TOKEN_RE = re.compile(r"[a-z0-9]+")


def _normalise_tokens(text: str) -> list[str]:
    tokens = []
    for token in TOKEN_RE.findall((text or "").lower()):
        if len(token) <= 1:
            continue
        if len(token) > 4 and token.endswith("s") and not token.endswith("ss"):
            token = token[:-1]
        tokens.append(token)
    return tokens


class HashingEmbedder:
    """Signed feature hashing over words + bigrams.

    Not a neural model, but deterministic, fast, dependency-free and good
    enough for clause-level retrieval when fused with BM25.
    """

    name = "hashing-512"
    dim = DIM

    def embed(self, text: str) -> np.ndarray:
        vec = np.zeros(self.dim, dtype=np.float32)
        tokens = _normalise_tokens(text)
        features: list[tuple[str, float]] = [(t, 1.0) for t in tokens]
        features += [(a + "_" + b, 0.6) for a, b in zip(tokens, tokens[1:])]
        for feature, weight in features:
            digest = hashlib.blake2b(feature.encode("utf-8"), digest_size=8).digest()
            value = int.from_bytes(digest, "little")
            idx = value % self.dim
            sign = 1.0 if (value >> 40) & 1 else -1.0
            vec[idx] += sign * weight
        norm = float(np.linalg.norm(vec))
        if norm > 0:
            vec /= norm
        return vec

    def embed_many(self, texts: list[str]) -> list[np.ndarray]:
        return [self.embed(t) for t in texts]


class SentenceTransformerEmbedder:
    name = "sentence-transformers"

    def __init__(self, model_name: str = "all-MiniLM-L6-v2"):
        from sentence_transformers import SentenceTransformer  # optional dependency

        self.model = SentenceTransformer(model_name)
        self.dim = int(self.model.get_sentence_embedding_dimension())
        self.name = f"sentence-transformers:{model_name}"

    def embed(self, text: str) -> np.ndarray:
        vec = self.model.encode([text or ""], normalize_embeddings=True)[0]
        return np.asarray(vec, dtype=np.float32)

    def embed_many(self, texts: list[str]) -> list[np.ndarray]:
        arr = self.model.encode(texts, normalize_embeddings=True)
        return [np.asarray(v, dtype=np.float32) for v in arr]


_EMBEDDER = None


def get_embedder():
    global _EMBEDDER
    if _EMBEDDER is None:
        backend = os.environ.get("NIYAMAI_EMBEDDER", "hashing").lower()
        if backend.startswith("sentence"):
            try:
                _EMBEDDER = SentenceTransformerEmbedder(
                    os.environ.get("NIYAMAI_EMBEDDING_MODEL", "all-MiniLM-L6-v2"))
            except Exception:
                _EMBEDDER = HashingEmbedder()
        else:
            _EMBEDDER = HashingEmbedder()
    return _EMBEDDER


def to_blob(vec: np.ndarray) -> bytes:
    return np.asarray(vec, dtype=np.float32).tobytes()


def from_blob(blob: bytes | None) -> np.ndarray | None:
    if not blob:
        return None
    return np.frombuffer(blob, dtype=np.float32)
