export interface SensorDefinition {
  id: number;
  equipment_id: number;
  channel_name: string;
  display_name: string;
  unit: string;
  min_expected: number;
  max_expected: number;
  warning_threshold?: number | null;
  critical_threshold?: number | null;
  sampling_frequency_hz: number;
  resolution: number;
  max_rate_of_change: number;
  is_critical: boolean;
  is_active: boolean;
  created_at: string;
}

export interface Equipment {
  id: number;
  equipment_code: string;
  name: string;
  equipment_type: string;
  location: string;
  description?: string | null;
  operating_status: string;
  health_status: string;
  trust_status: string;
  sampling_frequency_hz: number;
  data_source_mode: string;
  last_updated_at?: string | null;
  created_at: string;
  sensors: SensorDefinition[];
}

export interface Measurement {
  id: number;
  equipment_id: number;
  dataset_id?: number | null;
  device_id?: number | null;
  data_source: string;
  scenario_name?: string | null;
  recorded_at: string;
  original_timestamp?: string | null;
  replay_timestamp?: string | null;
  temperature?: number | null;
  vibration?: number | null;
  rpm?: number | null;
  current?: number | null;
  extra_channels: Record<string, unknown>;
  label?: string | null;
  is_fault_injected: boolean;
  is_validated: boolean;
}

export interface SensorChannelTrust {
  sensor_name: string;
  display_name: string;
  unit: string;
  is_critical: boolean;
  current_reading: number | null;
  quality_status: 'ACCEPTABLE' | 'DEGRADED' | 'UNRELIABLE';
  trust_score: number;
  trust_note: string;
  fault_reason: string | null;
  detected_fault_types: string[];
  detection_method: string;
  window_size: number;
  data_source: string;
  timestamp: string;
}

export interface SensorTrustAssessment {
  equipment_id: number;
  equipment_code: string;
  overall_trust_status: 'ACCEPTABLE' | 'DEGRADED' | 'UNRELIABLE';
  overall_trust_score: number;
  trust_disclaimer: string;
  channels: SensorChannelTrust[];
  assessed_at: string;
}

export interface FaultInjectionExperiment {
  id: number;
  equipment_id: number;
  sensor_channel: string;
  fault_type: string;
  intensity: number;
  duration_seconds: number;
  record_count: number;
  status: string;
  label_note: string;
  trust_before: number;
  trust_after: number;
  detection_result: string;
  detection_accuracy: number | null;
  original_signal: (number | null)[];
  modified_signal: (number | null)[];
  details: Record<string, unknown>;
  created_at: string;
}

export interface ModelRegistryEntry {
  id: number;
  model_name: string;
  model_type: string;
  version: string;
  feature_schema: string;
  feature_columns: string[];
  training_dataset: string;
  artifact_path: string;
  threshold?: number | null;
  metrics: Record<string, unknown>;
  is_active: boolean;
  notes?: string | null;
  created_at: string;
}

export interface DiagnosticEvent {
  id: number;
  equipment_id: number;
  prediction_id?: number | null;
  policy_mode: string;
  outcome: string;
  distinction_category: string;
  overall_trust_status: string;
  missing_channels: string[];
  sensor_fault_reasons: string[];
  summary: string;
  evidence: Record<string, unknown>;
  latency_ms: number;
  created_at: string;
}

export interface PredictionRecord {
  id: number;
  equipment_id: number;
  model_id?: number | null;
  model_version: string;
  feature_schema: string;
  data_source: string;
  window_start: string;
  window_end: string;
  window_size: number;
  policy_mode: string;
  decision: string;
  anomaly_score?: number | null;
  predicted_class?: string | null;
  class_scores: Record<string, number>;
  sensor_trust_summary: Record<string, unknown>;
  feature_contributions: Record<string, number>;
  explanation_summary: string;
  created_at: string;
}

export interface AlertItem {
  id: number;
  equipment_id: number;
  sensor_name?: string | null;
  severity: 'INFO' | 'WARNING' | 'CRITICAL';
  category: string;
  title: string;
  message: string;
  triggering_measurements: Record<string, unknown>;
  status: 'OPEN' | 'ACKNOWLEDGED' | 'RESOLVED';
  assigned_to?: string | null;
  maintenance_notes?: string | null;
  resolution_history: Array<Record<string, string>>;
  acknowledged_at?: string | null;
  resolved_at?: string | null;
  created_at: string;
}

export interface CitationSnippet {
  chunk_id: number;
  document_id: number;
  document_title: string;
  section_title: string;
  page_number: number;
  similarity_score: number;
  excerpt: string;
}

export interface CopilotResponse {
  id: number;
  equipment_id?: number | null;
  diagnostic_event_id?: number | null;
  query: string;
  provider_mode: string;
  structured_response: {
    observed_evidence: string;
    possible_interpretation: string;
    recommended_inspection: string;
    supporting_documents: CitationSnippet[];
    uncertainty: string;
    human_review_required: string;
  };
  cited_chunk_ids: number[];
  human_review_required: boolean;
  human_approved: boolean;
  created_at: string;
}

export interface DatasetItem {
  id: number;
  name: string;
  dataset_type: string;
  source_provenance: string;
  filename?: string | null;
  equipment_id?: number | null;
  total_rows: number;
  accepted_rows: number;
  rejected_rows: number;
  available_channels: string[];
  column_mapping: Record<string, unknown>;
  validation_summary: Record<string, unknown>;
  has_labels: boolean;
  created_at: string;
}

export interface DeviceItem {
  id: number;
  device_id: string;
  equipment_id?: number | null;
  hardware_type: string;
  firmware_version: string;
  status: string;
  phase_label: string;
  last_sequence_number?: number | null;
  last_heartbeat_at?: string | null;
  sensor_mapping: Record<string, string>;
  created_at: string;
}

export interface EvaluationReport {
  id: number;
  equipment_id?: number | null;
  dataset_name: string;
  sample_count: number;
  comparison_metrics: Record<string, Record<string, unknown>>;
  sensor_fault_metrics: Record<string, unknown>;
  system_metrics: Record<string, unknown>;
  rag_metrics: Record<string, unknown>;
  created_at: string;
}
