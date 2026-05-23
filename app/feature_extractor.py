from __future__ import annotations

from pathlib import Path

import numpy as np
import trimesh

from app.mesh_loader import CADMeshLoadError, load_cad_mesh
from app.process_classifier import (
    classify_complexity,
    classify_material_removal_difficulty,
    classify_part_size,
    classify_setup_difficulty,
    classify_thin_wall_risk,
    suggest_processes,
)


class CADFeatureExtractionError(ValueError):
    """Raised when a CAD mesh cannot be loaded or interpreted."""


def extract_stl_features(file_path: str | Path) -> dict:
    return extract_cad_features(file_path)


def extract_cad_features(file_path: str | Path) -> dict:
    path = Path(file_path)
    if not path.exists():
        raise CADFeatureExtractionError(f"CAD file does not exist: {path}")

    try:
        loaded = load_cad_mesh(path)
    except CADMeshLoadError as exc:
        raise CADFeatureExtractionError(str(exc)) from exc

    mesh = loaded.mesh

    if mesh.is_empty or len(mesh.vertices) == 0 or len(mesh.faces) == 0:
        raise CADFeatureExtractionError("The uploaded CAD file could not be loaded as a valid mesh.")

    bbox = mesh.bounding_box.extents
    if np.any(~np.isfinite(bbox)):
        raise CADFeatureExtractionError("The uploaded CAD file has invalid bounding box dimensions.")

    x_mm, y_mm, z_mm = [float(v) for v in bbox]
    volume = float(mesh.volume) if mesh.is_watertight and mesh.volume > 0 else None
    surface_area = float(mesh.area) if mesh.area > 0 else None
    convex_hull_volume = _safe_convex_hull_volume(mesh)
    compactness = _safe_ratio(volume, convex_hull_volume)
    sa_to_volume = _safe_ratio(surface_area, volume)
    max_dim = float(max(x_mm, y_mm, z_mm))
    min_dim = float(min(x_mm, y_mm, z_mm))
    faces = int(len(mesh.faces))
    envelope_volume = x_mm * y_mm * z_mm
    footprint_area = _footprint_area(x_mm, y_mm, z_mm)
    flatness_ratio = _safe_ratio(min_dim, max_dim)

    complexity_level = classify_complexity(
        faces=faces,
        surface_area_to_volume_ratio=sa_to_volume,
        is_watertight=bool(mesh.is_watertight),
        compactness=compactness,
    )

    return {
        "filename": path.name,
        "file_type": loaded.file_type,
        "loader_notes": loaded.loader_notes,
        "volume_mm3": volume,
        "surface_area_mm2": surface_area,
        "bounding_box": {"x_mm": x_mm, "y_mm": y_mm, "z_mm": z_mm},
        "max_dimension_mm": max_dim,
        "min_dimension_mm": min_dim,
        "envelope_volume_mm3": envelope_volume,
        "footprint_area_mm2": footprint_area,
        "flatness_ratio": flatness_ratio,
        "vertices": int(len(mesh.vertices)),
        "faces": faces,
        "is_watertight": bool(mesh.is_watertight),
        "convex_hull_volume_mm3": convex_hull_volume,
        "compactness": compactness,
        "surface_area_to_volume_ratio": sa_to_volume,
        "part_size_category": classify_part_size(max_dim),
        "complexity_level": complexity_level,
        "material_removal_difficulty": classify_material_removal_difficulty(
            volume,
            convex_hull_volume,
            complexity_level,
        ),
        "thin_wall_risk": classify_thin_wall_risk(min_dim, bool(mesh.is_watertight)),
        "setup_difficulty": classify_setup_difficulty(max_dim, complexity_level, faces),
        "suggested_processes": suggest_processes(
            x_mm,
            y_mm,
            z_mm,
            faces,
            bool(mesh.is_watertight),
            complexity_level,
        ),
        "quote_features": _build_quote_features(
            x_mm=x_mm,
            y_mm=y_mm,
            z_mm=z_mm,
            max_dim=max_dim,
            min_dim=min_dim,
            surface_area=surface_area,
            envelope_volume=envelope_volume,
            footprint_area=footprint_area,
            flatness_ratio=flatness_ratio,
            faces=faces,
            is_watertight=bool(mesh.is_watertight),
            complexity_level=complexity_level,
        ),
    }


def _safe_convex_hull_volume(mesh: trimesh.Trimesh) -> float | None:
    try:
        volume = float(mesh.convex_hull.volume)
    except Exception:
        return None
    return volume if volume > 0 else None


def _safe_ratio(numerator: float | None, denominator: float | None) -> float | None:
    if numerator is None or denominator is None or denominator <= 0:
        return None
    return float(numerator / denominator)


def _footprint_area(x_mm: float, y_mm: float, z_mm: float) -> float:
    dimensions = sorted([x_mm, y_mm, z_mm], reverse=True)
    return float(dimensions[0] * dimensions[1])


def _build_quote_features(
    *,
    x_mm: float,
    y_mm: float,
    z_mm: float,
    max_dim: float,
    min_dim: float,
    surface_area: float | None,
    envelope_volume: float,
    footprint_area: float,
    flatness_ratio: float | None,
    faces: int,
    is_watertight: bool,
    complexity_level: str,
) -> dict:
    return {
        "dimensions_summary": f"{x_mm:.1f} x {y_mm:.1f} x {z_mm:.1f} mm",
        "max_dimension_mm": round(max_dim, 2),
        "min_dimension_mm": round(min_dim, 2),
        "surface_area_cm2": round(surface_area / 100.0, 2) if surface_area is not None else None,
        "envelope_volume_cm3": round(envelope_volume / 1000.0, 2),
        "footprint_area_cm2": round(footprint_area / 100.0, 2),
        "flatness_ratio": round(flatness_ratio, 4) if flatness_ratio is not None else None,
        "mesh_face_count": faces,
        "mesh_repair_required": not is_watertight,
        "quote_complexity": complexity_level,
        "cost_time_implications": _cost_time_implications(
            max_dim=max_dim,
            min_dim=min_dim,
            flatness_ratio=flatness_ratio,
            faces=faces,
            is_watertight=is_watertight,
            complexity_level=complexity_level,
        ),
    }


def _cost_time_implications(
    *,
    max_dim: float,
    min_dim: float,
    flatness_ratio: float | None,
    faces: int,
    is_watertight: bool,
    complexity_level: str,
) -> list[str]:
    implications: list[str] = []
    if not is_watertight:
        implications.append("Mesh is not watertight; add engineering review or repair time before quoting additive/solid-volume processes.")
    if max_dim > 200:
        implications.append("Largest dimension is over 200 mm; check machine bed/work envelope and handling setup.")
    if min_dim < 3:
        implications.append("Very thin minimum dimension; laser/sheet processing may be plausible, but rigidity and tolerance risk are higher.")
    if flatness_ratio is not None and flatness_ratio < 0.05:
        implications.append("Part is very flat relative to its length/width; process choice may be closer to plate, sheet, routing, or relief machining than a full solid part.")
    if faces > 50000:
        implications.append("High mesh face count; CAM preparation, slicing, or toolpath generation may take longer.")
    if complexity_level in {"medium", "high"}:
        implications.append(f"{complexity_level.title()} geometry complexity increases setup and inspection uncertainty.")
    if not implications:
        implications.append("No major geometry-driven quote risks detected from the CAD mesh.")
    return implications
