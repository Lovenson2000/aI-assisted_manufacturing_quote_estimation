from __future__ import annotations


def classify_part_size(max_dimension_mm: float) -> str:
    if max_dimension_mm < 75:
        return "small"
    if max_dimension_mm < 300:
        return "medium"
    return "large"


def classify_complexity(
    faces: int,
    surface_area_to_volume_ratio: float | None,
    is_watertight: bool,
    compactness: float | None = None,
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

    if compactness is not None and compactness < 0.35:
        score += 1

    if not is_watertight:
        score += 1

    if score >= 4:
        return "high"
    if score >= 2:
        return "medium"
    return "low"


def classify_material_removal_difficulty(
    volume_mm3: float | None,
    convex_hull_volume_mm3: float | None,
    complexity_level: str,
) -> str:
    if volume_mm3 is None or convex_hull_volume_mm3 is None or convex_hull_volume_mm3 <= 0:
        return "unknown"

    fill_ratio = volume_mm3 / convex_hull_volume_mm3
    if fill_ratio < 0.35 or complexity_level == "high":
        return "high"
    if fill_ratio < 0.65 or complexity_level == "medium":
        return "medium"
    return "low"


def classify_thin_wall_risk(min_dimension_mm: float, is_watertight: bool) -> str:
    if not is_watertight:
        return "unknown"
    if min_dimension_mm < 2:
        return "high"
    if min_dimension_mm < 5:
        return "medium"
    return "low"


def classify_setup_difficulty(max_dimension_mm: float, complexity_level: str, faces: int) -> str:
    if max_dimension_mm > 500 or complexity_level == "high" or faces > 8000:
        return "high"
    if max_dimension_mm > 200 or complexity_level == "medium" or faces > 2000:
        return "medium"
    return "low"


def suggest_processes(
    x_mm: float,
    y_mm: float,
    z_mm: float,
    faces: int,
    is_watertight: bool,
    complexity_level: str,
) -> list[str]:
    max_dim = max(x_mm, y_mm, z_mm)
    min_dim = min(x_mm, y_mm, z_mm)
    processes: list[str] = []

    if is_watertight:
        processes.append("3D printing")

    if max_dim < 500 and min_dim > 2:
        processes.append("CNC milling")

    if min_dim < 5 and max_dim > 100:
        processes.append("sheet metal / laser cutting")

    if faces > 3000 or complexity_level == "high":
        processes.append("high-resolution additive manufacturing")

    if max_dim < 100 and is_watertight and complexity_level in {"medium", "high"}:
        processes.append("SLA/SLS prototyping")

    if not processes:
        processes.append("manual engineering review required")

    return processes
