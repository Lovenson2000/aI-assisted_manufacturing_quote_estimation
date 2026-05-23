from pydantic import BaseModel, Field
from typing import Any, List, Optional


class BoundingBox(BaseModel):
    x_mm: float
    y_mm: float
    z_mm: float


class CADFeatures(BaseModel):
    filename: str
    file_type: str
    loader_notes: List[str] = Field(default_factory=list)
    volume_mm3: Optional[float]
    surface_area_mm2: Optional[float]
    bounding_box: BoundingBox
    max_dimension_mm: float
    min_dimension_mm: float
    envelope_volume_mm3: Optional[float] = None
    footprint_area_mm2: Optional[float] = None
    flatness_ratio: Optional[float] = None
    vertices: int
    faces: int
    is_watertight: bool
    convex_hull_volume_mm3: Optional[float]
    compactness: Optional[float]
    surface_area_to_volume_ratio: Optional[float]
    part_size_category: str
    complexity_level: str
    material_removal_difficulty: str
    thin_wall_risk: str
    setup_difficulty: str
    suggested_processes: List[str]
    quote_features: dict[str, Any] = Field(default_factory=dict)


class CostPrediction(BaseModel):
    manufacturing_process: str
    likely_machine: str
    estimated_cost_low: float
    estimated_cost_high: float
    currency: str = "USD"
    estimated_lead_time_days: float
    estimated_machine_time_minutes: Optional[float] = None
    setup_time_minutes: Optional[float] = None
    main_cost_drivers: List[str] = Field(default_factory=list)
    reasoning: str
    risk_notes: List[str] = Field(default_factory=list)


class EstimateResponse(BaseModel):
    features: CADFeatures
    cad_description: str
    cad_details: dict[str, Any]
    bom: dict[str, Any] = Field(default_factory=dict)
    cost_evidence: dict[str, Any] = Field(default_factory=dict)
    prediction: dict[str, Any]
