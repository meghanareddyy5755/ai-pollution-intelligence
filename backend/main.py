"""FastAPI application entry point for AI-Powered Pollution Intelligence."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from backend.config import settings
from backend.schemas.pollution import (
    HealthResponse,
    PredictRequest,
    PredictResponse,
    StationResponse,
    StationsListResponse,
)
from backend.services.location_service import classify_pm25_severity
from backend.services.pollution_service import fetch_pollution
from backend.services.prediction_service import generate_prediction
from backend.services.weather_service import fetch_weather
from ml.predict import PM25Forecaster

logging.basicConfig(
    level=getattr(logging, settings.log_level, logging.INFO),
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
# Prevent httpx INFO logs from printing full external API URLs containing API keys
logging.getLogger("httpx").setLevel(logging.WARNING)
logger = logging.getLogger(__name__)

forecaster = PM25Forecaster(bundle_path=settings.model_bundle_path)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Ensure the ML model is loaded when the server starts."""
    if not forecaster.is_loaded:
        logger.warning("ML model bundle missing at startup; attempting reload.")
        forecaster.load()
    logger.info(
        "%s v%s started | model_loaded=%s | openaq=%s | mappls=%s | tomtom=%s | google_routes=%s",
        settings.app_name,
        settings.app_version,
        forecaster.is_loaded,
        bool(settings.openaq_api_key),
        bool(settings.mappls_api_key),
        bool(settings.tomtom_api_key),
        bool(settings.google_routes_api_key),
    )
    yield


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="Location-based PM2.5 estimation and 30–60 minute short-term forecasting API.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
async def root() -> dict:
    """Application status endpoint."""
    return {
        "service": settings.app_name,
        "version": settings.app_version,
        "status": "online",
        "tagline": "We don't just tell users what the pollution is. We predict where it is heading.",
        "docs_url": "/docs",
    }


@app.get("/api/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    """Return backend and ML model health status."""
    meta = forecaster.metadata
    return HealthResponse(
        status="healthy" if forecaster.is_loaded else "degraded",
        backend_version=settings.app_version,
        ml_model_loaded=forecaster.is_loaded,
        selected_models=meta.get("selected_models", {}),
        dataset_source=str(meta.get("dataset_source", "unknown")),
        xgboost_available=bool(meta.get("xgboost_available", False)),
        openaq_configured=bool(settings.openaq_api_key),
        mappls_configured=bool(settings.mappls_api_key),
        tomtom_configured=bool(settings.tomtom_api_key),
        google_routes_configured=bool(settings.google_routes_api_key),
        timestamp_iso=datetime.now(timezone.utc).isoformat(),
    )


@app.get("/api/stations", response_model=StationsListResponse)
async def get_stations(
    lat: float = Query(default=settings.default_lat, ge=-90.0, le=90.0),
    lon: float = Query(default=settings.default_lon, ge=-180.0, le=180.0),
) -> StationsListResponse:
    """Return available PM2.5 monitoring stations and coordinates."""
    try:
        weather = await fetch_weather(lat, lon)
        pollution = await fetch_pollution(lat, lon, weather=weather.current)
        items = [
            StationResponse(
                id=s.id,
                name=s.name,
                lat=s.lat,
                lon=s.lon,
                pm25=s.pm25,
                severity=classify_pm25_severity(s.pm25),
                source=s.source,  # type: ignore[arg-type]
                is_synthetic=s.is_synthetic,
                zone=s.zone,
                observed_at=s.observed_at.isoformat(),
                distance_km=s.distance_km,
            )
            for s in pollution.stations
        ]
        is_syn = pollution.source == "synthetic-fallback"
        note = (
            "Displaying synthetic Hyderabad monitoring stations (not real station readings). "
            "Set OPENAQ_API_KEY in backend/.env to connect live OpenAQ v3 stations."
            if is_syn
            else "Displaying live monitoring station measurements from OpenAQ API v3."
        )
        return StationsListResponse(
            source=pollution.source,
            count=len(items),
            is_synthetic_fallback=is_syn,
            stations=items,
            note=note,
        )
    except Exception as exc:
        logger.exception("Failed to retrieve stations: %s", exc)
        raise HTTPException(status_code=500, detail="Failed to retrieve monitoring stations.") from exc


@app.post("/api/predict", response_model=PredictResponse)
async def predict_pollution(request: PredictRequest) -> PredictResponse:
    """Estimate current PM2.5 and forecast +30m and +60m pollution for any coordinate."""
    if not forecaster.is_loaded:
        forecaster.load()
    if not forecaster.is_loaded:
        raise HTTPException(
            status_code=503,
            detail="ML forecasting model is not loaded. Run `python -m ml.train` to generate model artifacts.",
        )

    try:
        return await generate_prediction(
            forecaster=forecaster,
            lat=request.lat,
            lon=request.lon,
            location_name=request.location_name,
        )
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Prediction failed for (%.4f, %.4f): %s", request.lat, request.lon, exc)
        raise HTTPException(
            status_code=500,
            detail="An unexpected error occurred while generating the pollution forecast.",
        ) from exc
