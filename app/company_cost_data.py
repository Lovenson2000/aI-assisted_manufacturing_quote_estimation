from __future__ import annotations

import csv
import os
import statistics
from pathlib import Path
from typing import Any, Iterable


DEFAULT_COMPANY_COST_DIR = Path("data/company_costs")
MAX_ROWS_PER_FILE = 1000
MAX_MATCHES_IN_PROMPT = 8


MARKET_BENCHMARKS = {
    "CNC milling": {
        "hourly_rate_low": 40,
        "hourly_rate_high": 200,
        "currency": "USD",
        "source": "Market benchmark fallback from recent public CNC hourly-rate guides.",
        "source_urls": [
            "https://www.customproc.com/how-much-does-cnc-machining-cost-per-hour-guide/",
            "https://www.makercost.com/blog/cnc-machining-pricing",
        ],
    },
    "3D printing": {
        "hourly_rate_low": 2,
        "hourly_rate_high": 12,
        "currency": "USD",
        "source": "Market benchmark fallback from recent public 3D-printing pricing guides.",
        "source_urls": [
            "https://www.3dcraft.ee/en/articles/3d-printing-pricing-breakdown",
            "https://latestcost.com/3d-printing-cost-per-hour-practical-pricing/",
        ],
    },
    "high-resolution additive manufacturing": {
        "hourly_rate_low": 8,
        "hourly_rate_high": 25,
        "currency": "USD",
        "source": "Market benchmark fallback for SLA/SLS-style service pricing.",
        "source_urls": [
            "https://www.3dcraft.ee/en/articles/3d-printing-pricing-breakdown",
            "https://latestcost.com/3d-printing-cost-per-hour-practical-pricing/",
        ],
    },
    "sheet metal / laser cutting": {
        "hourly_rate_low": 60,
        "hourly_rate_high": 160,
        "currency": "USD",
        "source": "Market benchmark fallback for laser/plasma cutting service pricing.",
        "source_urls": [
            "https://smartbuy.alibaba.com/buyingguides/laser-cutting-services",
        ],
    },
}


def load_company_cost_evidence(
    features: dict[str, Any],
    material: str,
    quantity: int,
    currency: str,
) -> dict[str, Any]:
    data_dir = Path(os.getenv("COMPANY_COST_DATA_DIR", DEFAULT_COMPANY_COST_DIR)).resolve()
    process = _select_process(features)
    benchmark = MARKET_BENCHMARKS.get(process, MARKET_BENCHMARKS["CNC milling"])

    evidence: dict[str, Any] = {
        "source_priority": [
            "1. Matching company purchase orders and operations history",
            "2. Public market benchmark fallback",
            "3. Geometry-only heuristic fallback",
        ],
        "company_data_dir": str(data_dir),
        "company_data_status": "not_found",
        "company_files_found": [],
        "records_considered": 0,
        "matching_records": [],
        "historical_cost_statistics": None,
        "market_benchmark": {
            "process": process,
            **benchmark,
        },
        "warnings": [],
    }

    if not data_dir.exists():
        evidence["warnings"].append(
            "No company cost data directory found. Add CSV/XLSX purchase orders or operations files "
            f"under {data_dir}, or set COMPANY_COST_DATA_DIR."
        )
        return evidence

    files = sorted(
        path
        for path in data_dir.iterdir()
        if path.is_file() and path.suffix.lower() in {".csv", ".xlsx", ".xlsm"}
    )
    evidence["company_files_found"] = [str(path) for path in files]
    if not files:
        evidence["company_data_status"] = "empty"
        evidence["warnings"].append("Company cost data directory exists but contains no CSV/XLSX files.")
        return evidence

    rows: list[dict[str, Any]] = []
    for path in files:
        try:
            rows.extend(_read_cost_rows(path))
        except Exception as exc:
            evidence["warnings"].append(f"Could not read {path.name}: {exc}")

    evidence["records_considered"] = len(rows)
    if not rows:
        evidence["company_data_status"] = "unreadable"
        return evidence

    matches = _rank_matches(rows, features, material, currency)
    evidence["matching_records"] = matches[:MAX_MATCHES_IN_PROMPT]
    evidence["company_data_status"] = "matched" if matches else "no_match"
    evidence["historical_cost_statistics"] = _cost_statistics(matches, quantity, currency)

    if not matches:
        evidence["warnings"].append(
            "Company cost files were readable, but no rows matched the requested material/process/part."
        )

    return evidence


def _read_cost_rows(path: Path) -> list[dict[str, Any]]:
    if path.suffix.lower() == ".csv":
        return _read_csv_rows(path)
    return _read_excel_rows(path)


def _read_csv_rows(path: Path) -> list[dict[str, Any]]:
    with path.open("r", encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        return [_normalize_row(row, path.name) for _, row in zip(range(MAX_ROWS_PER_FILE), reader)]


def _read_excel_rows(path: Path) -> list[dict[str, Any]]:
    try:
        from openpyxl import load_workbook
    except ImportError as exc:
        raise RuntimeError("openpyxl is required to read Excel files; install requirements.txt") from exc

    workbook = load_workbook(path, read_only=True, data_only=True)
    sheet = workbook.active
    rows = sheet.iter_rows(values_only=True)
    headers = next(rows, None)
    if not headers:
        return []

    normalized_headers = [_normalize_key(str(header or "")) for header in headers]
    records: list[dict[str, Any]] = []
    for index, values in zip(range(MAX_ROWS_PER_FILE), rows):
        raw = {
            key: value
            for key, value in zip(normalized_headers, values)
            if key
        }
        records.append(_normalize_row(raw, path.name))
    return records


def _normalize_row(row: dict[str, Any], source_file: str) -> dict[str, Any]:
    normalized = {_normalize_key(key): value for key, value in row.items()}
    return {
        "source_file": source_file,
        "date": _first(normalized, "date", "po_date", "order_date", "created_at"),
        "vendor": _first(normalized, "vendor", "supplier", "shop", "company"),
        "part": _first(normalized, "part", "part_name", "item", "item_name", "description"),
        "description": _first(normalized, "description", "notes", "operation", "operation_description"),
        "material": _first(normalized, "material", "material_grade", "raw_material"),
        "process": _first(normalized, "process", "manufacturing_process", "operation_type", "machine_type"),
        "machine": _first(normalized, "machine", "machine_name", "work_center"),
        "quantity": _number(_first(normalized, "quantity", "qty", "order_qty")),
        "unit_cost": _money(_first(normalized, "unit_cost", "unit_price", "price_each", "cost_each")),
        "total_cost": _money(_first(normalized, "total_cost", "extended_cost", "po_total", "amount")),
        "currency": str(_first(normalized, "currency", "curr") or "").upper(),
        "lead_time_days": _number(_first(normalized, "lead_time_days", "lead_time", "days")),
        "machine_time_minutes": _number(
            _first(normalized, "machine_time_minutes", "cycle_time_minutes", "runtime_minutes")
        ),
        "setup_time_minutes": _number(_first(normalized, "setup_time_minutes", "setup_minutes")),
    }


def _rank_matches(
    rows: Iterable[dict[str, Any]],
    features: dict[str, Any],
    material: str,
    currency: str,
) -> list[dict[str, Any]]:
    object_tokens = _tokens(str(features.get("filename", "")))
    material_tokens = _tokens(material)
    process_tokens = _tokens(" ".join(features.get("suggested_processes") or []))
    scored: list[tuple[int, dict[str, Any]]] = []

    for row in rows:
        haystack = " ".join(str(row.get(key) or "") for key in ("part", "description", "material", "process", "machine"))
        row_tokens = _tokens(haystack)
        score = 0
        score += 5 * len(material_tokens & row_tokens)
        score += 4 * len(process_tokens & row_tokens)
        score += 3 * len(object_tokens & row_tokens)
        row_currency = str(row.get("currency") or "").upper()
        if row_currency and row_currency == currency.upper():
            score += 2
        if _row_unit_cost(row) is not None:
            score += 2
        if score > 0:
            compact = {key: value for key, value in row.items() if value not in (None, "")}
            compact["match_score"] = score
            scored.append((score, compact))

    scored.sort(key=lambda item: item[0], reverse=True)
    return [row for _, row in scored]


def _cost_statistics(matches: list[dict[str, Any]], quantity: int, currency: str) -> dict[str, Any] | None:
    unit_costs = [
        unit_cost
        for row in matches
        if (not row.get("currency") or str(row.get("currency")).upper() == currency.upper())
        for unit_cost in [_row_unit_cost(row)]
        if unit_cost is not None
    ]
    if not unit_costs:
        return None

    low_unit = min(unit_costs)
    high_unit = max(unit_costs)
    mean_unit = statistics.fmean(unit_costs)
    return {
        "matched_record_count": len(unit_costs),
        "unit_cost_low": round(low_unit, 2),
        "unit_cost_mean": round(mean_unit, 2),
        "unit_cost_high": round(high_unit, 2),
        "estimated_total_low_for_requested_quantity": round(low_unit * quantity, 2),
        "estimated_total_high_for_requested_quantity": round(high_unit * quantity, 2),
        "currency": currency,
    }


def _row_unit_cost(row: dict[str, Any]) -> float | None:
    unit_cost = row.get("unit_cost")
    if unit_cost is not None:
        return float(unit_cost)
    total_cost = row.get("total_cost")
    quantity = row.get("quantity")
    if total_cost is None or not quantity:
        return None
    return float(total_cost) / float(quantity)


def _select_process(features: dict[str, Any]) -> str:
    suggestions = features.get("suggested_processes") or []
    return suggestions[0] if suggestions else "CNC milling"


def _first(row: dict[str, Any], *keys: str) -> Any:
    for key in keys:
        value = row.get(key)
        if value not in (None, ""):
            return value
    return None


def _normalize_key(key: str) -> str:
    return key.strip().lower().replace(" ", "_").replace("-", "_")


def _tokens(value: str) -> set[str]:
    return {token for token in "".join(char.lower() if char.isalnum() else " " for char in value).split() if len(token) > 2}


def _number(value: Any) -> float | None:
    if value in (None, ""):
        return None
    try:
        return float(str(value).replace(",", "").strip())
    except ValueError:
        return None


def _money(value: Any) -> float | None:
    if value in (None, ""):
        return None
    cleaned = "".join(char for char in str(value) if char.isdigit() or char in ".-")
    return _number(cleaned)
