"""Offline fitting and evaluation. Run explicitly; never called by serving code."""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
import json
import os
import tempfile
import uuid

import joblib
import pandas as pd
import sklearn
from sklearn.metrics import (
    accuracy_score, brier_score_loss, f1_score, mean_absolute_error,
    precision_score, r2_score, recall_score, roc_auc_score, root_mean_squared_error,
)

from Backend.model_store import (
    MODEL_ROOT, MODEL_SPECS, checksum, load_artifact,
)
from Helpers.config import DATA

def json_write(path, obj):
    path.write_text(json.dumps(obj, indent=2, allow_nan=False) + "\n", encoding="utf-8")

def evaluate(name, estimator, test_x, test_y):
    predicted = estimator.predict(test_x)
    if name != "Risk":
        return {
            "mae": float(mean_absolute_error(test_y, predicted)),
            "rmse": float(root_mean_squared_error(test_y, predicted)),
            "r2": float(r2_score(test_y, predicted)),
        }
    probability = estimator.predict_proba(test_x)[:, 1]
    return {
        "accuracy": float(accuracy_score(test_y, predicted)),
        "precision": float(precision_score(test_y, predicted, zero_division=0)),
        "recall": float(recall_score(test_y, predicted, zero_division=0)),
        "f1": float(f1_score(test_y, predicted, zero_division=0)),
        "roc_auc": float(roc_auc_score(test_y, probability)),
        "brier_score": float(brier_score_loss(test_y, probability)),
        "threshold": 0.5,
    }

def training_data_profile(frame, spec):
    """Compact, order-independent record of training rows and feature/target ranges."""
    columns = ["day", *spec["features"], spec["target"]]
    sample = frame[columns].copy()
    row_hashes = sorted(sha256(row.encode("utf-8")).hexdigest() for row in
                        pd.util.hash_pandas_object(sample, index=False).astype(str))
    stats = {}
    for column in [*spec["features"], spec["target"]]:
        values = pd.to_numeric(sample[column], errors="raise")
        stats[column] = {"mean": float(values.mean()), "std": float(values.std(ddof=0))}
    return {"columns": columns, "rows": len(sample), "row_hashes": row_hashes, "stats": stats}

def train_release(output_dir=MODEL_ROOT, *, replace=False, data_dir=DATA):
    """Chronological 80/20 day split; deploy the evaluated estimator, not a refit."""
    output_dir = Path(output_dir)
    data_dir = Path(data_dir)
    if not replace and any(
        (output_dir / name / filename).exists()
        for name, spec in MODEL_SPECS.items()
        for filename in (spec["file"], "metadata.json", "metrics.json")
    ):
        raise FileExistsError("Model files already exist. Use a candidate output directory or explicitly pass --replace while serving is stopped.")
    now = datetime.now(timezone.utc)
    release_id = "synthetic-" + now.strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:8]
    summaries = {}
    output_dir.parent.mkdir(parents=True, exist_ok=True)
    # Build and validate the entire release before promoting any files.
    with tempfile.TemporaryDirectory(prefix="routing-models-", dir=output_dir.parent) as tmp:
        stage = Path(tmp)
        for name, spec in MODEL_SPECS.items():
            dataset = data_dir / spec["dataset"]
            df = pd.read_csv(dataset).sort_values("day", kind="stable")
            data_profile = training_data_profile(df, spec)
            days = sorted(df.day.unique())
            split = int(len(days) * 0.8)
            if split < 1 or split >= len(days):
                raise ValueError(f"{name}: at least two days are required")
            train = df[df.day < days[split]]
            test = df[df.day >= days[split]]
            features = list(spec["features"])
            target = spec["target"]
            model = (spec["estimator"](random_state=42, max_iter=1000)
                     if name == "Risk" else spec["estimator"]())
            model.fit(train[features], train[target])
            metrics = evaluate(name, model, test[features], test[target])
            folder = stage / name
            folder.mkdir()
            artifact = folder / spec["file"]
            joblib.dump(model, artifact, compress=3)
            json_write(folder / "metrics.json", metrics)
            metadata = {
                "schema_version": 2,
                "release_id": release_id,
                "model": name,
                "estimator": type(model).__name__,
                "file": spec["file"],
                "features": features,
                "target": target,
                "dataset": spec["dataset"],
                "dataset_sha256": checksum(dataset),
                "training_data_profile": data_profile,
                "synthetic_data": True,
                "trained_at_utc": now.isoformat(),
                "split": "chronological 80/20 by unique synthetic day",
                "train_rows": len(train),
                "test_rows": len(test),
                "train_day_start": int(train.day.min()),
                "train_day_end": int(train.day.max()),
                "test_day_start": int(test.day.min()),
                "test_day_end": int(test.day.max()),
                "scikit_learn_version": sklearn.__version__,
                "joblib_version": joblib.__version__,
                "artifact_sha256": checksum(artifact),
                "metrics_sha256": checksum(folder / "metrics.json"),
            }
            json_write(folder / "metadata.json", metadata)
            loaded = load_artifact(name, stage)
            # Verify the persisted estimator can actually perform inference.
            loaded.predict(test[features].head(2))
            summaries[name] = metrics
        for name, spec in MODEL_SPECS.items():
            folder = output_dir / name
            folder.mkdir(parents=True, exist_ok=True)
            # Serving must be stopped during in-place promotion; metadata written last.
            for filename in (spec["file"], "metrics.json", "metadata.json"):
                os.replace(stage / name / filename, folder / filename)
    return release_id, summaries

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=MODEL_ROOT)
    parser.add_argument("--replace", action="store_true",
                        help="Explicitly replace existing model files. Stop serving before use.")
    args = parser.parse_args()
    release, metrics = train_release(args.output_dir, replace=args.replace)
    print(json.dumps({"release_id": release, "metrics": metrics}, indent=2))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
