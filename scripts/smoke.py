"""Smoke test: exercise the pricing engine + Excel generator with no UI."""
from __future__ import annotations

import sys
from pathlib import Path

# Let this script run from the repo root without installing the package.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.app.services.excel_generator import generate_workbook
from backend.app.services.pricing_engine import (
    Item,
    PricingInputs,
    inputs_from_data_points,
    run_pricing,
)


def main() -> None:
    # Hand-made data points that look like what extraction would yield.
    data_points = [
        {"category": "cost", "key": "hourly_labor_cost", "value_text": "42",
         "value_number": 42.0, "unit": "USD/hr", "confidence": 0.85,
         "source_type": "note", "source_ref": "pasted notes"},
        {"category": "margin", "key": "current_margin", "value_text": "35",
         "value_number": 35.0, "unit": "%", "confidence": 0.7,
         "source_type": "document", "source_ref": "p&l.pdf p3"},
        {"category": "competitor", "key": "competitor_median", "value_text": "120",
         "value_number": 120.0, "unit": "USD", "confidence": 0.6,
         "source_type": "document", "source_ref": "benchmark.xlsx"},
        {"category": "service", "key": "tax_prep_basic", "value_text": "95",
         "value_number": 95.0, "unit": "USD", "confidence": 0.8,
         "source_type": "document", "source_ref": "services.docx"},
        {"category": "service", "key": "bookkeeping_monthly", "value_text": "350",
         "value_number": 350.0, "unit": "USD/mo", "confidence": 0.75,
         "source_type": "document", "source_ref": "services.docx"},
    ]

    inputs = inputs_from_data_points("profit_margin", data_points)
    # Inject some competitor/WTP context for the two items
    for it in inputs.items:
        it.competitor_median = 120.0
        it.expected_volume = 50.0
    output = run_pricing(inputs)

    excel = generate_workbook(
        business_name="Acme Advisors LLC",
        project_name="Q2 repricing",
        version=1,
        run_output=output,
        data_points=data_points,
        summary_markdown="Smoke-test summary: this is deterministic output.",
    )
    print("Wrote:", excel)
    for rec in output["recommendations"]:
        print(f"  {rec['item_name']}: ${rec['conservative_price']} / ${rec['target_price']} / ${rec['premium_price']}"
              f"  ({rec['expected_margin_pct']}%)")


if __name__ == "__main__":
    main()
