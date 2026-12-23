"""Pollution monitoring service backed by OpenAQ API v3 with explicit synthetic fallback."""

from __future__ import annotations

import logging
import math
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx

from backend.config import HYDERABAD_PRESETS, settings
from backend.models.domain import PollutionResult, StationReading, WeatherSnapshot
from backend.services.cache import TTLCache
from backend.services.location_service import haversine_km
from backend.services.traffic_service import compute_rush_hour_proxy

logger = logging.getLogger(__name__)

_pollution_cache = TTLCache(ttl_seconds=settings.pollution_cache_ttl_seconds)

OPENAQ_LOCATIONS_URL = "https://api.openaq.org/v3/locations"


def _synthetic_station_pm25(
    preset: dict[str, Any],
    at_utc: datetime,
    weather: WeatherSnapshot | None = None,
) -> float:
    """Compute a deterministic, physically-plausible synthetic PM2.5 reading for a station.

    Uses the same atmospheric physics as the training generator (traffic, wind dispersion,
    nocturnal trapping, humidity growth) so synthetic stations behave consistently over time.
    Always explicitly labeled as `synthetic-fallback`.
    """
    ist = at_utc + timedelta(hours=5, minutes=30)
    local_hour = ist.hour + ist.minute / 60.0
    traffic = compute_rush_hour_proxy(at_utc)

    if weather is not None:
        temp = weather.temperature_c
        hum = weather.humidity_pct
        wind = max(1.0, weather.wind_speed_kmh)
        wind_dir = weather.wind_direction_deg
    else:
        temp = 25.8 + 4.8 * math.sin(2.0 * math.pi * (local_hour - 8.5) / 24.0)
        hum = max(25.0, min(90.0, 58.0 - 16.0 * math.sin(2.0 * math.pi * (local_hour - 8.5) / 24.0)))
        wind = max(2.5, 8.8 + 3.5 * math.sin(2.0 * math.pi * (local_hour - 9.0) / 24.0))
        wind_dir = 225.0

    daytime_mixing = 0.55 + 0.45 * max(0.0, min(1.0, math.sin(math.pi * (local_hour - 6.5) / 13.0)))
    dispersion = 1.0 / (0.48 + 0.068 * wind * daytime_mixing)
    night_trap = 1.0 + 0.24 * max(0.0, min(1.0, -math.sin(math.pi * (local_hour - 6.0) / 12.0)))
    humidity_factor = 1.0 + 0.0042 * max(0.0, hum - 50.0)
    temp_factor = 1.0 - 0.008 * max(-8.0, min(12.0, temp - 26.0))
    wind_advection = 4.5 * math.cos(math.radians(wind_dir - 95.0))

    emission = float(preset["base_pm25"]) * 0.58 + 28.0 * float(preset["traffic_sens"]) * (traffic - 0.65)
    pm25 = emission * dispersion * night_trap * humidity_factor * temp_factor + wind_advection
    return round(max(8.0, min(320.0, pm25)), 1)


def _build_synthetic_stations(
    target_lat: float | None = None,
    target_lon: float | None = None,
    weather: WeatherSnapshot | None = None,
) -> list[StationReading]:
    """Generate the 8 clearly-labeled synthetic Hyderabad monitoring stations."""
    now_utc = datetime.now(timezone.utc)
    stations: list[StationReading] = []

    for preset in HYDERABAD_PRESETS:
        pm25_now = _synthetic_station_pm25(preset, now_utc, weather)
        # Recent 3 observations (t-90m, t-60m, t-30m) for lag-aware ML inference
        hist = [
            _synthetic_station_pm25(preset, now_utc - timedelta(minutes=90), weather),
            _synthetic_station_pm25(preset, now_utc - timedelta(minutes=60), weather),
            _synthetic_station_pm25(preset, now_utc - timedelta(minutes=30), weather),
        ]
        dist = None
        if target_lat is not None and target_lon is not None:
            dist = haversine_km(target_lat, target_lon, float(preset["lat"]), float(preset["lon"]))
        stations.append(
            StationReading(
                id=str(preset["id"]),
                name=str(preset["name"]),
                lat=float(preset["lat"]),
                lon=float(preset["lon"]),
                pm25=pm25_now,
                source="synthetic-fallback",
                is_synthetic=True,
                observed_at=now_utc,
                zone=str(preset.get("zone", "Urban")),
                distance_km=dist,
                recent_pm25=hist,
            )
        )

    if target_lat is not None and target_lon is not None:
        stations.sort(key=lambda s: s.distance_km if s.distance_km is not None else float("inf"))
    return stations


async def _fetch_openaq_stations(lat: float, lon: float) -> list[StationReading]:
    """Query OpenAQ API v3 for nearby PM2.5 stations and recent measurements."""
    headers = {"X-API-Key": settings.openaq_api_key}
    params = {
        "coordinates": f"{round(lat, 4)},{round(lon, 4)}",
        "radius": 25000,
        "parameters_id": 2,  # PM2.5
        "limit": 12,
    }
    now_utc = datetime.now(timezone.utc)
    stations: list[StationReading] = []

    async with httpx.AsyncClient(timeout=settings.api_timeout_seconds) as client:
        loc_resp = await client.get(OPENAQ_LOCATIONS_URL, headers=headers, params=params)
        if loc_resp.status_code == 429:
            raise RuntimeError("OpenAQ rate limit exceeded (HTTP 429)")
        if loc_resp.status_code in (401, 403):
            raise RuntimeError(f"OpenAQ authentication failed (HTTP {loc_resp.status_code})")
        loc_resp.raise_for_status()
        locations = loc_resp.json().get("results") or []

        for loc in locations:
            coords = loc.get("coordinates") or {}
            s_lat, s_lon = coords.get("latitude"), coords.get("longitude")
            if s_lat is None or s_lon is None:
                continue
            sensors = loc.get("sensors") or []
            pm25_sensor = next(
                (s for s in sensors if (s.get("parameter") or {}).get("name") == "pm25"),
                None,
            )
            if not pm25_sensor or not pm25_sensor.get("id"):
                continue

            sensor_id = pm25_sensor["id"]
            meas_resp = await client.get(
                f"https://api.openaq.org/v3/sensors/{sensor_id}/measurements",
                headers=headers,
                params={"limit": 4},
            )
            if meas_resp.status_code != 200:
                continue

            results = meas_resp.json().get("results") or []
            valid_vals: list[tuple[datetime, float]] = []
            for item in results:
                val = item.get("value")
                period = item.get("period") or {}
                dt_str = (period.get("datetimeTo") or period.get("datetimeFrom") or {}).get("utc")
                if val is None or dt_str is None:
                    continue
                fval = float(val)
                if fval < 0 or fval > 1000:
                    continue
                try:
                    dt = datetime.fromisoformat(dt_str.replace("Z", "+00:00"))
                    if dt.tzinfo is None:
                        dt = dt.replace(tzinfo=timezone.utc)
                    valid_vals.append((dt, fval))
                except Exception:
                    continue

            if not valid_vals:
                continue

            valid_vals.sort(key=lambda item: item[0])
            obs_dt, latest_val = valid_vals[-1]
            # Order oldest -> newest for ML lags (up to 3 prior readings)
            recent = [round(v, 1) for _, v in valid_vals[:-1][-3:]]
            if not recent:
                recent = [round(latest_val, 1)]

            stations.append(
                StationReading(
                    id=f"openaq-{loc.get('id')}",
                    name=str(loc.get("name") or f"OpenAQ Station {loc.get('id')}"),
                    lat=float(s_lat),
                    lon=float(s_lon),
                    pm25=round(latest_val, 1),
                    source="openaq-live",
                    is_synthetic=False,
                    observed_at=obs_dt,
                    zone="OpenAQ Station",
                    distance_km=haversine_km(lat, lon, float(s_lat), float(s_lon)),
                    recent_pm25=recent,
                )
            )

    stations.sort(key=lambda s: s.distance_km if s.distance_km is not None else float("inf"))
    return stations


async def fetch_pollution(
    lat: float,
    lon: float,
    weather: WeatherSnapshot | None = None,
) -> PollutionResult:
    """Fetch nearby PM2.5 monitoring stations from OpenAQ v3 or explicit synthetic fallback."""
    cache_key = f"aq:{round(lat, 2)}:{round(lon, 2)}"
    now_utc = datetime.now(timezone.utc)

    # Check cache only if OpenAQ key is configured (synthetic stays aligned with live weather)
    if settings.openaq_api_key:
        cached: PollutionResult | None = _pollution_cache.get(cache_key)
        if cached is not None:
            freshness = max(0.0, (now_utc - (cached.nearest_station.observed_at if cached.nearest_station else now_utc)).total_seconds() / 60.0)
            return PollutionResult(
                stations=cached.stations,
                nearest_station=cached.nearest_station,
                source=cached.source,
                freshness_minutes=round(freshness, 1),
                warning=cached.warning,
            )

        try:
            stations = await _fetch_openaq_stations(lat, lon)
            if stations:
                nearest = stations[0]
                freshness = max(0.0, (now_utc - nearest.observed_at).total_seconds() / 60.0)
                result = PollutionResult(
                    stations=stations,
                    nearest_station=nearest,
                    source="openaq-live",
                    freshness_minutes=round(freshness, 1),
                )
                _pollution_cache.set(cache_key, result)
                return result
            warning = "No nearby OpenAQ v3 PM2.5 stations returned observations; using synthetic Hyderabad fallback."
        except Exception as exc:
            logger.warning("OpenAQ v3 API error: %s", exc)
            warning = f"OpenAQ v3 unavailable ({exc}); using synthetic Hyderabad fallback."
    else:
        warning = "OPENAQ_API_KEY not configured; using clearly labeled synthetic Hyderabad monitoring stations."

    synthetic = _build_synthetic_stations(lat, lon, weather)
    return PollutionResult(
        stations=synthetic,
        nearest_station=synthetic[0] if synthetic else None,
        source="synthetic-fallback",
        freshness_minutes=0.0,
        warning=warning,
    )
