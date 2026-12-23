from LLMs.llm_factory import summarize_intent

def supervisor(state):
    s=state["scenario"]
    return {"plan":summarize_intent(s.request,s.llm_provider),"partial":False,"retry_count":0,
            "execution_log":["Supervisor: accepted explicit objectives and constraints."]}
