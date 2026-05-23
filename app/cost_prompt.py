import json


def build_cost_prompt(
    features: dict,
    material: str,
    quantity: int,
    currency: str = "USD",
    cost_evidence: dict | None = None,
    bom: dict | None = None,
) -> str:
    evidence_text = json.dumps(cost_evidence or {}, indent=2)
    bom_text = json.dumps(bom or {}, indent=2)
    return f"""
You are a manufacturing quoting assistant.

Your task:
Estimate the manufacturing process, likely machines, cost range, and lead time
based on extracted CAD features.

Important:
- This is only an estimate.
- Use practical manufacturing reasoning.
- Consider material, part size, complexity, machine type, setup time, and quantity.
- Accuracy priority:
  1. Prefer matching company purchase-order and operations history when present.
  2. If company history is missing or has no relevant match, use the market benchmark fallback.
  3. If both are weak, use geometry-only manufacturing reasoning and mark the risk clearly.
- Do not invent company purchase-order data. Only use records shown in Cost evidence.
- Use CAD features.quote_features as the store-manager summary for time/cost risk:
  dimensions, surface area, envelope volume, footprint, flatness ratio, mesh repair need,
  complexity, and cost_time_implications.
- Use Estimated material BOM to account for primary raw material, stock form, consumables,
  waste/support allowance, and material-volume or mass assumptions.
- Explain which cost source drove the estimate.
- Return valid JSON only.

CAD features:
{json.dumps(features, indent=2)}

Customer inputs:
Material: {material}
Quantity: {quantity}
Currency: {currency}

Cost evidence:
{evidence_text}

Estimated material BOM:
{bom_text}

Consider these machine options:
1. 3-axis CNC mill
2. 5-axis CNC mill
3. CNC lathe
4. FDM 3D printer
5. SLA 3D printer
6. SLS 3D printer
7. Laser cutter
8. Sheet metal bending machine
9. Manual finishing tools

Return JSON with this structure:

{{
  "manufacturing_process": "...",
  "likely_machine": "...",
  "estimated_cost_low": 0,
  "estimated_cost_high": 0,
  "currency": "{currency}",
  "estimated_lead_time_days": 0,
  "estimated_machine_time_minutes": 0,
  "setup_time_minutes": 0,
  "main_cost_drivers": ["...", "..."],
  "bom_summary": "...",
  "cost_source": "company_purchase_orders_or_operations | market_benchmark_fallback | geometry_heuristic",
  "source_confidence": "high | medium | low",
  "source_evidence_summary": "...",
  "reasoning": "...",
  "risk_notes": ["...", "..."]
}}
""".strip()
