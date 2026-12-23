"""Automated tests for the ML pipeline, backend services, and FastAPI endpoints."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi.testclient import TestClient

from backend.main import app
from backend.services.location_service import classify_pm25_severity, haversine_km
from backend.services.traffic_service import compute_rush_hour_proxy
from ml.predict import PM25Forecaster

client = TestClient(app)


def test_haversine_distance_reasonable():
    # Gachibowli to Uppal is roughly ~22-23 km across Hyderabad
    dist = haversine_km(17.4401, 78.3489, 17.4058, 78.5591)
    assert 20.0 <= dist <= 26.0
    assert haversine_km(17.4, 78.4, 17.4, 78.4) == 0.0


def test_rush_hour_proxy_deterministic():
    morning = datetime(2026, 12, 23, 3, 45, tzinfo=timezone.utc)  # 09:15 IST
    night = datetime(2026, 12, 23, 21, 0, tzinfo=timezone.utc)  # 02:30 IST
    assert compute_rush_hour_proxy(morning) == compute_rush_hour_proxy(morning)
    assert compute_rush_hour_proxy(morning) > compute_rush_hour_proxy(night)


def test_severity_classification():
    assert classify_pm25_severity(8.0) == "Good"
    assert classify_pm25_severity(25.0) == "Moderate"
    assert classify_pm25_severity(45.0) == "Unhealthy for Sensitive"
    assert classify_pm25_severity(88.0) == "Unhealthy"
    assert classify_pm25_severity(180.0) == "Very Unhealthy"
    assert classify_pm25_severity(300.0) == "Hazardous"


def test_ml_forecaster_non_negative_and_fallback():
    forecaster = PM25Forecaster()
    assert forecaster.is_loaded, "Trained model bundle must exist"

    out_hist = forecaster.predict(
        lat=17.4065,
        lon=78.4772,
        temperature_c=29.5,
        humidity_pct=58.0,
        wind_speed_kmh=6.2,
        wind_direction_deg=185.0,
        traffic_multiplier=1.42,
        hour=18.5,
        day_of_week=2,
        recent_pm25=[60.0, 64.0, 67.5],
        forecast_30m_env={"temperature_c": 29.0, "humidity_pct": 60.0, "wind_speed_kmh": 5.6, "traffic_multiplier": 1.55},
        forecast_60m_env={"temperature_c": 28.4, "humidity_pct": 63.0, "wind_speed_kmh": 5.0, "traffic_multiplier": 1.62},
    )
    assert not out_hist.used_fallback_model
    assert out_hist.current_pm25 >= 0.0
    assert out_hist.forecast_30m_pm25 >= 0.0
    assert out_hist.forecast_60m_pm25 >= 0.0

    out_fb = forecaster.predict(
        lat=17.4065,
        lon=78.4772,
        temperature_c=29.5,
        humidity_pct=58.0,
        wind_speed_kmh=6.2,
        wind_direction_deg=185.0,
        traffic_multiplier=1.42,
        hour=18.5,
        day_of_week=2,
        recent_pm25=None,
    )
    assert out_fb.used_fallback_model
    assert out_fb.current_pm25 >= 0.0
    assert out_fb.forecast_30m_pm25 >= 0.0
    assert out_fb.forecast_60m_pm25 >= 0.0


def test_root_endpoint():
    resp = client.get("/")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "online"
    assert "AI-Powered Pollution Intelligence" in body["service"]


def test_health_endpoint():
    resp = client.get("/api/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["ml_model_loaded"] is True
    assert "status" in body
    assert "selected_models" in body


def test_stations_endpoint():
    resp = client.get("/api/stations?lat=17.4065&lon=78.4772")
    assert resp.status_code == 200
    body = resp.json()
    assert body["count"] >= 1
    assert len(body["stations"]) == body["count"]
    first = body["stations"][0]
    assert {"id", "name", "lat", "lon", "pm25", "source", "is_synthetic"} <= set(first.keys())


def test_predict_endpoint_contract():
    resp = client.post("/api/predict", json={"lat": 17.4065, "lon": 78.4772})
    assert resp.status_code == 200
    body = resp.json()
    assert set(
        [
            "location",
            "current_pm25",
            "forecast_30m_pm25",
            "forecast_60m_pm25",
            "trend",
            "confidence_pct",
            "drivers",
            "data_sources",
            "explanation",
            "model_metrics",
        ]
    ) <= set(body.keys())
    assert body["current_pm25"] >= 0.0
    assert body["forecast_30m_pm25"] >= 0.0
    assert body["forecast_60m_pm25"] >= 0.0
    assert body["trend"] in {"increasing", "decreasing", "stable"}
    assert 0 <= body["confidence_pct"] <= 100
    assert body["drivers"]["traffic_multiplier"] > 0


def test_predict_validation_error():
    resp = client.post("/api/predict", json={"lat": 120.0, "lon": 78.4})
    assert resp.status_code == 422


def test_decreasing_explanation_does_not_blame_pressure_factors():
    from backend.services.prediction_service import _generate_explanation

    text = _generate_explanation(
        trend="decreasing",
        current_pm25=116.2,
        forecast_30m_pm25=111.4,
        forecast_60m_pm25=110.7,
        wind_speed_kmh=7.4,
        wind_speed_60m=7.0,
        humidity_pct=58.0,
        traffic_mult=1.47,
        traffic_60m=1.40,
        traffic_source="mappls-live",
        pollution_source="openaq-live",
        nearest_station_km=1.89,
    )
    assert "due to elevated traffic" not in text
    assert "as levels stabilize, though elevated traffic and light winds" in text
    assert "may keep air quality elevated." in text

    text_wind = _generate_explanation(
        trend="decreasing",
        current_pm25=90.0,
        forecast_30m_pm25=80.0,
        forecast_60m_pm25=74.0,
        wind_speed_kmh=16.5,
        wind_speed_60m=18.0,
        humidity_pct=45.0,
        traffic_mult=0.95,
        traffic_60m=0.92,
        traffic_source="mappls-live",
        pollution_source="openaq-live",
        nearest_station_km=1.89,
    )
    assert "due to light traffic emissions and stronger winds aiding dispersion" in text_wind
