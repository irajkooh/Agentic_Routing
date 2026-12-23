"""Load trusted, pre-trained, versioned model artifacts. Never fit at inference."""
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
import json

import joblib
import sklearn
from sklearn.linear_model import LinearRegression, LogisticRegression

from Helpers.config import ROOT

MODEL_ROOT = ROOT / "Trained-models"
# The artifact path and model class are fixed by the deployment, never user input.
MODEL_SPECS = {
    "Demand": {
        "dataset": "historical_bookings.csv",
        "features": ("base", "weekend"),
        "target": "passengers",
        "estimator": LinearRegression,
        "file": "demand_model.joblib",
    },
    "Risk": {
        "dataset": "historical_delays.csv",
        "features": ("base_risk", "weather", "congestion"),
        "target": "delayed",
        "estimator": LogisticRegression,
        "file": "risk_model.joblib",
    },
    "Cost": {
        "dataset": "historical_costs.csv",
        "features": ("base_cost", "fuel_index"),
        "target": "cost",
        "estimator": LinearRegression,
        "file": "cost_model.joblib",
    },
}

class ModelArtifactError(ValueError):
    """Missing, incompatible, or damaged deployed artifact."""


def checksum(path: Path) -> str:
    h = sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def model_details(name: str, root: Path = MODEL_ROOT):
    if name not in MODEL_SPECS:
        raise ModelArtifactError(f"Unknown model: {name}")
    spec = MODEL_SPECS[name]
    folder = Path(root) / name
    artifact = folder / spec["file"]
    try:
        metadata = json.loads((folder / "metadata.json").read_text(encoding="utf-8"))
        metrics = json.loads((folder / "metrics.json").read_text(encoding="utf-8"))
        if not artifact.is_file():
            raise ModelArtifactError(f"{name} artifact is missing")
        if (metadata.get("schema_version") != 1
                or metadata.get("model") != name
                or metadata.get("file") != spec["file"]
                or metadata.get("features") != list(spec["features"])
                or metadata.get("target") != spec["target"]
                or metadata.get("estimator") != spec["estimator"].__name__):
            raise ModelArtifactError(f"{name} model metadata or features are incompatible")
        if metadata.get("scikit_learn_version") != sklearn.__version__:
            raise ModelArtifactError(f"{name} scikit-learn version mismatch; install the pinned requirements")
        if metadata.get("joblib_version") != joblib.__version__:
            raise ModelArtifactError(f"{name} joblib version mismatch; install the pinned requirements")
        if metadata.get("artifact_sha256") != checksum(artifact):
            raise ModelArtifactError(f"{name} artifact checksum mismatch")
        if metadata.get("metrics_sha256") != checksum(folder / "metrics.json"):
            raise ModelArtifactError(f"{name} metrics checksum mismatch")
        if not metadata.get("release_id"):
            raise ModelArtifactError(f"{name} release ID missing")
        return artifact, metadata, metrics
    except (OSError, KeyError, TypeError, AttributeError, json.JSONDecodeError) as exc:
        raise ModelArtifactError(
            f"{name} model files are unavailable or invalid; restore the trusted release or run offline training"
        ) from exc


def load_artifact(name: str, root: Path = MODEL_ROOT):
    """Use only trusted release files. Joblib is pickle-based; never load user uploads."""
    path, _, _ = model_details(name, root)
    try:
        model = joblib.load(path)
    except Exception as exc:
        raise ModelArtifactError(f"{name} artifact could not be loaded; restore the trusted release") from exc
    spec = MODEL_SPECS[name]
    if (type(model) is not spec["estimator"]
            or list(getattr(model, "feature_names_in_", [])) != list(spec["features"])
            or not hasattr(model, "coef_")):
        raise ModelArtifactError(f"{name} artifact has an incompatible estimator or feature schema")
    if name == "Risk" and list(model.classes_) != [0, 1]:
        raise ModelArtifactError("Risk model has an incompatible class schema")
    return model


@lru_cache(maxsize=1)
def load_models():
    """Cache one consistent deployment release for the lifetime of the worker."""
    release_ids = {model_details(name)[1]["release_id"] for name in MODEL_SPECS}
    if len(release_ids) != 1:
        raise ModelArtifactError("Model bundle contains mixed release IDs; redeploy a complete release")
    return {name: load_artifact(name) for name in MODEL_SPECS}


def model_inventory():
    """Read-only release and held-out evaluation details for the Settings tab."""
    rows = []
    for name in MODEL_SPECS:
        try:
            _, m, metrics = model_details(name)
            summary = (
                f"ROC-AUC {metrics['roc_auc']:.3f}; F1 {metrics['f1']:.3f}"
                if name == "Risk"
                else f"MAE {metrics['mae']:.2f}; RMSE {metrics['rmse']:.2f}; R² {metrics['r2']:.3f}"
            )
            rows.append([name, m["estimator"], m["release_id"], m["train_rows"],
                         m["test_rows"], summary, "Verified artifact"])
        except (ModelArtifactError, KeyError, TypeError):
            rows.append([name, MODEL_SPECS[name]["estimator"].__name__, "—",
                         0, 0, "—", "Unavailable or invalid"])
    return rows
