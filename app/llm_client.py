from __future__ import annotations

import json
import os
from typing import Any

from dotenv import load_dotenv

load_dotenv()


def predict_cost_with_llm(prompt: str) -> str:
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY is not configured.")

    from openai import OpenAI

    client = OpenAI(api_key=api_key)
    response = client.chat.completions.create(
        model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
        messages=[
            {
                "role": "system",
                "content": "You are a precise manufacturing cost estimation assistant. Return valid JSON only.",
            },
            {"role": "user", "content": prompt},
        ],
        temperature=0.2,
        response_format={"type": "json_object"},
    )

    content = response.choices[0].message.content
    if not content:
        raise RuntimeError("LLM returned an empty response.")
    return content


def build_heuristic_prediction(
    features: dict[str, Any],
    material: str,
    quantity: int,
    currency: str,
    cost_evidence: dict[str, Any] | None = None,
) -> dict[str, Any]:
    quantity = max(quantity, 1)
    process = _select_process(features)
    complexity = features.get("complexity_level", "medium")
    max_dim = float(features.get("max_dimension_mm") or 0)
    volume = float(features.get("volume_mm3") or 0)
    faces = int(features.get("faces") or 0)

    base_setup = {"low": 25, "medium": 45, "high": 75}.get(complexity, 45)
    machine_minutes = max(20.0, (volume / 1200.0) + (faces / 150.0) + (max_dim / 4.0))
    material_factor = _material_factor(material)
    process_factor = {
        "CNC milling": 1.45,
        "3D printing": 0.85,
        "sheet metal / laser cutting": 0.75,
        "high-resolution additive manufacturing": 1.2,
    }.get(process, 1.0)

    unit_cost = (base_setup / quantity * 1.2 + machine_minutes * 0.9) * material_factor * process_factor
    low = round(max(15.0, unit_cost * quantity * 0.8), 2)
    high = round(max(low + 10.0, unit_cost * quantity * 1.35), 2)
    lead_days = round(max(2.0, 1.5 + quantity / 20 + {"low": 0.5, "medium": 1.5, "high": 3}.get(complexity, 1.5)), 1)
    cost_source = "geometry_heuristic"
    source_confidence = "low"
    source_evidence_summary = "No matching company cost history was available; estimate uses extracted CAD mesh geometry."

    if cost_evidence:
        historical_stats = cost_evidence.get("historical_cost_statistics")
        if historical_stats:
            low = float(historical_stats["estimated_total_low_for_requested_quantity"])
            high = float(historical_stats["estimated_total_high_for_requested_quantity"])
            if high <= low:
                high = round(low * 1.15, 2)
            cost_source = "company_purchase_orders_or_operations"
            source_confidence = "high" if historical_stats.get("matched_record_count", 0) >= 3 else "medium"
            source_evidence_summary = (
                f"Used {historical_stats.get('matched_record_count')} matching historical cost records "
                f"from {cost_evidence.get('company_data_dir')}."
            )
        else:
            benchmark = cost_evidence.get("market_benchmark") or {}
            rate_low = benchmark.get("hourly_rate_low")
            rate_high = benchmark.get("hourly_rate_high")
            if rate_low is not None and rate_high is not None:
                hours = max(machine_minutes / 60.0, 0.25)
                low = round(max(low, (base_setup / 60.0 + hours * quantity) * float(rate_low)), 2)
                high = round(max(high, (base_setup / 60.0 + hours * quantity) * float(rate_high)), 2)
                cost_source = "market_benchmark_fallback"
                source_confidence = "medium"
                source_evidence_summary = (
                    f"Used public market benchmark for {benchmark.get('process', process)} because "
                    "matching company purchase-order or operations data was unavailable."
                )

    return {
        "manufacturing_process": process,
        "likely_machine": _machine_for_process(process, complexity),
        "estimated_cost_low": low,
        "estimated_cost_high": high,
        "currency": currency,
        "estimated_lead_time_days": lead_days,
        "estimated_machine_time_minutes": round(machine_minutes * quantity, 1),
        "setup_time_minutes": base_setup,
        "main_cost_drivers": [
            f"{complexity} geometry complexity",
            f"{material} material",
            f"quantity {quantity}",
            f"{max_dim:.1f} mm maximum dimension",
        ],
        "bom_summary": (
            f"Primary material is {material}. See top-level bom.items for estimated raw stock, "
            "consumables, waste/support allowance, and BOM assumptions."
        ),
        "cost_source": cost_source,
        "source_confidence": source_confidence,
        "source_evidence_summary": source_evidence_summary,
        "reasoning": (
            "Heuristic estimate generated locally. It uses mesh size, volume, face count, complexity, "
            "material, quantity, and any available company cost evidence or market benchmark fallback."
        ),
        "risk_notes": [
            "Mesh files do not include tolerances, threads, surface finish, or reliable material data.",
            "Company purchase-order and operations history is the preferred calibration source when available.",
            "Use this as an early RFQ estimate, not a supplier quote.",
        ],
    }


def parse_llm_json(raw_output: str) -> dict[str, Any]:
    return json.loads(raw_output)


def _select_process(features: dict[str, Any]) -> str:
    suggestions = features.get("suggested_processes") or []
    if "CNC milling" in suggestions:
        return "CNC milling"
    if "sheet metal / laser cutting" in suggestions:
        return "sheet metal / laser cutting"
    if "high-resolution additive manufacturing" in suggestions:
        return "high-resolution additive manufacturing"
    if "3D printing" in suggestions:
        return "3D printing"
    return suggestions[0] if suggestions else "manual engineering review required"


def _machine_for_process(process: str, complexity: str) -> str:
    if process == "CNC milling":
        return "5-axis CNC mill" if complexity == "high" else "3-axis CNC mill"
    if process == "sheet metal / laser cutting":
        return "laser cutter and sheet metal bending machine"
    if process == "high-resolution additive manufacturing":
        return "SLA or SLS 3D printer"
    if process == "3D printing":
        return "FDM 3D printer"
    return "manual engineering review"


def _material_factor(material: str) -> float:
    text = material.lower()
    if any(word in text for word in ("titanium", "inconel", "stainless")):
        return 1.8
    if any(word in text for word in ("steel", "brass", "copper")):
        return 1.35
    if any(word in text for word in ("aluminum", "aluminium", "6061")):
        return 1.1
    if any(word in text for word in ("pla", "abs", "nylon", "resin", "plastic")):
        return 0.8
    return 1.0
