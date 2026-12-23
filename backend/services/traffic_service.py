"""Traffic congestion service with tiered live providers and deterministic rush-hour fallback.

Priority order:
1. Mappls Routing API (`MAPPLS_API_KEY`) -> source "mappls-live"
2. TomTom Traffic Flow Segment Data API (`TOMTOM_API_KEY`) -> source "tomtom-live"
3. Google Routes API (`GOOGLE_ROUTES_API_KEY`) -> source "google-routes-live"
4. Deterministic IST time-of-day proxy -> source "rush-hour-proxy"
"""

from __future__ import annotations

import logging
import math
from datetime import datetime, timedelta, timezone

import httpx

from backend.config import settings
from backend.models.domain import TrafficResult
from backend.services.cache import TTLCache

logger = logging.getLogger(__name__)

_traffic_cache = TTLCache(ttl_seconds=settings.traffic_cache_ttl_seconds)

MAPPLS_ROUTE_ETA_BASE_URL = "https://apis.mappls.com/advancedmaps/v1"
MAPPLS_ROUTE_V2_URL = "https://route.mappls.com/routev2/direction/route"
TOMTOM_FLOW_SEGMENT_URL = "https://api.tomtom.com/traffic/services/4/flowSegmentData/absolute/10/json"
GOOGLE_ROUTES_URL = "https://routes.googleapis.com/directions/v2:computeRoutes"

# Urban arterial free-flow baseline speed for Mappls route_eta duration comparison (40 km/h)
URBAN_FREE_FLOW_MPS = 40.0 / 3.6


def compute_rush_hour_proxy(at_utc: datetime) -> float:
    """Deterministic time-of-day traffic congestion multiplier (IST UTC+5:30).

    Location-independent so identical timestamps always yield identical proxy multipliers.
    """
    ist = at_utc + timedelta(hours=5, minutes=30)
    h = (ist.hour + ist.minute / 60.0) % 24.0
    is_weekend = ist.weekday() >= 5

    morning_peak = 0.58 * math.exp(-0.5 * ((h - 9.25) / 1.35) ** 2)
    evening_peak = 0.72 * math.exp(-0.5 * ((h - 18.75) / 1.65) ** 2)
    midday_flow = 0.24 * math.exp(-0.5 * ((h - 13.75) / 2.5) ** 2)
    night_dip = -0.18 * math.exp(-0.5 * ((h - 2.5) / 2.2) ** 2)

    mult = 1.0 + morning_peak + evening_peak + midday_flow + night_dip
    if is_weekend:
        mult = 0.94 + 0.65 * (mult - 0.94)
    return round(max(0.78, min(2.20, mult)), 2)


def classify_traffic_label(multiplier: float) -> str:
    """Convert numeric congestion multiplier into a readable traffic band."""
    if multiplier >= 1.55:
        return "Heavy Congestion"
    if multiplier >= 1.30:
        return "Elevated / Rush"
    if multiplier >= 1.08:
        return "Moderate"
    return "Light / Free Flow"


def _clamp(value: float, low: float = 1.0, high: float = 3.0) -> float:
    return max(low, min(high, value))


def _project_traffic(live_mult: float, proxy_now: float, proxy_30m: float, proxy_60m: float, source: str) -> TrafficResult:
    scale_30 = proxy_30m / max(0.5, proxy_now)
    scale_60 = proxy_60m / max(0.5, proxy_now)
    return TrafficResult(
        traffic_multiplier=round(live_mult, 2),
        forecast_30m_multiplier=round(_clamp(live_mult * scale_30, 0.80, 3.50), 2),
        forecast_60m_multiplier=round(_clamp(live_mult * scale_60, 0.80, 3.50), 2),
        source=source,
        label=classify_traffic_label(live_mult),
    )


def _parse_google_duration_seconds(duration_str: str | None) -> float | None:
    if not duration_str or not isinstance(duration_str, str):
        return None
    cleaned = duration_str.strip().rstrip("s")
    try:
        val = float(cleaned)
        return val if math.isfinite(val) and val > 0 else None
    except ValueError:
        return None


def _sanitize_error(exc: Exception, secrets: tuple[str, ...]) -> str:
    """Return a non-empty, redacted exception description for backend logs."""
    msg = str(exc).strip()
    if not msg:
        return type(exc).__name__
    for sec in secrets:
        if sec:
            msg = msg.replace(sec, "***")
    return f"{type(exc).__name__}: {msg}" if not isinstance(exc, (RuntimeError, ValueError)) else msg


async def _fetch_mappls(lat: float, lon: float, proxy_now: float, proxy_30m: float, proxy_60m: float) -> TrafficResult:
    """Priority 1: Mappls Routing API (`route_eta`) using `MAPPLS_API_KEY`."""
    offset_lon = 0.015
    coords = f"{lon - offset_lon:.6f},{lat:.6f};{lon + offset_lon:.6f},{lat:.6f}"
    url = f"{MAPPLS_ROUTE_ETA_BASE_URL}/{settings.mappls_api_key}/route_eta/driving/{coords}"

    async with httpx.AsyncClient(timeout=settings.api_timeout_seconds) as client:
        resp = await client.get(url)
        if resp.status_code != 200:
            raise RuntimeError(f"Mappls HTTP {resp.status_code}")
        payload = resp.json()

    if payload.get("responseCode") not in (None, 200) and payload.get("code") != "Ok":
        raise ValueError(f"Mappls returned responseCode={payload.get('responseCode')}")

    routes = payload.get("routes") or []
    if not routes:
        raise ValueError("Mappls response contained no routes")

    route = routes[0]
    duration_s = float(route.get("duration") or 0.0)
    distance_m = float(route.get("distance") or 0.0)
    if not (math.isfinite(duration_s) and duration_s > 0 and math.isfinite(distance_m) and distance_m > 0):
        raise ValueError("Mappls returned invalid duration or distance")

    # Prefer explicit free-flow / static duration if provided; otherwise compare to 40 km/h urban baseline
    static_raw = route.get("staticDuration") or route.get("freeFlowDuration")
    if static_raw is not None and float(static_raw) > 0:
        baseline_s = float(static_raw)
    else:
        baseline_s = distance_m / URBAN_FREE_FLOW_MPS

    live_mult = _clamp(duration_s / max(baseline_s, 1.0), 1.0, 3.0)
    return _project_traffic(live_mult, proxy_now, proxy_30m, proxy_60m, "mappls-live")


async def _fetch_tomtom(lat: float, lon: float, proxy_now: float, proxy_30m: float, proxy_60m: float) -> TrafficResult:
    """Priority 2: TomTom Traffic Flow Segment Data API using `TOMTOM_API_KEY`."""
    params = {
        "key": settings.tomtom_api_key,
        "point": f"{lat:.6f},{lon:.6f}",
        "unit": "KMPH",
    }
    async with httpx.AsyncClient(timeout=settings.api_timeout_seconds) as client:
        resp = await client.get(TOMTOM_FLOW_SEGMENT_URL, params=params)
        if resp.status_code != 200:
            raise RuntimeError(f"TomTom HTTP {resp.status_code}")
        payload = resp.json()

    seg = payload.get("flowSegmentData") or {}
    current_speed = seg.get("currentSpeed")
    free_flow_speed = seg.get("freeFlowSpeed")
    if current_speed is None or free_flow_speed is None:
        raise ValueError("TomTom response missing currentSpeed or freeFlowSpeed")

    cur_v = float(current_speed)
    free_v = float(free_flow_speed)
    if not (math.isfinite(cur_v) and math.isfinite(free_v) and free_v > 0):
        raise ValueError("TomTom returned invalid speed values")

    live_mult = _clamp(free_v / max(cur_v, 1.0), 1.0, 3.0)
    return _project_traffic(live_mult, proxy_now, proxy_30m, proxy_60m, "tomtom-live")


async def _fetch_google_routes(lat: float, lon: float, proxy_now: float, proxy_30m: float, proxy_60m: float) -> TrafficResult:
    """Priority 3: Google Routes API using `GOOGLE_ROUTES_API_KEY`."""
    offset_lon = 0.015
    body = {
        "origin": {"location": {"latLng": {"latitude": lat, "longitude": lon - offset_lon}}},
        "destination": {"location": {"latLng": {"latitude": lat, "longitude": lon + offset_lon}}},
        "travelMode": "DRIVE",
        "routingPreference": "TRAFFIC_AWARE",
    }
    headers = {
        "Content-Type": "application/json",
        "X-Goog-Api-Key": settings.google_routes_api_key,
        "X-Goog-FieldMask": "routes.duration,routes.staticDuration",
    }

    async with httpx.AsyncClient(timeout=settings.api_timeout_seconds) as client:
        resp = await client.post(GOOGLE_ROUTES_URL, json=body, headers=headers)
        if resp.status_code != 200:
            raise RuntimeError(f"Google Routes HTTP {resp.status_code}")
        routes = resp.json().get("routes") or []

    if not routes:
        raise ValueError("No route returned by Google Routes API")

    dur = _parse_google_duration_seconds(routes[0].get("duration"))
    static_dur = _parse_google_duration_seconds(routes[0].get("staticDuration"))
    if dur is None or static_dur is None:
        raise ValueError("Missing or invalid duration / staticDuration in Google Routes response")

    live_mult = _clamp(dur / static_dur, 0.80, 3.50)
    return _project_traffic(live_mult, proxy_now, proxy_30m, proxy_60m, "google-routes-live")


async def fetch_traffic(lat: float, lon: float) -> TrafficResult:
    """Fetch live traffic multiplier using Mappls -> TomTom -> Google Routes -> Rush-Hour Proxy."""
    now_utc = datetime.now(timezone.utc)
    proxy_now = compute_rush_hour_proxy(now_utc)
    proxy_30m = compute_rush_hour_proxy(now_utc + timedelta(minutes=30))
    proxy_60m = compute_rush_hour_proxy(now_utc + timedelta(minutes=60))

    has_any_live_key = bool(
        settings.mappls_api_key or settings.tomtom_api_key or settings.google_routes_api_key
    )
    if not has_any_live_key:
        return TrafficResult(
            traffic_multiplier=proxy_now,
            forecast_30m_multiplier=proxy_30m,
            forecast_60m_multiplier=proxy_60m,
            source="rush-hour-proxy",
            label=classify_traffic_label(proxy_now),
            warning=(
                "No live traffic API key configured (MAPPLS_API_KEY, TOMTOM_API_KEY, or "
                "GOOGLE_ROUTES_API_KEY); using deterministic time-of-day traffic proxy (not live traffic)."
            ),
        )

    cache_key = f"tr:{round(lat, 2)}:{round(lon, 2)}"
    cached: TrafficResult | None = _traffic_cache.get(cache_key)
    if cached is not None:
        return cached

    secrets = (settings.mappls_api_key, settings.tomtom_api_key, settings.google_routes_api_key)
    failed_providers: list[str] = []

    # Priority 1: Mappls Routing API
    if settings.mappls_api_key:
        try:
            result = await _fetch_mappls(lat, lon, proxy_now, proxy_30m, proxy_60m)
            _traffic_cache.set(cache_key, result)
            return result
        except Exception as exc:
            msg = _sanitize_error(exc, secrets)
            logger.warning("Mappls Routing API failed (%s); trying fallback traffic provider.", msg)
            failed_providers.append("Mappls")

    # Priority 2: TomTom Traffic Flow Segment Data API
    if settings.tomtom_api_key:
        try:
            result = await _fetch_tomtom(lat, lon, proxy_now, proxy_30m, proxy_60m)
            if failed_providers:
                result.warning = (
                    "Primary traffic feed (Mappls) was temporarily unavailable; "
                    "switched seamlessly to TomTom Live Traffic Flow."
                )
            _traffic_cache.set(cache_key, result)
            return result
        except Exception as exc:
            msg = _sanitize_error(exc, secrets)
            logger.warning("TomTom Traffic Flow API failed (%s); trying fallback traffic provider.", msg)
            failed_providers.append("TomTom")

    # Priority 3: Google Routes API
    if settings.google_routes_api_key:
        try:
            result = await _fetch_google_routes(lat, lon, proxy_now, proxy_30m, proxy_60m)
            if failed_providers:
                tried = " and ".join(failed_providers)
                result.warning = (
                    f"Primary traffic feed ({tried}) was temporarily unavailable; "
                    "switched seamlessly to Google Routes Live Traffic."
                )
            _traffic_cache.set(cache_key, result)
            return result
        except Exception as exc:
            msg = _sanitize_error(exc, secrets)
            logger.warning("Google Routes API failed (%s); using deterministic rush-hour proxy.", msg)
            failed_providers.append("Google Routes")

    # Priority 4: Deterministic time-of-day rush-hour proxy
    if failed_providers:
        tried = ", ".join(failed_providers)
        warning_text = (
            f"Live traffic providers ({tried}) were temporarily unavailable; "
            "using deterministic time-of-day rush-hour proxy."
        )
    else:
        warning_text = "Using deterministic rush-hour proxy (not live traffic)."
    return TrafficResult(
        traffic_multiplier=proxy_now,
        forecast_30m_multiplier=proxy_30m,
        forecast_60m_multiplier=proxy_60m,
        source="rush-hour-proxy",
        label=classify_traffic_label(proxy_now),
        warning=warning_text,
    )
