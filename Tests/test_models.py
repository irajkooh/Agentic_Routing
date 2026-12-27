import json
import shutil

import pytest
from sklearn.linear_model import LinearRegression, LogisticRegression

from Backend import model_store
from Backend.prediction_engine import predict_demand, predict_risk, predict_cost
from Backend.schemas import Scenario
from Agents import trainer_agent as trainer_module
from Helpers.config import DATA
from Helpers.data_loader import load_inputs
from Helpers.model_trainers import ensure_cost_model, ensure_demand_model, ensure_risk_model
from Helpers.train_models import train_release


def ensure_all(data_dir, model_root):
    return [ensure_demand_model(data_dir=data_dir, model_root=model_root),
            ensure_cost_model(data_dir=data_dir, model_root=model_root),
            ensure_risk_model(data_dir=data_dir, model_root=model_root)]


def test_trainer_skips_all_model_work_when_prediction_is_off(monkeypatch):
    def fail_if_called(**kwargs):
        raise AssertionError("OFF mode must not inspect or create model artifacts")
    monkeypatch.setattr(trainer_module, "load_models", fail_if_called)

    result = trainer_module.trainer_agent({"scenario": Scenario(use_predictions=False)})
    assert result["model_status"]["Demand"]["action"] == "skipped"
    assert "OFF" in result["execution_log"][0]


def test_runtime_trainers_create_verify_and_reuse_independent_models(tmp_path):
    dataset_dir = tmp_path / "data"
    dataset_dir.mkdir()
    for source in DATA.glob("*.csv"):
        shutil.copy2(source, dataset_dir / source.name)
    root = tmp_path / "models"

    first = ensure_all(dataset_dir, root)
    assert [item["action"] for item in first] == ["trained"] * 3
    for name in model_store.MODEL_SPECS:
        artifact, meta, metrics = model_store.model_details(name, root)
        assert artifact.is_file() and meta["training_data_profile"]["rows"] > 0
        assert meta["synthetic_data"] and metrics
        assert model_store.load_artifact(name, root) is not None

    second = ensure_all(dataset_dir, root)
    assert [item["action"] for item in second] == ["loaded"] * 3
    assert all("within drift thresholds" in item["reason"] for item in second)


def test_minor_training_data_change_reuses_but_significant_change_retrains(tmp_path):
    dataset_dir = tmp_path / "data"
    dataset_dir.mkdir()
    for source in DATA.glob("*.csv"):
        shutil.copy2(source, dataset_dir / source.name)
    root = tmp_path / "models"
    original = ensure_demand_model(data_dir=dataset_dir, model_root=root)
    path = dataset_dir / "historical_bookings.csv"
    rows = path.read_text(encoding="utf-8").splitlines()
    first = rows[1].split(",")
    first[-1] = str(int(first[-1]) + 1)
    rows[1] = ",".join(first)
    path.write_text("\n".join(rows) + "\n", encoding="utf-8")
    minor = ensure_demand_model(data_dir=dataset_dir, model_root=root)
    assert minor["action"] == "loaded"
    assert minor["release_id"] == original["release_id"]

    rows = path.read_text(encoding="utf-8").splitlines()
    for index in range(1, len(rows)):
        fields = rows[index].split(",")
        fields[-1] = str(int(fields[-1]) + 25)
        rows[index] = ",".join(fields)
    path.write_text("\n".join(rows) + "\n", encoding="utf-8")
    changed = ensure_demand_model(data_dir=dataset_dir, model_root=root)
    assert changed["action"] == "trained"
    assert changed["release_id"] != original["release_id"]


def test_prediction_agents_load_prepared_models_without_fitting(tmp_path, monkeypatch):
    model_root = tmp_path / "models"
    ensure_all(DATA, model_root)
    monkeypatch.setattr(model_store, "MODEL_ROOT", model_root)
    model_store.load_models.cache_clear()

    def fail(*args, **kwargs):
        raise AssertionError("predictors must load prepared models without fitting")
    monkeypatch.setattr(LinearRegression, "fit", fail)
    monkeypatch.setattr(LogisticRegression, "fit", fail)

    _, flights, demand = load_inputs()
    scenario = Scenario(use_predictions=True, weekend=True)
    demand_result = predict_demand(demand.to_dict("records"), scenario)
    risk_result = predict_risk(flights.to_dict("records"), scenario)
    cost_result = predict_cost(flights.to_dict("records"), scenario)
    assert sum(row["passengers"] for row in demand_result) > 800
    assert len(risk_result) == len(cost_result) == 12
    assert all(0 <= value <= 1 for value in risk_result.values())
    assert all(value >= 0 for value in cost_result.values())
    model_store.load_models.cache_clear()


def test_corrupt_artifact_is_rejected_before_deserialization(tmp_path, monkeypatch):
    ensure_demand_model(data_dir=DATA, model_root=tmp_path)
    path = tmp_path / "Demand" / "demand_model.joblib"
    path.write_bytes(b"corruption")
    def fail(*args, **kwargs):
        raise AssertionError("corrupt model must not be deserialized")
    monkeypatch.setattr(model_store.joblib, "load", fail)
    with pytest.raises(model_store.ModelArtifactError, match="checksum mismatch"):
        model_store.load_artifact("Demand", tmp_path)


def test_offline_candidate_release_and_no_implicit_overwrite(tmp_path):
    output = tmp_path / "candidate"
    release, metrics = train_release(output)
    assert len(metrics) == 3
    for name in model_store.MODEL_SPECS:
        assert model_store.model_details(name, output)[1]["release_id"] == release
        assert model_store.load_artifact(name, output) is not None
    with pytest.raises(FileExistsError):
        train_release(output)
