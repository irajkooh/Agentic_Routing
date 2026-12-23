import shutil
import pytest
from sklearn.linear_model import LinearRegression, LogisticRegression

from Backend import model_store
from Backend.prediction_engine import predict_demand, predict_risk, predict_cost
from Backend.schemas import Scenario
from Helpers.data_loader import load_inputs
from Helpers.train_models import train_release

def test_model_release_has_consistent_metadata_and_metrics():
    releases=set()
    for name in model_store.MODEL_SPECS:
        p,meta,metrics=model_store.model_details(name)
        releases.add(meta["release_id"])
        assert p.stat().st_size>0
        assert meta["synthetic_data"]
        assert meta["train_day_end"]<meta["test_day_start"]
        assert meta["train_rows"]>meta["test_rows"]>0
        if name=="Risk":
            assert 0 <= metrics["roc_auc"] <= 1
        else:
            assert metrics["mae"]>=0
    assert len(releases)==1

def test_predictions_load_without_training(monkeypatch):
    def fail(*args,**kwargs):
        raise AssertionError("fit must not be called at inference")
    monkeypatch.setattr(LinearRegression,"fit",fail)
    monkeypatch.setattr(LogisticRegression,"fit",fail)
    model_store.load_models.cache_clear()
    _,flight,demand=load_inputs()
    s=Scenario(use_predictions=True,weekend=True)
    ds=predict_demand(demand.to_dict("records"),s)
    rs=predict_risk(flight.to_dict("records"),s)
    cs=predict_cost(flight.to_dict("records"),s)
    assert sum(d["passengers"] for d in ds)>800
    assert len(rs)==len(cs)==12
    assert all(0<=r<=1 for r in rs.values())
    assert all(c>=0 for c in cs.values())

def test_missing_artifact_fails_closed(tmp_path):
    with pytest.raises(model_store.ModelArtifactError):
        model_store.load_artifact("Demand",tmp_path)

def test_corrupt_artifact_rejected_before_deserialization(tmp_path, monkeypatch):
    shutil.copytree(model_store.MODEL_ROOT/"Demand",tmp_path/"Demand")
    p=tmp_path/"Demand"/"demand_model.joblib"
    p.write_bytes(b"corruption")
    def fail(*args,**kwargs):
        raise AssertionError("corrupt model must not be deserialized")
    monkeypatch.setattr(model_store.joblib,"load",fail)
    with pytest.raises(model_store.ModelArtifactError,match="checksum mismatch"):
        model_store.load_artifact("Demand",tmp_path)

def test_offline_candidate_release_and_no_implicit_overwrite(tmp_path):
    output=tmp_path/"candidate"
    release,metrics=train_release(output)
    assert len(metrics)==3
    for name in model_store.MODEL_SPECS:
        assert model_store.model_details(name,output)[1]["release_id"]==release
        assert model_store.load_artifact(name,output) is not None
    with pytest.raises(FileExistsError):
        train_release(output)
