"""Normalized SQLAlchemy ORM entities for SMARTGUARD AI."""

from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(50), default="engineer", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Equipment(Base):
    __tablename__ = "equipment"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    equipment_code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    equipment_type: Mapped[str] = mapped_column(String(100), nullable=False)
    location: Mapped[str] = mapped_column(String(160), default="Bay A - Lab Bench", nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    operating_status: Mapped[str] = mapped_column(String(40), default="RUNNING", nullable=False)
    health_status: Mapped[str] = mapped_column(String(40), default="HEALTHY", nullable=False)
    trust_status: Mapped[str] = mapped_column(String(40), default="ACCEPTABLE", nullable=False)
    sampling_frequency_hz: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    data_source_mode: Mapped[str] = mapped_column(String(40), default="DEMO", nullable=False)
    last_updated_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    sensors: Mapped[list["SensorDefinition"]] = relationship(
        back_populates="equipment", cascade="all, delete-orphan"
    )
    devices: Mapped[list["Device"]] = relationship(
        back_populates="equipment", cascade="all, delete-orphan"
    )


class SensorDefinition(Base):
    __tablename__ = "sensor_definitions"
    __table_args__ = (
        UniqueConstraint("equipment_id", "channel_name", name="uq_equipment_channel"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    equipment_id: Mapped[int] = mapped_column(ForeignKey("equipment.id", ondelete="CASCADE"), nullable=False, index=True)
    channel_name: Mapped[str] = mapped_column(String(64), nullable=False)
    display_name: Mapped[str] = mapped_column(String(100), nullable=False)
    unit: Mapped[str] = mapped_column(String(32), nullable=False)
    min_expected: Mapped[float] = mapped_column(Float, nullable=False)
    max_expected: Mapped[float] = mapped_column(Float, nullable=False)
    warning_threshold: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    critical_threshold: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    sampling_frequency_hz: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    resolution: Mapped[float] = mapped_column(Float, default=0.01, nullable=False)
    max_rate_of_change: Mapped[float] = mapped_column(Float, default=25.0, nullable=False)
    is_critical: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    equipment: Mapped["Equipment"] = relationship(back_populates="sensors")


class Device(Base):
    __tablename__ = "devices"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    device_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    equipment_id: Mapped[Optional[int]] = mapped_column(ForeignKey("equipment.id", ondelete="SET NULL"), nullable=True)
    hardware_type: Mapped[str] = mapped_column(String(80), default="ESP32_DEVKIT_V1", nullable=False)
    firmware_version: Mapped[str] = mapped_column(String(40), default="1.0.0", nullable=False)
    auth_token_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="OFFLINE", nullable=False)
    phase_label: Mapped[str] = mapped_column(String(64), default="PHASE_II_HARDWARE_READY", nullable=False)
    last_sequence_number: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    last_heartbeat_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    sensor_mapping: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    equipment: Mapped[Optional["Equipment"]] = relationship(back_populates="devices")


class Dataset(Base):
    __tablename__ = "datasets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    dataset_type: Mapped[str] = mapped_column(String(64), nullable=False)  # UPLOADED_CSV, AI4I_2020, CWRU, PADERBORN, SYNTHETIC
    source_provenance: Mapped[str] = mapped_column(String(64), nullable=False)
    filename: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    equipment_id: Mapped[Optional[int]] = mapped_column(ForeignKey("equipment.id", ondelete="SET NULL"), nullable=True)
    total_rows: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    accepted_rows: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    rejected_rows: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    available_channels: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    column_mapping: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    validation_summary: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    has_labels: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class RawMeasurement(Base):
    __tablename__ = "raw_measurements"
    __table_args__ = (
        Index("ix_raw_equip_recorded", "equipment_id", "recorded_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    equipment_id: Mapped[int] = mapped_column(ForeignKey("equipment.id", ondelete="CASCADE"), nullable=False, index=True)
    dataset_id: Mapped[Optional[int]] = mapped_column(ForeignKey("datasets.id", ondelete="SET NULL"), nullable=True, index=True)
    device_id: Mapped[Optional[int]] = mapped_column(ForeignKey("devices.id", ondelete="SET NULL"), nullable=True)
    data_source: Mapped[str] = mapped_column(String(48), nullable=False, index=True)  # DEMO, SYNTHETIC, REPLAY, MANUAL, UPLOADED_DATASET, PUBLIC_DATASET, DEVICE_ESP32
    scenario_name: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
    original_timestamp: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    replay_timestamp: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    sequence_number: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    temperature: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    vibration: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    rpm: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    current: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    extra_channels: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)

    label: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    is_fault_injected: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_validated: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class DerivedFeature(Base):
    __tablename__ = "derived_features"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    equipment_id: Mapped[int] = mapped_column(ForeignKey("equipment.id", ondelete="CASCADE"), nullable=False, index=True)
    window_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    window_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    window_size: Mapped[int] = mapped_column(Integer, nullable=False)
    feature_schema: Mapped[str] = mapped_column(String(80), nullable=False)
    data_source: Mapped[str] = mapped_column(String(48), nullable=False)
    features: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class SensorQualityEvent(Base):
    __tablename__ = "sensor_quality_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    equipment_id: Mapped[int] = mapped_column(ForeignKey("equipment.id", ondelete="CASCADE"), nullable=False, index=True)
    sensor_name: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    current_reading: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    quality_status: Mapped[str] = mapped_column(String(32), nullable=False)  # ACCEPTABLE, DEGRADED, UNRELIABLE
    trust_score: Mapped[float] = mapped_column(Float, nullable=False)  # Heuristic data-quality score [0, 100]
    fault_reason: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    detected_fault_types: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    detection_method: Mapped[str] = mapped_column(String(120), nullable=False)
    window_size: Mapped[int] = mapped_column(Integer, default=20, nullable=False)
    data_source: Mapped[str] = mapped_column(String(48), default="DEMO", nullable=False)
    assessed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


class FaultInjectionExperiment(Base):
    __tablename__ = "fault_injection_experiments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    equipment_id: Mapped[int] = mapped_column(ForeignKey("equipment.id", ondelete="CASCADE"), nullable=False, index=True)
    sensor_channel: Mapped[str] = mapped_column(String(64), nullable=False)
    fault_type: Mapped[str] = mapped_column(String(64), nullable=False)  # DROPOUT, FLATLINE, DRIFT, BIAS, NOISE, SPIKE
    intensity: Mapped[float] = mapped_column(Float, nullable=False)
    duration_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    record_count: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="COMPLETED", nullable=False)
    label_note: Mapped[str] = mapped_column(String(160), default="SOFTWARE_INJECTED_FAULT", nullable=False)
    trust_before: Mapped[float] = mapped_column(Float, nullable=False)
    trust_after: Mapped[float] = mapped_column(Float, nullable=False)
    detection_result: Mapped[str] = mapped_column(String(64), nullable=False)
    detection_accuracy: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    original_signal: Mapped[list[Any]] = mapped_column(JSON, default=list, nullable=False)
    modified_signal: Mapped[list[Any]] = mapped_column(JSON, default=list, nullable=False)
    details: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class ModelRegistryEntry(Base):
    __tablename__ = "model_registry"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    model_name: Mapped[str] = mapped_column(String(120), nullable=False)
    model_type: Mapped[str] = mapped_column(String(64), nullable=False)  # ISOLATION_FOREST, RANDOM_FOREST, XGBOOST
    version: Mapped[str] = mapped_column(String(48), nullable=False)
    feature_schema: Mapped[str] = mapped_column(String(100), nullable=False)
    feature_columns: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    training_dataset: Mapped[str] = mapped_column(String(160), nullable=False)
    artifact_path: Mapped[str] = mapped_column(String(255), nullable=False)
    threshold: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    metrics: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class ModelTrainingRun(Base):
    __tablename__ = "model_training_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    model_id: Mapped[Optional[int]] = mapped_column(ForeignKey("model_registry.id", ondelete="SET NULL"), nullable=True)
    dataset_id: Mapped[Optional[int]] = mapped_column(ForeignKey("datasets.id", ondelete="SET NULL"), nullable=True)
    model_type: Mapped[str] = mapped_column(String(64), nullable=False)
    split_strategy: Mapped[str] = mapped_column(String(64), nullable=False)
    train_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    val_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    test_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    metrics: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="COMPLETED", nullable=False)
    duration_ms: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Prediction(Base):
    __tablename__ = "predictions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    equipment_id: Mapped[int] = mapped_column(ForeignKey("equipment.id", ondelete="CASCADE"), nullable=False, index=True)
    model_id: Mapped[Optional[int]] = mapped_column(ForeignKey("model_registry.id", ondelete="SET NULL"), nullable=True)
    model_version: Mapped[str] = mapped_column(String(64), nullable=False)
    feature_schema: Mapped[str] = mapped_column(String(100), nullable=False)
    data_source: Mapped[str] = mapped_column(String(48), nullable=False)
    window_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    window_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    window_size: Mapped[int] = mapped_column(Integer, nullable=False)
    policy_mode: Mapped[str] = mapped_column(String(32), default="TRUST_GATED_ML", nullable=False)
    decision: Mapped[str] = mapped_column(String(48), nullable=False)  # NORMAL, ANOMALOUS, WARNING, ABSTAIN, DEGRADED
    anomaly_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    predicted_class: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    class_scores: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    sensor_trust_summary: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    feature_contributions: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    explanation_summary: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


class DiagnosticEvent(Base):
    __tablename__ = "diagnostic_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    equipment_id: Mapped[int] = mapped_column(ForeignKey("equipment.id", ondelete="CASCADE"), nullable=False, index=True)
    prediction_id: Mapped[Optional[int]] = mapped_column(ForeignKey("predictions.id", ondelete="SET NULL"), nullable=True)
    policy_mode: Mapped[str] = mapped_column(String(32), nullable=False)
    outcome: Mapped[str] = mapped_column(String(48), nullable=False)  # NORMAL, MACHINE_ANOMALY, SENSOR_FAULT_ABSTAIN, DEGRADED_INFERENCE, INSUFFICIENT_EVIDENCE
    distinction_category: Mapped[str] = mapped_column(String(64), nullable=False)  # GENUINE_MACHINE_ABNORMALITY, FAULTY_SENSOR, COMMUNICATION_PROBLEM, INSUFFICIENT_EVIDENCE, NORMAL_OPERATION
    overall_trust_status: Mapped[str] = mapped_column(String(32), nullable=False)
    missing_channels: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    sensor_fault_reasons: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    latency_ms: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


class Alert(Base):
    __tablename__ = "alerts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    equipment_id: Mapped[int] = mapped_column(ForeignKey("equipment.id", ondelete="CASCADE"), nullable=False, index=True)
    sensor_name: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    severity: Mapped[str] = mapped_column(String(32), nullable=False)  # INFO, WARNING, CRITICAL
    category: Mapped[str] = mapped_column(String(48), nullable=False)  # SENSOR_FAULT, MACHINE_ANOMALY, CRITICAL_READING, COMMUNICATION_FAILURE, MODEL_WARNING
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    triggering_measurements: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="OPEN", nullable=False, index=True)  # OPEN, ACKNOWLEDGED, RESOLVED
    assigned_to: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    maintenance_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    resolution_history: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    acknowledged_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    resolved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


class MaintenanceLog(Base):
    __tablename__ = "maintenance_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    equipment_id: Mapped[int] = mapped_column(ForeignKey("equipment.id", ondelete="CASCADE"), nullable=False, index=True)
    alert_id: Mapped[Optional[int]] = mapped_column(ForeignKey("alerts.id", ondelete="SET NULL"), nullable=True)
    action_type: Mapped[str] = mapped_column(String(64), nullable=False)  # INSPECTION, SENSOR_CALIBRATION, BEARING_CHECK, THERMAL_CHECK, HUMAN_REVIEW
    performed_by: Mapped[str] = mapped_column(String(120), nullable=False)
    human_approved: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    notes: Mapped[str] = mapped_column(Text, nullable=False)
    outcome: Mapped[str] = mapped_column(String(64), default="COMPLETED", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class KnowledgeDocument(Base):
    __tablename__ = "knowledge_documents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    document_type: Mapped[str] = mapped_column(String(64), default="MANUAL_SOP", nullable=False)
    is_approved: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    chunk_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    metadata_info: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    chunks: Mapped[list["RetrievedDocumentChunk"]] = relationship(
        back_populates="document", cascade="all, delete-orphan"
    )


class RetrievedDocumentChunk(Base):
    __tablename__ = "retrieved_document_chunks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("knowledge_documents.id", ondelete="CASCADE"), nullable=False, index=True)
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    section_title: Mapped[str] = mapped_column(String(200), default="General", nullable=False)
    page_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    embedding: Mapped[list[float]] = mapped_column(JSON, default=list, nullable=False)
    retrieval_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_similarity_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    document: Mapped["KnowledgeDocument"] = relationship(back_populates="chunks")


class LLMResponse(Base):
    __tablename__ = "llm_responses"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    equipment_id: Mapped[Optional[int]] = mapped_column(ForeignKey("equipment.id", ondelete="SET NULL"), nullable=True)
    diagnostic_event_id: Mapped[Optional[int]] = mapped_column(ForeignKey("diagnostic_events.id", ondelete="SET NULL"), nullable=True)
    query: Mapped[str] = mapped_column(Text, nullable=False)
    provider_mode: Mapped[str] = mapped_column(String(64), nullable=False)  # FALLBACK_RETRIEVAL, OPENAI, GEMINI
    structured_response: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    cited_chunk_ids: Mapped[list[int]] = mapped_column(JSON, default=list, nullable=False)
    human_review_required: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    human_approved: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    actor: Mapped[str] = mapped_column(String(120), default="system", nullable=False)
    action: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    entity_type: Mapped[str] = mapped_column(String(80), nullable=False)
    entity_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    details: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


class EvaluationReportRun(Base):
    __tablename__ = "evaluation_report_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    equipment_id: Mapped[Optional[int]] = mapped_column(ForeignKey("equipment.id", ondelete="SET NULL"), nullable=True)
    dataset_name: Mapped[str] = mapped_column(String(160), nullable=False)
    sample_count: Mapped[int] = mapped_column(Integer, nullable=False)
    comparison_metrics: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    sensor_fault_metrics: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    system_metrics: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    rag_metrics: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
