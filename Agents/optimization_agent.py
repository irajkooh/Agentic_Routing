from Backend.optimization_engine import optimize

def optimization_agent(state):
    solution=optimize(state["routes"],state["demand"],state["flights"],state["scenario"],state["partial"])
    return {"solution":solution,"execution_log":[f"Optimization: {solution['status']} (partial mode: {state['partial']})."]}
