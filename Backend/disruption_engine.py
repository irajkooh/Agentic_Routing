def recovery_allowed(state):
    """Partial service is opt-in and never changes a physical hard constraint."""
    return (state["solution"]["status"]=="INFEASIBLE"
            and state["scenario"].allow_partial
            and not state.get("partial",False)
            and state.get("retry_count",0)<1)
