from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.bom import build_material_bom
from app.cad_description import build_cad_details
from app.company_cost_data import load_company_cost_evidence
from app.cost_prompt import build_cost_prompt
from app.feature_extractor import extract_cad_features
from app.llm_client import build_heuristic_prediction, parse_llm_json, predict_cost_with_llm


OUTPUT_DIR = Path("outputs")
OUTPUT_DIR.mkdir(exist_ok=True)


def estimate_stl_file(
    file_path: Path,
    material: str,
    quantity: int,
    currency: str,
    use_llm: bool,
) -> dict[str, Any]:
    return estimate_cad_file(file_path, material, quantity, currency, use_llm)


def estimate_cad_file(
    file_path: Path,
    material: str,
    quantity: int,
    currency: str,
    use_llm: bool,
) -> dict[str, Any]:
    features = extract_cad_features(file_path)
    cad_details = build_cad_details(features)
    bom = build_material_bom(features, material, quantity)
    cost_evidence = load_company_cost_evidence(features, material, quantity, currency)
    prediction = predict(features, material, quantity, currency, use_llm, cost_evidence, bom)
    output = {
        "features": features,
        "cad_description": cad_details["description"],
        "cad_details": cad_details,
        "bom": bom,
        "cost_evidence": cost_evidence,
        "prediction": prediction,
    }

    output_path = OUTPUT_DIR / f"{file_path.stem}_estimate.json"
    output_path.write_text(json.dumps(output, indent=2), encoding="utf-8")
    return output


def predict(
    features: dict[str, Any],
    material: str,
    quantity: int,
    currency: str,
    use_llm: bool,
    cost_evidence: dict[str, Any] | None = None,
    bom: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if cost_evidence is None:
        cost_evidence = load_company_cost_evidence(features, material, quantity, currency)
    if bom is None:
        bom = build_material_bom(features, material, quantity)

    if use_llm:
        try:
            prompt = build_cost_prompt(features, material, quantity, currency, cost_evidence, bom)
            return parse_llm_json(predict_cost_with_llm(prompt))
        except Exception as exc:
            fallback = build_heuristic_prediction(features, material, quantity, currency, cost_evidence)
            fallback["warning"] = f"LLM prediction unavailable; used local heuristic instead: {exc}"
            return fallback

    return build_heuristic_prediction(features, material, quantity, currency, cost_evidence)
