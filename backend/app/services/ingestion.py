"""End-to-end ingestion: parse → chunk → embed → store."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

from sqlalchemy.orm import Session

from ..models import Document, DocumentChunk, Project, TextNote
from . import vectorstore
from .chunker import chunk_text
from .parsers import parse_file


def ingest_document(db: Session, project: Project, doc: Document) -> int:
    """Parse, chunk, and embed a single document. Returns #chunks produced."""
    try:
        text = parse_file(doc.storage_path, doc.mime_type)
    except Exception as e:
        doc.parse_status = "failed"
        doc.error_text = str(e)[:500] if hasattr(doc, "error_text") else doc.error_text
        db.commit()
        return 0

    chunks = chunk_text(text)
    chunk_rows: list[DocumentChunk] = []
    for i, ch in enumerate(chunks):
        row = DocumentChunk(
            document_id=doc.id,
            chunk_index=i,
            text=ch,
            token_count=len(ch) // 4,
            vector_id="",
        )
        db.add(row)
        chunk_rows.append(row)
    db.flush()

    vs_items = [{
        "id": f"doc{doc.id}_ch{r.chunk_index}",
        "text": r.text,
        "metadata": {
            "project_id": project.id,
            "document_id": doc.id,
            "chunk_index": r.chunk_index,
            "filename": doc.filename,
        },
    } for r in chunk_rows]
    vector_ids = vectorstore.add_chunks(project.id, vs_items)
    for r, vid in zip(chunk_rows, vector_ids):
        r.vector_id = vid

    doc.parse_status = "parsed"
    doc.parsed_at = datetime.utcnow()
    db.commit()
    return len(chunk_rows)


def ingest_note(db: Session, project: Project, note: TextNote) -> int:
    """Treat a pasted note like a document for retrieval purposes."""
    chunks = chunk_text(note.content)
    vs_items = [{
        "id": f"note{note.id}_ch{i}",
        "text": ch,
        "metadata": {
            "project_id": project.id,
            "note_id": note.id,
            "chunk_index": i,
            "filename": f"note_{note.id}",
        },
    } for i, ch in enumerate(chunks)]
    vectorstore.add_chunks(project.id, vs_items)
    return len(chunks)


def project_upload_dir(upload_root: str, project_id: int) -> Path:
    p = Path(upload_root) / f"project_{project_id}"
    p.mkdir(parents=True, exist_ok=True)
    return p
