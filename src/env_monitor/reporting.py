"""Human-readable reporting: structured summaries and Markdown reports."""
from __future__ import annotations

from typing import Dict, Iterable, List

from .aggregation import describe_readings, latest_per_sensor
from .aqi import overall_aqi
from .models import METRICS, Alert, Reading, Sensor, Station
from .quality import sensor_health


def station_summary(station: Station, sensors: List[Sensor],
                    readings: List[Reading]) -> Dict[str, object]:
    sensor_ids = {s.id for s in sensors}
    own = [r for r in readings if r.sensor_id in sensor_ids]
    latest = latest_per_sensor(own)
    by_metric: Dict[str, dict] = {}
    for sensor in sensors:
        sensor_readings = [r for r in own if r.sensor_id == sensor.id]
        entry = describe_readings(sensor_readings)
        entry["unit"] = sensor.unit
        entry["latest"] = (latest[sensor.id].value if sensor.id in latest else None)
        entry["latest_at"] = (latest[sensor.id].timestamp
                              if sensor.id in latest else None)
        by_metric[sensor.metric] = entry
    pm25 = by_metric.get("pm25", {}).get("latest")
    pm10 = by_metric.get("pm10", {}).get("latest")
    aqi = None
    if pm25 is not None or pm10 is not None:
        aqi = overall_aqi(pm25=pm25, pm10=pm10)
    return {
        "station": station.to_dict(),
        "sensor_count": len(sensors),
        "reading_count": len(own),
        "metrics": by_metric,
        "aqi": aqi,
    }


def platform_summary(stations: List[Station], sensors: List[Sensor],
                     readings: List[Reading],
                     alerts: List[Alert]) -> Dict[str, object]:
    return {
        "stations": len(stations),
        "sensors": len(sensors),
        "active_sensors": sum(1 for s in sensors if s.status == "active"),
        "readings": len(readings),
        "alerts": {
            "total": len(alerts),
            "open": sum(1 for a in alerts if a.status == "open"),
            "acknowledged": sum(1 for a in alerts if a.status == "acknowledged"),
            "resolved": sum(1 for a in alerts if a.status == "resolved"),
            "critical": sum(1 for a in alerts if a.severity == "critical"),
            "warning": sum(1 for a in alerts if a.severity == "warning"),
        },
        "metrics_present": sorted({s.metric for s in sensors}),
    }


def _fmt(value) -> str:
    if value is None:
        return "-"
    if isinstance(value, float):
        return f"{value:.2f}"
    return str(value)


def markdown_report(title: str, stations: List[Station],
                    sensors: List[Sensor], readings: List[Reading],
                    alerts: List[Alert]) -> str:
    summary = platform_summary(stations, sensors, readings, alerts)
    lines: List[str] = [f"# {title}", ""]
    lines.append(f"- Stations: {summary['stations']}")
    lines.append(f"- Sensors: {summary['sensors']} "
                 f"({summary['active_sensors']} active)")
    lines.append(f"- Readings: {summary['readings']}")
    alert_counts = summary["alerts"]  # type: ignore[assignment]
    lines.append(f"- Alerts: {alert_counts['total']} total, "
                 f"{alert_counts['open']} open, "
                 f"{alert_counts['critical']} critical")
    lines.append("")

    sensors_by_station: Dict[str, List[Sensor]] = {}
    for sensor in sensors:
        sensors_by_station.setdefault(sensor.station_id, []).append(sensor)

    for station in sorted(stations, key=lambda s: s.id):
        own_sensors = sensors_by_station.get(station.id, [])
        detail = station_summary(station, own_sensors, readings)
        lines.append(f"## {station.name} ({station.id})")
        lines.append("")
        lines.append(f"- Kind: {station.kind}; location: "
                     f"{station.latitude:.5f}, {station.longitude:.5f}; "
                     f"elevation {station.elevation_m:g} m")
        lines.append(f"- Sensors: {detail['sensor_count']}; "
                     f"readings: {detail['reading_count']}")
        if detail["aqi"]:
            aqi = detail["aqi"]  # type: ignore[assignment]
            lines.append(f"- AQI: {aqi['aqi']} ({aqi['category']}, "
                         f"dominant {aqi['dominant']})")
        lines.append("")
        if detail["metrics"]:
            lines.append("| Metric | Unit | Count | Latest | Mean | Min | Max |")
            lines.append("|---|---|---|---|---|---|---|")
            for metric in sorted(detail["metrics"]):  # type: ignore[arg-type]
                stats = detail["metrics"][metric]  # type: ignore[index]
                label = METRICS.get(metric, {}).get("label", metric)
                lines.append(
                    f"| {label} ({metric}) | {stats['unit']} | {stats['count']} "
                    f"| {_fmt(stats['latest'])} | {_fmt(stats['mean'])} "
                    f"| {_fmt(stats['min'])} | {_fmt(stats['max'])} |")
            lines.append("")

    open_alerts = [a for a in alerts if a.status != "resolved"]
    lines.append("## Open alerts")
    lines.append("")
    if not open_alerts:
        lines.append("No open alerts.")
    else:
        lines.append("| ID | Severity | Station | Metric | Value | Threshold | Status |")
        lines.append("|---|---|---|---|---|---|---|")
        for alert in open_alerts:
            lines.append(
                f"| {alert.id} | {alert.severity} | {alert.station_id} "
                f"| {alert.metric} | {_fmt(alert.value)} "
                f"| {_fmt(alert.threshold)} | {alert.status} |")
    lines.append("")

    lines.append("## Sensor health")
    lines.append("")
    if not sensors:
        lines.append("No sensors registered.")
    else:
        lines.append("| Sensor | Metric | Readings | Health score | Outliers |")
        lines.append("|---|---|---|---|---|")
        for sensor in sorted(sensors, key=lambda s: s.id):
            own = [r for r in readings if r.sensor_id == sensor.id]
            health = sensor_health(own)
            lines.append(f"| {sensor.id} | {sensor.metric} | {len(own)} "
                         f"| {health['health_score']} | {health['outliers']} |")
    lines.append("")
    return "\n".join(lines)
