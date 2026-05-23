from __future__ import annotations

import re
from urllib.parse import quote_plus
from typing import Any


def describe_cad_file(features: dict[str, Any]) -> str:
    details = build_cad_details(features)
    return details["description"]


def build_cad_details(features: dict[str, Any]) -> dict[str, Any]:
    filename = str(features.get("filename") or "uploaded CAD mesh")
    file_type = str(features.get("file_type") or "cad").upper()
    object_name = _humanize_filename(filename)
    bbox = features.get("bounding_box") or {}
    dimensions = _format_dimensions(bbox)
    part_size = features.get("part_size_category", "unknown-size")
    complexity = features.get("complexity_level", "unknown-complexity")
    watertight = "watertight" if features.get("is_watertight") else "not watertight"
    processes = features.get("suggested_processes") or []
    process_text = ", ".join(processes) if processes else "manual engineering review"

    description = (
        f"This CAD file appears to be a {object_name} {file_type} mesh. "
        f"It is a {part_size}, {complexity}-complexity part with approximate dimensions "
        f"{dimensions}. The mesh is {watertight}, has {features.get('faces', 0)} faces, "
        f"and is likely suitable for {process_text}. "
        "Because mesh files contain geometry only, this description is inferred from "
        "the filename and extracted geometry, not exact semantic CAD recognition."
    )
    simple_description = (
        f"A {part_size} {object_name} model with approximate dimensions {dimensions}."
    )

    return {
        "object_name": object_name,
        "description": description,
        "simple_description": simple_description,
        "color": {
            "value": None,
            "note": "Color/material appearance is not used for cost extraction from mesh data.",
        },
        "size": {
            "category": part_size,
            "dimensions_mm": {
                "x": _as_float(bbox.get("x_mm")),
                "y": _as_float(bbox.get("y_mm")),
                "z": _as_float(bbox.get("z_mm")),
            },
            "formatted": dimensions,
        },
        "similar_models": _similar_models(object_name),
        "image_links": _image_links(object_name),
    }


def _format_dimensions(bbox: dict[str, Any]) -> str:
    x_mm = _as_float(bbox.get("x_mm"))
    y_mm = _as_float(bbox.get("y_mm"))
    z_mm = _as_float(bbox.get("z_mm"))
    return f"{x_mm:.1f} x {y_mm:.1f} x {z_mm:.1f} mm"


def _humanize_filename(filename: str) -> str:
    stem = filename.rsplit("/", 1)[-1].rsplit(".", 1)[0]
    stem = re.sub(r"(?i)(stl|obj|fbx|blend)$", "", stem)
    stem = re.sub(r"[_\-]+", " ", stem)
    stem = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", stem)
    stem = stem.strip()

    if not stem:
        return "CAD part"

    compact = stem.replace(" ", "").lower()
    known_names = {
        "teamug": "tea mug",
        "coffeemug": "coffee mug",
        "cup": "cup",
        "bracket": "bracket",
        "gear": "gear",
        "housing": "housing",
        "enclosure": "enclosure",
        "mount": "mount",
    }
    for token, label in known_names.items():
        if token in compact:
            return label

    return stem.lower()


def _similar_models(object_name: str) -> list[str]:
    compact = object_name.replace(" ", "").lower()
    if "mug" in compact:
        return ["coffee mug", "tea cup", "ceramic mug", "handled cup"]
    if "cup" in compact:
        return ["drinking cup", "tea cup", "small container"]
    if "gear" in compact:
        return ["spur gear", "machine gear", "toothed wheel"]
    if "bracket" in compact:
        return ["mounting bracket", "angle bracket", "support bracket"]
    if "housing" in compact or "enclosure" in compact:
        return ["electronics enclosure", "protective housing", "device case"]
    if "mount" in compact:
        return ["mounting plate", "fixture mount", "support mount"]
    return [f"{object_name} CAD model", f"{object_name} mesh model", f"{object_name} 3D print"]


def _image_links(object_name: str) -> dict[str, str]:
    query = quote_plus(f"{object_name} CAD mesh model")
    return {
        "google_images": f"https://www.google.com/search?tbm=isch&q={query}",
        "thingiverse": f"https://www.thingiverse.com/search?q={query}&type=things",
        "printables": f"https://www.printables.com/search/models?q={query}",
    }


def _as_float(value: Any) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0
