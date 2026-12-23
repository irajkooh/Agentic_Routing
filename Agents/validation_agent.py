from Backend.validation_engine import validate

def validation_agent(state):
    v=validate(state["solution"],state["demand"],state["flights"],state["costs"],state["risks"],state["scenario"])
    return {"validation":v,"execution_log":[f"Validation: {'PASS' if v['valid'] else 'FAIL'}, {len(v['errors'])} findings."]}
