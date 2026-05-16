# CAD Cost Estimator MVP

FastAPI MVP for AI-assisted manufacturing quote estimation from STL files.

## What It Does

- Processes an STL CAD file placed in this project directory.
- Extracts mesh features with `trimesh`.
- Classifies basic manufacturability indicators.
- Sends the features to an OpenAI-compatible LLM when `OPENAI_API_KEY` is configured.
- Falls back to a local heuristic estimate when no LLM key is available.
- Saves quote outputs to `outputs/`.

## Setup

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Edit `.env` if you want LLM-backed estimates:

```env
OPENAI_API_KEY=your_api_key_here
OPENAI_MODEL=gpt-4o-mini
```

## Run

```bash
uvicorn app.main:app --reload
```

Open:

```text
http://localhost:8000/docs
```

Place an STL file in this project directory, for example:

```text
teamugstl.stl
```

Then use `POST /estimate-file` with:

- `filename`: for example `teamugstl.stl`
- `material`: for example `Aluminum 6061`
- `quantity`: for example `10`
- `currency`: for example `USD`
- `use_llm`: `true` or `false`

You can also call it directly:

```text
http://localhost:8000/estimate-file?filename=teamugstl.stl&material=Aluminum%206061&quantity=1&currency=USD&use_llm=false
```

Or run it from the terminal:

```bash
venv/bin/python -m app.process_file teamugstl.stl --material "Aluminum 6061" --quantity 1 --no-llm
```

The upload endpoint is still available as a secondary option. Use `POST /estimate` with:

- `file`: `.stl`
- `material`: for example `Aluminum 6061`
- `quantity`: for example `10`
- `currency`: for example `USD`
- `use_llm`: `true` or `false`

## API Endpoints

- `GET /`: health check.
- `GET /files`: list `.stl` files found in the project directory.
- `POST /estimate-file`: estimate a local `.stl` file by filename.
- `GET /estimate-file`: estimate a local `.stl` file by query string.
- `POST /estimate`: upload an STL and return extracted features plus a quote estimate.
- `GET /history`: list saved quote outputs.

## Limitations

This MVP only supports STL. STL files do not include tolerances, exact feature topology, threads, material, surface finish, or inspection requirements. Treat the output as an early RFQ estimate, not a final supplier quote.
# aI-assisted_manufacturing_quote_estimation
