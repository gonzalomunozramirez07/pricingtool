"""Thin vector store wrapper. Uses Chroma when available, else a JSON-backed fallback.

The fallback keeps the prototype runnable on minimal environments. Both
implementations expose the same `add` and `query` surface keyed by a
per-project collection name.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..config import get_settings
from .embeddings import embed

_client = None


def _collection_name(project_id: int) -> str:
    return f"project_{project_id}"


def _get_chroma():
    global _client
    if _client is not None:
        return _client
    try:
        import chromadb
        _client = chromadb.PersistentClient(path=get_settings().chroma_dir)
        return _client
    except Exception:
        return None


def add_chunks(project_id: int, chunks: list[dict[str, Any]]) -> list[str]:
    """chunks: [{id, text, metadata}]. Returns list of vector ids."""
    if not chunks:
        return []
    texts = [c["text"] for c in chunks]
    ids = [str(c["id"]) for c in chunks]
    metadatas = [c.get("metadata", {}) for c in chunks]
    vectors = embed(texts)

    client = _get_chroma()
    if client is not None:
        col = client.get_or_create_collection(_collection_name(project_id))
        col.upsert(ids=ids, documents=texts, embeddings=vectors, metadatas=metadatas)
        return ids

    # JSON fallback
    return _fallback_add(project_id, ids, texts, vectors, metadatas)


def query(project_id: int, query_text: str, k: int = 8) -> list[dict[str, Any]]:
    q_vec = embed([query_text])[0]
    client = _get_chroma()
    if client is not None:
        try:
            col = client.get_collection(_collection_name(project_id))
        except Exception:
            return []
        res = col.query(query_embeddings=[q_vec], n_results=k)
        hits = []
        for i in range(len(res.get("ids", [[]])[0])):
            hits.append({
                "id": res["ids"][0][i],
                "text": res["documents"][0][i],
                "metadata": (res.get("metadatas") or [[{}]])[0][i] or {},
                "distance": (res.get("distances") or [[0.0]])[0][i],
            })
        return hits
    return _fallback_query(project_id, q_vec, k)


# ---------- fallback store ----------

def _fallback_path(project_id: int) -> Path:
    return Path(get_settings().chroma_dir) / f"fallback_project_{project_id}.json"


def _fallback_add(project_id, ids, texts, vectors, metadatas):
    p = _fallback_path(project_id)
    data = json.loads(p.read_text()) if p.exists() else {"items": []}
    by_id = {item["id"]: item for item in data["items"]}
    for i, id_ in enumerate(ids):
        by_id[id_] = {"id": id_, "text": texts[i], "vector": vectors[i], "metadata": metadatas[i]}
    data["items"] = list(by_id.values())
    p.write_text(json.dumps(data))
    return ids


def _fallback_query(project_id, q_vec, k):
    p = _fallback_path(project_id)
    if not p.exists():
        return []
    data = json.loads(p.read_text())
    scored = []
    for item in data["items"]:
        v = item["vector"]
        score = sum(a * b for a, b in zip(q_vec, v))  # cosine (vectors are normalized)
        scored.append((score, item))
    scored.sort(key=lambda x: x[0], reverse=True)
    out = []
    for score, item in scored[:k]:
        out.append({
            "id": item["id"],
            "text": item["text"],
            "metadata": item.get("metadata", {}),
            "distance": 1.0 - score,
        })
    return out
