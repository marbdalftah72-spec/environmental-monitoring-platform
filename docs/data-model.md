# Data model

## Entities

### Station
`id`, `name`, `latitude` [-90, 90], `longitude` [-180, 180],
`kind` (`air` | `water` | `weather` | `noise` | `multi`),
`elevation_m`, `installed_on`, `notes`.

### Sensor
`id`, `station_id`, `metric`, `unit` (defaults to the metric's canonical
unit), `status` (`active` | `maintenance` | `offline` | `retired`),
`calibration_offset`, `calibration_scale` (non-zero),
`installed_on`, `last_calibrated_on`.
Calibrated value = `raw * calibration_scale + calibration_offset`.
Retired sensors reject new readings.

### Reading
`sensor_id`, `timestamp` (ISO-8601, normalised to UTC offset form),
`value` (calibrated), `raw_value`, `quality` (`good` | `suspect` | `bad`).
Identity for de-duplication is `(sensor_id, timestamp)`.

### Alert
`id` (`alert-N`), `station_id`, `sensor_id`, `metric`, `severity`
(`info` | `warning` | `critical`), `message`, `value`, `threshold`,
`created_at` (the reading's timestamp), `status`
(`open` → `acknowledged` → `resolved`), `acknowledged_by`, `resolved_at`.
A resolved alert cannot be acknowledged. Re-raising the same severity for
the same sensor is suppressed inside the rule's cooldown window.

## Metrics and plausible ranges

| Metric | Unit | Range | Default warning | Default critical |
|---|---|---|---|---|
| temperature_c | degC | -60..60 | 38 | 45 |
| humidity_pct | %RH | 0..100 | — | — |
| pressure_hpa | hPa | 800..1100 | — | — |
| pm25 | ug/m3 | 0..1000 | 35.4 | 150.4 |
| pm10 | ug/m3 | 0..1500 | 154 | 354 |
| co2_ppm | ppm | 300..10000 | 1000 | 2000 |
| co_ppm | ppm | 0..500 | 9 | 35 |
| no2_ppb | ppb | 0..2000 | — | — |
| o3_ppb | ppb | 0..1000 | — | — |
| wind_speed_ms | m/s | 0..80 | — | — |
| rainfall_mm | mm | 0..500 | — | — |
| ph | pH | 0..14 | — | — |
| dissolved_oxygen_mgl | mg/L | 0..20 | below 5 | below 3 |
| turbidity_ntu | NTU | 0..4000 | 5 | 50 |
| noise_db | dB | 0..140 | 70 | 90 |
| uv_index | UVI | 0..20 | — | — |

Ranges are enforced when `strict_range_validation` is on (the default);
thresholds live in `PlatformConfig` and can be overridden per deployment.
Custom rules (including `below` direction) can be added with
`platform.add_rule(ThresholdRule(...))`.

## Persisted state

The JSON store holds one object with `stations`, `sensors`, `readings`
and `alerts` arrays — exactly the `to_dict()` forms above — written
atomically (temp file in the same directory, then rename).
