"""Excel workbook generator — five standardized tabs.

Matches the design in DESIGN.md §10. Uses openpyxl formulas where useful so
CPA reviewers can tweak a cost in-cell and see downstream impact.
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

from openpyxl import Workbook
from openpyxl.chart import BarChart, Reference
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from ..config import get_settings
from .objectives import objective_by_id

HEADER_FILL = PatternFill("solid", fgColor="1F3A5F")
HEADER_FONT = Font(bold=True, color="FFFFFF")
SUBHEADER_FILL = PatternFill("solid", fgColor="DCE6F1")
WARN_FILL = PatternFill("solid", fgColor="FFF2CC")
CRIT_FILL = PatternFill("solid", fgColor="F8CBAD")


def generate_workbook(
    *,
    business_name: str,
    project_name: str,
    version: int,
    run_output: dict[str, Any],
    data_points: list[dict[str, Any]],
    summary_markdown: str,
) -> str:
    wb = Workbook()
    _tab_executive(wb.active, business_name, project_name, version, run_output, summary_markdown)
    _tab_inputs(wb.create_sheet("Business Inputs"), data_points)
    _tab_assumptions(wb.create_sheet("Assumptions"), run_output)
    _tab_recommendations(wb.create_sheet("Pricing Recommendations"), run_output)
    _tab_scenarios(wb.create_sheet("Scenario Analysis"), run_output)

    out_dir = Path(get_settings().export_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.utcnow().strftime("%Y%m%d")
    safe_biz = _safe(business_name)
    safe_proj = _safe(project_name)
    path = out_dir / f"PricingIQ_{safe_biz}_{safe_proj}_v{version}_{stamp}.xlsx"
    wb.save(path)
    return str(path)


def _safe(s: str) -> str:
    return "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in s)[:60] or "project"


def _style_header(ws, row: int, values: list[str]):
    for col, val in enumerate(values, 1):
        cell = ws.cell(row=row, column=col, value=val)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="left", vertical="center")


def _autosize(ws, widths: list[int]):
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w


# --- Tab 1: Executive Summary ---
def _tab_executive(ws, biz: str, project: str, version: int, output: dict, summary_md: str):
    ws.title = "Executive Summary"
    ws["A1"] = "PricingIQ — Executive Summary"
    ws["A1"].font = Font(bold=True, size=16)
    ws.merge_cells("A1:F1")

    obj = objective_by_id(output.get("objective", "")) or {"label": output.get("objective", ""), "description": ""}
    ws["A3"] = "Business"
    ws["B3"] = biz
    ws["A4"] = "Project"
    ws["B4"] = project
    ws["A5"] = "Run version"
    ws["B5"] = version
    ws["A6"] = "Generated"
    ws["B6"] = datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC")
    ws["A7"] = "Pricing objective"
    ws["B7"] = obj["label"]
    ws["C7"] = obj["description"]
    for r in range(3, 8):
        ws[f"A{r}"].font = Font(bold=True)

    ws["A9"] = "Key findings"
    ws["A9"].font = Font(bold=True, size=12)
    ws["A9"].fill = SUBHEADER_FILL
    findings = _top_findings(output, summary_md)
    for i, line in enumerate(findings, start=10):
        ws.cell(row=i, column=1, value="• " + line).alignment = Alignment(wrap_text=True, vertical="top")
        ws.merge_cells(start_row=i, start_column=1, end_row=i, end_column=6)

    start = 10 + len(findings) + 1
    ws.cell(row=start, column=1, value="Recommended pricing ranges").font = Font(bold=True, size=12)
    ws.cell(row=start, column=1).fill = SUBHEADER_FILL
    _style_header(ws, start + 1, ["Item", "Type", "Unit", "Conservative", "Target", "Premium"])
    row = start + 2
    for rec in output.get("recommendations", []):
        ws.cell(row=row, column=1, value=rec["item_name"])
        ws.cell(row=row, column=2, value=rec["item_type"])
        ws.cell(row=row, column=3, value=rec["unit"])
        ws.cell(row=row, column=4, value=rec["conservative_price"]).number_format = "$#,##0.00"
        ws.cell(row=row, column=5, value=rec["target_price"]).number_format = "$#,##0.00"
        ws.cell(row=row, column=6, value=rec["premium_price"]).number_format = "$#,##0.00"
        row += 1

    row += 1
    ws.cell(row=row, column=1, value="Top assumptions").font = Font(bold=True, size=12)
    ws.cell(row=row, column=1).fill = SUBHEADER_FILL
    for a in (output.get("assumptions") or [])[:3]:
        row += 1
        ws.cell(row=row, column=1, value="• " + a.get("text", "")).alignment = Alignment(wrap_text=True)
        ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=6)

    row += 2
    ws.cell(row=row, column=1, value="Warnings & data gaps").font = Font(bold=True, size=12)
    ws.cell(row=row, column=1).fill = SUBHEADER_FILL
    for w in (output.get("warnings") or [])[:3]:
        row += 1
        c = ws.cell(row=row, column=1, value="• " + w.get("text", ""))
        c.alignment = Alignment(wrap_text=True)
        c.fill = WARN_FILL if w.get("severity") != "critical" else CRIT_FILL
        ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=6)

    _autosize(ws, [22, 22, 12, 16, 16, 16])


def _top_findings(output: dict, summary_md: str) -> list[str]:
    recs = output.get("recommendations", [])
    findings = []
    if recs:
        top = recs[0]
        findings.append(
            f"Target price for '{top['item_name']}': "
            f"${top['target_price']:.2f} ({top['expected_margin_pct']}% margin)."
        )
    sc = output.get("scenarios", [])
    target = next((s for s in sc if s["scenario"] == "Target"), None)
    if target:
        findings.append(
            f"Target-scenario blended revenue: ${target['blended_revenue']:.0f} "
            f"at {target['blended_margin_pct']}% margin."
        )
    findings.append(f"Objective: {objective_by_id(output.get('objective', '')) or {'label': output.get('objective', '')}}.")
    return findings[:5]


# --- Tab 2: Business Inputs ---
def _tab_inputs(ws, data_points: list[dict]):
    _style_header(ws, 1, ["Category", "Key", "Value", "Unit", "Source", "Confidence"])
    by_cat: dict[str, list[dict]] = {}
    for dp in data_points:
        by_cat.setdefault(dp.get("category", "other"), []).append(dp)
    row = 2
    for cat in sorted(by_cat):
        for dp in by_cat[cat]:
            ws.cell(row=row, column=1, value=cat)
            ws.cell(row=row, column=2, value=dp.get("key", ""))
            val = dp.get("value_number") if dp.get("value_number") is not None else dp.get("value_text", "")
            ws.cell(row=row, column=3, value=val)
            ws.cell(row=row, column=4, value=dp.get("unit", ""))
            ws.cell(row=row, column=5, value=f"{dp.get('source_type','')} {dp.get('source_ref','')}".strip())
            c = ws.cell(row=row, column=6, value=round(float(dp.get("confidence", 0.5)), 2))
            if c.value < 0.6:
                for col in range(1, 7):
                    ws.cell(row=row, column=col).fill = WARN_FILL
            row += 1
    if row == 2:
        ws.cell(row=2, column=1, value="(no inputs extracted — add documents or notes and regenerate)")
    _autosize(ws, [16, 30, 16, 12, 28, 12])


# --- Tab 3: Assumptions ---
def _tab_assumptions(ws, output: dict):
    _style_header(ws, 1, ["Category", "Assumption", "Rationale / Source", "Confidence", "Impact if wrong"])
    row = 2
    for a in output.get("assumptions", []) or []:
        ws.cell(row=row, column=1, value=a.get("category", ""))
        ws.cell(row=row, column=2, value=a.get("text", "")).alignment = Alignment(wrap_text=True)
        ws.cell(row=row, column=3, value=a.get("rationale", "")).alignment = Alignment(wrap_text=True)
        ws.cell(row=row, column=4, value=round(float(a.get("confidence", 0.5)), 2))
        ws.cell(row=row, column=5, value=a.get("impact", "Medium"))
        row += 1
    if row == 2:
        ws.cell(row=2, column=1, value="(no assumptions required — inputs were complete)")
    _autosize(ws, [14, 50, 50, 12, 16])


# --- Tab 4: Pricing Recommendations ---
def _tab_recommendations(ws, output: dict):
    _style_header(ws, 1, [
        "Item", "Type", "Unit", "Unit cost",
        "Conservative", "Target", "Premium",
        "Expected margin %", "Strategy notes",
    ])
    row = 2
    # The engine does not return unit_cost back, so we leave a placeholder column
    # where the reviewer can enter it; margin formula uses it if set.
    for rec in output.get("recommendations", []):
        ws.cell(row=row, column=1, value=rec["item_name"])
        ws.cell(row=row, column=2, value=rec["item_type"])
        ws.cell(row=row, column=3, value=rec["unit"])
        ws.cell(row=row, column=4, value=None)  # reviewer fills
        ws.cell(row=row, column=5, value=rec["conservative_price"]).number_format = "$#,##0.00"
        ws.cell(row=row, column=6, value=rec["target_price"]).number_format = "$#,##0.00"
        ws.cell(row=row, column=7, value=rec["premium_price"]).number_format = "$#,##0.00"
        # Margin formula: if unit cost entered, show live margin; else show engine's margin.
        ws.cell(row=row, column=8,
                value=f'=IF(D{row}>0,(F{row}-D{row})/F{row},{rec["expected_margin_pct"]/100})'
                ).number_format = "0.0%"
        ws.cell(row=row, column=9, value=rec.get("notes", "")).alignment = Alignment(wrap_text=True)
        row += 1
    _autosize(ws, [26, 12, 10, 12, 14, 14, 14, 16, 60])


# --- Tab 5: Scenario Analysis ---
def _tab_scenarios(ws, output: dict):
    _style_header(ws, 1, ["Scenario", "Blended revenue", "Blended margin %", "Volume assumption", "Revenue Δ vs. current"])
    row = 2
    scenarios = output.get("scenarios", [])
    for sc in scenarios:
        ws.cell(row=row, column=1, value=sc["scenario"])
        ws.cell(row=row, column=2, value=sc["blended_revenue"]).number_format = "$#,##0"
        ws.cell(row=row, column=3, value=sc["blended_margin_pct"]).number_format = "0.0"
        ws.cell(row=row, column=4, value=sc["volume_assumption"])
        ws.cell(row=row, column=5, value=sc.get("revenue_delta_vs_current", 0.0)).number_format = "$#,##0"
        row += 1

    if scenarios:
        chart = BarChart()
        chart.type = "col"
        chart.style = 11
        chart.title = "Blended revenue by scenario"
        chart.y_axis.title = "Revenue"
        chart.x_axis.title = "Scenario"
        data = Reference(ws, min_col=2, min_row=1, max_row=1 + len(scenarios), max_col=2)
        cats = Reference(ws, min_col=1, min_row=2, max_row=1 + len(scenarios))
        chart.add_data(data, titles_from_data=True)
        chart.set_categories(cats)
        ws.add_chart(chart, "G2")
    _autosize(ws, [16, 20, 18, 20, 24])
