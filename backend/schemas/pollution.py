"""Pydantic request/response schemas for the FastAPI endpoints."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class PredictRequest(BaseModel):
    lat: float = Field(..., ge=-90.0, le=90.0, description="Target latitude in decimal degrees")
    lon: float = Field(..., ge=-180.0, le=180.0, description="Target longitude in decimal degrees")
    location_name: str | None = Field(default=None, max_length=120, description="Optional display name for the location")


class LocationInfo(BaseModel):
    lat: float
    lon: float
    name: str
    nearest_station_km: float
    nearest_station_name: str
    nearest_station_source: Literal["openaq-live", "synthetic-fallback"]


class DriversInfo(BaseModel):
    temperature_c: float
    humidity_pct: float
    wind_speed_kmh: float
    wind_direction_deg: float
    traffic_multiplier: float
    traffic_label: str = "Moderate"


class DataSourcesInfo(BaseModel):
    weather: str
    pm25: str
    traffic: str


class ModelMetricsInfo(BaseModel):
    baseline_mae: float
    model_mae: float
    baseline_mae_60m: float = 0.0
    model_mae_60m: float = 0.0
    model_rmse: float = 0.0
    model_r2: float = 0.0
    selected_model: str = "random_forest"
    dataset_source: str = "synthetic-fallback"


class ConfidenceBreakdown(BaseModel):
    score: int
    historical_data_pct: int
    station_proximity_pct: int
    weather_availability_pct: int
    model_validation_pct: int
    freshness_pct: int
    disclosure: str


class PredictResponse(BaseModel):
    location: LocationInfo
    current_pm25: float
    forecast_30m_pm25: float
    forecast_60m_pm25: float
    forecast_30m_change: float
    forecast_60m_change: float
    severity: str
    trend: Literal["increasing", "decreasing", "stable"]
    confidence_pct: int
    confidence_breakdown: ConfidenceBreakdown
    drivers: DriversInfo
    data_sources: DataSourcesInfo
    explanation: str
    model_metrics: ModelMetricsInfo
    timestamp_iso: str
    forecast_30m_iso: str
    forecast_60m_iso: str
    used_fallback_model: bool = False
    data_limitations: list[str] = Field(default_factory=list)


class StationResponse(BaseModel):
    id: str
    name: str
    lat: float
    lon: float
    pm25: float
    severity: str
    source: Literal["openaq-live", "synthetic-fallback"]
    is_synthetic: bool
    zone: str
    observed_at: str
    distance_km: float | None = None


class StationsListResponse(BaseModel):
    source: str
    count: int
    is_synthetic_fallback: bool
    stations: list[StationResponse]
    note: str


class HealthResponse(BaseModel):
    status: str
    backend_version: str
    ml_model_loaded: bool
    selected_models: dict[str, str]
    dataset_source: str
    xgboost_available: bool
    openaq_configured: bool
    mappls_configured: bool = False
    tomtom_configured: bool = False
    google_routes_configured: bool
    timestamp_iso: str
