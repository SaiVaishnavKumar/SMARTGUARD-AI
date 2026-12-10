# Industrial DC Motor Preventive Maintenance SOP

## Thermal & Winding Temperature Inspection
When motor casing temperature exceeds warning thresholds (>68 C) under normal shaft load:
- Verify cooling fan airflow and clear dust from ventilation fins.
- Inspect armature and field winding resistance with a calibrated multimeter after lock-out/tag-out.
- Check ambient enclosure ventilation and verify DS18B20 thermal probe mounting contact.

## Bearing & Vibration Diagnostics
Elevated radial vibration (>0.45 g RMS) accompanied by speed fluctuation may indicate shaft misalignment, rotor unbalance, or bearing race wear:
- Inspect shaft coupling alignment and mounting bolts before assuming bearing replacement.
- Listen for periodic impact noise using a mechanical stethoscope during controlled low-speed inspection.
- Verify ADXL345 accelerometer rigid mounting on the bearing housing; loose adhesive mounts cause false broadband noise.

## Current & Hall-Effect RPM Sensor Checks
If current reading drops near zero while shaft RPM remains high, suspect an open current-sense loop or ACS712/INA219 wiring fault rather than motor failure.
If RPM suddenly reads flatline constant while motor current fluctuates normally, inspect the A3144 Hall-effect sensor gap and magnet disk alignment.