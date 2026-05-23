from __future__ import annotations

from typing import Any


DENSITY_G_PER_CM3 = {
    "aluminum": 2.7,
    "aluminium": 2.7,
    "6061": 2.7,
    "steel": 7.85,
    "stainless": 8.0,
    "brass": 8.5,
    "copper": 8.96,
    "titanium": 4.5,
    "pla": 1.24,
    "abs": 1.04,
    "nylon": 1.15,
    "resin": 1.1,
}


def build_material_bom(features: dict[str, Any], material: str, quantity: int) -> dict[str, Any]:
    quantity = max(quantity, 1)
    process = _select_process(features)
    bbox = features.get("bounding_box") or {}
    x_mm = float(bbox.get("x_mm") or 0)
    y_mm = float(bbox.get("y_mm") or 0)
    z_mm = float(bbox.get("z_mm") or 0)
    min_dim = float(features.get("min_dimension_mm") or min(x_mm, y_mm, z_mm, 0))
    footprint_area = float(features.get("footprint_area_mm2") or _footprint_area(x_mm, y_mm, z_mm))
    envelope_volume = float(features.get("envelope_volume_mm3") or x_mm * y_mm * z_mm)
    part_volume = features.get("volume_mm3")
    is_watertight = bool(features.get("is_watertight"))

    primary = _primary_material_item(
        process=process,
        material=material,
        quantity=quantity,
        x_mm=x_mm,
        y_mm=y_mm,
        z_mm=z_mm,
        min_dim=min_dim,
        footprint_area_mm2=footprint_area,
        envelope_volume_mm3=envelope_volume,
        part_volume_mm3=float(part_volume) if part_volume else None,
        is_watertight=is_watertight,
    )
    consumables = _consumables(process)
    warnings = [
        "Mesh files do not contain a true BOM, material grade, fasteners, coatings, packaging, or assembly structure.",
        "This BOM is estimated from geometry, selected material, quantity, and likely manufacturing process.",
    ]
    if not is_watertight:
        warnings.append(
            "Mesh is not watertight, so solid material volume is estimated from the bounding envelope or stock size."
        )

    return {
        "bom_type": "estimated_manufacturing_bom",
        "source": "cad_mesh_geometry_plus_customer_material_and_quantity",
        "confidence": "medium" if is_watertight else "low",
        "process_basis": process,
        "requested_quantity": quantity,
        "primary_material": material,
        "items": [primary, *consumables],
        "assumptions": _assumptions(process),
        "warnings": warnings,
    }


def _primary_material_item(
    *,
    process: str,
    material: str,
    quantity: int,
    x_mm: float,
    y_mm: float,
    z_mm: float,
    min_dim: float,
    footprint_area_mm2: float,
    envelope_volume_mm3: float,
    part_volume_mm3: float | None,
    is_watertight: bool,
) -> dict[str, Any]:
    density = _density(material)
    if process == "sheet metal / laser cutting":
        sheet_area_mm2 = footprint_area_mm2 * quantity * 1.15
        raw_volume_mm3 = sheet_area_mm2 * max(min_dim, 0.1)
        return _item(
            name=f"{material} sheet or plate stock",
            role="primary raw material",
            quantity_summary=f"{sheet_area_mm2 / 100.0:.2f} cm2 sheet area at about {min_dim:.2f} mm thickness",
            raw_volume_mm3=raw_volume_mm3,
            density_g_per_cm3=density,
            waste_factor=0.15,
            notes=[
                "Uses footprint area plus nesting/kerf allowance.",
                "Confirm real stock thickness and grain/finish requirements before purchase.",
            ],
        )

    if process in {"3D printing", "high-resolution additive manufacturing", "SLA/SLS prototyping"}:
        base_volume = part_volume_mm3 if part_volume_mm3 is not None else envelope_volume_mm3 * 0.35
        waste_factor = 0.2 if is_watertight else 0.35
        raw_volume_mm3 = base_volume * quantity * (1 + waste_factor)
        return _item(
            name=f"{material} print material",
            role="primary print material",
            quantity_summary=f"{raw_volume_mm3 / 1000.0:.2f} cm3 including support/waste allowance",
            raw_volume_mm3=raw_volume_mm3,
            density_g_per_cm3=density,
            waste_factor=waste_factor,
            notes=[
                "Uses mesh volume when watertight; otherwise estimates filled volume from the bounding envelope.",
                "Support material depends on orientation and printer technology.",
            ],
        )

    allowance_mm = 6.0
    stock_x = max(x_mm + allowance_mm, x_mm)
    stock_y = max(y_mm + allowance_mm, y_mm)
    stock_z = max(z_mm + allowance_mm, z_mm)
    raw_volume_mm3 = stock_x * stock_y * stock_z * quantity
    return _item(
        name=f"{material} billet, plate, or bar stock",
        role="primary raw material",
        quantity_summary=f"{quantity} blank(s), approx. {stock_x:.1f} x {stock_y:.1f} x {stock_z:.1f} mm each",
        raw_volume_mm3=raw_volume_mm3,
        density_g_per_cm3=density,
        waste_factor=None,
        notes=[
            "Adds machining allowance to the bounding box for workholding and cleanup.",
            "Confirm actual stock form, datum strategy, and fixture allowance before purchase.",
        ],
    )


def _item(
    *,
    name: str,
    role: str,
    quantity_summary: str,
    raw_volume_mm3: float,
    density_g_per_cm3: float | None,
    waste_factor: float | None,
    notes: list[str],
) -> dict[str, Any]:
    volume_cm3 = raw_volume_mm3 / 1000.0
    mass_kg = (volume_cm3 * density_g_per_cm3 / 1000.0) if density_g_per_cm3 else None
    return {
        "name": name,
        "role": role,
        "quantity": quantity_summary,
        "estimated_raw_volume_cm3": round(volume_cm3, 2),
        "estimated_mass_kg": round(mass_kg, 3) if mass_kg is not None else None,
        "density_g_per_cm3": density_g_per_cm3,
        "waste_factor": waste_factor,
        "notes": notes,
    }


def _consumables(process: str) -> list[dict[str, Any]]:
    if process == "CNC milling":
        return [
            _consumable("Cutting tools/end mills", "tooling", "As needed based on toolpath and material."),
            _consumable("Coolant/lubricant", "shop consumable", "As needed during machining."),
            _consumable("Fixturing/workholding material", "setup consumable", "Soft jaws, clamps, tabs, or sacrificial plate if required."),
            _consumable("Deburring/finishing supplies", "finishing consumable", "Abrasives or hand-finishing tools."),
        ]
    if process == "sheet metal / laser cutting":
        return [
            _consumable("Assist gas", "machine consumable", "Nitrogen, oxygen, or compressed air depending on edge requirements."),
            _consumable("Deburring/edge finishing supplies", "finishing consumable", "Abrasives or tumbling media if edge finish is required."),
        ]
    if process in {"3D printing", "high-resolution additive manufacturing", "SLA/SLS prototyping"}:
        return [
            _consumable("Support material or powder/resin handling allowance", "print consumable", "Depends on print orientation and technology."),
            _consumable("Post-processing supplies", "finishing consumable", "Wash/cure media, blasting media, or support removal tools."),
        ]
    return [_consumable("Engineering review allowance", "planning item", "Required because process selection is uncertain.")]


def _consumable(name: str, role: str, quantity: str) -> dict[str, Any]:
    return {
        "name": name,
        "role": role,
        "quantity": quantity,
        "estimated_raw_volume_cm3": None,
        "estimated_mass_kg": None,
        "density_g_per_cm3": None,
        "waste_factor": None,
        "notes": [],
    }


def _assumptions(process: str) -> list[str]:
    return [
        f"BOM is based on the selected process basis: {process}.",
        "Customer-selected material is treated as the primary material.",
        "No fasteners, inserts, coatings, packaging, or purchased subcomponents are inferred from mesh geometry.",
        "Final BOM should be checked against engineering drawings, tolerances, finish, and supplier requirements.",
    ]


def _select_process(features: dict[str, Any]) -> str:
    suggestions = features.get("suggested_processes") or []
    for process in ("CNC milling", "sheet metal / laser cutting", "high-resolution additive manufacturing", "3D printing"):
        if process in suggestions:
            return process
    return suggestions[0] if suggestions else "manual engineering review required"


def _density(material: str) -> float | None:
    text = material.lower()
    for token, density in DENSITY_G_PER_CM3.items():
        if token in text:
            return density
    return None


def _footprint_area(x_mm: float, y_mm: float, z_mm: float) -> float:
    dimensions = sorted([x_mm, y_mm, z_mm], reverse=True)
    return dimensions[0] * dimensions[1]
