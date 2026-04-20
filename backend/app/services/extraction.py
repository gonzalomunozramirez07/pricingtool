"""Category-specific retrieval + Claude extraction into structured data points."""
from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from ..models import ExtractedDataPoint, Project, TextNote
from . import vectorstore
from .llm import call_claude_json

CATEGORY_QUERIES: dict[str, str] = {
    "cost": "cost of goods sold COGS unit cost hourly labor cost overhead materials cost",
    "margin": "gross margin net margin profit margin contribution margin",
    "competitor": "competitor pricing benchmark market rate comparable price",
    "segment": "customer segment target customer persona willingness to pay",
    "recurring": "subscription MRR ARR retainer monthly recurring revenue churn",
    "constraint": "pricing floor ceiling regulatory contract minimum maximum constraint",
    "service": "service offering deliverable scope package tier",
    "product": "product SKU unit of sale product line",
    "market": "market size industry trend positioning TAM SAM",
}

EXTRACTION_SYSTEM = """You are a senior pricing analyst helping extract structured data from
small-business documents. You are precise and conservative. If a value is ambiguous,
you return a lower confidence score. Never invent numbers that are not in the source.

For each finding, return a single data point with:
- category: one of cost, margin, competitor, segment, recurring, constraint, service, product, market
- key: short snake_case label (e.g. hourly_labor_cost, competitor_price_basic_plan)
- value_text: exact value as a string
- value_number: numeric value if applicable, else null
- unit: e.g. USD, USD/hr, USD/mo, %, units
- confidence: float 0..1 (0.3 guess, 0.6 plausible, 0.85 clearly stated)
- source_ref: a short quote from the source text
- rationale: one sentence explaining why this is the right category/value"""

SCHEMA_HINT = """{
  "data_points": [
    {"category": "...", "key": "...", "value_text": "...", "value_number": 0,
     "unit": "...", "confidence": 0.0, "source_ref": "...", "rationale": "..."}
  ]
}"""


def run_extraction(db: Session, project: Project) -> list[ExtractedDataPoint]:
    """Run retrieval + extraction over the project's ingested corpus and notes.

    Returns the list of newly-created ExtractedDataPoint rows (existing points
    are left alone so CPA edits are not overwritten).
    """
    notes = db.query(TextNote).filter_by(project_id=project.id).all()
    notes_blob = "\n\n".join(n.content for n in notes if n.content.strip())

    created: list[ExtractedDataPoint] = []
    seen_keys: set[tuple[str, str]] = {
        (p.category, p.key)
        for p in db.query(ExtractedDataPoint).filter_by(project_id=project.id).all()
    }

    for category, query in CATEGORY_QUERIES.items():
        hits = vectorstore.query(project.id, query, k=6)
        retrieved = "\n\n".join(
            f"[{h['metadata'].get('filename', 'note')}:{h['metadata'].get('chunk_index', '?')}]\n{h['text']}"
            for h in hits
        )
        user_prompt = f"""Pricing category focus: {category}

Retrieved context:
{retrieved or '(no retrieved context)'}

Additional pasted notes:
{notes_blob or '(none)'}

Extract ONLY data points relevant to the "{category}" category. If nothing
relevant is in the source, return an empty list.
"""
        result = call_claude_json(EXTRACTION_SYSTEM, user_prompt, SCHEMA_HINT)
        for dp in result.get("data_points", []) or []:
            cat = dp.get("category", category)
            key = (dp.get("key") or "").strip()
            if not key:
                continue
            if (cat, key) in seen_keys:
                continue
            seen_keys.add((cat, key))
            row = ExtractedDataPoint(
                project_id=project.id,
                category=cat,
                key=key,
                value_text=str(dp.get("value_text") or ""),
                value_number=_to_float(dp.get("value_number")),
                unit=str(dp.get("unit") or ""),
                confidence=float(dp.get("confidence") or 0.5),
                source_type="document" if hits else "note",
                source_ref=str(dp.get("source_ref") or "")[:500],
                needs_review=float(dp.get("confidence") or 0.5) < 0.6,
                rationale=str(dp.get("rationale") or "")[:1000],
            )
            db.add(row)
            created.append(row)
    db.commit()
    return created


def _to_float(v: Any) -> float | None:
    if v is None:
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None
