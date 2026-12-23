"""Application configuration loaded from environment variables with sensible defaults."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(Path(__file__).resolve().parent / ".env")
load_dotenv(BASE_DIR / ".env")


def _parse_origins(raw: str) -> list[str]:
    items = [o.strip() for o in raw.split(",") if o.strip()]
    return items or ["http://localhost:3000", "http://127.0.0.1:3000"]


@dataclass(frozen=True)
class Settings:
    app_name: str = "AI-Powered Pollution Intelligence"
    app_version: str = "1.0.0"
    openaq_api_key: str = os.getenv("OPENAQ_API_KEY", "").strip()
    mappls_api_key: str = os.getenv("MAPPLS_API_KEY", "").strip()
    tomtom_api_key: str = os.getenv("TOMTOM_API_KEY", "").strip()
    google_routes_api_key: str = os.getenv("GOOGLE_ROUTES_API_KEY", "").strip()
    allowed_origins: list[str] = field(
        default_factory=lambda: _parse_origins(
            os.getenv("CORS_ORIGINS")
            or os.getenv("ALLOWED_ORIGINS")
            or "http://localhost:3000,http://127.0.0.1:3000"
        )
    )
    api_timeout_seconds: float = float(os.getenv("API_TIMEOUT_SECONDS", "8"))
    weather_cache_ttl_seconds: int = int(os.getenv("WEATHER_CACHE_TTL_SECONDS", "600"))
    pollution_cache_ttl_seconds: int = int(os.getenv("POLLUTION_CACHE_TTL_SECONDS", "300"))
    traffic_cache_ttl_seconds: int = int(os.getenv("TRAFFIC_CACHE_TTL_SECONDS", "300"))
    log_level: str = os.getenv("LOG_LEVEL", "INFO").upper()

    # Default city: Hyderabad, India
    default_lat: float = 17.4065
    default_lon: float = 78.4772
    default_location_name: str = "Hyderabad, India"

    # Model artifact location
    model_bundle_path: Path = BASE_DIR / "ml" / "model" / "pm25_forecaster.joblib"
    model_metadata_path: Path = BASE_DIR / "ml" / "model" / "model_metadata.json"

    # Stability threshold (ug/m3) for trend classification
    trend_threshold_ugm3: float = 1.5


# Representative Hyderabad neighborhoods used for presets & clearly-labeled synthetic fallback stations
HYDERABAD_PRESETS: list[dict[str, Any]] = [
    {"id": "hyd-gachibowli", "name": "Gachibowli", "lat": 17.4401, "lon": 78.3489, "zone": "IT / Green Belt", "base_pm25": 46.0, "traffic_sens": 1.05},
    {"id": "hyd-hitec-city", "name": "HITEC City", "lat": 17.4435, "lon": 78.3772, "zone": "Tech Corridor", "base_pm25": 54.0, "traffic_sens": 1.25},
    {"id": "hyd-madhapur", "name": "Madhapur", "lat": 17.4483, "lon": 78.3915, "zone": "Commercial Hub", "base_pm25": 58.0, "traffic_sens": 1.30},
    {"id": "hyd-kukatpally", "name": "Kukatpally", "lat": 17.4849, "lon": 78.4138, "zone": "Dense Urban", "base_pm25": 68.0, "traffic_sens": 1.22},
    {"id": "hyd-banjara-hills", "name": "Banjara Hills", "lat": 17.4156, "lon": 78.4347, "zone": "Residential / Elevated", "base_pm25": 44.0, "traffic_sens": 0.95},
    {"id": "hyd-ameerpet", "name": "Ameerpet", "lat": 17.4375, "lon": 78.4483, "zone": "High-Traffic Transit", "base_pm25": 65.0, "traffic_sens": 1.38},
    {"id": "hyd-secunderabad", "name": "Secunderabad", "lat": 17.4399, "lon": 78.4983, "zone": "Rail / Mixed Urban", "base_pm25": 62.0, "traffic_sens": 1.28},
    {"id": "hyd-uppal", "name": "Uppal", "lat": 17.4058, "lon": 78.5591, "zone": "Eastern Industrial", "base_pm25": 72.0, "traffic_sens": 1.18},
]

settings = Settings()
