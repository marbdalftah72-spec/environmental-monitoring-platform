# API reference

## Python facade

```python
from env_monitor import Platform, Station, Sensor

platform = Platform()                    # in-memory
platform = Platform(db_path="data.json") # persisted, atomic JSON writes
```

| Method | Returns | Notes |
|---|---|---|
| `add_station(Station)` | `Station` | Validates; duplicate id raises `ValueError` |
| `get_station(id)` / `list_stations()` | station(s) | Unknown id raises `KeyError` |
| `remove_station(id)` | `bool` | Also removes its sensors |
| `add_sensor(Sensor)` | `Sensor` | Station must exist; unit defaults from metric |
| `list_sensors(station_id=None)` | list | |
| `nearest_station(lat, lon)` | `(Station, km)` or `None` | Haversine |
| `ingest_dicts(rows)` / `ingest_csv(text)` / `ingest_json_lines(text)` | `IngestResult` | `.accepted`, `.errors`, `.duplicates`, `.summary()` |
| `readings_for(sensor_id=None, metric=None)` | list | Sorted by sensor, timestamp |
| `describe(sensor_id)` | dict | count/mean/median/min/max/stddev/p95/sum |
| `buckets(sensor_id, "hour"\|"day"\|"month")` | dict | Per-bucket statistics |
| `forecast(sensor_id, horizon=3)` | dict | Three methods + trend + band |
| `sensor_health(sensor_id)` | dict | Completeness, gaps, outliers, score |
| `station_aqi(station_id)` | dict or `None` | From latest PM readings |
| `Platform.aqi(pm25=..., pm10=...)` | dict | Static; at least one input |
| `list_alerts(status=None)` | list | `open` / `acknowledged` / `resolved` |
| `acknowledge_alert(id, by)` / `resolve_alert(id)` | `Alert` | Lifecycle transitions |
| `summary()` | dict | Counts + metrics present |
| `markdown_report()` | str | Full human-readable report |
| `export_csv()` / `export_geojson()` | str / dict | |
| `prune(retention_days=None)` | int removed | Uses config retention by default |
| `events.subscribe(type, handler)` | handler | `"*"` subscribes to everything |

Events published: `station.added`, `station.removed`, `sensor.added`,
`readings.ingested`, `alert.raised`, `alert.resolved`.

## HTTP (WSGI) routes

Serve with `python -m env_monitor serve --db data.json --port 8765`
or embed `make_wsgi_app(platform)` in any WSGI container.

| Route | Method | Description |
|---|---|---|
| `/health` | GET | `{"status": "ok", "service": ...}` |
| `/summary` | GET | Platform summary JSON |
| `/stations` | GET / POST | List stations / create one (201) |
| `/sensors?station_id=` | GET | List sensors |
| `/sensors` | POST | Create a sensor (201) |
| `/readings?sensor_id=&metric=` | GET | List readings |
| `/readings` | POST | Ingest one object or a list; returns counts + errors |
| `/alerts?status=` | GET | List alerts |
| `/report` | GET | Markdown report (`text/markdown`) |
| `/geojson` | GET | Stations as a GeoJSON FeatureCollection |

Validation failures return `400` with `{"error": "..."}`; unknown routes
return `404`. There is no authentication layer — put the app behind your
own gateway if you expose it beyond localhost.
