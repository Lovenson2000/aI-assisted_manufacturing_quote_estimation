# CAD Cost Estimator MVP

FastAPI application for estimating manufacturing cost and lead time from CAD mesh files.

The app extracts geometry from a CAD mesh, builds a plain-English CAD summary, estimates a manufacturing BOM, checks company RFQ/PO/operations history when available, and returns a cost and lead-time prediction.

## Features

- Extracts STL and OBJ geometry with `trimesh`.
- Supports FBX and BLEND as optional imports when the Blender CLI is installed and available as `blender` on PATH.
- Produces a CAD description from filename and mesh features.
- Classifies manufacturability signals such as size, complexity, setup difficulty, thin-wall risk, and suggested processes.
- Builds a quote-facing `quote_features` summary for managers and LLM prompts.
- Builds an estimated manufacturing BOM from selected material, quantity, geometry, and likely process.
- Uses company purchase-order, RFQ, receipt, or operations history from CSV/XLSX files when available.
- Falls back to market benchmark rates and local heuristics when company data or an LLM key is unavailable.
- Saves estimates to `outputs/`.

## Setup

Requires Python 3.10 or newer. Python 3.13 works.

```bash
/opt/homebrew/bin/python3 -m venv venv
source venv/bin/activate
python --version
pip install -r requirements.txt
```

If `pip install -r requirements.txt` fails with `No matching distribution found for numpy==2.2.1`, the virtual environment was created with an older Python. Delete and recreate the venv with Python 3.10+:

```bash
deactivate 2>/dev/null || true
rm -rf venv
/opt/homebrew/bin/python3 -m venv venv
source venv/bin/activate
python --version
pip install -r requirements.txt
```

Optional `.env`:

```env
OPENAI_API_KEY=your_api_key_here
OPENAI_MODEL=gpt-4o-mini
COMPANY_COST_DATA_DIR=data/company_costs
```

If `OPENAI_API_KEY` is not set, the app uses the local heuristic estimator.

## Run

```bash
source venv/bin/activate
python -m uvicorn app.main:app --reload
```

Open:

```text
http://localhost:8000/docs
```

Use `python -m uvicorn` instead of plain `uvicorn` so the app runs with the active virtual environment. If the traceback mentions `/opt/homebrew/Cellar/python@3.9` or `/opt/homebrew/lib/python3.9`, you are running the global Python 3.9 executable instead of the project venv.

## Command Line Usage

Place supported CAD mesh files in `3d_files/`, then run:

```bash
venv/bin/python -m app.process_file "3d_files/helmet.obj" --material "Aluminum 6061" --quantity 2 --no-llm
```

If the filename is not found in the project root, the app also checks `3d_files/`, so `helmet.obj` works as shorthand for `3d_files/helmet.obj`.

Remove `--no-llm` to use the configured OpenAI model.

## API Endpoints

- `GET /`: health check.
- `GET /files`: list supported CAD mesh files found in the project directory.
- `POST /estimate-file`: estimate a local CAD mesh file by filename.
- `GET /estimate-file`: estimate a local CAD mesh file by query string.
- `POST /estimate`: upload a supported CAD mesh file and estimate it.
- `GET /history`: list saved estimates from `outputs/`.

## Response Sections

- `features`: extracted CAD mesh geometry and manufacturability features.
- `cad_description`: plain-English description inferred from filename and mesh.
- `cad_details`: object name, size, color availability note, similar model guesses, and image links.
- `bom`: estimated manufacturing bill of materials.
- `cost_evidence`: company data matches, historical statistics, and market fallback information.
- `prediction`: estimated process, machine, cost range, lead time, machine time, setup time, drivers, and risk notes.

## Extracted CAD Features

The extractor currently supports `.stl` and `.obj` directly. `.fbx` and `.blend` require Blender CLI conversion. It returns:

- Basic file info: `filename`, `file_type`, `loader_notes`
- Dimensions: `bounding_box`, `max_dimension_mm`, `min_dimension_mm`
- Geometry: `volume_mm3`, `surface_area_mm2`, `envelope_volume_mm3`, `footprint_area_mm2`, `flatness_ratio`
- Mesh quality: `vertices`, `faces`, `is_watertight`, `convex_hull_volume_mm3`, `compactness`, `surface_area_to_volume_ratio`
- Manufacturing classification: `part_size_category`, `complexity_level`, `material_removal_difficulty`, `thin_wall_risk`, `setup_difficulty`, `suggested_processes`
- Quote summary: `quote_features`

`quote_features` includes manager-friendly fields such as:

- `dimensions_summary`
- `surface_area_cm2`
- `envelope_volume_cm3`
- `footprint_area_cm2`
- `mesh_repair_required`
- `quote_complexity`
- `cost_time_implications`

## BOM

The BOM is an estimated manufacturing BOM. Mesh files do not contain a true BOM, material grade, fasteners, inserts, coatings, packaging, or assembly structure.

The generated `bom` includes:

- `bom_type`
- `confidence`
- `process_basis`
- `requested_quantity`
- `primary_material`
- `items`
- `assumptions`
- `warnings`

Typical BOM items include:

- Primary raw material, such as billet, plate, sheet, bar stock, resin, filament, or powder.
- Estimated stock size, raw volume, and mass when material density is known.
- Tooling and consumables such as cutting tools, coolant, fixturing, assist gas, support material, and finishing supplies.

## Company Cost Data

For better accuracy, place historical purchase orders, RFQs, receipts, supplier quotes, or operations exports in:

```text
data/company_costs/
```

Supported file types:

- `.csv`
- `.xlsx`
- `.xlsm`

You can point to another private folder:

```env
COMPANY_COST_DATA_DIR=/path/to/company/cost/history
```

Recognized columns include:

- `part`, `part_name`, `item`, `description`
- `material`, `material_grade`, `raw_material`
- `process`, `manufacturing_process`, `operation_type`, `machine_type`
- `machine`, `machine_name`, `work_center`
- `quantity`, `qty`, `order_qty`
- `unit_cost`, `unit_price`, `price_each`, `cost_each`
- `total_cost`, `extended_cost`, `po_total`, `amount`
- `currency`
- `lead_time_days`, `lead_time`
- `machine_time_minutes`, `cycle_time_minutes`, `runtime_minutes`
- `setup_time_minutes`, `setup_minutes`
- `vendor`, `supplier`, `date`, `quote_id`, `rfq_id`, `po_number`, `invoice_number`

Optional geometry columns improve matching:

- `x_mm`, `y_mm`, `z_mm`
- `max_dimension_mm`, `min_dimension_mm`
- `volume_mm3`
- `surface_area_mm2`
- `faces`
- `complexity_level`
- `part_size_category`

## Cost Source Priority

The estimator uses this order:

1. Matching company RFQ/PO/operations history.
2. Public market benchmark fallback.
3. Geometry-only local heuristic.

The response includes `cost_source`, `source_confidence`, and `source_evidence_summary` so the user can see why the estimate was chosen.

## Limitations

- Supported direct mesh formats are `.stl` and `.obj`.
- `.fbx` and `.blend` require Blender CLI conversion.
- Mesh files do not include tolerances, threads, surface finish, real material, coatings, inserts, or assembly structure.
- Non-watertight meshes cannot provide reliable solid volume.
- The BOM is an estimate, not an engineering-approved purchasing BOM.
- Treat outputs as early RFQ guidance, not a final supplier quote.
