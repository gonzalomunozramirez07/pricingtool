"""Orchestrates an end-to-end pricing run.

1. Re-run extraction over the current corpus.
2. Collapse extracted + user-provided data into PricingInputs.
3. Call the deterministic pricing engine.
4. Ask Claude for a plain-English summary (no numeric invention).
5. Generate the Excel workbook.
6. Persist the PricingRun.
"""
from __future__ import annotations

import json
from typing import Any

from sqlalchemy.orm import Session

from ..models import ExtractedDataPoint, PricingRun, Project, Workspace
from .excel_generator import generate_workbook
from .extraction import run_extraction
from .llm import call_claude_text
from .objectives import objective_by_id
from .pricing_engine import inputs_from_data_points, run_pricing

SUMMARY_SYSTEM = """You are a CPA-firm pricing analyst. Write for a small-business owner.
Rules:
- Do NOT change or invent any numbers. Only use the numbers given to you.
- Reference the chosen pricing objective by name.
- Call out the top 3 assumptions and top 3 data gaps (if any).
- 150–250 words. Use short paragraphs and 2–3 bullets. No headings."""


def run_pricing_for_project(db: Session, project: Project, objective: str, created_by_user_id: int) -> PricingRun:
    # 1. Extraction (idempotent — won't duplicate keys)
    run_extraction(db, project)

    dps = [
        {
            "category": d.category, "key": d.key, "value_text": d.value_text,
            "value_number": d.value_number, "unit": d.unit, "confidence": d.confidence,
            "source_type": d.source_type, "source_ref": d.source_ref,
        }
        for d in db.query(ExtractedDataPoint).filter_by(project_id=project.id).all()
    ]

    # 2. Collapse to engine inputs
    inputs = inputs_from_data_points(objective, dps)

    # 3. Deterministic pricing
    output = run_pricing(inputs)

    # 4. AI summary (text only, no arithmetic)
    summary_user = _summary_prompt(project, objective, output, dps)
    summary = call_claude_text(SUMMARY_SYSTEM, summary_user)
    output["summary_markdown"] = summary

    # 5. Excel
    ws = db.get(Workspace, project.workspace_id)
    biz = ws.business_name if ws else "business"
    version = _next_version(db, project.id)
    excel_path = generate_workbook(
        business_name=biz,
        project_name=project.name,
        version=version,
        run_output=output,
        data_points=dps,
        summary_markdown=summary,
    )

    # 6. Persist
    run = PricingRun(
        project_id=project.id,
        version_number=version,
        pricing_objective=objective,
        inputs_snapshot_json={"data_points": dps, "engine_inputs": _inputs_to_dict(inputs)},
        output_json=output,
        excel_path=excel_path,
        summary_markdown=summary,
        status="succeeded",
        created_by_user_id=created_by_user_id,
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    return run


def _next_version(db: Session, project_id: int) -> int:
    existing = db.query(PricingRun).filter_by(project_id=project_id).count()
    return existing + 1


def _inputs_to_dict(inp) -> dict[str, Any]:
    return {
        "objective": inp.objective,
        "items": [vars(i) for i in inp.items],
        "target_margin": inp.target_margin,
        "min_margin": inp.min_margin,
        "positioning": inp.positioning,
        "fixed_costs": inp.fixed_costs,
        "churn_monthly": inp.churn_monthly,
        "arpu": inp.arpu,
    }


def _summary_prompt(project, objective: str, output: dict, dps: list[dict]) -> str:
    obj = objective_by_id(objective) or {"label": objective, "description": ""}
    return (
        f"Project: {project.name}\n"
        f"Pricing objective: {obj['label']} — {obj['description']}\n\n"
        f"Deterministic engine output (DO NOT change numbers):\n"
        f"{json.dumps({k: output.get(k) for k in ('recommendations', 'scenarios')}, indent=2)}\n\n"
        f"Assumptions: {json.dumps(output.get('assumptions', []))}\n"
        f"Warnings: {json.dumps(output.get('warnings', []))}\n"
        f"Data points on file (n={len(dps)}).\n\n"
        "Write the summary."
    )
