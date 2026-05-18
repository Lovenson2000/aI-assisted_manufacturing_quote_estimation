from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.cad_description import build_cad_details
from app.cost_prompt import build_cost_prompt
from app.feature_extractor import extract_stl_features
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
    features = extract_stl_features(file_path)
    cad_details = build_cad_details(features)
    prediction = predict(features, material, quantity, currency, use_llm)
    output = {
        "features": features,
        "cad_description": cad_details["description"],
        "cad_details": cad_details,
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
) -> dict[str, Any]:
    if use_llm:
        try:
            prompt = build_cost_prompt(features, material, quantity, currency)
            return parse_llm_json(predict_cost_with_llm(prompt))
        except Exception as exc:
            fallback = build_heuristic_prediction(features, material, quantity, currency)
            fallback["warning"] = f"LLM prediction unavailable; used local heuristic instead: {exc}"
            return fallback

    return build_heuristic_prediction(features, material, quantity, currency)
