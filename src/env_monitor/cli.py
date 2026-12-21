"""Command-line interface.

Examples (with ``PYTHONPATH=src``)::

    python -m env_monitor demo
    python -m env_monitor aqi --pm25 35.4 --pm10 80
    python -m env_monitor convert --value 25 --from celsius --to fahrenheit
    python -m env_monitor ingest --db data.json --csv examples/readings.csv
    python -m env_monitor report --db data.json
    python -m env_monitor serve --db data.json --port 8765
"""
from __future__ import annotations

import argparse
import json
import sys
from typing import List, Optional

from . import units
from .api import Platform, make_wsgi_app, seed_demo
from .models import Sensor, Station


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="env-monitor",
        description="Environmental Monitoring Platform")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("demo", help="seed demo data and print a report")

    p_aqi = sub.add_parser("aqi", help="compute an air-quality index")
    p_aqi.add_argument("--pm25", type=float, default=None)
    p_aqi.add_argument("--pm10", type=float, default=None)

    p_conv = sub.add_parser("convert", help="convert between units")
    p_conv.add_argument("--value", type=float, required=True)
    p_conv.add_argument("--from", dest="from_unit", required=True)
    p_conv.add_argument("--to", dest="to_unit", required=True)

    p_station = sub.add_parser("add-station", help="add a station to a db")
    p_station.add_argument("--db", required=True)
    p_station.add_argument("--id", required=True)
    p_station.add_argument("--name", required=True)
    p_station.add_argument("--latitude", type=float, required=True)
    p_station.add_argument("--longitude", type=float, required=True)
    p_station.add_argument("--kind", default="multi")

    p_sensor = sub.add_parser("add-sensor", help="add a sensor to a db")
    p_sensor.add_argument("--db", required=True)
    p_sensor.add_argument("--id", required=True)
    p_sensor.add_argument("--station-id", required=True)
    p_sensor.add_argument("--metric", required=True)

    p_ingest = sub.add_parser("ingest", help="ingest a CSV file into a db")
    p_ingest.add_argument("--db", required=True)
    p_ingest.add_argument("--csv", required=True)

    p_report = sub.add_parser("report", help="print a Markdown report")
    p_report.add_argument("--db", required=True)

    p_summary = sub.add_parser("summary", help="print a JSON summary")
    p_summary.add_argument("--db", required=True)

    p_export = sub.add_parser("export", help="export readings as CSV")
    p_export.add_argument("--db", required=True)

    p_forecast = sub.add_parser("forecast", help="forecast a sensor series")
    p_forecast.add_argument("--db", required=True)
    p_forecast.add_argument("--sensor-id", required=True)
    p_forecast.add_argument("--horizon", type=int, default=3)

    p_serve = sub.add_parser("serve", help="serve the JSON API (wsgiref)")
    p_serve.add_argument("--db", default=None)
    p_serve.add_argument("--host", default="127.0.0.1")
    p_serve.add_argument("--port", type=int, default=8765)
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "demo":
            platform = seed_demo(Platform())
            print(platform.markdown_report())
            print(json.dumps(platform.summary(), indent=2, sort_keys=True))
            return 0
        if args.command == "aqi":
            print(json.dumps(Platform.aqi(pm25=args.pm25, pm10=args.pm10),
                             indent=2, sort_keys=True))
            return 0
        if args.command == "convert":
            result = units.convert(args.value, args.from_unit, args.to_unit)
            print(f"{args.value:g} {args.from_unit} = {result:g} {args.to_unit}")
            return 0
        if args.command == "serve":
            from wsgiref.simple_server import make_server
            platform = Platform(db_path=args.db) if args.db else seed_demo(Platform())
            server = make_server(args.host, args.port, make_wsgi_app(platform))
            print(f"Serving on http://{args.host}:{args.port} (Ctrl+C to stop)")
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass
            return 0

        platform = Platform(db_path=args.db)
        if args.command == "add-station":
            station = platform.add_station(Station(
                id=args.id, name=args.name, latitude=args.latitude,
                longitude=args.longitude, kind=args.kind))
            print(json.dumps(station.to_dict(), indent=2, sort_keys=True))
        elif args.command == "add-sensor":
            sensor = platform.add_sensor(Sensor(
                id=args.id, station_id=args.station_id, metric=args.metric))
            print(json.dumps(sensor.to_dict(), indent=2, sort_keys=True))
        elif args.command == "ingest":
            with open(args.csv, "r", encoding="utf-8") as handle:
                result = platform.ingest_csv(handle.read())
            print(json.dumps(result.summary() | {"errors_detail": result.errors},
                             indent=2, sort_keys=True))
            if result.error_count:
                return 1
        elif args.command == "report":
            print(platform.markdown_report())
        elif args.command == "summary":
            print(json.dumps(platform.summary(), indent=2, sort_keys=True))
        elif args.command == "export":
            sys.stdout.write(platform.export_csv())
        elif args.command == "forecast":
            print(json.dumps(platform.forecast(args.sensor_id, args.horizon),
                             indent=2, sort_keys=True))
        return 0
    except (ValueError, KeyError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
