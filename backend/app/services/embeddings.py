"""Embedding provider abstraction.

The prototype defaults to `mock`, a deterministic hash-based embedding so
the pipeline runs end-to-end without any paid API key. Swap the provider
via EMBEDDING_PROVIDER to use real embeddings in production.
"""
from __future__ import annotations

import hashlib
import math
from typing import Sequence

from ..config import get_settings

EMBED_DIM = 256


def embed(texts: Sequence[str]) -> list[list[float]]:
    provider = get_settings().embedding_provider.lower()
    if provider == "voyage":
        return _embed_voyage(list(texts))
    if provider == "openai":
        return _embed_openai(list(texts))
    return [_mock_embed(t) for t in texts]


def _mock_embed(text: str) -> list[float]:
    """Deterministic hashed bag-of-words embedding. Good enough for a demo."""
    vec = [0.0] * EMBED_DIM
    for token in (text or "").lower().split():
        h = int(hashlib.md5(token.encode()).hexdigest(), 16)
        idx = h % EMBED_DIM
        vec[idx] += 1.0
    # L2 normalize
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


def _embed_voyage(texts: list[str]) -> list[list[float]]:
    import httpx
    s = get_settings()
    r = httpx.post(
        "https://api.voyageai.com/v1/embeddings",
        headers={"Authorization": f"Bearer {s.voyage_api_key}"},
        json={"input": texts, "model": "voyage-3"},
        timeout=60.0,
    )
    r.raise_for_status()
    return [item["embedding"] for item in r.json()["data"]]


def _embed_openai(texts: list[str]) -> list[list[float]]:
    import httpx
    s = get_settings()
    r = httpx.post(
        "https://api.openai.com/v1/embeddings",
        headers={"Authorization": f"Bearer {s.openai_api_key}"},
        json={"input": texts, "model": "text-embedding-3-small"},
        timeout=60.0,
    )
    r.raise_for_status()
    return [item["embedding"] for item in r.json()["data"]]
