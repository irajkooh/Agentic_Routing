import pytest
from Agents.tools import solve_routing
from Backend.schemas import Scenario
from Backend.validation_engine import validate

@pytest.fixture(scope="module")
def baseline():
    return solve_routing()

def test_baseline(baseline):
    v=baseline["validation"]
    assert v["valid"] and baseline["solution"]["optimal"]
    assert v["served"]==v["demand"]==800
    assert v["total_cost"]==235600
    assert len(baseline["routes"])==18
    assert all(f["used"]<=f["available"] for f in v["capacity"])

def test_cost_only():
    s=solve_routing({"weights":[1,0,0]})
    assert s["validation"]["valid"]
    assert s["validation"]["total_cost"]<=235600

def test_strict_closure():
    s=solve_routing({"closed_airport":"ATL"})
    assert s["solution"]["status"]=="INFEASIBLE"
    assert not s["validation"]["valid"]
    assert not s["solution"]["allocations"]

def test_partial_recovery():
    s=solve_routing({"closed_airport":"ATL","allow_partial":True})
    assert s["validation"]["valid"] and s["solution"]["optimal"]
    assert s["validation"]["served"]==530
    assert s["validation"]["unserved"]==270
    assert s["retry_count"]==1
    assert all("ATL" not in r["path"] for r in s["solution"]["allocations"])

def test_no_routes_partial():
    s=solve_routing({"max_stops":0,"allow_partial":True})
    assert s["validation"]["valid"] and s["validation"]["served"]==0

def test_reserve():
    s=solve_routing({"spare_capacity":.1})
    assert s["validation"]["valid"]
    assert all(f["available"]<=f["original"]*.9+1e-9 for f in s["validation"]["capacity"])

def test_bad_weights():
    with pytest.raises(ValueError):
        Scenario(weights=(0,0,0))

def test_bad_closure():
    with pytest.raises(ValueError):
        solve_routing({"closed_airport":"XYZ"})

def test_validation_rejects_overload(baseline):
    sol={**baseline["solution"],"allocations":[{**baseline["solution"]["allocations"][0],"passengers":5000}]}
    v=validate(sol,baseline["demand"],baseline["flights"],baseline["costs"],baseline["risks"],baseline["scenario"])
    assert not v["valid"]
    assert any("Capacity violation" in x for x in v["errors"])

def test_predictions(tmp_path, monkeypatch):
    from Backend import model_store
    from Helpers.train_models import train_release
    train_release(tmp_path)
    monkeypatch.setattr(model_store, "MODEL_ROOT", tmp_path)
    model_store.load_models.cache_clear()
    s=solve_routing({"use_predictions":True,"weekend":True,"allow_partial":True})
    assert s["validation"]["demand"]>800
    assert s["validation"]["valid"]
    assert all(0<=r<=1 for r in s["risks"].values())
    model_store.load_models.cache_clear()

def test_parallel_join():
    s=solve_routing()
    logs=s["execution_log"]
    routing=next(i for i,x in enumerate(logs) if x.startswith("Routing:"))
    for prefix in ["Network:","Demand:","Risk:","Cost:"]:
        assert next(i for i,x in enumerate(logs) if x.startswith(prefix))<routing
