"""Train and compare ML models for short-term PM2.5 estimation and forecasting.

Trains and evaluates:
1. Persistence baseline (forecast = last observed PM2.5)
2. Random Forest Regressor
3. XGBoost Regressor (automatically used if installed; gracefully skipped otherwise)

Uses a strict chronological train/test split (no random shuffling across time) to
prevent data leakage. Saves the best-performing model per horizon plus a no-history
fallback model using joblib.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

from ml.data_collection import DEFAULT_DATASET_META_PATH, DEFAULT_DATASET_PATH, collect_or_generate_dataset
from ml.feature_engineering import (
    BASE_FEATURES,
    FALLBACK_FEATURES,
    FORECAST_DELTA_FEATURES,
    HORIZON_FEATURES,
    build_training_features,
)

try:
    from xgboost import XGBRegressor

    XGBOOST_AVAILABLE = True
except Exception:
    XGBRegressor = None  # type: ignore[assignment]
    XGBOOST_AVAILABLE = False

logger = logging.getLogger(__name__)

ML_DIR = Path(__file__).resolve().parent
MODEL_DIR = ML_DIR / "model"
MODEL_BUNDLE_PATH = MODEL_DIR / "pm25_forecaster.joblib"
METADATA_PATH = MODEL_DIR / "model_metadata.json"


def _compute_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict[str, float]:
    """Compute regression metrics rounded cleanly."""
    y_pred_clean = np.maximum(0.0, y_pred)
    mae = float(mean_absolute_error(y_true, y_pred_clean))
    rmse = float(np.sqrt(mean_squared_error(y_true, y_pred_clean)))
    r2 = float(r2_score(y_true, y_pred_clean))
    return {"mae": round(mae, 3), "rmse": round(rmse, 3), "r2": round(r2, 4)}


def _chronological_split(df: pd.DataFrame, train_ratio: float = 0.8) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Split time-series data strictly chronologically by timestamp."""
    unique_ts = np.sort(df["timestamp"].unique())
    cutoff_idx = max(1, int(len(unique_ts) * train_ratio))
    cutoff_ts = unique_ts[min(cutoff_idx, len(unique_ts) - 1)]
    train_df = df[df["timestamp"] < cutoff_ts].copy()
    test_df = df[df["timestamp"] >= cutoff_ts].copy()
    return train_df, test_df


def _build_candidates(seed: int = 42) -> dict[str, Any]:
    """Instantiate candidate regression models."""
    candidates: dict[str, Any] = {
        "random_forest": RandomForestRegressor(
            n_estimators=160,
            max_depth=14,
            min_samples_leaf=3,
            random_state=seed,
            n_jobs=-1,
        )
    }
    if XGBOOST_AVAILABLE and XGBRegressor is not None:
        candidates["xgboost"] = XGBRegressor(
            n_estimators=220,
            max_depth=6,
            learning_rate=0.05,
            subsample=0.85,
            colsample_bytree=0.85,
            reg_alpha=0.2,
            reg_lambda=1.0,
            random_state=seed,
            n_jobs=-1,
            objective="reg:squarederror",
        )
    return candidates


def _select_best_model(
    X_train: pd.DataFrame,
    y_train: pd.Series,
    X_test: pd.DataFrame,
    y_test: pd.Series,
    baseline_pred: np.ndarray,
    horizon_name: str,
) -> tuple[str, Any, dict[str, Any]]:
    """Train candidates, evaluate against persistence baseline, and select best by MAE."""
    baseline_metrics = _compute_metrics(y_test.to_numpy(), baseline_pred)
    results: dict[str, dict[str, float]] = {"persistence_baseline": baseline_metrics}

    best_name = ""
    best_model = None
    best_mae = float("inf")

    for name, model in _build_candidates().items():
        logger.info("Training %s for horizon '%s' (%d train / %d test rows)...", name, horizon_name, len(X_train), len(X_test))
        model.fit(X_train, y_train)
        preds = np.maximum(0.0, model.predict(X_test))
        metrics = _compute_metrics(y_test.to_numpy(), preds)
        results[name] = metrics
        logger.info("  [%s | %s] MAE=%.3f RMSE=%.3f R2=%.4f", horizon_name, name, metrics["mae"], metrics["rmse"], metrics["r2"])
        if metrics["mae"] < best_mae:
            best_mae = metrics["mae"]
            best_name = name
            best_model = model

    # Store top feature importances if supported
    importances: dict[str, float] = {}
    if best_model is not None and hasattr(best_model, "feature_importances_"):
        pairs = sorted(
            zip(X_train.columns, best_model.feature_importances_),
            key=lambda kv: kv[1],
            reverse=True,
        )
        importances = {k: round(float(v), 4) for k, v in pairs[:10]}

    summary = {
        "selected_model": best_name,
        "selected_metrics": results[best_name],
        "baseline_metrics": baseline_metrics,
        "all_candidates": results,
        "improvement_over_baseline_mae": round(baseline_metrics["mae"] - results[best_name]["mae"], 3),
        "top_features": importances,
    }
    return best_name, best_model, summary


def _rename_horizon_deltas(df: pd.DataFrame, suffix: str) -> pd.DataFrame:
    """Rename delta columns (`*_30m` or `*_60m`) to canonical HORIZON_FEATURES names."""
    rename_map = {
        f"temp_delta_{suffix}": "temp_delta",
        f"humidity_delta_{suffix}": "humidity_delta",
        f"wind_speed_delta_{suffix}": "wind_speed_delta",
        f"traffic_delta_{suffix}": "traffic_delta",
    }
    return df.rename(columns=rename_map)[HORIZON_FEATURES]


def train_and_save(
    dataset_path: Path = DEFAULT_DATASET_PATH,
    days: int = 30,
    prefer_live_weather: bool = True,
) -> dict[str, Any]:
    """Full end-to-end training pipeline: collect/load -> engineer -> train -> evaluate -> save."""
    MODEL_DIR.mkdir(parents=True, exist_ok=True)

    if dataset_path.exists():
        raw_df = pd.read_csv(dataset_path)
        meta_file = DEFAULT_DATASET_META_PATH
        dataset_meta = json.loads(meta_file.read_text(encoding="utf-8")) if meta_file.exists() else {
            "dataset_source": "synthetic-fallback",
            "is_synthetic_pm25": True,
        }
        logger.info("Loaded existing dataset from %s (%d rows).", dataset_path, len(raw_df))
    else:
        raw_df, dataset_meta = collect_or_generate_dataset(
            output_path=dataset_path,
            days=days,
            prefer_live_weather=prefer_live_weather,
        )

    features_df, fallback_df = build_training_features(raw_df)
    train_df, test_df = _chronological_split(features_df, train_ratio=0.8)
    fb_train_df, fb_test_df = _chronological_split(fallback_df, train_ratio=0.8)

    logger.info(
        "Chronological split complete: train=%d rows (%s to %s), test=%d rows (%s to %s)",
        len(train_df),
        train_df["timestamp"].min(),
        train_df["timestamp"].max(),
        len(test_df),
        test_df["timestamp"].min(),
        test_df["timestamp"].max(),
    )

    # 1. Current PM2.5 spatial-temporal estimator (with recent lags)
    cur_name, cur_model, cur_summary = _select_best_model(
        train_df[BASE_FEATURES],
        train_df["target_current"],
        test_df[BASE_FEATURES],
        test_df["target_current"],
        baseline_pred=test_df["pm25_lag_1"].to_numpy(),
        horizon_name="current",
    )

    # 2. +30-minute forecast model (uses recent lags + forecast weather/traffic deltas)
    h30_name, h30_model, h30_summary = _select_best_model(
        _rename_horizon_deltas(train_df, "30m"),
        train_df["target_30m"],
        _rename_horizon_deltas(test_df, "30m"),
        test_df["target_30m"],
        baseline_pred=test_df["target_current"].to_numpy(),
        horizon_name="30m",
    )

    # 3. +60-minute forecast model (uses recent lags + forecast weather/traffic deltas)
    h60_name, h60_model, h60_summary = _select_best_model(
        _rename_horizon_deltas(train_df, "60m"),
        train_df["target_60m"],
        _rename_horizon_deltas(test_df, "60m"),
        test_df["target_60m"],
        baseline_pred=test_df["target_current"].to_numpy(),
        horizon_name="60m",
    )

    # 4. Fallback model (no historical PM2.5 lag required — baseline is global training mean)
    mean_baseline = np.full(len(fb_test_df), float(fb_train_df["target_current"].mean()))
    fb_name, fb_model, fb_summary = _select_best_model(
        fb_train_df[FALLBACK_FEATURES],
        fb_train_df["target_current"],
        fb_test_df[FALLBACK_FEATURES],
        fb_test_df["target_current"],
        baseline_pred=mean_baseline,
        horizon_name="fallback_no_history",
    )

    metadata: dict[str, Any] = {
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "xgboost_available": XGBOOST_AVAILABLE,
        "dataset_source": dataset_meta.get("dataset_source", "synthetic-fallback"),
        "is_synthetic_pm25": bool(dataset_meta.get("is_synthetic_pm25", True)),
        "train_rows": int(len(train_df)),
        "test_rows": int(len(test_df)),
        "split_strategy": "chronological_80_20",
        "split_cutoff_timestamp": str(test_df["timestamp"].min()),
        "features": {
            "base": BASE_FEATURES,
            "forecast_deltas": FORECAST_DELTA_FEATURES,
            "horizon": HORIZON_FEATURES,
            "fallback": FALLBACK_FEATURES,
        },
        "horizons": {
            "current": cur_summary,
            "30m": h30_summary,
            "60m": h60_summary,
            "fallback_no_history": fb_summary,
        },
        "selected_models": {
            "current": cur_name,
            "30m": h30_name,
            "60m": h60_name,
            "fallback_no_history": fb_name,
        },
    }

    bundle = {
        "current_model": cur_model,
        "forecast_30m_model": h30_model,
        "forecast_60m_model": h60_model,
        "fallback_model": fb_model,
        "metadata": metadata,
    }
    joblib.dump(bundle, MODEL_BUNDLE_PATH)
    METADATA_PATH.write_text(json.dumps(metadata, indent=2), encoding="utf-8")

    logger.info("Saved model bundle to %s", MODEL_BUNDLE_PATH)
    logger.info("Saved model metadata to %s", METADATA_PATH)
    return metadata


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    meta = train_and_save()
    print("\n=== Training Summary ===")
    print(f"Dataset source: {meta['dataset_source']}")
    print(f"XGBoost available: {meta['xgboost_available']}")
    for h, summary in meta["horizons"].items():
        sm = summary["selected_metrics"]
        bm = summary["baseline_metrics"]
        print(
            f"  [{h}] Best={summary['selected_model']} | "
            f"MAE={sm['mae']} (baseline={bm['mae']}) | RMSE={sm['rmse']} | R2={sm['r2']}"
        )
