# Environmental Monitoring Platform

By Ammar — AI Engineer

A runnable dependency-free environmental monitoring platform written
in pure Python (standard library only, Python 3.10+). It models monitoring
stations and sensors, ingests readings from CSV / JSON-lines / dicts,
validates and calibrates them, stores them in memory or on disk, computes
aggregates and air-quality indices, raises threshold alerts, detects data
quality problems, forecasts short-term trends, and produces reports and
exports in Markdown, CSV, JSON and GeoJSON.

It ships with two interfaces:

- a **command-line interface** (`python -m env_monitor ...`), and
- an **API-like interface**: a Python facade (`Platform`) plus a small
  WSGI application (stdlib `wsgiref`-compatible) exposing JSON routes.

## Subsystems

| Subsystem | Module | Responsibility |
|---|---|---|
| Domain models | `models` | Stations, sensors, readings, alerts, metric catalogue |
| Validation | `validation` | Coordinates, timestamps, metric ranges, identifiers |
| Units | `units` | Temperature, pressure, wind, concentration conversions |
| Geography | `geo` | Haversine distance, bounding boxes, nearest station |
| Configuration | `config` | Typed platform configuration with validation |
| Events | `events` | In-process publish/subscribe event bus with history |
| Persistence | `storage` | In-memory store and atomic JSON-file store |
| Sensors | `sensors` | Registry, calibration (offset/scale), drift checks |
| Ingestion | `ingestion` | CSV / JSON-lines / dict ingestion, de-duplication |
| Aggregation | `aggregation` | Mean/min/max/median/std, time buckets, rolling windows |
| Air quality | `aqi` | PM2.5 / PM10 AQI sub-indices and categories |
| Alerts | `alerts` | Threshold rules, severity, acknowledge / resolve lifecycle |
| Forecasting | `forecasting` | Moving average, exponential smoothing, linear trend |
| Data quality | `quality` | Completeness, gaps, outliers, stuck-sensor detection |
| Reporting | `reporting` | Markdown and structured summary reports |
| Exporters | `exporters` | CSV, JSON and GeoJSON export |
| API | `api` | `Platform` facade and WSGI JSON application |
| CLI | `cli` | `demo`, `aqi`, `convert`, `ingest`, `report`, `serve` commands |

## Quick start

No installation or third-party packages are required.

```bash
cd project57-environmental-monitoring-platform
export PYTHONPATH=src

# Run the built-in demonstration (creates stations, ingests readings,
# evaluates alerts, prints a Markdown report)
python3 -m env_monitor demo

# Compute an air-quality index
python3 -m env_monitor aqi --pm25 35.4 --pm10 80

# Convert units
python3 -m env_monitor convert --value 25 --from celsius --to fahrenheit

# Ingest a CSV file into a JSON database and report on it
python3 -m env_monitor ingest --db data.json --csv examples/readings.csv
python3 -m env_monitor report --db data.json

# Serve the JSON API locally (stdlib wsgiref)
python3 -m env_monitor serve --db data.json --port 8765
# then: curl localhost:8765/health ; curl localhost:8765/stations
```

## Python API

```python
from env_monitor import Platform, Station, Sensor

platform = Platform()                      # in-memory by default
platform.add_station(Station(id="st-1", name="Riverside",
                             latitude=30.05, longitude=31.25))
platform.add_sensor(Sensor(id="s-1", station_id="st-1",
                           metric="pm25", unit="ug/m3"))
platform.ingest_dicts([
    {"sensor_id": "s-1", "timestamp": "2026-12-20T10:00:00+00:00",
     "value": 42.0},
])
print(platform.summary())
print(platform.markdown_report())
```

For persistence pass a path: `Platform(db_path="data.json")` — state is
written atomically after every mutation and reloaded on construction.

## Metrics

`temperature_c`, `humidity_pct`, `pressure_hpa`, `pm25`, `pm10`,
`co2_ppm`, `co_ppm`, `no2_ppb`, `o3_ppb`, `wind_speed_ms`,
`rainfall_mm`, `ph`, `dissolved_oxygen_mgl`, `turbidity_ntu`,
`noise_db`, `uv_index`. Each metric has a canonical unit and a plausible
physical range enforced during validation; see `docs/data-model.md`.

## Tests

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

The suite covers every subsystem (validation, units, geo, storage,
ingestion, aggregation, AQI, alerts, forecasting, quality, reporting,
exporters, API/WSGI, CLI) with more than fifty tests.

## Documentation

- `docs/architecture.md` — subsystem map and data flow
- `docs/api.md` — Python facade and HTTP routes
- `docs/usage.md` — CLI cookbook and CSV format
- `docs/data-model.md` — entities, metrics, ranges, alert lifecycle

## License

MIT License.


---

## 🖼️ Project Snapshot

![Environmental Monitoring cover](https://capsule-render.vercel.app/api?type=waving&color=0:11998e,100:38ef7d&height=160&section=header&text=Environmental%20Monitoring&fontSize=36&fontColor=ffffff&animation=fadeIn)

![Environmental Monitoring repository card](https://github-readme-stats.vercel.app/api/pin/?username=marbdalftah72-spec&repo=environmental-monitoring-platform&theme=tokyonight&hide_border=true)

[🌐 Portfolio](https://marbdalftah72-spec.github.io/portfolio/) · [🐙 GitHub Profile](https://github.com/marbdalftah72-spec)
