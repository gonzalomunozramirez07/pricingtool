"""Simple character-based chunker with overlap. ~800 tokens ≈ 3200 chars."""
from __future__ import annotations


def chunk_text(text: str, target_chars: int = 3200, overlap_chars: int = 480) -> list[str]:
    text = (text or "").strip()
    if not text:
        return []
    if len(text) <= target_chars:
        return [text]
    chunks: list[str] = []
    start = 0
    n = len(text)
    while start < n:
        end = min(start + target_chars, n)
        # Prefer breaking at a paragraph boundary near the end of the window.
        if end < n:
            break_at = text.rfind("\n\n", start, end)
            if break_at == -1 or break_at < start + int(target_chars * 0.5):
                break_at = text.rfind(". ", start, end)
            if break_at == -1 or break_at < start + int(target_chars * 0.5):
                break_at = end
            else:
                break_at += 1
            end = break_at
        chunks.append(text[start:end].strip())
        if end >= n:
            break
        start = max(end - overlap_chars, start + 1)
    return [c for c in chunks if c]
