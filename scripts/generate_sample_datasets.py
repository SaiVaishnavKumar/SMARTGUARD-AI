"""Generate sample CSV files in datasets/ for testing CSV upload and validation."""

import csv
import math
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATASETS_DIR = ROOT / "datasets"
DATASETS_DIR.mkdir(parents=True, exist_ok=True)

now = datetime.now(timezone.utc)

# 1. Clean + slightly anomalous CSV with 2 intentional invalid rows to demonstrate accepted/rejected reporting
sample_path = DATASETS_DIR / "motor_telemetry_sample.csv"
with sample_path.open("w", newline="", encoding="utf-8") as f:
    writer = csv.writer(f)
    writer.writerow(["timestamp", "temperature_c", "vibration_g", "rpm", "current_a", "label"])
    for i in range(30):
        ts = (now - timedelta(seconds=(30 - i) * 5)).isoformat()
        temp = round(43.5 + 0.5 * math.sin(i * 0.2) + (18.0 if i >= 22 else 0.0), 2)
        vib = round(0.17 + 0.02 * math.cos(i * 0.3) + (0.45 if i >= 22 else 0.0), 3)
        rpm = round(1450 - (80 if i >= 22 else 0) + 5 * math.sin(i), 1)
        cur = round(1.9 + (1.1 if i >= 22 else 0.0), 2)
        lbl = "ANOMALOUS" if i >= 22 else "NORMAL"
        writer.writerow([ts, temp, vib, rpm, cur, lbl])
    # Add 2 invalid rows for CSV rejection demo
    writer.writerow([now.isoformat(), "INVALID_TEXT", 0.2, 1450, 1.9, "NORMAL"])
    writer.writerow([now.isoformat(), 45.0, 0.2, -250, 1.9, "NORMAL"])

print(f"Wrote sample dataset: {sample_path}")
