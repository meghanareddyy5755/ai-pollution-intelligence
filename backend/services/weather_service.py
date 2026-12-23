"""Weather & wind service backed by live Open-Meteo API with transparent caching/fallback."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

import httpx

from backend.config import settings
from backend.models.domain import WeatherResult, WeatherSnapshot
from backend.services.cache import TTLCache

logger = logging.getLogger(__name__)

_weather_cache = TTLCache(ttl_seconds=settings.weather_cache_ttl_seconds)

OPEN_METEO_FORECAST_URL = "https://api.open-meteo.com/v1/forecast"


def _interpolate_snapshot(
    times: list[str],
    temps: list[float | None],
    hums: list[float | None],
    winds: list[float | None],
    dirs: list[float | None],
    target_dt: datetime,
    fallback: WeatherSnapshot,
) -> WeatherSnapshot:
    """Find or interpolate the nearest future forecast snapshot for `target_dt`."""
    parsed: list[tuple[datetime, WeatherSnapshot]] = []
    for t_str, temp, hum, wind, wdir in zip(times, temps, hums, winds, dirs):
        if temp is None or hum is None or wind is None or wdir is None:
            continue
        try:
            dt = datetime.fromisoformat(t_str.replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            parsed.append(
                (
                    dt,
                    WeatherSnapshot(
                        temperature_c=float(temp),
                        humidity_pct=float(hum),
                        wind_speed_kmh=float(wind),
                        wind_direction_deg=float(wdir) % 360.0,
                    ),
                )
            )
        except Exception:
            continue

    if not parsed:
        return fallback

    parsed.sort(key=lambda item: item[0])

    # Exact bracketing for smooth linear interpolation
    for i in range(len(parsed) - 1):
        t0, s0 = parsed[i]
        t1, s1 = parsed[i + 1]
        if t0 <= target_dt <= t1:
            span = (t1 - t0).total_seconds()
            if span <= 0:
                return s0
            w = (target_dt - t0).total_seconds() / span
            # Shortest-angle interpolation for wind direction
            diff_deg = (s1.wind_direction_deg - s0.wind_direction_deg + 540.0) % 360.0 - 180.0
            interp_dir = (s0.wind_direction_deg + w * diff_deg) % 360.0
            return WeatherSnapshot(
                temperature_c=round(s0.temperature_c + w * (s1.temperature_c - s0.temperature_c), 1),
                humidity_pct=round(s0.humidity_pct + w * (s1.humidity_pct - s0.humidity_pct), 1),
                wind_speed_kmh=round(s0.wind_speed_kmh + w * (s1.wind_speed_kmh - s0.wind_speed_kmh), 1),
                wind_direction_deg=round(interp_dir, 1),
            )

    # Otherwise choose closest entry
    _, closest = min(parsed, key=lambda item: abs((item[0] - target_dt).total_seconds()))
    return closest


def _extract_result_from_payload(payload: dict[str, Any], now_utc: datetime) -> WeatherResult:
    cur_raw = payload.get("current") or {}
    current = WeatherSnapshot(
        temperature_c=round(float(cur_raw.get("temperature_2m", 28.0)), 1),
        humidity_pct=round(float(cur_raw.get("relative_humidity_2m", 55.0)), 1),
        wind_speed_kmh=round(float(cur_raw.get("wind_speed_10m", 8.0)), 1),
        wind_direction_deg=round(float(cur_raw.get("wind_direction_10m", 220.0)) % 360.0, 1),
    )

    from datetime import timedelta

    t_30m = now_utc + timedelta(minutes=30)
    t_60m = now_utc + timedelta(minutes=60)

    # Prefer minutely_15 if available for sharp 30m/60m forecasts, else hourly
    min15 = payload.get("minutely_15") or {}
    hourly = payload.get("hourly") or {}

    if min15.get("time"):
        f30 = _interpolate_snapshot(
            min15.get("time", []),
            min15.get("temperature_2m", []),
            min15.get("relative_humidity_2m", []),
            min15.get("wind_speed_10m", []),
            min15.get("wind_direction_10m", []),
            t_30m,
            current,
        )
        f60 = _interpolate_snapshot(
            min15.get("time", []),
            min15.get("temperature_2m", []),
            min15.get("relative_humidity_2m", []),
            min15.get("wind_speed_10m", []),
            min15.get("wind_direction_10m", []),
            t_60m,
            f30,
        )
    else:
        f30 = _interpolate_snapshot(
            hourly.get("time", []),
            hourly.get("temperature_2m", []),
            hourly.get("relative_humidity_2m", []),
            hourly.get("wind_speed_10m", []),
            hourly.get("wind_direction_10m", []),
            t_30m,
            current,
        )
        f60 = _interpolate_snapshot(
            hourly.get("time", []),
            hourly.get("temperature_2m", []),
            hourly.get("relative_humidity_2m", []),
            hourly.get("wind_speed_10m", []),
            hourly.get("wind_direction_10m", []),
            t_60m,
            f30,
        )

    return WeatherResult(
        current=current,
        forecast_30m=f30,
        forecast_60m=f60,
        source="open-meteo-live",
        observed_at=now_utc,
        freshness_minutes=0.0,
    )


async def fetch_weather(lat: float, lon: float) -> WeatherResult:
    """Fetch live weather & wind forecast from Open-Meteo with explicit cache/fallback disclosure."""
    cache_key = f"wx:{round(lat, 2)}:{round(lon, 2)}"
    cached: WeatherResult | None = _weather_cache.get(cache_key)
    now_utc = datetime.now(timezone.utc)
    if cached is not None:
        freshness = max(0.0, (now_utc - cached.observed_at).total_seconds() / 60.0)
        return WeatherResult(
            current=cached.current,
            forecast_30m=cached.forecast_30m,
            forecast_60m=cached.forecast_60m,
            source=cached.source,
            observed_at=cached.observed_at,
            freshness_minutes=round(freshness, 1),
            warning=cached.warning,
        )

    params = {
        "latitude": round(lat, 4),
        "longitude": round(lon, 4),
        "current": "temperature_2m,relative_humidity_2m,wind_speed_10m,wind_direction_10m",
        "hourly": "temperature_2m,relative_humidity_2m,wind_speed_10m,wind_direction_10m",
        "minutely_15": "temperature_2m,relative_humidity_2m,wind_speed_10m,wind_direction_10m",
        "wind_speed_unit": "kmh",
        "forecast_days": 2,
        "timezone": "UTC",
    }

    try:
        async with httpx.AsyncClient(timeout=settings.api_timeout_seconds) as client:
            resp = await client.get(OPEN_METEO_FORECAST_URL, params=params)
            resp.raise_for_status()
            payload = resp.json()

        result = _extract_result_from_payload(payload, now_utc)
        _weather_cache.set(cache_key, result)
        return result
    except Exception as exc:
        logger.warning("Open-Meteo request failed for (%.4f, %.4f): %s", lat, lon, exc)
        stale: WeatherResult | None = _weather_cache.get_stale(cache_key)
        if stale is not None:
            freshness = max(0.0, (now_utc - stale.observed_at).total_seconds() / 60.0)
            return WeatherResult(
                current=stale.current,
                forecast_30m=stale.forecast_30m,
                forecast_60m=stale.forecast_60m,
                source="open-meteo-cached",
                observed_at=stale.observed_at,
                freshness_minutes=round(freshness, 1),
                warning="Live Open-Meteo API temporarily unavailable; using cached observation.",
            )

        # No cached reading exists: return explicitly-labeled unavailable fallback (never fake live!)
        local_hour = ((now_utc.hour + now_utc.minute / 60.0) + 5.5) % 24.0
        import math

        temp = round(25.8 + 4.8 * math.sin(2.0 * math.pi * (local_hour - 8.5) / 24.0), 1)
        hum = round(max(25.0, min(90.0, 58.0 - 16.0 * math.sin(2.0 * math.pi * (local_hour - 8.5) / 24.0))), 1)
        wind = round(max(2.5, 8.5 + 3.5 * math.sin(2.0 * math.pi * (local_hour - 9.0) / 24.0)), 1)
        # Slight expected drift for +30m/+60m
        def _at(dh: float) -> WeatherSnapshot:
            lh = (local_hour + dh) % 24.0
            return WeatherSnapshot(
                temperature_c=round(25.8 + 4.8 * math.sin(2.0 * math.pi * (lh - 8.5) / 24.0), 1),
                humidity_pct=round(max(25.0, min(90.0, 58.0 - 16.0 * math.sin(2.0 * math.pi * (lh - 8.5) / 24.0))), 1),
                wind_speed_kmh=round(max(2.5, 8.5 + 3.5 * math.sin(2.0 * math.pi * (lh - 9.0) / 24.0)), 1),
                wind_direction_deg=225.0,
            )

        return WeatherResult(
            current=WeatherSnapshot(temperature_c=temp, humidity_pct=hum, wind_speed_kmh=wind, wind_direction_deg=225.0),
            forecast_30m=_at(0.5),
            forecast_60m=_at(1.0),
            source="weather-unavailable-fallback",
            observed_at=now_utc,
            freshness_minutes=0.0,
            warning="Open-Meteo weather API could not be reached; using climatological fallback values (not live weather).",
        )
