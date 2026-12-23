"""Geospatial helpers: Haversine distance, preset matching, and severity classification."""

from __future__ import annotations

import math
from typing import Any

from backend.config import HYDERABAD_PRESETS

EARTH_RADIUS_KM = 6371.0088


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Compute great-circle distance between two coordinates in kilometers."""
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)

    a = math.sin(d_phi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2.0) ** 2
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))
    return round(EARTH_RADIUS_KM * c, 2)


def resolve_location_name(lat: float, lon: float, requested_name: str | None = None) -> str:
    """Resolve a human-friendly name using requested label or nearest Hyderabad neighborhood."""
    if requested_name and requested_name.strip():
        return requested_name.strip()

    # Check proximity to known Hyderabad neighborhoods
    best_preset: dict[str, Any] | None = None
    best_dist = float("inf")
    for preset in HYDERABAD_PRESETS:
        d = haversine_km(lat, lon, float(preset["lat"]), float(preset["lon"]))
        if d < best_dist:
            best_dist = d
            best_preset = preset

    if best_preset and best_dist <= 2.2:
        return f"{best_preset['name']}, Hyderabad"
    if haversine_km(lat, lon, 17.4065, 78.4772) <= 22.0:
        return "Selected Hyderabad Location"
    return f"Location ({lat:.4f}, {lon:.4f})"


def classify_pm25_severity(pm25: float) -> str:
    """Categorize PM2.5 (µg/m³) into clear air quality severity bands (EPA-aligned)."""
    if pm25 <= 12.0:
        return "Good"
    if pm25 <= 35.4:
        return "Moderate"
    if pm25 <= 55.4:
        return "Unhealthy for Sensitive"
    if pm25 <= 150.4:
        return "Unhealthy"
    if pm25 <= 250.4:
        return "Very Unhealthy"
    return "Hazardous"
