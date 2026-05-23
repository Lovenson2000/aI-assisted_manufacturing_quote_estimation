from __future__ import annotations

import json
import os
import shutil
from pathlib import Path
from typing import Any
from uuid import uuid4

from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile

from app.bom import build_material_bom
from app.cad_description import build_cad_details
from app.company_cost_data import load_company_cost_evidence
from app.feature_extractor import CADFeatureExtractionError, extract_cad_features
from app.estimator import OUTPUT_DIR, estimate_cad_file, predict
from app.mesh_loader import is_supported_cad_file, supported_extensions_label
from app.schemas import EstimateResponse

app = FastAPI(title="CAD Cost Estimator MVP", version="0.1.0")

BASE_DIR = Path.cwd().resolve()
CAD_DIR = Path("3d_files")
UPLOAD_DIR = Path("uploads")
UPLOAD_DIR.mkdir(exist_ok=True)
OUTPUT_DIR.mkdir(exist_ok=True)


@app.get("/")
def health_check() -> dict[str, str]:
    return {"status": "ok", "message": "CAD Cost Estimator MVP is running"}


@app.get("/files")
def list_cad_files() -> list[dict[str, Any]]:
    files: list[dict[str, Any]] = []
    ignored_dirs = {"venv", ".git", "__pycache__", "outputs"}
    for root, dirs, filenames in os.walk(BASE_DIR):
        dirs[:] = [dirname for dirname in dirs if dirname not in ignored_dirs]
        for name in filenames:
            path = Path(root) / name
            if not is_supported_cad_file(path):
                continue
            stat = path.stat()
            files.append(
                {
                    "filename": str(path.relative_to(BASE_DIR)),
                    "size_bytes": stat.st_size,
                    "modified_time": stat.st_mtime,
                }
            )
    files.sort(key=lambda item: item["filename"])
    return files


@app.post("/estimate-file", response_model=EstimateResponse)
def estimate_local_file(
    filename: str = Form(...),
    material: str = Form("Aluminum 6061"),
    quantity: int = Form(1),
    currency: str = Form("USD"),
    use_llm: bool = Form(True),
) -> dict[str, Any]:
    if quantity < 1:
        raise HTTPException(status_code=400, detail="Quantity must be at least 1.")

    try:
        file_path = resolve_cad_file(filename)
        return estimate_cad_file(file_path, material, quantity, currency, use_llm)
    except CADFeatureExtractionError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/estimate", response_model=EstimateResponse)
async def estimate_cost(
    file: UploadFile = File(...),
    material: str = Form("Aluminum 6061"),
    quantity: int = Form(1),
    currency: str = Form("USD"),
    use_llm: bool = Form(True),
) -> dict[str, Any]:
    if quantity < 1:
        raise HTTPException(status_code=400, detail="Quantity must be at least 1.")

    original_name = Path(file.filename or "upload.cad").name
    suffix = Path(original_name).suffix.lower()
    if not is_supported_cad_file(original_name):
        raise HTTPException(
            status_code=400,
            detail=f"Supported CAD mesh files are: {supported_extensions_label()}.",
        )

    file_path = UPLOAD_DIR / f"{Path(original_name).stem}_{uuid4().hex[:8]}{suffix}"
    try:
        with file_path.open("wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
    finally:
        await file.close()

    try:
        features = extract_cad_features(file_path)
        cad_details = build_cad_details(features)
        bom = build_material_bom(features, material, quantity)
        cost_evidence = load_company_cost_evidence(features, material, quantity, currency)
        prediction = predict(features, material, quantity, currency, use_llm, cost_evidence, bom)
    except CADFeatureExtractionError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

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


@app.get("/estimate-file", response_model=EstimateResponse)
def estimate_local_file_get(
    filename: str = Query(...),
    material: str = Query("Aluminum 6061"),
    quantity: int = Query(1),
    currency: str = Query("USD"),
    use_llm: bool = Query(True),
) -> dict[str, Any]:
    return estimate_local_file(filename, material, quantity, currency, use_llm)


@app.get("/history")
def list_history() -> list[dict[str, Any]]:
    history: list[dict[str, Any]] = []
    for path in sorted(OUTPUT_DIR.glob("*_estimate.json"), key=lambda p: p.stat().st_mtime, reverse=True):
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        history.append(
            {
                "id": path.stem.replace("_estimate", ""),
                "output_file": str(path),
                "filename": payload.get("features", {}).get("filename"),
                "cad_description": payload.get("cad_description"),
                "cad_details": payload.get("cad_details", {}),
                "bom": payload.get("bom", {}),
                "prediction": payload.get("prediction", {}),
            }
        )
    return history


def resolve_cad_file(filename: str) -> Path:
    requested = Path(filename)
    if requested.is_absolute():
        path = requested.resolve()
    else:
        path = (BASE_DIR / requested).resolve()
        if not path.exists() and requested.parent == Path("."):
            path = (BASE_DIR / CAD_DIR / requested).resolve()

    if BASE_DIR not in path.parents and path != BASE_DIR:
        raise ValueError("File must be inside the project directory.")
    if not path.exists():
        raise ValueError(f"CAD file not found: {filename}")
    if not path.is_file():
        raise ValueError(f"CAD path is not a file: {filename}")
    if not is_supported_cad_file(path):
        raise ValueError(f"Supported CAD mesh files are: {supported_extensions_label()}.")

    return path
