"""Deterministic pricing engine. Pure Python, no LLM calls.

Consumes a normalized dict of inputs (derived from extracted data points +
structured user inputs) and the chosen objective; produces a structured
PricingOutput that the Excel generator and summary writer consume.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class Item:
    name: str
    item_type: str = "service"  # service | product | package | segment
    unit: str = "unit"
    unit_cost: float = 0.0
    current_price: float | None = None
    expected_volume: float | None = None
    competitor_median: float | None = None
    willingness_to_pay: float | None = None


@dataclass
class PricingInputs:
    objective: str
    items: list[Item] = field(default_factory=list)
    fixed_costs: float = 0.0
    min_margin: float = 0.15           # absolute floor
    target_margin: float = 0.40        # used by several strategies
    positioning: str = "parity"        # budget | parity | premium
    churn_monthly: float | None = None
    arpu: float | None = None
    elasticity: float = 1.0            # placeholder for value-based grids
    warnings: list[str] = field(default_factory=list)
    assumptions: list[dict] = field(default_factory=list)


def run_pricing(inputs: PricingInputs) -> dict[str, Any]:
    if not inputs.items:
        # Manufacture a single generic item from available data so we never
        # hand the user an empty output.
        inputs.items.append(Item(name="Core offering"))
        inputs.warnings.append(
            "No itemized products or services were found. Output uses a single 'Core offering' placeholder."
        )

    recs: list[dict[str, Any]] = []
    for it in inputs.items:
        triple = _price_for_item(inputs, it)
        notes = _strategy_notes(inputs.objective, it, triple)
        recs.append({
            "item_name": it.name,
            "item_type": it.item_type,
            "unit": it.unit,
            "conservative_price": round(triple[0], 2),
            "target_price": round(triple[1], 2),
            "premium_price": round(triple[2], 2),
            "expected_margin_pct": _margin_pct(triple[1], it.unit_cost),
            "notes": notes,
        })

    scenarios = _scenario_summary(recs, inputs.items)

    return {
        "objective": inputs.objective,
        "recommendations": recs,
        "scenarios": scenarios,
        "assumptions": inputs.assumptions,
        "warnings": [{"severity": "warn", "text": w} for w in inputs.warnings],
    }


# --------- strategies ---------

def _price_for_item(inputs: PricingInputs, it: Item) -> tuple[float, float, float]:
    o = inputs.objective
    if o == "profit_margin":
        return _profit_margin(inputs, it)
    if o == "competitive":
        return _competitive(inputs, it)
    if o == "market_share":
        return _market_share(inputs, it)
    if o == "recurring":
        return _recurring(inputs, it)
    if o == "break_even_plus":
        return _break_even_plus(inputs, it)
    if o == "value_based":
        return _value_based(inputs, it)
    # "other" / fallback: blend of competitive + profit_margin
    a = _competitive(inputs, it)
    b = _profit_margin(inputs, it)
    return tuple((x + y) / 2 for x, y in zip(a, b))  # type: ignore


def _profit_margin(inputs: PricingInputs, it: Item) -> tuple[float, float, float]:
    cost = max(it.unit_cost, 0.01)
    target = cost / max(1e-6, 1 - inputs.target_margin)
    conservative = cost / max(1e-6, 1 - max(inputs.target_margin - 0.10, inputs.min_margin))
    premium = cost / max(1e-6, 1 - min(inputs.target_margin + 0.10, 0.80))
    return _enforce_floor(inputs, it, (conservative, target, premium))


def _competitive(inputs: PricingInputs, it: Item) -> tuple[float, float, float]:
    median = it.competitor_median or max(it.unit_cost * (1 + inputs.target_margin), 10.0)
    pos = {"budget": 0.85, "parity": 1.00, "premium": 1.15}.get(inputs.positioning, 1.00)
    target = median * pos
    return _enforce_floor(inputs, it, (target * 0.92, target, target * 1.10))


def _market_share(inputs: PricingInputs, it: Item) -> tuple[float, float, float]:
    median = it.competitor_median or max(it.unit_cost * (1 + inputs.target_margin), 10.0)
    target = median * 0.85
    return _enforce_floor(inputs, it, (target * 0.90, target, target * 1.05))


def _recurring(inputs: PricingInputs, it: Item) -> tuple[float, float, float]:
    arpu = inputs.arpu or max(it.current_price or (it.unit_cost * 2.5), 20.0)
    # Small grid: LTV = arpu / churn_monthly; pick peak-LTV ARPU tier.
    churn = inputs.churn_monthly or 0.05
    grid = [arpu * m for m in (0.85, 1.00, 1.15, 1.30)]
    ltv = [(p / max(churn, 0.005), p) for p in grid]
    ltv.sort(reverse=True)
    target = ltv[0][1]
    return _enforce_floor(inputs, it, (target * 0.9, target, target * 1.15))


def _break_even_plus(inputs: PricingInputs, it: Item) -> tuple[float, float, float]:
    volume = it.expected_volume or 100.0
    per_unit_fixed = inputs.fixed_costs / max(volume, 1.0)
    base = per_unit_fixed + it.unit_cost
    target = base * (1 + inputs.target_margin)
    return _enforce_floor(inputs, it, (base * 1.05, target, target * 1.15))


def _value_based(inputs: PricingInputs, it: Item) -> tuple[float, float, float]:
    wtp = it.willingness_to_pay or (it.competitor_median or it.unit_cost * 3.0)
    floor = it.unit_cost * (1 + inputs.min_margin)
    target = max(floor, min(wtp * 0.85, wtp))
    return _enforce_floor(inputs, it, (max(floor, wtp * 0.70), target, wtp * 1.10))


def _enforce_floor(inputs: PricingInputs, it: Item, triple: tuple[float, float, float]) -> tuple[float, float, float]:
    floor = it.unit_cost * (1 + inputs.min_margin)
    c, t, p = triple
    return (max(c, floor), max(t, floor), max(p, floor))


def _margin_pct(price: float, cost: float) -> float:
    if price <= 0:
        return 0.0
    return round((price - cost) / price * 100, 1)


def _strategy_notes(objective: str, it: Item, triple: tuple[float, float, float]) -> str:
    c, t, p = triple
    if objective == "profit_margin":
        return f"Target aligns with margin-optimization goal; ±10% band for risk posture."
    if objective == "competitive":
        anchor = it.competitor_median
        return f"Anchored on competitor median {anchor or 'inferred'}; positioned at {'+15%' if p > (anchor or 0) else 'parity'}."
    if objective == "market_share":
        return "Undercuts competitor median by ~15% while holding minimum margin floor."
    if objective == "recurring":
        return "Chosen to maximize LTV given churn assumption; premium tier tests higher-ARPU elasticity."
    if objective == "break_even_plus":
        return "Covers allocated fixed cost at expected volume, then applies target margin."
    if objective == "value_based":
        return "Pegged to estimated willingness-to-pay with cost-floor enforcement."
    return "Blended strategy: weighted mix of competitive anchor and margin target."


def _scenario_summary(recs: list[dict], items: list[Item]) -> list[dict]:
    vols = [max(i.expected_volume or 100.0, 1.0) for i in items]
    scenarios = []
    for label, key in [("Conservative", "conservative_price"), ("Target", "target_price"), ("Premium", "premium_price")]:
        revenue = sum(r[key] * v for r, v in zip(recs, vols))
        cost = sum(items[i].unit_cost * vols[i] for i in range(len(items)))
        margin = 0.0 if revenue <= 0 else round((revenue - cost) / revenue * 100, 1)
        scenarios.append({
            "scenario": label,
            "blended_revenue": round(revenue, 2),
            "blended_margin_pct": margin,
            "volume_assumption": round(sum(vols), 2),
        })
    # Revenue delta vs. "current" using current_price where available
    current_revenue = sum(
        (i.current_price or 0.0) * v for i, v in zip(items, vols)
    )
    for sc in scenarios:
        delta = sc["blended_revenue"] - current_revenue
        sc["revenue_delta_vs_current"] = round(delta, 2)
    return scenarios


# --- helpers to build PricingInputs from ExtractedDataPoint rows ---

def inputs_from_data_points(objective: str, data_points: list[dict], structured: dict | None = None) -> PricingInputs:
    """Collapse a list of ExtractedDataPoint dicts into a PricingInputs.

    This is intentionally forgiving — the engine should run even if the data
    is half-populated. Missing values become assumptions.
    """
    structured = structured or {}
    assumptions: list[dict] = []
    warnings: list[str] = []

    def by(cat: str) -> list[dict]:
        return [d for d in data_points if d.get("category") == cat]

    # Costs & margins
    costs = by("cost")
    margins = by("margin")
    competitors = by("competitor")
    recurring = by("recurring")
    services = by("service") + by("product")

    def pick_num(rows: list[dict], default: float, assumption: str) -> float:
        for r in rows:
            v = r.get("value_number")
            if isinstance(v, (int, float)):
                return float(v)
        assumptions.append({"category": "input", "text": assumption, "confidence": 0.4, "impact": "Medium"})
        return default

    unit_cost_default = pick_num(costs, 25.0, "Assumed unit cost of $25 — update with real COGS for accurate output.")
    competitor_median = None
    if competitors:
        nums = [c["value_number"] for c in competitors if isinstance(c.get("value_number"), (int, float))]
        if nums:
            sorted_nums = sorted(nums)
            competitor_median = sorted_nums[len(sorted_nums) // 2]
    if competitor_median is None and objective == "competitive":
        warnings.append("No competitor prices found; competitive strategy is anchoring on cost + target margin.")

    target_margin = 0.40
    if margins:
        for m in margins:
            v = m.get("value_number")
            if isinstance(v, (int, float)):
                target_margin = float(v) / 100.0 if v > 1.0 else float(v)
                break
    else:
        assumptions.append({"category": "input", "text": f"Assumed target margin {int(target_margin*100)}% (industry default).", "confidence": 0.4, "impact": "High"})

    # Items
    items: list[Item] = []
    if services:
        for s in services[:12]:  # cap to keep output readable
            name = s.get("key") or "Offering"
            v = s.get("value_number")
            current_price = float(v) if isinstance(v, (int, float)) else None
            items.append(Item(
                name=name.replace("_", " ").title(),
                item_type="service" if s.get("category") == "service" else "product",
                unit=s.get("unit") or "unit",
                unit_cost=unit_cost_default,
                current_price=current_price,
                competitor_median=competitor_median,
            ))
    if structured.get("items"):
        for s in structured["items"]:
            items.append(Item(**s))
    if not items:
        items.append(Item(
            name="Core offering",
            unit_cost=unit_cost_default,
            competitor_median=competitor_median,
        ))
        warnings.append("No discrete offerings found — generated a single 'Core offering' placeholder.")

    churn = None
    arpu = None
    for r in recurring:
        if "churn" in r.get("key", "").lower() and isinstance(r.get("value_number"), (int, float)):
            churn = float(r["value_number"]) / 100.0 if r["value_number"] > 1 else float(r["value_number"])
        if ("arpu" in r.get("key", "").lower() or "monthly" in r.get("key", "").lower()) and isinstance(r.get("value_number"), (int, float)):
            arpu = float(r["value_number"])

    return PricingInputs(
        objective=objective,
        items=items,
        target_margin=target_margin,
        min_margin=0.15,
        fixed_costs=float(structured.get("fixed_costs", 0.0)),
        positioning=structured.get("positioning", "parity"),
        churn_monthly=churn,
        arpu=arpu,
        warnings=warnings,
        assumptions=assumptions,
    )
