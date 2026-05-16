from __future__ import annotations

from pathlib import Path

import numpy as np
import trimesh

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
    path = Path(file_path)
    if not path.exists():
        raise CADFeatureExtractionError(f"CAD file does not exist: {path}")
    if path.suffix.lower() != ".stl":
        raise CADFeatureExtractionError("Only STL files are supported in the MVP.")

    try:
        mesh = trimesh.load_mesh(path, force="mesh")
    except Exception as exc:
        raise CADFeatureExtractionError("The uploaded CAD file could not be loaded as STL.") from exc

    if mesh.is_empty or len(mesh.vertices) == 0 or len(mesh.faces) == 0:
        raise CADFeatureExtractionError("The uploaded CAD file could not be loaded as a valid mesh.")

    bbox = mesh.bounding_box.extents
    if np.any(~np.isfinite(bbox)):
        raise CADFeatureExtractionError("The uploaded STL has invalid bounding box dimensions.")

    x_mm, y_mm, z_mm = [float(v) for v in bbox]
    volume = float(mesh.volume) if mesh.is_watertight and mesh.volume > 0 else None
    surface_area = float(mesh.area) if mesh.area > 0 else None
    convex_hull_volume = _safe_convex_hull_volume(mesh)
    compactness = _safe_ratio(volume, convex_hull_volume)
    sa_to_volume = _safe_ratio(surface_area, volume)
    max_dim = float(max(x_mm, y_mm, z_mm))
    min_dim = float(min(x_mm, y_mm, z_mm))
    faces = int(len(mesh.faces))

    complexity_level = classify_complexity(
        faces=faces,
        surface_area_to_volume_ratio=sa_to_volume,
        is_watertight=bool(mesh.is_watertight),
        compactness=compactness,
    )

    return {
        "filename": path.name,
        "file_type": "stl",
        "volume_mm3": volume,
        "surface_area_mm2": surface_area,
        "bounding_box": {"x_mm": x_mm, "y_mm": y_mm, "z_mm": z_mm},
        "max_dimension_mm": max_dim,
        "min_dimension_mm": min_dim,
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
