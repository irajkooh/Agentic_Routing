from Backend.prediction_engine import predict_demand

def demand_agent(state):
    demand=predict_demand(state["raw_demand"],state["scenario"])
    return {"demand":demand,"execution_log":[f"Demand: {sum(d['passengers'] for d in demand)} passengers."]}
