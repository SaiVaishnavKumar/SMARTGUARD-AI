"""ML training, model registry, diagnostics, and explainability schemas."""

from datetime import datetime
from typing import Any, Optional
from pydantic import BaseModel, Field

from app.schemas.common import ORMModel


class TrainModelRequest(BaseModel):
    equipment_id: Optional[int] = None
    dataset_id: Optional[int] = None
    model_type: str = Field(default="ISOLATION_FOREST", pattern="^(ISOLATION_FOREST|RANDOM_FOREST|XGBOOST)$")
    feature_columns: Optional[list[str]] = None
    contamination: float = Field(default=0.1, gt=0.01, le=0.45)
    split_strategy: str = Field(default="CHRONOLOGICAL")


class ModelRegistryRead(ORMModel):
    id: int
    model_name: str
    model_type: str
    version: str
    feature_schema: str
    feature_columns: list[str]
    training_dataset: str
    artifact_path: str
    threshold: Optional[float]
    metrics: dict[str, Any]
    is_active: bool
    notes: Optional[str]
    created_at: datetime


class ModelTrainingRunRead(ORMModel):
    id: int
    model_id: Optional[int]
    dataset_id: Optional[int]
    model_type: str
    split_strategy: str
    train_count: int
    val_count: int
    test_count: int
    metrics: dict[str, Any]
    status: str
    duration_ms: float
    created_at: datetime


class DiagnosticRunRequest(BaseModel):
    equipment_id: int
    policy_mode: str = Field(default="TRUST_GATED_ML", pattern="^(THRESHOLD_ONLY|ML_ONLY|TRUST_GATED_ML)$")
    window_size: int = Field(default=20, ge=5, le=200)
    model_id: Optional[int] = None


class PredictionRead(ORMModel):
    id: int
    equipment_id: int
    model_id: Optional[int]
    model_version: str
    feature_schema: str
    data_source: str
    window_start: datetime
    window_end: datetime
    window_size: int
    policy_mode: str
    decision: str
    anomaly_score: Optional[float]
    predicted_class: Optional[str]
    class_scores: dict[str, Any]
    sensor_trust_summary: dict[str, Any]
    feature_contributions: dict[str, Any]
    explanation_summary: str
    created_at: datetime


class DiagnosticEventRead(ORMModel):
    id: int
    equipment_id: int
    prediction_id: Optional[int]
    policy_mode: str
    outcome: str
    distinction_category: str
    overall_trust_status: str
    missing_channels: list[str]
    sensor_fault_reasons: list[str]
    summary: str
    evidence: dict[str, Any]
    latency_ms: float
    created_at: datetime


class DiagnosticRunResponse(BaseModel):
    diagnostic: DiagnosticEventRead
    prediction: Optional[PredictionRead] = None
    trust_assessment: dict[str, Any]
    feature_values: dict[str, Any]
    explanations: dict[str, Any]
