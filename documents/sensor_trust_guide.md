# Sensor Reliability & Trust-Gated Diagnostics Guide

## Distinguishing Sensor Faults from Machine Failures
SMARTGUARD AI separates signal data-quality evaluation from mechanical health classification:
- Missing Data / Dropout: Check telemetry cabling, loose jumper pins, or Wi-Fi/MQTT packet loss before inspecting the motor.
- Stuck / Flatline Signal: Inspect ADC freeze, I2C bus lockup on ADXL345, or disconnected Hall sensor pull-up resistor.
- Gradual Drift & Fixed Bias: Perform zero-offset calibration and compare against a secondary reference thermometer or handheld tachometer.
- Cross-Channel Inconsistency: Verify physical consistency between shaft speed (RPM), armature current (A), and vibration (g).

## Human-in-the-Loop Maintenance Approval
All AI Copilot suggestions are advisory only. A certified maintenance technician must review diagnostic evidence and sensor trust logs prior to lock-out/tag-out or physical teardown.