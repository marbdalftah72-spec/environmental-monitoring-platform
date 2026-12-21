"""Runnable example: seed the demo platform and print its report.

Run from the project root:  PYTHONPATH=src python3 examples/demo.py
"""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from env_monitor import Platform, seed_demo  # noqa: E402


def main() -> int:
    platform = seed_demo(Platform())
    print(platform.markdown_report())
    print(json.dumps(platform.summary(), indent=2, sort_keys=True))
    print("Forecast for s-pm25:")
    print(json.dumps(platform.forecast("s-pm25", horizon=3),
                     indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
