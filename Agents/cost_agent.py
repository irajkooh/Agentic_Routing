from Backend.prediction_engine import predict_cost

def cost_agent(state):
    return {"costs":predict_cost(state["raw_flights"],state["scenario"]),
            "execution_log":["Cost: incremental per-passenger costs prepared."]}
