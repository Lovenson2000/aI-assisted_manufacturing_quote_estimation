import json


def build_cost_prompt(features: dict, material: str, quantity: int, currency: str = "USD") -> str:
    return f"""
You are a manufacturing quoting assistant.

Your task:
Estimate the manufacturing process, likely machines, cost range, and lead time
based on extracted CAD features.

Important:
- This is only an estimate.
- Use practical manufacturing reasoning.
- Consider material, part size, complexity, machine type, setup time, and quantity.
- Return valid JSON only.

CAD features:
{json.dumps(features, indent=2)}

Customer inputs:
Material: {material}
Quantity: {quantity}
Currency: {currency}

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
  "reasoning": "...",
  "risk_notes": ["...", "..."]
}}
""".strip()
