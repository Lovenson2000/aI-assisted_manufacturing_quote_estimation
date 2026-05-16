# CAD Feature Extraction ETL + LLM Manufacturing Cost Estimator

## Goal

Build a simple working MVP that can:

1. Accept a CAD file.
2. Extract useful geometric/manufacturing features.
3. Estimate what machines/processes a manufacturer may use.
4. Ask an LLM to predict manufacturing cost and production time.
5. Return a structured quote-like result.

This is not meant to replace a real factory quote. The MVP is for research, prototyping, and demonstrating an AI-assisted RFQ workflow.

---

# 1. MVP Scope

## Input

Start with:

- STL files for the simplest MVP
- STEP files for the better version

Recommended order:

1. MVP 1: STL only using `trimesh`
2. MVP 2: STEP support using `pythonocc-core`
3. MVP 3: Add real quote data and train/fine-tune models

---

# 2. MVP Architecture

```text
CAD File
   ↓
CAD Parser
   ↓
Feature Extractor
   ↓
Manufacturing Process Classifier
   ↓
Cost/Time Feature JSON
   ↓
LLM Prompt
   ↓
Predicted Cost + Lead Time + Explanation
```

---

# 3. Recommended Simple Tech Stack

## Backend

- Python
- FastAPI
- Trimesh for STL feature extraction
- pythonOCC-core later for STEP files
- Pydantic for schemas
- SQLite or PostgreSQL for saved results

## LLM Layer

Use one of:

- OpenAI API
- Claude API
- Local model through Ollama
- OpenRouter
- Any internal LLM endpoint

For the simplest MVP, use an API-based LLM.

## Storage

Start simple:

- Save uploaded CAD files in `/uploads`
- Save extracted JSON in `/outputs`
- Optional: SQLite database

---

# 4. Features to Extract from CAD

## Basic Geometry Features

For STL, extract:

- Volume
- Surface area
- Bounding box length, width, height
- Maximum dimension
- Minimum dimension
- Number of vertices
- Number of faces
- Watertight or not
- Convex hull volume
- Compactness
- Surface area to volume ratio

## Manufacturing-Relevant Features

For MVP, estimate:

- Part size category: small, medium, large
- Complexity level: low, medium, high
- Material removal difficulty
- Thin-wall risk
- Setup difficulty
- Possible process:
  - CNC milling
  - 3D printing
  - laser cutting
  - sheet metal
  - injection molding

## Later STEP Features

With STEP files, add:

- Number of planar faces
- Number of cylindrical faces
- Number of holes
- Number of pockets
- Number of chamfers
- Number of fillets
- Number of bosses
- Number of slots
- Number of threaded features

---

# 5. MVP Folder Structure

```text
cad-cost-estimator/
│
├── app/
│   ├── main.py
│   ├── cad_parser.py
│   ├── feature_extractor.py
│   ├── process_classifier.py
│   ├── cost_prompt.py
│   ├── llm_client.py
│   └── schemas.py
│
├── uploads/
├── outputs/
├── examples/
├── requirements.txt
├── .env.example
└── README.md
```

---

# 6. requirements.txt

```txt
fastapi
uvicorn
python-multipart
pydantic
trimesh
numpy
openai
python-dotenv
```

For STEP support later:

```txt
pythonocc-core
cadquery
```

Note: `pythonocc-core` can be harder to install, so start with STL and Trimesh first.

---

# 7. Core Data Schema

```python
from pydantic import BaseModel
from typing import List, Optional


class BoundingBox(BaseModel):
    x_mm: float
    y_mm: float
    z_mm: float


class CADFeatures(BaseModel):
    filename: str
    file_type: str
    volume_mm3: Optional[float]
    surface_area_mm2: Optional[float]
    bounding_box: BoundingBox
    max_dimension_mm: float
    min_dimension_mm: float
    vertices: int
    faces: int
    is_watertight: bool
    surface_area_to_volume_ratio: Optional[float]
    complexity_level: str
    suggested_processes: List[str]


class CostPrediction(BaseModel):
    estimated_cost_low: float
    estimated_cost_high: float
    currency: str
    estimated_lead_time_days: float
    likely_machine: str
    manufacturing_process: str
    reasoning: str
    risk_notes: List[str]
```

---

# 8. Feature Extraction Using Trimesh

## `app/feature_extractor.py`

```python
import trimesh
from pathlib import Path


def extract_stl_features(file_path: str) -> dict:
    mesh = trimesh.load(file_path, force="mesh")

    if mesh.is_empty:
        raise ValueError("The uploaded CAD file could not be loaded as a valid mesh.")

    bbox = mesh.bounding_box.extents
    x, y, z = [float(v) for v in bbox]

    volume = float(mesh.volume) if mesh.is_watertight else None
    surface_area = float(mesh.area)

    max_dim = float(max(x, y, z))
    min_dim = float(min(x, y, z))

    if volume and volume > 0:
        sa_to_volume = surface_area / volume
    else:
        sa_to_volume = None

    complexity_level = classify_complexity(
        faces=len(mesh.faces),
        surface_area_to_volume_ratio=sa_to_volume,
        is_watertight=mesh.is_watertight
    )

    return {
        "filename": Path(file_path).name,
        "file_type": "stl",
        "volume_mm3": volume,
        "surface_area_mm2": surface_area,
        "bounding_box": {
            "x_mm": x,
            "y_mm": y,
            "z_mm": z
        },
        "max_dimension_mm": max_dim,
        "min_dimension_mm": min_dim,
        "vertices": int(len(mesh.vertices)),
        "faces": int(len(mesh.faces)),
        "is_watertight": bool(mesh.is_watertight),
        "surface_area_to_volume_ratio": sa_to_volume,
        "complexity_level": complexity_level,
        "suggested_processes": suggest_processes(x, y, z, len(mesh.faces), mesh.is_watertight)
    }


def classify_complexity(
    faces: int,
    surface_area_to_volume_ratio: float | None,
    is_watertight: bool
) -> str:
    score = 0

    if faces > 5000:
        score += 2
    elif faces > 1000:
        score += 1

    if surface_area_to_volume_ratio is not None:
        if surface_area_to_volume_ratio > 1.0:
            score += 2
        elif surface_area_to_volume_ratio > 0.4:
            score += 1

    if not is_watertight:
        score += 1

    if score >= 4:
        return "high"
    elif score >= 2:
        return "medium"
    return "low"


def suggest_processes(
    x: float,
    y: float,
    z: float,
    faces: int,
    is_watertight: bool
) -> list[str]:
    max_dim = max(x, y, z)
    min_dim = min(x, y, z)

    processes = []

    if is_watertight:
        processes.append("3D printing")

    if max_dim < 500 and min_dim > 2:
        processes.append("CNC milling")

    if min_dim < 5 and max_dim > 100:
        processes.append("sheet metal / laser cutting")

    if faces > 3000:
        processes.append("high-resolution additive manufacturing")

    if not processes:
        processes.append("manual engineering review required")

    return processes
```

---

# 9. LLM Cost Prompt

## `app/cost_prompt.py`

```python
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
"""
```

---

# 10. LLM Client

## `app/llm_client.py`

```python
import os
from openai import OpenAI
from dotenv import load_dotenv

load_dotenv()

client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))


def predict_cost_with_llm(prompt: str) -> str:
    response = client.chat.completions.create(
        model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
        messages=[
            {
                "role": "system",
                "content": "You are a precise manufacturing cost estimation assistant. Return valid JSON only."
            },
            {
                "role": "user",
                "content": prompt
            }
        ],
        temperature=0.2
    )

    return response.choices[0].message.content
```

---

# 11. FastAPI Endpoint

## `app/main.py`

```python
import json
import shutil
from pathlib import Path

from fastapi import FastAPI, UploadFile, File, Form, HTTPException

from app.feature_extractor import extract_stl_features
from app.cost_prompt import build_cost_prompt
from app.llm_client import predict_cost_with_llm

app = FastAPI(title="CAD Cost Estimator MVP")

UPLOAD_DIR = Path("uploads")
OUTPUT_DIR = Path("outputs")

UPLOAD_DIR.mkdir(exist_ok=True)
OUTPUT_DIR.mkdir(exist_ok=True)


@app.get("/")
def health_check():
    return {"status": "ok", "message": "CAD Cost Estimator MVP is running"}


@app.post("/estimate")
async def estimate_cost(
    file: UploadFile = File(...),
    material: str = Form("Aluminum 6061"),
    quantity: int = Form(1),
    currency: str = Form("USD")
):
    suffix = Path(file.filename).suffix.lower()

    if suffix not in [".stl"]:
        raise HTTPException(
            status_code=400,
            detail="MVP currently supports STL only. STEP support can be added in v2."
        )

    file_path = UPLOAD_DIR / file.filename

    with file_path.open("wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    try:
        features = extract_stl_features(str(file_path))
        prompt = build_cost_prompt(features, material, quantity, currency)
        llm_result = predict_cost_with_llm(prompt)

        try:
            prediction = json.loads(llm_result)
        except json.JSONDecodeError:
            prediction = {
                "raw_llm_output": llm_result,
                "warning": "LLM did not return valid JSON."
            }

        output = {
            "features": features,
            "prediction": prediction
        }

        output_path = OUTPUT_DIR / f"{Path(file.filename).stem}_estimate.json"
        output_path.write_text(json.dumps(output, indent=2), encoding="utf-8")

        return output

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
```

---

# 12. Environment File

## `.env.example`

```env
OPENAI_API_KEY=your_api_key_here
OPENAI_MODEL=gpt-4o-mini
```

---

# 13. Run the MVP

```bash
python -m venv venv
source venv/bin/activate

pip install -r requirements.txt

cp .env.example .env
# Add your API key to .env

uvicorn app.main:app --reload
```

Then open:

```text
http://localhost:8000/docs
```

Upload an STL file to:

```text
POST /estimate
```

---

# 14. Example Response

```json
{
  "features": {
    "filename": "bracket.stl",
    "file_type": "stl",
    "volume_mm3": 18523.5,
    "surface_area_mm2": 9821.2,
    "bounding_box": {
      "x_mm": 120.0,
      "y_mm": 80.0,
      "z_mm": 20.0
    },
    "max_dimension_mm": 120.0,
    "min_dimension_mm": 20.0,
    "vertices": 2540,
    "faces": 5080,
    "is_watertight": true,
    "surface_area_to_volume_ratio": 0.53,
    "complexity_level": "high",
    "suggested_processes": [
      "3D printing",
      "CNC milling",
      "high-resolution additive manufacturing"
    ]
  },
  "prediction": {
    "manufacturing_process": "CNC milling",
    "likely_machine": "3-axis CNC mill",
    "estimated_cost_low": 45,
    "estimated_cost_high": 95,
    "currency": "USD",
    "estimated_lead_time_days": 3,
    "estimated_machine_time_minutes": 65,
    "setup_time_minutes": 30,
    "main_cost_drivers": [
      "high face count",
      "medium part size",
      "aluminum material",
      "setup and finishing time"
    ],
    "reasoning": "The part is small enough for a standard CNC mill and appears suitable for 3-axis machining. The high face count suggests additional toolpath complexity.",
    "risk_notes": [
      "STL files do not contain tolerance information",
      "Exact hole and pocket features require STEP analysis"
    ]
  }
}
```

---

# 15. LLM-Based Coding Workflow

Use coding agents as implementation partners.

## Claude Code

Best for:

- Refactoring
- Multi-file implementation
- Explaining architecture
- Creating tests
- Improving code quality

Prompt:

```text
You are helping me build a Python FastAPI MVP for CAD manufacturing cost estimation.

Repository goal:
- Upload STL CAD file
- Extract features using trimesh
- Classify possible manufacturing processes
- Send features to an LLM
- Return cost/time estimate as JSON

Create the project structure:
app/main.py
app/feature_extractor.py
app/cost_prompt.py
app/llm_client.py
app/schemas.py
requirements.txt
.env.example
README.md

Keep the implementation simple and runnable.
Use clear error handling.
Do not add STEP support yet.
```

## Codex

Best for:

- Implementing individual files
- Adding tests
- Generating CLI scripts
- Fixing errors

Prompt:

```text
Implement app/feature_extractor.py.

Requirements:
- Load STL files with trimesh.
- Extract volume, surface area, bounding box, vertices, faces, watertight status.
- Compute surface_area_to_volume_ratio when possible.
- Add a simple complexity classifier.
- Add a simple manufacturing process suggester.
- Return a plain Python dictionary.
- Include helpful exceptions.
```

## GitHub Copilot

Best for:

- Inline completion
- Small helper functions
- Type hints
- Fast endpoint generation

Use comments like:

```python
# Load an STL file with trimesh and return volume, surface area, bounding box, vertices, faces, and watertight status
```

---

# 16. Suggested Development Steps

## Day 1: Basic File Upload

Build:

- FastAPI app
- `/estimate` endpoint
- STL upload support
- Save file to `/uploads`

Success condition:

- You can upload a file from Swagger UI.

## Day 2: Feature Extraction

Build:

- `extract_stl_features()`
- Basic JSON output
- Error handling for invalid STL files

Success condition:

- API returns volume, area, bounding box, face count, and complexity.

## Day 3: LLM Integration

Build:

- Cost prompt
- LLM client
- JSON parsing
- Return prediction

Success condition:

- API returns extracted features and cost/time prediction.

## Day 4: Better Process Logic

Add:

- Machine/process classifier
- CNC vs 3D printing vs sheet metal logic
- Material and quantity inputs

Success condition:

- Different materials/quantities change the LLM estimate.

## Day 5: Save Results

Add:

- Save output JSON
- Optional SQLite table
- Simple history endpoint

Success condition:

- Each quote result is saved.

## Day 6-7: Demo + Paper Draft

Prepare:

- Example CAD files
- Screenshots
- Evaluation table
- Paper structure

---

# 17. Research Paper Structure

## Title

**FeatureForge: A Lightweight ETL Pipeline for LLM-Assisted Manufacturing Cost Estimation from CAD Files**

## Abstract

This paper presents a lightweight ETL pipeline that extracts geometric features from CAD files and uses a large language model to estimate manufacturing cost and lead time. The system converts 3D models into structured features including volume, surface area, bounding box dimensions, mesh complexity, and estimated manufacturability indicators. These features are passed to an LLM-based reasoning layer that predicts likely manufacturing processes, machine types, cost range, and lead time. A prototype implementation using FastAPI and Trimesh demonstrates the feasibility of integrating CAD feature extraction with LLM-based quoting workflows.

## Sections

1. Introduction
2. Background
3. Related Work
4. System Architecture
5. CAD Feature Extraction
6. LLM-Based Cost Prediction
7. Implementation
8. Evaluation
9. Limitations
10. Future Work
11. Conclusion

---

# 18. Evaluation Plan

Use 10-30 sample CAD files.

For each file, record:

| CAD File | Volume | Surface Area | Faces | Suggested Process | LLM Cost | Human Estimate | Error |
|---|---:|---:|---:|---|---:|---:|---:|

Metrics:

- Mean Absolute Error for cost
- Mean Absolute Error for lead time
- Process classification accuracy
- Human rating of explanation quality

---

# 19. Important Limitations

The MVP has limitations:

- STL does not contain exact CAD features like holes, pockets, tolerances, or threads.
- STL does not contain material information.
- STL does not contain surface finish or tolerance requirements.
- LLM estimates are approximate.
- Real factory quotes depend on:
  - machine availability
  - batch size
  - tooling
  - operator cost
  - region
  - finishing
  - inspection requirements

This is why the MVP should be described as an AI-assisted early quoting tool, not a final quote generator.

---

# 20. Better Version with STEP Files

After the MVP works, add STEP support.

## Why STEP is better

STEP files preserve real CAD topology:

- Faces
- Edges
- Cylinders
- Planes
- Holes
- Pockets
- Fillets
- Chamfers

## STEP Extraction Plan

Use:

- pythonOCC-core
- CadQuery
- Open Cascade

Extract:

- solid volume
- surface area
- number of solids
- face types
- cylindrical surfaces
- planar surfaces
- edge count
- hole candidates
- bounding box

Then send richer features to the LLM.

---

# 21. Future Improvements

## Better Cost Model

Use hybrid prediction:

```text
CAD Features
   ↓
XGBoost / Random Forest cost baseline
   ↓
LLM explanation layer
```

This is stronger than LLM-only prediction.

## Add Real Quote Dataset

Collect:

- CAD file
- material
- quantity
- process
- quoted price
- lead time
- supplier region
- machine used

## Fine-Tune Model

Fine-tune an open model to map:

```json
{
  "features": "...",
  "material": "...",
  "quantity": 10
}
```

to:

```json
{
  "cost": 150,
  "lead_time_days": 5,
  "process": "CNC milling"
}
```

---

# 22. Final MVP Definition

The first working version should be:

> A FastAPI app where a user uploads an STL CAD file, selects material and quantity, and receives extracted geometry features plus an LLM-generated manufacturing cost/time estimate with likely machine and process.

That is enough for:

- A class project
- A demo
- A research prototype
- A startup proof of concept
- A paper draft
