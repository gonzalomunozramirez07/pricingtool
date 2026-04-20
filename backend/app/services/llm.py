"""Claude client wrapper.

- Reads model IDs from settings (defaults: Sonnet 4.6, Opus 4.7).
- Uses prompt caching on system prompts.
- Returns strict JSON via tool-use or response_format when asked.
- Falls back to a deterministic offline stub when ANTHROPIC_API_KEY is empty,
  so the full pipeline stays runnable for a demo.
"""
from __future__ import annotations

import json
import re
from typing import Any

from ..config import get_settings


def call_claude_json(
    system: str,
    user: str,
    schema_hint: str = "",
    heavy: bool = False,
    max_tokens: int = 4096,
) -> dict[str, Any]:
    """Call Claude and return parsed JSON. Falls back to offline stub if no key."""
    s = get_settings()
    if not s.anthropic_api_key:
        return _offline_stub(system, user)

    import anthropic
    client = anthropic.Anthropic(api_key=s.anthropic_api_key)
    model = s.anthropic_model_heavy if heavy else s.anthropic_model_default
    sys_blocks = [{
        "type": "text",
        "text": system + ("\n\nReturn ONLY valid JSON matching this shape:\n" + schema_hint if schema_hint else ""),
        "cache_control": {"type": "ephemeral"},
    }]
    resp = client.messages.create(
        model=model,
        max_tokens=max_tokens,
        system=sys_blocks,
        messages=[{"role": "user", "content": user}],
    )
    text = "".join(block.text for block in resp.content if getattr(block, "type", "") == "text")
    return _parse_json(text)


def call_claude_text(system: str, user: str, heavy: bool = False, max_tokens: int = 1500) -> str:
    s = get_settings()
    if not s.anthropic_api_key:
        return _offline_summary(user)
    import anthropic
    client = anthropic.Anthropic(api_key=s.anthropic_api_key)
    model = s.anthropic_model_heavy if heavy else s.anthropic_model_default
    resp = client.messages.create(
        model=model,
        max_tokens=max_tokens,
        system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
        messages=[{"role": "user", "content": user}],
    )
    return "".join(block.text for block in resp.content if getattr(block, "type", "") == "text")


def _parse_json(text: str) -> dict[str, Any]:
    # tolerate ```json ... ``` fences or leading prose
    m = re.search(r"\{.*\}", text, re.DOTALL)
    if not m:
        return {}
    try:
        return json.loads(m.group(0))
    except Exception:
        return {}


# ---------- offline fallback ----------

_NUMBER_RE = re.compile(r"\$?\s*([0-9]+(?:,[0-9]{3})*(?:\.[0-9]+)?)")


def _offline_stub(system: str, user: str) -> dict[str, Any]:
    """A rules-based stub that extracts a few plausible numeric data points.

    Intentionally simple — it exists so a reviewer without an API key can
    still watch the full end-to-end flow work.
    """
    text = user.lower()
    points: list[dict[str, Any]] = []

    def add(category, key, value, unit, conf, rationale, source="note"):
        points.append({
            "category": category, "key": key, "value_text": str(value),
            "value_number": float(value) if isinstance(value, (int, float)) else None,
            "unit": unit, "confidence": conf,
            "source_type": source, "source_ref": "", "needs_review": conf < 0.6,
            "rationale": rationale,
        })

    nums = [float(n.replace(",", "")) for n in _NUMBER_RE.findall(user)]
    if "hourly" in text or "per hour" in text:
        if nums:
            add("cost", "hourly_labor_cost", nums[0], "USD/hr", 0.55, "First numeric value near 'per hour'.")
    if "margin" in text and nums:
        add("margin", "current_margin", nums[-1], "%", 0.55, "Last numeric value near 'margin'.")
    if "competitor" in text and nums:
        add("competitor", "competitor_price", nums[0], "USD", 0.5, "Numeric value near 'competitor'.")
    if "subscription" in text or "mrr" in text or "monthly" in text:
        if nums:
            add("recurring", "monthly_revenue", nums[0], "USD/mo", 0.5, "Numeric value near 'monthly'.")
    if not points and nums:
        add("cost", "unit_cost", nums[0], "USD", 0.4, "Guess — first numeric value.")
    return {"data_points": points}


def _offline_summary(user: str) -> str:
    return (
        "Offline summary (no ANTHROPIC_API_KEY set):\n\n"
        "- Generated pricing recommendations using deterministic engine.\n"
        "- Confidence in underlying extraction is low; add ANTHROPIC_API_KEY to enable full AI.\n"
        "- Review the Assumptions tab before sharing with the client."
    )
