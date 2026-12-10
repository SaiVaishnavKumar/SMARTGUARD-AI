"""Sensor trust and fault injection schemas."""

from datetime import datetime
from typing import Any, Optional
from pydantic import BaseModel, Field

from app.schemas.common import ORMModel


class SensorChannelTrustResult(BaseModel):
    sensor_name: str
    display_name: str
    unit: str
    is_critical: bool
    current_reading: Optional[float]
    quality_status: str  # ACCEPTABLE, DEGRADED, UNRELIABLE
    trust_score: float
    trust_note: str
    fault_reason: Optional[str]
    detected_fault_types: list[str]
    detection_method: str
    window_size: int
    data_source: str
    timestamp: datetime


class SensorTrustAssessmentResponse(BaseModel):
    equipment_id: int
    equipment_code: str
    overall_trust_status: str
    overall_trust_score: float
    trust_disclaimer: str
    channels: list[SensorChannelTrustResult]
    assessed_at: datetime


class SensorQualityEventRead(ORMModel):
    id: int
    equipment_id: int
    sensor_name: str
    current_reading: Optional[float]
    quality_status: str
    trust_score: float
    fault_reason: Optional[str]
    detected_fault_types: list[str]
    detection_method: str
    window_size: int
    data_source: str
    assessed_at: datetime


class FaultInjectionRequest(BaseModel):
    equipment_id: int
    sensor_channel: str
    fault_type: str = Field(..., pattern="^(DROPOUT|FLATLINE|DRIFT|BIAS|NOISE|SPIKE)$")
    intensity: float = Field(default=1.0, gt=0.0, le=50.0)
    duration_seconds: int = Field(default=30, ge=5, le=3600)
    record_count: int = Field(default=25, ge=5, le=200)
    persist_to_measurements: bool = True


class FaultInjectionExperimentRead(ORMModel):
    id: int
    equipment_id: int
    sensor_channel: str
    fault_type: str
    intensity: float
    duration_seconds: int
    record_count: int
    status: str
    label_note: str
    trust_before: float
    trust_after: float
    detection_result: str
    detection_accuracy: Optional[float]
    original_signal: list[Any]
    modified_signal: list[Any]
    details: dict[str, Any]
    created_at: datetime
