"""Pricing objective library. Keep descriptions user-facing and concise."""
from __future__ import annotations

OBJECTIVES: list[dict] = [
    {
        "id": "profit_margin",
        "label": "Profit margin optimization",
        "description": "Maximize margin on every unit. Use when you have pricing power, strong differentiation, or rising costs you need to pass through.",
    },
    {
        "id": "competitive",
        "label": "Competitive pricing",
        "description": "Price at, above, or below market benchmarks. Use when the market is crowded and buyers compare directly.",
    },
    {
        "id": "market_share",
        "label": "Market share growth",
        "description": "Price aggressively to win volume. Use when you have room on unit economics and an acquisition goal over the next 2–4 quarters.",
    },
    {
        "id": "recurring",
        "label": "Recurring revenue optimization",
        "description": "Maximize LTV across a subscription or retainer base. Use when churn and ARPU are the real levers.",
    },
    {
        "id": "break_even_plus",
        "label": "Break-even plus target margin",
        "description": "Cover fixed + variable cost at expected volume, then add a target margin. Use for new products or uncertain demand.",
    },
    {
        "id": "value_based",
        "label": "Value-based pricing",
        "description": "Price against the value delivered to the customer. Use when you can quantify ROI or willingness-to-pay by segment.",
    },
    {
        "id": "other",
        "label": "Other / custom blend",
        "description": "Hybrid of the above. Use when the business has constraints that don't fit a single objective.",
    },
]

OBJECTIVE_IDS = {o["id"] for o in OBJECTIVES}


def objective_by_id(oid: str) -> dict | None:
    for o in OBJECTIVES:
        if o["id"] == oid:
            return o
    return None
