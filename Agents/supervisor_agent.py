from LLMs.llm_factory import convert_scenario_text, summarize_intent

def supervisor(state):
    s=state["scenario"]
    return {"plan":summarize_intent(s.request,s.llm_provider),"partial":False,"retry_count":0,
            "execution_log":["Supervisor: accepted explicit objectives and constraints."]}


def scenario_json_from_text(request, base_scenario, provider, valid_airports=None,
                            available_flights=None, airport_catalog=None):
    """Convert a planning note into validated settings and explicit network edits."""
    return convert_scenario_text(
        request, base_scenario, provider, valid_airports=valid_airports,
        available_flights=available_flights, airport_catalog=airport_catalog,
    )
