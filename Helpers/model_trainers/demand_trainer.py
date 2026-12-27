"""Ensure the synthetic passenger-demand model is current and loadable."""
from pathlib import Path
from Backend.model_store import MODEL_ROOT
from Helpers.config import DATA
from Helpers.model_trainers.common import ensure_model

def ensure_demand_model(*, data_dir: Path = DATA, model_root: Path = MODEL_ROOT) -> dict:
    return ensure_model("Demand", data_dir=data_dir, model_root=model_root)
