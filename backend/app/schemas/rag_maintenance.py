"""Knowledge base RAG, Maintenance Copilot, Alerts, Reports, and ESP32 Device schemas."""

from datetime import datetime
from typing import Any, Optional
from pydantic import BaseModel, Field

from app.schemas.common import ORMModel


class KnowledgeDocumentRead(ORMModel):
    id: int
    title: str
    filename: str
    document_type: str
    is_approved: bool
    chunk_count: int
    metadata_info: dict[str, Any]
    created_at: datetime


class CopilotQueryRequest(BaseModel):
    query: str = Field(..., min_length=3, max_length=2000)
    equipment_id: Optional[int] = None
    diagnostic_event_id: Optional[int] = None
    top_k: int = Field(default=4, ge=1, le=10)


class CitationSnippet(BaseModel):
    chunk_id: int
    document_id: int
    document_title: str
    section_title: str
    page_number: int
    similarity_score: float
    excerpt: str


class CopilotStructuredAnswer(BaseModel):
    observed_evidence: str
    possible_interpretation: str
    recommended_inspection: str
    supporting_documents: list[CitationSnippet]
    uncertainty: str
    human_review_required: str


class LLMResponseRead(ORMModel):
    id: int
    equipment_id: Optional[int]
    diagnostic_event_id: Optional[int]
    query: str
    provider_mode: str
    structured_response: dict[str, Any]
    cited_chunk_ids: list[int]
    human_review_required: bool
    human_approved: bool
    created_at: datetime


class AlertCreate(BaseModel):
    equipment_id: int
    sensor_name: Optional[str] = None
    severity: str = Field(..., pattern="^(INFO|WARNING|CRITICAL)$")
    category: str = Field(..., pattern="^(SENSOR_FAULT|MACHINE_ANOMALY|CRITICAL_READING|COMMUNICATION_FAILURE|MODEL_WARNING)$")
    title: str = Field(..., min_length=3, max_length=200)
    message: str
    triggering_measurements: dict[str, Any] = Field(default_factory=dict)


class AlertActionRequest(BaseModel):
    assigned_to: Optional[str] = None
    maintenance_notes: Optional[str] = None
    actor: Optional[str] = None


class AlertRead(ORMModel):
    id: int
    equipment_id: int
    sensor_name: Optional[str]
    severity: str
    category: str
    title: str
    message: str
    triggering_measurements: dict[str, Any]
    status: str
    assigned_to: Optional[str]
    maintenance_notes: Optional[str]
    resolution_history: list[dict[str, Any]]
    acknowledged_at: Optional[datetime]
    resolved_at: Optional[datetime]
    created_at: datetime


class MaintenanceLogCreate(BaseModel):
    equipment_id: int
    alert_id: Optional[int] = None
    action_type: str = Field(default="INSPECTION")
    performed_by: str = Field(default="Maintenance Engineer")
    human_approved: bool = True
    notes: str = Field(..., min_length=3)
    outcome: str = Field(default="COMPLETED")


class MaintenanceLogRead(ORMModel):
    id: int
    equipment_id: int
    alert_id: Optional[int]
    action_type: str
    performed_by: str
    human_approved: bool
    notes: str
    outcome: str
    created_at: datetime


class DeviceCreate(BaseModel):
    device_id: str = Field(..., min_length=3, max_length=64)
    equipment_id: Optional[int] = None
    hardware_type: str = Field(default="ESP32_DEVKIT_V1")
    firmware_version: str = Field(default="1.0.0")
    auth_token: str = Field(default="esp32-dev-token-001", min_length=8)
    sensor_mapping: dict[str, Any] = Field(
        default_factory=lambda: {
            "temperature": "DS18B20",
            "vibration": "ADXL345",
            "rpm": "A3144",
            "current": "ACS712/INA219",
        }
    )


class DeviceRead(ORMModel):
    id: int
    device_id: str
    equipment_id: Optional[int]
    hardware_type: str
    firmware_version: str
    status: str
    phase_label: str
    last_sequence_number: Optional[int]
    last_heartbeat_at: Optional[datetime]
    sensor_mapping: dict[str, Any]
    created_at: datetime


class DeviceTelemetryPayload(BaseModel):
    device_id: str
    sequence_number: int = Field(..., ge=0)
    timestamp: datetime
    firmware_version: str
    temperature: Optional[float] = None
    vibration: Optional[float] = None
    rpm: Optional[float] = None
    current: Optional[float] = None
    units: dict[str, str] = Field(default_factory=dict)


class ComparativeEvaluationRequest(BaseModel):
    equipment_id: Optional[int] = None
    dataset_id: Optional[int] = None
    sample_limit: int = Field(default=120, ge=20, le=1000)


class EvaluationReportRunRead(ORMModel):
    id: int
    equipment_id: Optional[int]
    dataset_name: str
    sample_count: int
    comparison_metrics: dict[str, Any]
    sensor_fault_metrics: dict[str, Any]
    system_metrics: dict[str, Any]
    rag_metrics: dict[str, Any]
    created_at: datetime
