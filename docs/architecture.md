# Architecture

The platform is a layered, dependency-free Python package. Lower layers
know nothing about higher ones; the `Platform` facade in `api.py` is the
only place where subsystems are wired together.

```
            CLI (cli.py)            WSGI JSON app (api.make_wsgi_app)
                  \                        /
                   ------ Platform facade ------
                  /    |      |       |        \
           ingestion alerts reporting forecast quality/export
                  \    |      |       |        /
             sensors registry   aggregation   aqi
                          \       |          /
                    models + validation + units + geo
                                  |
                    storage (memory | atomic JSON file)
                                  |
                    events (pub/sub)   config (typed settings)
```

## Data flow

1. A station and its sensors are registered (validated, persisted,
   `station.added` / `sensor.added` events published).
2. Readings arrive as dicts, CSV or JSON-lines. Ingestion looks up the
   sensor, applies its linear calibration, validates the calibrated value
   against the metric's plausible range, de-duplicates on
   `(sensor_id, timestamp)` and collects per-row errors instead of
   aborting the batch.
3. Accepted readings are stored, then evaluated against threshold rules.
   Breaches raise alerts subject to a per-sensor/per-severity cooldown.
4. Queries aggregate (statistics, hour/day/month buckets), forecast
   (moving average, exponential smoothing, linear trend with a band),
   score data quality (completeness, gaps, outliers, stuck runs) and
   compute AQI from the latest PM2.5/PM10 values.
5. Reports render as Markdown; exports render as CSV, JSON-lines or
   GeoJSON. Every mutation is persisted atomically when a JSON-file
   store is configured (temp file + `os.replace`).

## Design choices

- **Stdlib only.** `dataclasses`, `csv`, `json`, `argparse`, `wsgiref`,
  `statistics`-free hand-rolled math. Runs anywhere Python 3.10+ runs.
- **Errors are data.** Ingestion returns accepted rows plus structured
  errors; validators raise `ValueError` with actionable messages.
- **Determinism.** No randomness, no wall-clock dependence in core logic
  (timestamps come from the readings), so tests are exact.
- **Persistence is a port.** `MemoryStore` and `JsonFileStore` share one
  dict-shaped state contract; a SQL backend could implement the same two
  methods (`load`/`save`).
