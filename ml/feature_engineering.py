"""Feature engineering utilities shared between ML training and backend inference.

Carefully designed to avoid data leakage:
- Lag features (pm25_lag_1, pm25_lag_2, pm25_lag_3) use strictly past observations.
- Rolling statistics (pm25_rolling_mean_3) and change rate (pm25_change_rate) use
  only observations available up to prediction time t.
- Cyclic encodings represent circular variables (hour, day_of_week, wind_direction) smoothly.
- Forecast environmental deltas capture expected changes over the next 30m and 60m.
"""

from __future__ import annotations

import math
from typing import Iterable

import numpy as np
import pandas as pd

# Features for the primary horizon models (requires recent historical PM2.5 lag observations)
BASE_FEATURES: list[str] = [
    "temperature_c",
    "humidity_pct",
    "wind_speed_kmh",
    "wind_direction_deg",
    "wind_sin",
    "wind_cos",
    "traffic_multiplier",
    "hour",
    "hour_sin",
    "hour_cos",
    "day_of_week",
    "is_weekend",
    "lat",
    "lon",
    "pm25_lag_1",
    "pm25_lag_2",
    "pm25_lag_3",
    "pm25_rolling_mean_3",
    "pm25_change_rate",
    "ventilation_index",
    "traffic_wind_ratio",
]

# Additional forecast-window features used by +30m and +60m models
FORECAST_DELTA_FEATURES: list[str] = [
    "temp_delta",
    "humidity_delta",
    "wind_speed_delta",
    "traffic_delta",
]

HORIZON_FEATURES: list[str] = BASE_FEATURES + FORECAST_DELTA_FEATURES

# Fallback model features when insufficient historical PM2.5 observations exist
FALLBACK_FEATURES: list[str] = [
    "temperature_c",
    "humidity_pct",
    "wind_speed_kmh",
    "wind_direction_deg",
    "wind_sin",
    "wind_cos",
    "traffic_multiplier",
    "hour",
    "hour_sin",
    "hour_cos",
    "day_of_week",
    "is_weekend",
    "lat",
    "lon",
    "ventilation_index",
    "traffic_wind_ratio",
]


def _add_cyclic_and_interaction_features(df: pd.DataFrame) -> pd.DataFrame:
    """Add cyclic encodings and domain-informed atmospheric interaction features."""
    out = df.copy()

    # Clamp invalid inputs safely
    out["humidity_pct"] = out["humidity_pct"].clip(0.0, 100.0)
    out["wind_speed_kmh"] = out["wind_speed_kmh"].clip(0.1, 150.0)
    out["wind_direction_deg"] = out["wind_direction_deg"] % 360.0
    out["traffic_multiplier"] = out["traffic_multiplier"].clip(0.5, 5.0)
    out["hour"] = out["hour"].astype(float) % 24.0
    out["day_of_week"] = out["day_of_week"].astype(float) % 7.0

    # Cyclic encodings
    wind_rad = np.deg2rad(out["wind_direction_deg"])
    out["wind_sin"] = np.sin(wind_rad)
    out["wind_cos"] = np.cos(wind_rad)

    hour_rad = 2.0 * np.pi * out["hour"] / 24.0
    out["hour_sin"] = np.sin(hour_rad)
    out["hour_cos"] = np.cos(hour_rad)

    out["is_weekend"] = (out["day_of_week"] >= 5).astype(float)

    # Atmospheric dispersion / ventilation proxy: wind speed * daytime mixing proxy
    mixing_proxy = 0.6 + 0.4 * np.clip(np.sin(np.pi * (out["hour"] - 6.0) / 14.0), 0.0, 1.0)
    out["ventilation_index"] = out["wind_speed_kmh"] * mixing_proxy

    # Accumulation pressure: high traffic + stagnant air increases PM2.5 buildup
    out["traffic_wind_ratio"] = out["traffic_multiplier"] / (out["wind_speed_kmh"] + 1.5)

    return out


def build_training_features(raw_df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Build leakage-free supervised training frames for current, +30m, and +60m horizons.

    Expects 30-minute interval observations per `station_id` sorted by `timestamp`.
    Returns:
      - `features_df`: aligned feature table including `timestamp`, `station_id`, and targets
        (`target_current`, `target_30m`, `target_60m`)
      - `fallback_df`: subset without lag requirement for training the no-history fallback model
    """
    required = {
        "timestamp",
        "station_id",
        "lat",
        "lon",
        "pm25",
        "temperature_c",
        "humidity_pct",
        "wind_speed_kmh",
        "wind_direction_deg",
        "traffic_multiplier",
    }
    missing = required - set(raw_df.columns)
    if missing:
        raise ValueError(f"Missing required columns for feature engineering: {sorted(missing)}")

    df = raw_df.copy()
    df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True)
    df = df.sort_values(["station_id", "timestamp"]).reset_index(drop=True)

    # Fill minor missing weather/traffic readings within each station chronologically (ffill only, no bfill leakage)
    num_cols = ["temperature_c", "humidity_pct", "wind_speed_kmh", "wind_direction_deg", "traffic_multiplier"]
    df[num_cols] = df.groupby("station_id")[num_cols].ffill()
    df[num_cols] = df[num_cols].fillna(df[num_cols].median())

    df["hour"] = df["timestamp"].dt.hour + df["timestamp"].dt.minute / 60.0
    df["day_of_week"] = df["timestamp"].dt.dayofweek

    df = _add_cyclic_and_interaction_features(df)

    # Group-wise strict temporal lags (no leakage across stations or from the future)
    grp = df.groupby("station_id", group_keys=False)

    # Previous PM2.5 observations at t-30m, t-60m, t-90m
    df["pm25_lag_1"] = grp["pm25"].shift(1)
    df["pm25_lag_2"] = grp["pm25"].shift(2)
    df["pm25_lag_3"] = grp["pm25"].shift(3)

    # Rolling mean of strictly past 3 observations (t-30m, t-60m, t-90m)
    df["pm25_rolling_mean_3"] = grp["pm25"].transform(
        lambda s: s.shift(1).rolling(window=3, min_periods=1).mean()
    )

    # Rate of change per 30-min step from strictly past observations
    df["pm25_change_rate"] = df["pm25_lag_1"] - df["pm25_lag_2"]

    # Targets
    df["target_current"] = df["pm25"]
    df["target_30m"] = grp["pm25"].shift(-1)
    df["target_60m"] = grp["pm25"].shift(-2)

    # Environmental deltas for forecast windows (known from weather forecast & traffic proxy)
    for horizon_steps, suffix in [(1, "30m"), (2, "60m")]:
        df[f"temp_delta_{suffix}"] = grp["temperature_c"].shift(-horizon_steps) - df["temperature_c"]
        df[f"humidity_delta_{suffix}"] = grp["humidity_pct"].shift(-horizon_steps) - df["humidity_pct"]
        df[f"wind_speed_delta_{suffix}"] = grp["wind_speed_kmh"].shift(-horizon_steps) - df["wind_speed_kmh"]
        df[f"traffic_delta_{suffix}"] = grp["traffic_multiplier"].shift(-horizon_steps) - df["traffic_multiplier"]

    fallback_df = df.dropna(subset=FALLBACK_FEATURES + ["target_current"]).copy()
    fallback_df = fallback_df.sort_values("timestamp").reset_index(drop=True)

    delta_cols = [
        "temp_delta_30m",
        "humidity_delta_30m",
        "wind_speed_delta_30m",
        "traffic_delta_30m",
        "temp_delta_60m",
        "humidity_delta_60m",
        "wind_speed_delta_60m",
        "traffic_delta_60m",
    ]
    features_df = df.dropna(
        subset=BASE_FEATURES + delta_cols + ["target_current", "target_30m", "target_60m"]
    ).copy()
    features_df = features_df.sort_values("timestamp").reset_index(drop=True)

    return features_df, fallback_df


def build_inference_row(
    *,
    lat: float,
    lon: float,
    temperature_c: float,
    humidity_pct: float,
    wind_speed_kmh: float,
    wind_direction_deg: float,
    traffic_multiplier: float,
    hour: float,
    day_of_week: int,
    recent_pm25: Iterable[float] | None = None,
    temp_delta: float = 0.0,
    humidity_delta: float = 0.0,
    wind_speed_delta: float = 0.0,
    traffic_delta: float = 0.0,
) -> tuple[pd.DataFrame, bool]:
    """Construct a single-row feature DataFrame for live inference.

    `recent_pm25` should be ordered from oldest to newest (up to 3 most recent values).
    Returns `(row_df, has_sufficient_history)`.
    """
    hist = [float(v) for v in (recent_pm25 or []) if v is not None and math.isfinite(float(v)) and float(v) >= 0.0]
    has_history = len(hist) >= 2

    if hist:
        lag_1 = hist[-1]
        lag_2 = hist[-2] if len(hist) >= 2 else hist[-1]
        lag_3 = hist[-3] if len(hist) >= 3 else lag_2
        rolling_mean = float(np.mean(hist[-3:]))
        change_rate = lag_1 - lag_2
    else:
        lag_1 = 0.0
        lag_2 = 0.0
        lag_3 = 0.0
        rolling_mean = 0.0
        change_rate = 0.0

    row = pd.DataFrame(
        [
            {
                "lat": float(lat),
                "lon": float(lon),
                "temperature_c": float(temperature_c),
                "humidity_pct": float(humidity_pct),
                "wind_speed_kmh": float(wind_speed_kmh),
                "wind_direction_deg": float(wind_direction_deg),
                "traffic_multiplier": float(traffic_multiplier),
                "hour": float(hour),
                "day_of_week": float(day_of_week),
                "pm25_lag_1": lag_1,
                "pm25_lag_2": lag_2,
                "pm25_lag_3": lag_3,
                "pm25_rolling_mean_3": rolling_mean,
                "pm25_change_rate": change_rate,
                "temp_delta": float(temp_delta),
                "humidity_delta": float(humidity_delta),
                "wind_speed_delta": float(wind_speed_delta),
                "traffic_delta": float(traffic_delta),
            }
        ]
    )
    row = _add_cyclic_and_interaction_features(row)
    return row, has_history


def get_horizon_feature_frame(row_df: pd.DataFrame) -> pd.DataFrame:
    """Select ordered horizon features for +30m / +60m model prediction."""
    return row_df[HORIZON_FEATURES]


def get_base_feature_frame(row_df: pd.DataFrame) -> pd.DataFrame:
    """Select ordered base features for current-PM2.5 estimation model."""
    return row_df[BASE_FEATURES]


def get_fallback_feature_frame(row_df: pd.DataFrame) -> pd.DataFrame:
    """Select ordered fallback features (no PM2.5 lag history required)."""
    return row_df[FALLBACK_FEATURES]
