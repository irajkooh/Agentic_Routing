def disruption_agent(state):
    return {"partial":True,"retry_count":state["retry_count"]+1,
            "execution_log":["Recovery: user-authorized partial service; maximize served passengers, then minimize score."]}
