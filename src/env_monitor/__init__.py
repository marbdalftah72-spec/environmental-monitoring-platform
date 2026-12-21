"""Environmental Monitoring Platform (stdlib-only).

Public surface: the :class:`Platform` facade, domain models, configuration
and the WSGI application factory. Subsystems live in their own modules:
``models``, ``validation``, ``units``, ``geo``, ``config``, ``events``,
``storage``, ``sensors``, ``ingestion``, ``aggregation``, ``aqi``,
``alerts``, ``forecasting``, ``quality``, ``reporting``, ``exporters``,
``api`` and ``cli``.
"""
from .api import Platform, make_wsgi_app, seed_demo
from .config import PlatformConfig
from .models import METRICS, Alert, Reading, Sensor, Station

__version__ = "1.0.0"
__all__ = [
    "Platform", "PlatformConfig", "make_wsgi_app", "seed_demo",
    "Station", "Sensor", "Reading", "Alert", "METRICS", "__version__",
]
