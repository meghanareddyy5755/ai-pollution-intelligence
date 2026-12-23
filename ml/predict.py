"""Inference engine for PM2.5 estimation and 30/60-minute forecasting."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

import joblib
import numpy as np

from ml.feature_engineering import (
    build_inference_row,
    get_base_feature_frame,
    get_fallback_feature_frame,
    get_horizon_feature_frame,
)

logger = logging.getLogger(__name__)

MODEL_BUNDLE_PATH = Path(__file__).resolve().parent / "model" / "pm25_forecaster.joblib"


@dataclass
class PredictionOutput:
    """Structured result returned by the ML forecaster."""

    current_pm25: float
    forecast_30m_pm25: float
    forecast_60m_pm25: float
    used_fallback_model: bool
    selected_model_30m: str
    selected_model_60m: str
    baseline_mae_30m: float
    model_mae_30m: float
    model_rmse_30m: float
    model_r2_30m: float
    baseline_mae_60m: float
    model_mae_60m: float
    dataset_source: str


class PM25Forecaster:
    """Loads saved joblib models and performs non-negative multi-horizon forecasting."""

    def __init__(self, bundle_path: Path = MODEL_BUNDLE_PATH) -> None:
        self.bundle_path = bundle_path
        self._bundle: dict[str, Any] | None = None
        self.load()

    def load(self) -> None:
        if not self.bundle_path.exists():
            logger.warning("Model bundle not found at %s. Run `python -m ml.train`.", self.bundle_path)
            self._bundle = None
            return
        self._bundle = joblib.load(self.bundle_path)
        logger.info("Loaded PM2.5 model bundle from %s", self.bundle_path)

    @property
    def is_loaded(self) -> bool:
        return self._bundle is not None

    @property
    def metadata(self) -> dict[str, Any]:
        return dict(self._bundle.get("metadata", {})) if self._bundle else {}

    def predict(
        self,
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
        forecast_30m_env: dict[str, float] | None = None,
        forecast_60m_env: dict[str, float] | None = None,
    ) -> PredictionOutput:
        """Predict current, +30m, and +60m PM2.5 concentrations.

        When sufficient recent PM2.5 observations are available (at least 2 values),
        uses the full lag-aware models. Otherwise, transparently uses the trained
        fallback model and propagates synthetic lag estimates into the horizon models.
        """
        if not self._bundle:
            raise RuntimeError("ML model bundle is not loaded. Run `python -m ml.train` first.")

        meta = self.metadata
        h30_meta = meta.get("horizons", {}).get("30m", {})
        h60_meta = meta.get("horizons", {}).get("60m", {})

        f30 = forecast_30m_env or {}
        f60 = forecast_60m_env or {}

        t_delta_30 = float(f30.get("temperature_c", temperature_c)) - temperature_c
        h_delta_30 = float(f30.get("humidity_pct", humidity_pct)) - humidity_pct
        w_delta_30 = float(f30.get("wind_speed_kmh", wind_speed_kmh)) - wind_speed_kmh
        tr_delta_30 = float(f30.get("traffic_multiplier", traffic_multiplier)) - traffic_multiplier

        t_delta_60 = float(f60.get("temperature_c", temperature_c)) - temperature_c
        h_delta_60 = float(f60.get("humidity_pct", humidity_pct)) - humidity_pct
        w_delta_60 = float(f60.get("wind_speed_kmh", wind_speed_kmh)) - wind_speed_kmh
        tr_delta_60 = float(f60.get("traffic_multiplier", traffic_multiplier)) - traffic_multiplier

        row_base, has_history = build_inference_row(
            lat=lat,
            lon=lon,
            temperature_c=temperature_c,
            humidity_pct=humidity_pct,
            wind_speed_kmh=wind_speed_kmh,
            wind_direction_deg=wind_direction_deg,
            traffic_multiplier=traffic_multiplier,
            hour=hour,
            day_of_week=day_of_week,
            recent_pm25=recent_pm25,
            temp_delta=t_delta_30,
            humidity_delta=h_delta_30,
            wind_speed_delta=w_delta_30,
            traffic_delta=tr_delta_30,
        )

        used_fallback = not has_history
        if has_history:
            current_pred = float(
                self._bundle["current_model"].predict(get_base_feature_frame(row_base))[0]
            )
            hist_for_forecast = list(recent_pm25 or [])
            # Anchor latest observation to the estimated current value for coherent forward trajectory
            hist_for_forecast = (hist_for_forecast + [current_pred])[-3:]
        else:
            # No/insufficient history -> use trained fallback model (does not use lag features)
            current_pred = float(
                self._bundle["fallback_model"].predict(get_fallback_feature_frame(row_base))[0]
            )
            # Estimate what PM2.5 looks like at the +30m and +60m future weather/traffic state
            # using the fallback model directly (plus blend with horizon model anchored at current_pred)
            hist_for_forecast = [current_pred, current_pred, current_pred]

        current_pred = float(np.maximum(0.0, current_pred))

        # +30m horizon prediction with forecast environmental deltas
        row_30, _ = build_inference_row(
            lat=lat,
            lon=lon,
            temperature_c=temperature_c,
            humidity_pct=humidity_pct,
            wind_speed_kmh=wind_speed_kmh,
            wind_direction_deg=wind_direction_deg,
            traffic_multiplier=traffic_multiplier,
            hour=hour,
            day_of_week=day_of_week,
            recent_pm25=hist_for_forecast,
            temp_delta=t_delta_30,
            humidity_delta=h_delta_30,
            wind_speed_delta=w_delta_30,
            traffic_delta=tr_delta_30,
        )
        pred_30 = float(
            self._bundle["forecast_30m_model"].predict(get_horizon_feature_frame(row_30))[0]
        )

        # +60m horizon prediction with +60m forecast environmental deltas
        row_60, _ = build_inference_row(
            lat=lat,
            lon=lon,
            temperature_c=temperature_c,
            humidity_pct=humidity_pct,
            wind_speed_kmh=wind_speed_kmh,
            wind_direction_deg=wind_direction_deg,
            traffic_multiplier=traffic_multiplier,
            hour=hour,
            day_of_week=day_of_week,
            recent_pm25=hist_for_forecast,
            temp_delta=t_delta_60,
            humidity_delta=h_delta_60,
            wind_speed_delta=w_delta_60,
            traffic_delta=tr_delta_60,
        )
        pred_60 = float(
            self._bundle["forecast_60m_model"].predict(get_horizon_feature_frame(row_60))[0]
        )

        if used_fallback:
            # Blend horizon forecast with direct fallback state evaluation at +30m/+60m
            # so changing future weather/traffic smoothly drives the forecast even without history
            f30_row, _ = build_inference_row(
                lat=lat,
                lon=lon,
                temperature_c=float(f30.get("temperature_c", temperature_c)),
                humidity_pct=float(f30.get("humidity_pct", humidity_pct)),
                wind_speed_kmh=float(f30.get("wind_speed_kmh", wind_speed_kmh)),
                wind_direction_deg=float(f30.get("wind_direction_deg", wind_direction_deg)),
                traffic_multiplier=float(f30.get("traffic_multiplier", traffic_multiplier)),
                hour=(hour + 0.5) % 24.0,
                day_of_week=(day_of_week + (1 if hour + 0.5 >= 24.0 else 0)) % 7,
            )
            f60_row, _ = build_inference_row(
                lat=lat,
                lon=lon,
                temperature_c=float(f60.get("temperature_c", temperature_c)),
                humidity_pct=float(f60.get("humidity_pct", humidity_pct)),
                wind_speed_kmh=float(f60.get("wind_speed_kmh", wind_speed_kmh)),
                wind_direction_deg=float(f60.get("wind_direction_deg", wind_direction_deg)),
                traffic_multiplier=float(f60.get("traffic_multiplier", traffic_multiplier)),
                hour=(hour + 1.0) % 24.0,
                day_of_week=(day_of_week + (1 if hour + 1.0 >= 24.0 else 0)) % 7,
            )
            fb_30 = float(self._bundle["fallback_model"].predict(get_fallback_feature_frame(f30_row))[0])
            fb_60 = float(self._bundle["fallback_model"].predict(get_fallback_feature_frame(f60_row))[0])
            pred_30 = 0.65 * pred_30 + 0.35 * fb_30
            pred_60 = 0.60 * pred_60 + 0.40 * fb_60

        pred_30 = float(np.maximum(0.0, pred_30))
        pred_60 = float(np.maximum(0.0, pred_60))

        return PredictionOutput(
            current_pm25=round(current_pred, 1),
            forecast_30m_pm25=round(pred_30, 1),
            forecast_60m_pm25=round(pred_60, 1),
            used_fallback_model=used_fallback,
            selected_model_30m=str(h30_meta.get("selected_model", "random_forest")),
            selected_model_60m=str(h60_meta.get("selected_model", "random_forest")),
            baseline_mae_30m=float(h30_meta.get("baseline_metrics", {}).get("mae", 0.0)),
            model_mae_30m=float(h30_meta.get("selected_metrics", {}).get("mae", 0.0)),
            model_rmse_30m=float(h30_meta.get("selected_metrics", {}).get("rmse", 0.0)),
            model_r2_30m=float(h30_meta.get("selected_metrics", {}).get("r2", 0.0)),
            baseline_mae_60m=float(h60_meta.get("baseline_metrics", {}).get("mae", 0.0)),
            model_mae_60m=float(h60_meta.get("selected_metrics", {}).get("mae", 0.0)),
            dataset_source=str(meta.get("dataset_source", "synthetic-fallback")),
        )


if __name__ == "__main__":
    forecaster = PM25Forecaster()
    sample = forecaster.predict(
        lat=17.4065,
        lon=78.4772,
        temperature_c=29.2,
        humidity_pct=56.0,
        wind_speed_kmh=6.8,
        wind_direction_deg=185.0,
        traffic_multiplier=1.45,
        hour=18.5,
        day_of_week=2,
        recent_pm25=[68.2, 71.5, 74.0],
        forecast_30m_env={"temperature_c": 28.6, "humidity_pct": 59.0, "wind_speed_kmh": 5.9, "traffic_multiplier": 1.62},
        forecast_60m_env={"temperature_c": 27.9, "humidity_pct": 62.0, "wind_speed_kmh": 5.2, "traffic_multiplier": 1.68},
    )
    print(sample)
