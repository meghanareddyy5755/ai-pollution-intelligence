"""Data collection and physically-grounded synthetic dataset generation for PM2.5 modeling.

Tries real historical data sources when available:
1. Open-Meteo Historical Archive API (no API key required) for hourly Hyderabad weather.
2. OpenAQ API v3 (when OPENAQ_API_KEY is configured) for real PM2.5 station measurements.

If real historical PM2.5 observations are unavailable, generates a clearly labeled,
physically-grounded synthetic 30-minute time-series dataset modeling realistic interactions
between traffic, wind dispersion, humidity, boundary-layer trapping, temporal persistence,
and spatial station characteristics across Hyderabad.
"""

from __future__ import annotations

import json
import logging
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import requests

logger = logging.getLogger(__name__)

ML_DIR = Path(__file__).resolve().parent
DATASETS_DIR = ML_DIR / "datasets"
DEFAULT_DATASET_PATH = DATASETS_DIR / "hyderabad_pm25_training.csv"
DEFAULT_DATASET_META_PATH = DATASETS_DIR / "dataset_metadata.json"

# 8 representative Hyderabad monitoring station locations (used for synthetic fallback)
HYDERABAD_STATIONS: list[dict[str, Any]] = [
    {"id": "hyd-gachibowli", "name": "Gachibowli", "lat": 17.4401, "lon": 78.3489, "base_pm25": 46.0, "traffic_sens": 1.05},
    {"id": "hyd-hitec-city", "name": "HITEC City", "lat": 17.4435, "lon": 78.3772, "base_pm25": 54.0, "traffic_sens": 1.25},
    {"id": "hyd-madhapur", "name": "Madhapur", "lat": 17.4483, "lon": 78.3915, "base_pm25": 58.0, "traffic_sens": 1.30},
    {"id": "hyd-kukatpally", "name": "Kukatpally", "lat": 17.4849, "lon": 78.4138, "base_pm25": 68.0, "traffic_sens": 1.22},
    {"id": "hyd-banjara-hills", "name": "Banjara Hills", "lat": 17.4156, "lon": 78.4347, "base_pm25": 44.0, "traffic_sens": 0.95},
    {"id": "hyd-ameerpet", "name": "Ameerpet", "lat": 17.4375, "lon": 78.4483, "base_pm25": 65.0, "traffic_sens": 1.38},
    {"id": "hyd-secunderabad", "name": "Secunderabad", "lat": 17.4399, "lon": 78.4983, "base_pm25": 62.0, "traffic_sens": 1.28},
    {"id": "hyd-uppal", "name": "Uppal", "lat": 17.4058, "lon": 78.5591, "base_pm25": 72.0, "traffic_sens": 1.18},
]


def deterministic_traffic_multiplier(hour: float, day_of_week: int) -> float:
    """Deterministic time-of-day traffic congestion proxy (1.0 = free-flow baseline)."""
    h = hour % 24.0
    is_weekend = day_of_week >= 5

    # Smooth Gaussian rush-hour peaks (morning ~09:15, evening ~18:45)
    morning_peak = 0.58 * np.exp(-0.5 * ((h - 9.25) / 1.35) ** 2)
    evening_peak = 0.72 * np.exp(-0.5 * ((h - 18.75) / 1.65) ** 2)
    midday_flow = 0.24 * np.exp(-0.5 * ((h - 13.75) / 2.5) ** 2)
    night_dip = -0.18 * np.exp(-0.5 * ((h - 2.5) / 2.2) ** 2)

    base = 1.0 + morning_peak + evening_peak + midday_flow + night_dip
    if is_weekend:
        # Weekends have softer morning rush and slightly shifted midday/evening activity
        base = 0.94 + 0.65 * (base - 0.94)
    return float(np.clip(base, 0.78, 2.20))


def fetch_open_meteo_archive(
    lat: float = 17.4065,
    lon: float = 78.4772,
    days: int = 30,
    timeout: float = 12.0,
) -> pd.DataFrame | None:
    """Attempt to fetch real historical hourly weather from Open-Meteo Archive API."""
    end_date = (datetime.now(timezone.utc) - timedelta(days=2)).date()
    start_date = end_date - timedelta(days=days - 1)
    url = "https://archive-api.open-meteo.com/v1/archive"
    params = {
        "latitude": lat,
        "longitude": lon,
        "start_date": start_date.isoformat(),
        "end_date": end_date.isoformat(),
        "hourly": "temperature_2m,relative_humidity_2m,wind_speed_10m,wind_direction_10m",
        "wind_speed_unit": "kmh",
        "timezone": "UTC",
    }
    try:
        resp = requests.get(url, params=params, timeout=timeout)
        resp.raise_for_status()
        payload = resp.json()
        hourly = payload.get("hourly") or {}
        times = hourly.get("time") or []
        if not times:
            return None
        df = pd.DataFrame(
            {
                "timestamp": pd.to_datetime(times, utc=True),
                "temperature_c": hourly.get("temperature_2m"),
                "humidity_pct": hourly.get("relative_humidity_2m"),
                "wind_speed_kmh": hourly.get("wind_speed_10m"),
                "wind_direction_deg": hourly.get("wind_direction_10m"),
            }
        ).dropna()
        if len(df) < 24 * 7:
            return None
        # Resample to 30-minute intervals via smooth linear interpolation
        df = df.set_index("timestamp").resample("30min").interpolate(method="time").reset_index()
        logger.info("Loaded %d real weather rows from Open-Meteo Archive API.", len(df))
        return df
    except Exception as exc:
        logger.info("Open-Meteo archive unavailable (%s); using synthetic weather generator.", exc)
        return None


def fetch_openaq_historical(
    api_key: str,
    lat: float = 17.4065,
    lon: float = 78.4772,
    radius_m: int = 25000,
    timeout: float = 10.0,
) -> pd.DataFrame | None:
    """Attempt to fetch recent PM2.5 observations from OpenAQ API v3."""
    if not api_key:
        return None
    headers = {"X-API-Key": api_key}
    try:
        loc_resp = requests.get(
            "https://api.openaq.org/v3/locations",
            headers=headers,
            params={"coordinates": f"{lat},{lon}", "radius": radius_m, "parameters_id": 2, "limit": 8},
            timeout=timeout,
        )
        loc_resp.raise_for_status()
        locations = loc_resp.json().get("results") or []
        if not locations:
            return None

        rows: list[dict[str, Any]] = []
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
            if not pm25_sensor:
                continue
            sensor_id = pm25_sensor.get("id")
            if not sensor_id:
                continue
            meas_resp = requests.get(
                f"https://api.openaq.org/v3/sensors/{sensor_id}/measurements",
                headers=headers,
                params={"limit": 500},
                timeout=timeout,
            )
            if meas_resp.status_code != 200:
                continue
            for item in meas_resp.json().get("results") or []:
                val = item.get("value")
                period = item.get("period") or {}
                dt_info = (period.get("datetimeTo") or period.get("datetimeFrom") or {})
                ts = dt_info.get("utc")
                if val is None or ts is None or val < 0 or val > 1000:
                    continue
                rows.append(
                    {
                        "timestamp": ts,
                        "station_id": f"openaq-{loc.get('id')}",
                        "station_name": loc.get("name") or "OpenAQ Station",
                        "lat": float(s_lat),
                        "lon": float(s_lon),
                        "pm25": float(val),
                        "data_source": "openaq-live",
                    }
                )
        if len(rows) < 200:
            logger.info("Insufficient OpenAQ historical rows (%d); falling back to synthetic dataset.", len(rows))
            return None
        df = pd.DataFrame(rows)
        df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True)
        return df.sort_values(["station_id", "timestamp"]).reset_index(drop=True)
    except Exception as exc:
        logger.warning("OpenAQ historical fetch failed: %s", exc)
        return None


def _generate_synthetic_weather(timestamps: pd.DatetimeIndex, rng: np.random.Generator) -> pd.DataFrame:
    """Generate realistic diurnal + synoptic Hyderabad weather series at 30-min cadence."""
    n = len(timestamps)
    # Convert UTC to IST (+5:30) for diurnal solar heating curve
    local_hours = ((timestamps.hour + timestamps.minute / 60.0) + 5.5) % 24.0
    t_days = np.arange(n) / 48.0

    # Synoptic multi-day weather wave (simulates passing pressure systems / clean vs stagnant spells)
    synoptic_wave = np.sin(2.0 * np.pi * t_days / 6.5) + 0.5 * np.cos(2.0 * np.pi * t_days / 11.0)
    stagnation_wave = np.clip(-np.sin(2.0 * np.pi * t_days / 5.2 + 0.7), -1.0, 1.0)

    # Temperature: cool pre-dawn (~21C), warm afternoon (~31C)
    temp = (
        25.8
        + 5.2 * np.sin(2.0 * np.pi * (local_hours - 8.5) / 24.0)
        + 1.6 * synoptic_wave
        + rng.normal(0.0, 0.35, n)
    )
    # Humidity: inversely correlated with temperature (~38% afternoon, ~78% dawn)
    humidity = np.clip(
        58.0
        - 19.0 * np.sin(2.0 * np.pi * (local_hours - 8.5) / 24.0)
        - 6.0 * synoptic_wave
        + rng.normal(0.0, 1.8, n),
        20.0,
        96.0,
    )
    # Wind speed: calmer at night/early morning, stronger convective breeze afternoon
    wind_base = (
        9.0
        + 4.5 * np.sin(2.0 * np.pi * (local_hours - 9.0) / 24.0)
        - 2.6 * stagnation_wave
    )
    # AR(1) wind persistence so 30m/60m forecasts carry real signal
    wind_noise = np.zeros(n)
    for i in range(1, n):
        wind_noise[i] = 0.88 * wind_noise[i - 1] + rng.normal(0.0, 0.55)
    wind_speed = np.clip(wind_base + wind_noise, 1.2, 34.0)

    # Slowly drifting wind direction (random walk around prevailing WSW/NW Hyderabad winds)
    wind_dir = np.zeros(n)
    wind_dir[0] = 245.0
    for i in range(1, n):
        pull = 0.015 * ((230.0 - wind_dir[i - 1] + 540.0) % 360.0 - 180.0)
        wind_dir[i] = (wind_dir[i - 1] + pull + rng.normal(0.0, 4.5)) % 360.0

    return pd.DataFrame(
        {
            "timestamp": timestamps,
            "temperature_c": np.round(temp, 2),
            "humidity_pct": np.round(humidity, 2),
            "wind_speed_kmh": np.round(wind_speed, 2),
            "wind_direction_deg": np.round(wind_dir, 1),
        }
    )


def generate_synthetic_dataset(
    days: int = 30,
    seed: int = 42,
    weather_df: pd.DataFrame | None = None,
) -> tuple[pd.DataFrame, str]:
    """Generate physically-grounded 30-minute PM2.5 dataset across 8 Hyderabad stations.

    Models realistic causal relationships:
    - Rush-hour traffic emissions and weekday/weekend shifts
    - Wind dispersion and daytime boundary-layer mixing (inversely lowers PM2.5)
    - Hygroscopic particle growth at high relative humidity
    - Nocturnal inversion trapping (cooler stagnant nights accumulate PM2.5)
    - Prevailing wind advection (easterly/northeasterly industrial drift adds slight load)
    - AR(1) temporal inertia across 30-minute steps
    - City-wide regional episode factor + station-specific micro-scale variation
    """
    rng = np.random.default_rng(seed)

    if weather_df is not None and len(weather_df) >= 24 * 14:
        base_weather = weather_df.copy().reset_index(drop=True)
        dataset_source = "synthetic-pm25-with-open-meteo-archive-weather"
    else:
        end_ts = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
        start_ts = end_ts - timedelta(days=days)
        timestamps = pd.date_range(start=start_ts, end=end_ts, freq="30min", tz="UTC")
        base_weather = _generate_synthetic_weather(timestamps, rng)
        dataset_source = "synthetic-fallback"

    n = len(base_weather)
    ts_series = pd.to_datetime(base_weather["timestamp"], utc=True)
    # Use IST (+5:30) for realistic Hyderabad rush-hour timing
    local_ts = ts_series + timedelta(hours=5, minutes=30)
    local_hours = (local_ts.dt.hour + local_ts.dt.minute / 60.0).to_numpy()
    local_dow = local_ts.dt.dayofweek.to_numpy()

    traffic_series = np.array(
        [deterministic_traffic_multiplier(h, int(d)) for h, d in zip(local_hours, local_dow)]
    )

    # Regional multi-day pollution episode factor shared across all stations (AR(1))
    regional_episode = np.zeros(n)
    for i in range(1, n):
        regional_episode[i] = 0.96 * regional_episode[i - 1] + rng.normal(0.0, 1.4)

    all_rows: list[pd.DataFrame] = []
    for station in HYDERABAD_STATIONS:
        # Micro-scale weather variation around city weather
        temp = np.round(base_weather["temperature_c"].to_numpy() + rng.normal(0.0, 0.45, n), 2)
        humidity = np.round(np.clip(base_weather["humidity_pct"].to_numpy() + rng.normal(0.0, 1.6, n), 15.0, 98.0), 2)
        wind_speed = np.round(np.clip(base_weather["wind_speed_kmh"].to_numpy() + rng.normal(0.0, 0.55, n), 0.8, 40.0), 2)
        wind_dir = np.round((base_weather["wind_direction_deg"].to_numpy() + rng.normal(0.0, 5.0, n)) % 360.0, 1)
        traffic = np.round(np.clip(traffic_series * (1.0 + rng.normal(0.0, 0.025, n)), 0.72, 2.40), 3)

        # Equilibrium PM2.5 governed by atmospheric physics
        base = station["base_pm25"]
        sens = station["traffic_sens"]

        # Wind & convective mixing factor (low wind -> high concentration)
        daytime_mixing = 0.55 + 0.45 * np.clip(np.sin(np.pi * (local_hours - 6.5) / 13.0), 0.0, 1.0)
        dispersion = 1.0 / (0.48 + 0.068 * wind_speed * daytime_mixing)

        # Nocturnal inversion trap (between 20:00 and 07:30 IST)
        night_trap = 1.0 + 0.24 * np.clip(-np.sin(np.pi * (local_hours - 6.0) / 12.0), 0.0, 1.0)

        # Humidity hygroscopic growth factor (subtle boost above 55% RH)
        humidity_factor = 1.0 + 0.0042 * np.maximum(0.0, humidity - 50.0)

        # Temperature effect (slightly higher dispersion in hot afternoons)
        temp_factor = 1.0 - 0.008 * np.clip(temp - 26.0, -8.0, 12.0)

        # Directional advection: winds from east/industrial belt (45°-145°) raise PM2.5 slightly
        wind_advection = 4.5 * np.cos(np.deg2rad(wind_dir - 95.0))

        # Traffic emission contribution
        emission = (base * 0.58) + (28.0 * sens * (traffic - 0.65))
        equilibrium = emission * dispersion * night_trap * humidity_factor * temp_factor + wind_advection + regional_episode
        equilibrium = np.clip(equilibrium, 8.0, 320.0)

        # AR(1) temporal evolution (30-min inertia: real air mass relaxes toward equilibrium)
        pm25 = np.zeros(n)
        pm25[0] = equilibrium[0]
        alpha = 0.34  # relaxation rate per 30 minutes
        for i in range(1, n):
            noise = rng.normal(0.0, 1.85)
            pm25[i] = max(4.0, (1.0 - alpha) * pm25[i - 1] + alpha * equilibrium[i] + noise)

        station_df = pd.DataFrame(
            {
                "timestamp": ts_series,
                "station_id": station["id"],
                "station_name": station["name"],
                "lat": station["lat"],
                "lon": station["lon"],
                "pm25": np.round(pm25, 2),
                "temperature_c": temp,
                "humidity_pct": humidity,
                "wind_speed_kmh": wind_speed,
                "wind_direction_deg": wind_dir,
                "traffic_multiplier": traffic,
                "data_source": "synthetic-fallback",
            }
        )
        all_rows.append(station_df)

    full_df = pd.concat(all_rows, ignore_index=True).sort_values(["timestamp", "station_id"]).reset_index(drop=True)
    return full_df, dataset_source


def collect_or_generate_dataset(
    output_path: Path = DEFAULT_DATASET_PATH,
    days: int = 30,
    prefer_live_weather: bool = True,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Build and persist the training dataset along with explicit provenance metadata."""
    DATASETS_DIR.mkdir(parents=True, exist_ok=True)

    openaq_key = os.getenv("OPENAQ_API_KEY", "").strip()
    weather_df = fetch_open_meteo_archive(days=days) if prefer_live_weather else None
    openaq_df = fetch_openaq_historical(openaq_key) if openaq_key else None

    if openaq_df is not None and weather_df is not None:
        # Merge real OpenAQ readings with nearest-time real Open-Meteo archive weather
        merged = pd.merge_asof(
            openaq_df.sort_values("timestamp"),
            weather_df.sort_values("timestamp"),
            on="timestamp",
            direction="nearest",
            tolerance=pd.Timedelta("1h"),
        ).dropna()
        if len(merged) >= 200:
            local_ts = merged["timestamp"] + timedelta(hours=5, minutes=30)
            merged["traffic_multiplier"] = [
                deterministic_traffic_multiplier(h + m / 60.0, int(d))
                for h, m, d in zip(local_ts.dt.hour, local_ts.dt.minute, local_ts.dt.dayofweek)
            ]
            dataset_source = "openaq-live-with-open-meteo-archive"
            df = merged
        else:
            df, dataset_source = generate_synthetic_dataset(days=days, weather_df=weather_df)
    else:
        df, dataset_source = generate_synthetic_dataset(days=days, weather_df=weather_df)

    df.to_csv(output_path, index=False)

    metadata: dict[str, Any] = {
        "dataset_source": dataset_source,
        "is_synthetic_pm25": "synthetic" in dataset_source,
        "num_rows": int(len(df)),
        "num_stations": int(df["station_id"].nunique()),
        "start_timestamp": str(df["timestamp"].min()),
        "end_timestamp": str(df["timestamp"].max()),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "path": str(output_path),
    }
    DEFAULT_DATASET_META_PATH.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    return df, metadata


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    dataset, meta = collect_or_generate_dataset()
    print(f"Dataset saved: {meta['path']} ({meta['num_rows']} rows, source={meta['dataset_source']})")
