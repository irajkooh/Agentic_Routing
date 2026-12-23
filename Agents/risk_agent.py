from Backend.prediction_engine import predict_risk

def risk_agent(state):
    return {"risks":predict_risk(state["raw_flights"],state["scenario"]),
            "execution_log":["Risk: flight delay probabilities prepared."]}
