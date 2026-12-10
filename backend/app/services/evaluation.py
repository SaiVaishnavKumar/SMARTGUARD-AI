"""Comparative Evaluation & Reporting Engine computed strictly from stored test records."""

from __future__ import annotations

import csv
import io
import time
from typing import Any, Optional

import numpy as np
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score, precision_score, recall_score
from sqlalchemy.orm import Session

from app.ml.engine import extract_window_features, load_model_artifact
from app.models.entities import (
    DiagnosticEvent,
    Equipment,
    EvaluationReportRun,
    FaultInjectionExperiment,
    LLMResponse,
    ModelRegistryEntry,
    RawMeasurement,
    RetrievedDocumentChunk,
    SensorDefinition,
)
from app.sensor_trust.engine import assess_equipment_trust


def _compute_binary_metrics(y_true: list[int], y_pred: list[int]) -> dict[str, Any]:
    if not y_true:
        return {"accuracy": 0.0, "precision": 0.0, "recall": 0.0, "f1_score": 0.0, "confusion_matrix": [[0, 0], [0, 0]]}
    return {
        "accuracy": round(float(accuracy_score(y_true, y_pred)), 4),
        "precision": round(float(precision_score(y_true, y_pred, zero_division=0)), 4),
        "recall": round(float(recall_score(y_true, y_pred, zero_division=0)), 4),
        "f1_score": round(float(f1_score(y_true, y_pred, zero_division=0)), 4),
        "confusion_matrix": confusion_matrix(y_true, y_pred, labels=[0, 1]).tolist(),
    }


def run_comparative_evaluation(
    db: Session,
    equipment_id: Optional[int] = None,
    dataset_id: Optional[int] = None,
    sample_limit: int = 120,
) -> EvaluationReportRun:
    """Evaluate Threshold-Only vs ML-Only vs Trust-Gated ML over actual persisted measurements & fault runs."""
    t0 = time.perf_counter()

    eq = (
        db.query(Equipment).filter(Equipment.id == equipment_id).first()
        if equipment_id
        else db.query(Equipment).order_by(Equipment.id.asc()).first()
    )
    if not eq:
        raise ValueError("No equipment found to evaluate.")

    q = db.query(RawMeasurement).filter(RawMeasurement.equipment_id == eq.id)
    if dataset_id:
        q = q.filter(RawMeasurement.dataset_id == dataset_id)
    rows = q.order_by(RawMeasurement.recorded_at.asc(), RawMeasurement.id.asc()).limit(sample_limit).all()

    if len(rows) < 10:
        raise ValueError("At least 10 stored measurements are required for comparative evaluation.")

    sensors = {
        s.channel_name: s
        for s in db.query(SensorDefinition).filter(SensorDefinition.equipment_id == eq.id).all()
    }
    active_if = (
        db.query(ModelRegistryEntry)
        .filter(ModelRegistryEntry.model_type == "ISOLATION_FOREST", ModelRegistryEntry.is_active.is_(True))
        .order_by(ModelRegistryEntry.created_at.desc())
        .first()
    )
    artifact = load_model_artifact(active_if) if active_if else None

    # Ground-truth binary machine anomaly label (1 = genuine machine fault, 0 = normal OR sensor-only fault)
    y_true_machine: list[int] = []
    pred_threshold: list[int] = []
    pred_ml_only: list[int] = []
    pred_trust_gated: list[int] = []

    is_sensor_fault_flags: list[bool] = []
    abstained_count = 0

    win_size = 8
    for idx in range(win_size, len(rows) + 1):
        win = rows[idx - win_size : idx]
        latest = win[-1]
        lbl = (latest.label or "NORMAL").upper()
        is_sensor_only = latest.is_fault_injected or lbl.startswith("SENSOR_")
        is_machine_fault = (not is_sensor_only) and (lbl not in ("NORMAL", "HEALTHY", ""))

        y_true_machine.append(1 if is_machine_fault else 0)
        is_sensor_fault_flags.append(is_sensor_only)

        # 1. Threshold-Only prediction
        thresh_hit = 0
        for ch, sdef in sensors.items():
            val = getattr(latest, ch, None)
            if val is None:
                thresh_hit = 1  # threshold alarms or breaks on missing/out-of-range
            elif (sdef.warning_threshold is not None and val >= sdef.warning_threshold) or val < sdef.min_expected or val > sdef.max_expected:
                thresh_hit = 1
        pred_threshold.append(thresh_hit)

        # 2. ML-Only prediction (ignores sensor trust!)
        ml_hit = 0
        feats, _ = extract_window_features(win)
        if artifact and set(artifact["feature_columns"]).issubset(set(feats.keys())):
            vec = np.array([feats[c] for c in artifact["feature_columns"]], dtype=float)
            Xs = artifact["scaler"].transform(vec.reshape(1, -1))
            score = float(-artifact["model"].decision_function(Xs)[0])
            ml_hit = 1 if score > (active_if.threshold or 0.0) else 0
        else:
            ml_hit = thresh_hit
        pred_ml_only.append(ml_hit)

        # 3. Trust-Gated ML prediction
        override_recs = [
            {
                "recorded_at": r.recorded_at,
                "temperature": r.temperature,
                "vibration": r.vibration,
                "rpm": r.rpm,
                "current": r.current,
                "data_source": r.data_source,
            }
            for r in win
        ]
        trust_res = assess_equipment_trust(
            db, eq, window_size=len(win), persist_events=False, measurements_override=override_recs
        )
        if trust_res["overall_trust_status"] == "UNRELIABLE":
            abstained_count += 1
            pred_trust_gated.append(0)  # Abstains from false machine-failure alarm!
        else:
            pred_trust_gated.append(ml_hit)

    n_eval = len(y_true_machine)
    sensor_fault_indices = [i for i, flag in enumerate(is_sensor_fault_flags) if flag]

    def _false_alarm_on_sensor_fault(preds: list[int]) -> float:
        if not sensor_fault_indices:
            return 0.0
        fa = sum(1 for i in sensor_fault_indices if preds[i] == 1)
        return round(fa / len(sensor_fault_indices), 4)

    comparison_metrics = {
        "threshold_only": {
            **_compute_binary_metrics(y_true_machine, pred_threshold),
            "false_alarm_rate_on_sensor_faults": _false_alarm_on_sensor_fault(pred_threshold),
            "percentage_flagged": round(sum(pred_threshold) / max(n_eval, 1) * 100.0, 2),
        },
        "ml_only": {
            **_compute_binary_metrics(y_true_machine, pred_ml_only),
            "false_alarm_rate_on_sensor_faults": _false_alarm_on_sensor_fault(pred_ml_only),
            "percentage_flagged": round(sum(pred_ml_only) / max(n_eval, 1) * 100.0, 2),
        },
        "trust_gated_ml": {
            **_compute_binary_metrics(y_true_machine, pred_trust_gated),
            "false_alarm_rate_on_sensor_faults": _false_alarm_on_sensor_fault(pred_trust_gated),
            "percentage_flagged": round(sum(pred_trust_gated) / max(n_eval, 1) * 100.0, 2),
            "abstention_rate": round(abstained_count / max(n_eval, 1), 4),
        },
        "evaluated_windows": n_eval,
        "sensor_fault_windows": len(sensor_fault_indices),
    }

    # Sensor fault detection metrics computed directly from stored FaultInjectionExperiments
    experiments = db.query(FaultInjectionExperiment).all()
    by_fault_type: dict[str, dict[str, int]] = {}
    exp_y_true, exp_y_pred = [], []
    for exp in experiments:
        ft = exp.fault_type
        by_fault_type.setdefault(ft, {"total": 0, "detected": 0})
        by_fault_type[ft]["total"] += 1
        detected = exp.detection_result.startswith("DETECTED")
        if detected:
            by_fault_type[ft]["detected"] += 1
        exp_y_true.append(1)
        exp_y_pred.append(1 if detected else 0)

    sensor_fault_metrics = {
        "experiment_count": len(experiments),
        "precision": round(float(precision_score(exp_y_true, exp_y_pred, zero_division=0)), 4) if exp_y_true else None,
        "recall": round(float(recall_score(exp_y_true, exp_y_pred, zero_division=0)), 4) if exp_y_true else None,
        "f1_score": round(float(f1_score(exp_y_true, exp_y_pred, zero_division=0)), 4) if exp_y_true else None,
        "by_fault_type": by_fault_type,
    }

    # System performance metrics computed from persisted DiagnosticEvents & RawMeasurements
    diag_events = db.query(DiagnosticEvent).order_by(DiagnosticEvent.created_at.desc()).limit(100).all()
    latencies = [d.latency_ms for d in diag_events if d.latency_ms is not None]
    non_null_cells = sum(
        sum(1 for ch in ("temperature", "vibration", "rpm", "current") if getattr(r, ch) is not None)
        for r in rows
    )
    completeness = round(non_null_cells / max(len(rows) * 4, 1) * 100.0, 2)
    eval_ms = round((time.perf_counter() - t0) * 1000.0, 2)

    system_metrics = {
        "avg_diagnostic_latency_ms": round(float(np.mean(latencies)), 2) if latencies else eval_ms,
        "evaluation_runtime_ms": eval_ms,
        "data_completeness_pct": completeness,
        "persisted_diagnostics_count": len(diag_events),
    }

    # RAG evaluation metrics computed from stored LLMResponses & RetrievedDocumentChunks
    llm_rows = db.query(LLMResponse).all()
    chunks = db.query(RetrievedDocumentChunk).all()
    sim_scores = [c.last_similarity_score for c in chunks if c.last_similarity_score is not None]
    cited_count = sum(1 for r in llm_rows if len(r.cited_chunk_ids) > 0)
    abstention_rag = sum(1 for r in llm_rows if "ABSTAIN" in r.provider_mode)

    rag_metrics = {
        "total_queries": len(llm_rows),
        "citation_coverage": round(cited_count / max(len(llm_rows), 1), 4) if llm_rows else None,
        "avg_source_similarity": round(float(np.mean(sim_scores)), 4) if sim_scores else None,
        "abstention_rate": round(abstention_rag / max(len(llm_rows), 1), 4) if llm_rows else None,
        "indexed_chunks": len(chunks),
    }

    report = EvaluationReportRun(
        equipment_id=eq.id,
        dataset_name=f"{eq.equipment_code} Stored Evaluation ({len(rows)} rows)",
        sample_count=len(rows),
        comparison_metrics=comparison_metrics,
        sensor_fault_metrics=sensor_fault_metrics,
        system_metrics=system_metrics,
        rag_metrics=rag_metrics,
    )
    db.add(report)
    db.flush()
    return report


def export_evaluation_csv(report: EvaluationReportRun) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["SMARTGUARD AI Comparative Evaluation Report"])
    writer.writerow(["Report ID", report.id])
    writer.writerow(["Dataset", report.dataset_name])
    writer.writerow(["Samples", report.sample_count])
    writer.writerow(["Created At", report.created_at.isoformat()])
    writer.writerow([])
    writer.writerow(["Policy", "Accuracy", "Precision", "Recall", "F1-Score", "Sensor Fault False Alarm Rate", "Flagged %"])
    for key in ("threshold_only", "ml_only", "trust_gated_ml"):
        m = report.comparison_metrics.get(key, {})
        writer.writerow([
            key,
            m.get("accuracy"),
            m.get("precision"),
            m.get("recall"),
            m.get("f1_score"),
            m.get("false_alarm_rate_on_sensor_faults"),
            m.get("percentage_flagged"),
        ])
    return buf.getvalue()


def export_evaluation_pdf(report: EvaluationReportRun) -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=letter)
    width, height = letter
    y = height - 50
    c.setFont("Helvetica-Bold", 16)
    c.drawString(50, y, "SMARTGUARD AI - Evaluation & Diagnostics Report")
    y -= 24
    c.setFont("Helvetica", 10)
    c.drawString(50, y, f"Report ID: {report.id} | Dataset: {report.dataset_name} | Samples: {report.sample_count}")
    y -= 16
    c.drawString(50, y, f"Generated At: {report.created_at.isoformat()}")
    y -= 28

    c.setFont("Helvetica-Bold", 12)
    c.drawString(50, y, "1. Policy Comparison (Computed from Stored Evaluation Windows)")
    y -= 18
    c.setFont("Helvetica", 10)
    for key in ("threshold_only", "ml_only", "trust_gated_ml"):
        m = report.comparison_metrics.get(key, {})
        line = (
            f"  {key.upper()}: Acc={m.get('accuracy')} | Prec={m.get('precision')} | "
            f"Rec={m.get('recall')} | F1={m.get('f1_score')} | SensorFaultFA={m.get('false_alarm_rate_on_sensor_faults')}"
        )
        c.drawString(50, y, line)
        y -= 16

    y -= 12
    c.setFont("Helvetica-Bold", 12)
    c.drawString(50, y, "2. Sensor Fault Detection & System Performance")
    y -= 18
    c.setFont("Helvetica", 10)
    sf = report.sensor_fault_metrics
    c.drawString(50, y, f"  Experiments={sf.get('experiment_count')} | Precision={sf.get('precision')} | Recall={sf.get('recall')} | F1={sf.get('f1_score')}")
    y -= 16
    sm = report.system_metrics
    c.drawString(50, y, f"  Avg Latency={sm.get('avg_diagnostic_latency_ms')} ms | Completeness={sm.get('data_completeness_pct')}%")
    y -= 24

    c.setFont("Helvetica-Bold", 12)
    c.drawString(50, y, "3. RAG Maintenance Copilot Metrics")
    y -= 18
    c.setFont("Helvetica", 10)
    rm = report.rag_metrics
    c.drawString(50, y, f"  Queries={rm.get('total_queries')} | Citation Coverage={rm.get('citation_coverage')} | Avg Similarity={rm.get('avg_source_similarity')}")
    c.showPage()
    c.save()
    return buf.getvalue()
