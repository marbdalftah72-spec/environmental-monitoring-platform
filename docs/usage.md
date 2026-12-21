# Usage cookbook

All commands assume `PYTHONPATH=src` from the project root (or an
installed package, which provides the `env-monitor` console script).

## Demo

```bash
python3 -m env_monitor demo
```

Seeds two stations, four sensors and 32 readings, evaluates alerts and
prints the Markdown report plus a JSON summary.

## Build a database step by step

```bash
python3 -m env_monitor add-station --db data.json --id st-1 \
    --name Riverside --latitude 30.0444 --longitude 31.2357 --kind multi
python3 -m env_monitor add-sensor --db data.json --id s-pm25 \
    --station-id st-1 --metric pm25
python3 -m env_monitor add-sensor --db data.json --id s-temp \
    --station-id st-1 --metric temperature_c
python3 -m env_monitor ingest --db data.json --csv examples/readings.csv
python3 -m env_monitor report --db data.json
python3 -m env_monitor summary --db data.json
python3 -m env_monitor export --db data.json > readings-out.csv
python3 -m env_monitor forecast --db data.json --sensor-id s-pm25 --horizon 6
```

`ingest` exits non-zero if any row failed validation, and prints the
structured per-row errors as JSON.

## CSV format

Header row required; extra columns are ignored, `quality` is optional
(`good` | `suspect` | `bad`, default `good`):

```csv
sensor_id,timestamp,value
s-pm25,2026-12-20T00:00:00+00:00,18.0
s-temp,2026-12-20T00:00:00+00:00,19.0
```

Timestamps are ISO-8601; a trailing `Z` is accepted and naive timestamps
are treated as UTC. Values are raw sensor values — the sensor's
calibration (`value * scale + offset`) is applied before range checks.

## JSON-lines format

One object per line, same fields:

```json
{"sensor_id": "s-pm25", "timestamp": "2026-12-20T00:00:00Z", "value": 18.0}
```

## One-off calculators

```bash
python3 -m env_monitor aqi --pm25 35.4 --pm10 80
python3 -m env_monitor convert --value 1013.25 --from hpa --to mmhg
python3 -m env_monitor convert --value 10 --from m/s --to km/h
```

## Serving the API

```bash
python3 -m env_monitor serve --db data.json --port 8765
curl localhost:8765/health
curl localhost:8765/stations
curl -X POST localhost:8765/readings -H 'Content-Type: application/json' \
  -d '{"sensor_id":"s-pm25","timestamp":"2026-12-20T09:00:00Z","value":52}'
```
