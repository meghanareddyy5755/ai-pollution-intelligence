"""Internal dataclasses shared between backend services."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class WeatherSnapshot:
    temperature_c: float
    humidity_pct: float
    wind_speed_kmh: float
    wind_direction_deg: float


@dataclass
class WeatherResult:
    current: WeatherSnapshot
    forecast_30m: WeatherSnapshot
    forecast_60m: WeatherSnapshot
    source: str  # "open-meteo-live", "open-meteo-cached", "weather-unavailable-fallback"
    observed_at: datetime
    freshness_minutes: float
    warning: str | None = None


@dataclass
class StationReading:
    id: str
    name: str
    lat: float
    lon: float
    pm25: float
    source: str  # "openaq-live" or "synthetic-fallback"
    is_synthetic: bool
    observed_at: datetime
    zone: str = "Urban"
    distance_km: float | None = None
    recent_pm25: list[float] = field(default_factory=list)


@dataclass
class PollutionResult:
    stations: list[StationReading]
    nearest_station: StationReading | None
    source: str  # "openaq-live" or "synthetic-fallback"
    freshness_minutes: float
    warning: str | None = None


@dataclass
class TrafficResult:
    traffic_multiplier: float
    forecast_30m_multiplier: float
    forecast_60m_multiplier: float
    source: str  # "google-routes-live" or "rush-hour-proxy"
    label: str
    warning: str | None = None
