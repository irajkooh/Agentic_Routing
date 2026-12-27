"""Shared deterministic model validation, drift checks, fitting, and promotion."""
from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import tempfile
import uuid

import joblib
import pandas as pd
import sklearn

from Backend.model_store import MODEL_ROOT, MODEL_SPECS, ModelArtifactError, checksum, load_artifact, model_details
from Helpers.config import DATA
from Helpers.train_models import evaluate, training_data_profile

# Treat up to 5% changed/new/removed rows as insignificant. For model feature/target
# distributions, reuse is allowed while means move < 0.20 old standard deviations and
# standard deviations move < 20%. Schema changes or larger shifts always retrain.
MAX_CHANGED_ROW_FRACTION = 0.05
MAX_MEAN_SHIFT_STD = 0.20
MAX_SCALE_SHIFT_FRACTION = 0.20


def _json_write(path: Path, value: dict) -> None:
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def profile_drift_values(old: dict | None, new: dict) -> dict:
    """Return the row and feature drift values displayed before model action."""
    if not isinstance(old, dict):
        return {"available": False, "reason": "no saved training-data profile",
                "current_rows": int(new.get("rows", 0))}
    old_n, new_n = int(old.get("rows", 0)), int(new.get("rows", 0))
    old_rows, new_rows = Counter(old.get("row_hashes", [])), Counter(new.get("row_hashes", []))
    changed_rows = sum((old_rows - new_rows).values()) + sum((new_rows - old_rows).values())
    stats = {}
    for column, before in old.get("stats", {}).items():
        after = new.get("stats", {}).get(column)
        if after is None:
            continue
        old_std = float(before["std"])
        stats[column] = {
            "mean_shift_old_std": abs(float(after["mean"]) - float(before["mean"])) / max(old_std, 1e-9),
            "std_change_fraction": abs(float(after["std"]) - old_std) / max(old_std, 1e-9),
        }
    return {
        "available": old_n > 0 and new_n > 0,
        "columns_match": old.get("columns") == new.get("columns"),
        "previous_rows": old_n,
        "current_rows": new_n,
        "row_count_change_fraction": abs(new_n - old_n) / max(old_n, 1),
        "changed_row_fraction": changed_rows / 2 / max(old_n, new_n, 1),
        "stats": stats,
    }


def profile_change(old: dict, new: dict) -> tuple[bool, str]:
    values = profile_drift_values(old, new)
    if not values["columns_match"]:
        return True, "training columns changed"
    if not values["available"]:
        return True, "training data profile is empty or unavailable"
    if values["row_count_change_fraction"] > MAX_CHANGED_ROW_FRACTION:
        return True, f"training row count changed by more than {MAX_CHANGED_ROW_FRACTION:.0%}"
    if values["changed_row_fraction"] > MAX_CHANGED_ROW_FRACTION:
        return True, f"more than {MAX_CHANGED_ROW_FRACTION:.0%} of training rows changed"
    for column in old.get("stats", {}):
        item = values["stats"].get(column)
        if item is None:
            return True, f"{column} statistics are missing"
        if item["mean_shift_old_std"] > MAX_MEAN_SHIFT_STD:
            return True, f"{column} mean shifted by more than {MAX_MEAN_SHIFT_STD:.0%} of its prior standard deviation"
        if item["std_change_fraction"] > MAX_SCALE_SHIFT_FRACTION:
            return True, f"{column} standard deviation changed by more than {MAX_SCALE_SHIFT_FRACTION:.0%}"
    return False, "training data unchanged or within drift thresholds"


def _train_one(name: str, frame: pd.DataFrame, profile: dict, root: Path, data_path: Path) -> dict:
    spec = MODEL_SPECS[name]
    ordered = frame.sort_values("day", kind="stable")
    days = sorted(ordered.day.unique())
    split = int(len(days) * 0.8)
    if split < 1 or split >= len(days):
        raise ValueError(f"{name}: at least two unique training days are required")
    train, test = ordered[ordered.day < days[split]], ordered[ordered.day >= days[split]]
    features, target = list(spec["features"]), spec["target"]
    model = (spec["estimator"](random_state=42, max_iter=1000) if name == "Risk" else spec["estimator"]())
    model.fit(train[features], train[target])
    metrics = evaluate(name, model, test[features], test[target])
    now = datetime.now(timezone.utc)
    release_id = f"synthetic-{now.strftime('%Y%m%dT%H%M%SZ')}-{uuid.uuid4().hex[:8]}"
    root = Path(root)
    folder = root / name
    folder.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=f"{name.lower()}-trainer-", dir=root) as tmp:
        stage_root = Path(tmp)
        stage = stage_root / name
        stage.mkdir()
        artifact = stage / spec["file"]
        metrics_path = stage / "metrics.json"
        metadata_path = stage / "metadata.json"
        joblib.dump(model, artifact, compress=3)
        _json_write(metrics_path, metrics)
        metadata = {
            "schema_version": 2, "release_id": release_id, "model": name,
            "estimator": type(model).__name__, "file": spec["file"],
            "features": features, "target": target, "dataset": spec["dataset"],
            "dataset_sha256": checksum(data_path), "training_data_profile": profile,
            "synthetic_data": True, "trained_at_utc": now.isoformat(),
            "split": "chronological 80/20 by unique synthetic day",
            "train_rows": len(train), "test_rows": len(test),
            "train_day_start": int(train.day.min()), "train_day_end": int(train.day.max()),
            "test_day_start": int(test.day.min()), "test_day_end": int(test.day.max()),
            "scikit_learn_version": sklearn.__version__, "joblib_version": joblib.__version__,
            "artifact_sha256": checksum(artifact), "metrics_sha256": checksum(metrics_path),
        }
        _json_write(metadata_path, metadata)
        # Validate the staged bundle, including a real prediction, before replacing files.
        loaded = load_artifact(name, stage_root)
        loaded.predict(test[features].head(2))
        for source, destination in ((artifact, folder / spec["file"]),
                                    (metrics_path, folder / "metrics.json"),
                                    (metadata_path, folder / "metadata.json")):
            os.replace(source, destination)
    return {"model": name, "action": "trained", "reason": "model artifact was missing, invalid, or data drift was significant", "release_id": release_id}


def ensure_model(name: str, *, data_dir: Path = DATA, model_root: Path = MODEL_ROOT) -> dict:
    if name not in MODEL_SPECS:
        raise ValueError(f"Unknown model trainer: {name}")
    spec = MODEL_SPECS[name]
    data_path = Path(data_dir) / spec["dataset"]
    frame = pd.read_csv(data_path)
    if frame.empty or not set(["day", *spec["features"], spec["target"]]).issubset(frame.columns):
        raise ValueError(f"{name}: training dataset is empty or missing required columns")
    profile = training_data_profile(frame, spec)
    reason = "model artifact is missing or invalid"
    try:
        _, metadata, _ = model_details(name, Path(model_root))
        old_profile = metadata.get("training_data_profile")
        if not old_profile:
            raise ModelArtifactError("training data profile is unavailable")
        significant, reason = profile_change(old_profile, profile)
        if not significant:
            load_artifact(name, Path(model_root))
            return {"model": name, "action": "loaded", "reason": reason,
                    "release_id": metadata["release_id"]}
    except (ModelArtifactError, OSError, KeyError, TypeError, ValueError) as exc:
        reason = str(exc) or reason
    result = _train_one(name, frame, profile, Path(model_root), data_path)
    result["reason"] = reason
    # Ensure the promoted file is loadable before the caller can start prediction.
    load_artifact(name, Path(model_root))
    return result


def preview_model_action(name: str, *, data_dir: Path = DATA, model_root: Path = MODEL_ROOT) -> tuple[str, str, dict]:
    """Return the action, reason, and measured drift for live UI status."""
    spec = MODEL_SPECS[name]
    data_path = Path(data_dir) / spec["dataset"]
    frame = pd.read_csv(data_path)
    profile = training_data_profile(frame, spec)
    try:
        _, metadata, _ = model_details(name, Path(model_root))
        old_profile = metadata.get("training_data_profile")
        if not old_profile:
            return "train", "saved artifact has no training-data profile", profile_drift_values(None, profile)
        significant, reason = profile_change(old_profile, profile)
        return ("train" if significant else "load"), reason, profile_drift_values(old_profile, profile)
    except (ModelArtifactError, OSError, KeyError, TypeError, ValueError) as exc:
        return "train", str(exc) or "artifact is missing or invalid", profile_drift_values(None, profile)
