"""Prediction agents use models prepared by the workflow's deterministic Trainer."""
import pandas as pd
from Backend.model_store import load_models

def predict_demand(records, scenario):
    if not scenario.use_predictions:
        return [{**r,"passengers":round(r["passengers"]*scenario.demand_factor)} for r in records]
    if not records:
        return []
    model=load_models()["Demand"]
    x=pd.DataFrame([{"base":r["passengers"],"weekend":int(scenario.weekend)} for r in records])
    return [{**r,"passengers":max(0,round(p*scenario.demand_factor))} for r,p in zip(records,model.predict(x))]

def predict_risk(records, scenario):
    if not scenario.use_predictions:
        return {(r["origin"],r["destination"]):r["risk"] for r in records}
    x=pd.DataFrame([{"base_risk":r["risk"],"weather":scenario.weather,"congestion":scenario.congestion} for r in records])
    return {(r["origin"],r["destination"]):round(float(p),4) for r,p in zip(records,load_models()["Risk"].predict_proba(x)[:,1])}

def predict_cost(records, scenario):
    if not scenario.use_predictions:
        return {(r["origin"],r["destination"]):r["cost"] for r in records}
    x=pd.DataFrame([{"base_cost":r["cost"],"fuel_index":scenario.fuel_index} for r in records])
    return {(r["origin"],r["destination"]):max(0,round(float(p),2)) for r,p in zip(records,load_models()["Cost"].predict(x))}
