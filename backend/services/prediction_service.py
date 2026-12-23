"""Prediction orchestrator combining weather, pollution, traffic, ML inference, and explainability."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from backend.config import settings
from backend.models.domain import StationReading
from backend.schemas.pollution import (
    ConfidenceBreakdown,
    DataSourcesInfo,
    DriversInfo,
    LocationInfo,
    ModelMetricsInfo,
    PredictResponse,
)
from backend.services.location_service import classify_pm25_severity, resolve_location_name
from backend.services.pollution_service import fetch_pollution
from backend.services.traffic_service import fetch_traffic
from backend.services.weather_service import fetch_weather
from ml.predict import PM25Forecaster

logger = logging.getLogger(__name__)


def _idw_history(stations: list[StationReading], max_radius_km: float = 25.0) -> list[float]:
    """Compute inverse-distance-weighted recent PM2.5 history from nearby stations."""
    eligible = [
        s for s in stations if s.distance_km is not None and s.distance_km <= max_radius_km and s.recent_pm25
    ]
    if not eligible:
        return []

    # Use shortest common history length (up to 3 observations)
    hist_len = min(3, min(len(s.recent_pm25) for s in eligible))
    if hist_len <= 0:
        return []

    weighted_hist: list[float] = []
    for idx in range(-hist_len, 0):
        num = 0.0
        den = 0.0
        for s in eligible:
            w = 1.0 / max(0.35, float(s.distance_km or 0.35)) ** 1.6
            num += w * float(s.recent_pm25[idx])
            den += w
        weighted_hist.append(round(num / den, 2))
    return weighted_hist


def _detect_trend(current_pm25: float, forecast_60m_pm25: float, forecast_30m_pm25: float) -> str:
    """Classify trend using a stability threshold to ignore insignificant fluctuations."""
    diff_60 = forecast_60m_pm25 - current_pm25
    diff_30 = forecast_30m_pm25 - current_pm25
    effective_delta = diff_60 if abs(diff_60) >= abs(diff_30) else diff_30
    threshold = settings.trend_threshold_ugm3

    if effective_delta >= threshold:
        return "increasing"
    if effective_delta <= -threshold:
        return "decreasing"
    return "stable"


def _compute_confidence(
    *,
    has_history: bool,
    used_fallback_model: bool,
    nearest_station_km: float,
    weather_source: str,
    pollution_source: str,
    traffic_source: str,
    model_r2: float,
    freshness_minutes: float,
) -> ConfidenceBreakdown:
    """Compute a transparent internal reliability estimate from real data-quality signals."""
    # 1. Historical PM2.5 availability (25% weight)
    if has_history and not used_fallback_model:
        hist_score = 92 if pollution_source == "openaq-live" else 74
    else:
        hist_score = 48

    # 2. Spatial proximity to nearest monitoring station (25% weight)
    if nearest_station_km <= 2.5:
        prox_score = 96
    elif nearest_station_km <= 6.0:
        prox_score = 86
    elif nearest_station_km <= 12.0:
        prox_score = 72
    elif nearest_station_km <= 25.0:
        prox_score = 54
    else:
        prox_score = 32

    # 3. Weather data availability (20% weight)
    if weather_source == "open-meteo-live":
        wx_score = 96
    elif weather_source == "open-meteo-cached":
        wx_score = 78
    else:
        wx_score = 40

    # 4. ML validation performance (20% weight)
    val_score = int(round(max(35.0, min(96.0, 50.0 + model_r2 * 48.0))))

    # 5. Data freshness (10% weight)
    if freshness_minutes <= 15:
        fresh_score = 96
    elif freshness_minutes <= 45:
        fresh_score = 84
    elif freshness_minutes <= 120:
        fresh_score = 68
    else:
        fresh_score = 45

    overall = int(
        round(
            0.25 * hist_score
            + 0.25 * prox_score
            + 0.20 * wx_score
            + 0.20 * val_score
            + 0.10 * fresh_score
        )
    )
    if traffic_source == "rush-hour-proxy":
        overall = max(25, overall - 3)
    if pollution_source == "synthetic-fallback":
        overall = max(25, overall - 4)

    return ConfidenceBreakdown(
        score=max(20, min(95, overall)),
        historical_data_pct=hist_score,
        station_proximity_pct=prox_score,
        weather_availability_pct=wx_score,
        model_validation_pct=val_score,
        freshness_pct=fresh_score,
        disclosure=(
            "Internal reliability estimate combining historical data availability, nearest station distance, "
            "weather feed status, validation R², and data freshness — not a statistical guarantee."
        ),
    )


def _generate_explanation(
    *,
    trend: str,
    current_pm25: float,
    forecast_30m_pm25: float,
    forecast_60m_pm25: float,
    wind_speed_kmh: float,
    wind_speed_60m: float,
    humidity_pct: float,
    traffic_mult: float,
    traffic_60m: float,
    traffic_source: str,
    pollution_source: str,
    nearest_station_km: float,
) -> str:
    """Build a concise, grounded explanation that aligns causal phrasing with trend direction."""
    pressure_factors: list[str] = []
    easing_factors: list[str] = []

    is_live_traffic = traffic_source in {"mappls-live", "tomtom-live", "google-routes-live"}
    if traffic_mult >= 1.35:
        pressure_factors.append(
            "elevated traffic" if is_live_traffic else "rush-hour traffic proxy activity"
        )
    elif traffic_60m - traffic_mult >= 0.12:
        pressure_factors.append("rising upcoming traffic volume")
    elif traffic_mult <= 1.05:
        easing_factors.append("light traffic emissions")

    if wind_speed_kmh <= 7.5:
        pressure_factors.append("light winds limiting dispersion")
    elif wind_speed_kmh >= 14.0:
        easing_factors.append("stronger winds aiding dispersion")
    elif wind_speed_60m - wind_speed_kmh >= 2.0:
        easing_factors.append("strengthening wind speeds over the next hour")
    elif wind_speed_kmh - wind_speed_60m >= 2.0:
        pressure_factors.append("easing wind speeds reducing ventilation")

    if humidity_pct >= 68.0:
        pressure_factors.append("elevated humidity supporting fine-particle retention")

    if trend == "decreasing":
        drop = abs(current_pm25 - forecast_60m_pm25)
        ease_word = "ease slightly" if drop < 8.0 else "ease"
        if easing_factors and pressure_factors:
            body = (
                f"PM2.5 is projected to {ease_word} from {current_pm25:.1f} to {forecast_60m_pm25:.1f} µg/m³ "
                f"aided by {' and '.join(easing_factors[:2])}, though {' and '.join(pressure_factors[:2])} "
                "may keep air quality elevated."
            )
        elif easing_factors:
            body = (
                f"PM2.5 is projected to {ease_word} from {current_pm25:.1f} to {forecast_60m_pm25:.1f} µg/m³ "
                f"due to {' and '.join(easing_factors[:2])}."
            )
        elif pressure_factors:
            body = (
                f"PM2.5 is projected to {ease_word} from {current_pm25:.1f} to {forecast_60m_pm25:.1f} µg/m³ "
                f"as levels stabilize, though {' and '.join(pressure_factors[:2])} may keep air quality elevated."
            )
        else:
            body = (
                f"PM2.5 is projected to {ease_word} from {current_pm25:.1f} to {forecast_60m_pm25:.1f} µg/m³ "
                "as levels stabilize under steady local conditions."
            )
    elif trend == "increasing":
        if pressure_factors and easing_factors:
            body = (
                f"PM2.5 is projected to rise from {current_pm25:.1f} to {forecast_60m_pm25:.1f} µg/m³ "
                f"due to {' and '.join(pressure_factors[:2])}, partially offset by {easing_factors[0]}."
            )
        elif pressure_factors:
            body = (
                f"PM2.5 is projected to rise from {current_pm25:.1f} to {forecast_60m_pm25:.1f} µg/m³ "
                f"due to {' and '.join(pressure_factors[:2])}."
            )
        else:
            body = (
                f"PM2.5 is projected to rise from {current_pm25:.1f} to {forecast_60m_pm25:.1f} µg/m³ "
                "under steady local weather and traffic conditions."
            )
    else:
        if pressure_factors:
            body = (
                f"PM2.5 is expected to remain relatively stable near {current_pm25:.1f}–{forecast_30m_pm25:.1f} µg/m³, "
                f"with {' and '.join(pressure_factors[:2])} maintaining current levels."
            )
        elif easing_factors:
            body = (
                f"PM2.5 is expected to remain relatively stable near {current_pm25:.1f}–{forecast_30m_pm25:.1f} µg/m³ "
                f"supported by {' and '.join(easing_factors[:2])}."
            )
        else:
            body = (
                f"PM2.5 is expected to remain relatively stable near {current_pm25:.1f}–{forecast_30m_pm25:.1f} µg/m³ "
                "under steady local weather and traffic conditions."
            )

    note = ""
    if nearest_station_km > 15.0:
        note = " Spatial uncertainty is higher because the nearest station is over 15 km away."
    elif pollution_source == "synthetic-fallback":
        note = " Station readings currently use synthetic fallback data."

    return f"{body}{note}"


async def generate_prediction(
    forecaster: PM25Forecaster,
    lat: float,
    lon: float,
    location_name: str | None = None,
) -> PredictResponse:
    """Run the full end-to-end intelligence pipeline for a selected coordinate."""
    now_utc = datetime.now(timezone.utc)
    ist = now_utc + timedelta(hours=5, minutes=30)
    hour_ist = ist.hour + ist.minute / 60.0
    dow_ist = ist.weekday()

    # Fetch external signals in sequence/safely (weather feeds synthetic station physics)
    weather = await fetch_weather(lat, lon)
    traffic = await fetch_traffic(lat, lon)
    pollution = await fetch_pollution(lat, lon, weather=weather.current)

    nearest = pollution.nearest_station
    nearest_km = float(nearest.distance_km) if nearest and nearest.distance_km is not None else 99.9
    nearest_name = nearest.name if nearest else "No nearby station"
    nearest_source = nearest.source if nearest else "synthetic-fallback"

    recent_hist = _idw_history(pollution.stations, max_radius_km=25.0)
    if not recent_hist and nearest and nearest.recent_pm25:
        recent_hist = list(nearest.recent_pm25[-3:])

    # Run actual trained ML model
    ml_out = forecaster.predict(
        lat=lat,
        lon=lon,
        temperature_c=weather.current.temperature_c,
        humidity_pct=weather.current.humidity_pct,
        wind_speed_kmh=weather.current.wind_speed_kmh,
        wind_direction_deg=weather.current.wind_direction_deg,
        traffic_multiplier=traffic.traffic_multiplier,
        hour=hour_ist,
        day_of_week=dow_ist,
        recent_pm25=recent_hist if len(recent_hist) >= 2 else None,
        forecast_30m_env={
            "temperature_c": weather.forecast_30m.temperature_c,
            "humidity_pct": weather.forecast_30m.humidity_pct,
            "wind_speed_kmh": weather.forecast_30m.wind_speed_kmh,
            "wind_direction_deg": weather.forecast_30m.wind_direction_deg,
            "traffic_multiplier": traffic.forecast_30m_multiplier,
        },
        forecast_60m_env={
            "temperature_c": weather.forecast_60m.temperature_c,
            "humidity_pct": weather.forecast_60m.humidity_pct,
            "wind_speed_kmh": weather.forecast_60m.wind_speed_kmh,
            "wind_direction_deg": weather.forecast_60m.wind_direction_deg,
            "traffic_multiplier": traffic.forecast_60m_multiplier,
        },
    )

    trend = _detect_trend(ml_out.current_pm25, ml_out.forecast_60m_pm25, ml_out.forecast_30m_pm25)
    limitations: list[str] = []
    if weather.warning:
        limitations.append(weather.warning)
    if pollution.warning:
        limitations.append(pollution.warning)
    if traffic.warning:
        limitations.append(traffic.warning)
    if ml_out.used_fallback_model:
        limitations.append(
            "Insufficient recent historical PM2.5 observations at this location; "
            "used the trained no-history fallback model."
        )
    if nearest_km > 25.0:
        limitations.append(
            f"Nearest monitoring station is {nearest_km:.1f} km away; estimate relies more heavily on environmental modeling."
        )

    confidence = _compute_confidence(
        has_history=len(recent_hist) >= 2,
        used_fallback_model=ml_out.used_fallback_model,
        nearest_station_km=nearest_km,
        weather_source=weather.source,
        pollution_source=pollution.source,
        traffic_source=traffic.source,
        model_r2=ml_out.model_r2_30m,
        freshness_minutes=max(weather.freshness_minutes, pollution.freshness_minutes),
    )

    explanation = _generate_explanation(
        trend=trend,
        current_pm25=ml_out.current_pm25,
        forecast_30m_pm25=ml_out.forecast_30m_pm25,
        forecast_60m_pm25=ml_out.forecast_60m_pm25,
        wind_speed_kmh=weather.current.wind_speed_kmh,
        wind_speed_60m=weather.forecast_60m.wind_speed_kmh,
        humidity_pct=weather.current.humidity_pct,
        traffic_mult=traffic.traffic_multiplier,
        traffic_60m=traffic.forecast_60m_multiplier,
        traffic_source=traffic.source,
        pollution_source=pollution.source,
        nearest_station_km=nearest_km,
    )

    return PredictResponse(
        location=LocationInfo(
            lat=round(lat, 5),
            lon=round(lon, 5),
            name=resolve_location_name(lat, lon, location_name),
            nearest_station_km=round(nearest_km, 2),
            nearest_station_name=nearest_name,
            nearest_station_source=nearest_source,  # type: ignore[arg-type]
        ),
        current_pm25=ml_out.current_pm25,
        forecast_30m_pm25=ml_out.forecast_30m_pm25,
        forecast_60m_pm25=ml_out.forecast_60m_pm25,
        forecast_30m_change=round(ml_out.forecast_30m_pm25 - ml_out.current_pm25, 1),
        forecast_60m_change=round(ml_out.forecast_60m_pm25 - ml_out.current_pm25, 1),
        severity=classify_pm25_severity(ml_out.current_pm25),
        trend=trend,  # type: ignore[arg-type]
        confidence_pct=confidence.score,
        confidence_breakdown=confidence,
        drivers=DriversInfo(
            temperature_c=weather.current.temperature_c,
            humidity_pct=weather.current.humidity_pct,
            wind_speed_kmh=weather.current.wind_speed_kmh,
            wind_direction_deg=weather.current.wind_direction_deg,
            traffic_multiplier=traffic.traffic_multiplier,
            traffic_label=traffic.label,
        ),
        data_sources=DataSourcesInfo(
            weather=weather.source,
            pm25=pollution.source,
            traffic=traffic.source,
        ),
        explanation=explanation,
        model_metrics=ModelMetricsInfo(
            baseline_mae=round(ml_out.baseline_mae_30m, 2),
            model_mae=round(ml_out.model_mae_30m, 2),
            baseline_mae_60m=round(ml_out.baseline_mae_60m, 2),
            model_mae_60m=round(ml_out.model_mae_60m, 2),
            model_rmse=round(ml_out.model_rmse_30m, 2),
            model_r2=round(ml_out.model_r2_30m, 4),
            selected_model=ml_out.selected_model_30m,
            dataset_source=ml_out.dataset_source,
        ),
        timestamp_iso=now_utc.isoformat(),
        forecast_30m_iso=(now_utc + timedelta(minutes=30)).isoformat(),
        forecast_60m_iso=(now_utc + timedelta(minutes=60)).isoformat(),
        used_fallback_model=ml_out.used_fallback_model,
        data_limitations=limitations,
    )
