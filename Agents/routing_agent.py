from Backend.routing_engine import enumerate_routes

def routing_agent(state):
    routes=enumerate_routes(state["network"],state["demand"],state["costs"],state["risks"],state["scenario"])
    return {"routes":routes,"execution_log":[f"Routing: {len(routes)} feasible candidate paths."]}
