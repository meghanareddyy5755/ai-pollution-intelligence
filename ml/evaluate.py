"""Standalone evaluation script for the trained PM2.5 forecasting models."""

from __future__ import annotations

import json
from pathlib import Path

from ml.train import METADATA_PATH, MODEL_BUNDLE_PATH

REPORT_PATH = Path(__file__).resolve().parent / "model" / "evaluation_report.json"


def generate_evaluation_report() -> dict:
    """Load saved model metadata and print/save a clear comparison report."""
    if not MODEL_BUNDLE_PATH.exists() or not METADATA_PATH.exists():
        raise FileNotFoundError(
            "Trained model artifacts not found. Run `python -m ml.train` first."
        )

    metadata = json.loads(METADATA_PATH.read_text(encoding="utf-8"))
    report = {
        "trained_at": metadata.get("trained_at"),
        "dataset_source": metadata.get("dataset_source"),
        "is_synthetic_pm25": metadata.get("is_synthetic_pm25"),
        "split_strategy": metadata.get("split_strategy"),
        "xgboost_available": metadata.get("xgboost_available"),
        "train_rows": metadata.get("train_rows"),
        "test_rows": metadata.get("test_rows"),
        "horizons": {},
    }

    print("=== AI-Powered Pollution Intelligence: Model Evaluation Report ===")
    print(f"Dataset source : {report['dataset_source']}")
    print(f"Split strategy : {report['split_strategy']} (cutoff: {metadata.get('split_cutoff_timestamp')})")
    print(f"Rows           : {report['train_rows']} train / {report['test_rows']} test")
    print(f"XGBoost active : {report['xgboost_available']}\n")

    for horizon, summary in metadata.get("horizons", {}).items():
        print(f"Horizon: {horizon} -> Selected: {summary['selected_model']}")
        for model_name, m in summary.get("all_candidates", {}).items():
            marker = " *" if model_name == summary["selected_model"] else ""
            print(f"  - {model_name:22s} MAE={m['mae']:6.3f}  RMSE={m['rmse']:6.3f}  R2={m['r2']:7.4f}{marker}")
        print(f"  Improvement over baseline MAE: {summary['improvement_over_baseline_mae']:+.3f} ug/m3\n")
        report["horizons"][horizon] = summary

    REPORT_PATH.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


if __name__ == "__main__":
    generate_evaluation_report()
