"""Optional LLMs: summarize intent without altering explicit validated inputs."""
import os
import json
import re
import httpx
from pydantic import ValidationError
from Backend.schemas import FlightRemoval, Scenario, ScenarioDraft
from Prompts import load_prompt

_FIELD_REQUEST_PATTERNS = {
    "weights": r"\b(cost|time|risk|weight|priorit|objective)\w*\b",
    "spare_capacity": r"\b(reserve|spare|hold.?back)\w*\b",
    "max_stops": r"\bstops?\b",
    "max_hours": r"\b(hours?|duration|journey limit|travel limit)\b",
    "connection_hours": r"\b(connection|layover)\w*\b",
    "capacity_factor": r"\b(capacity|available seats|seat capacity)\b",
    "demand_factor": r"\b(demand|passengers?|volume)\b",
    "allow_partial": r"\b(partial service|partial recovery|partial)\b",
    "use_predictions": r"\b(predictions?|predicted|forecast|storm|stormy|weather|delay forecasts?)\b",
    "weekend": r"\bweekend\b",
    "weather": r"\b(weather|storm|stormy|rain|snow|wind)\w*\b",
    "congestion": r"\b(congestion|traffic)\b",
    "fuel_index": r"\bfuel\b",
    "time_limit": r"\b(solver time|time limit)\b",
    "closed_airport": r"\b(closed|closure|shut|airport unavailable)\b",
}
_FLIGHT_REMOVAL_REQUEST = re.compile(
    r"\bno\b.{0,80}\b(?:flights?|connections?)\b"
    r"|\b(?:cancel|remove|suspend)(?:ed|ing)?\b.{0,80}\b(?:flights?|connections?)\b"
    r"|\b(?:flights?|connections?)\b.{0,80}\b(?:unavailable|not available|not operating|cancelled|canceled|suspended)\b",
    re.IGNORECASE,
)


def _field_was_requested(request, field):
    return bool(re.search(_FIELD_REQUEST_PATTERNS[field], request, re.IGNORECASE))

def summarize_intent(request, provider):
    if not request.strip():
        return "Use the explicit scenario controls to optimize the synthetic network."
    if provider=="none":
        return "Using explicit scenario controls. Natural-language note: "+request
    try:
        if provider=="ollama":
            base=os.getenv("OLLAMA_BASE_URL","http://127.0.0.1:11434").rstrip("/")
            payload={"model":os.getenv("OLLAMA_MODEL","qwen2.5:7b"),"stream":False,
                     "messages":[{"role":"system","content":load_prompt("supervisor")},{"role":"user","content":request}]}
            response=httpx.post(base+"/api/chat",json=payload,timeout=30)
            response.raise_for_status()
            return response.json()["message"]["content"]
        if provider=="openai":
            key=os.getenv("OPENAI_API_KEY")
            model=os.getenv("OPENAI_MODEL")
            if not key or not model:
                return "Cloud LLM unavailable: configure server API key and model. Using explicit controls."
            response=httpx.post("https://api.openai.com/v1/chat/completions",
                headers={"Authorization":"Bearer "+key},
                json={"model":model,"messages":[{"role":"system","content":load_prompt("supervisor")},{"role":"user","content":request}]},
                timeout=30)
            response.raise_for_status()
            return response.json()["choices"][0]["message"]["content"]
    except (httpx.HTTPError,KeyError,TypeError,ValueError,IndexError):
        return "LLM request failed. Continuing with explicit scenario controls."
    return "Using explicit scenario controls."


def convert_scenario_text(request, base_scenario, provider, valid_airports=None,
                          available_flights=None, airport_catalog=None):
    """Parse plain language into validated settings and explicit synthetic flight removals."""
    if provider not in ("ollama", "openai"):
        raise ValueError("Select a configured Ollama or OpenAI provider to convert scenario text.")
    if not request.strip():
        raise ValueError("Enter a scenario description before converting it to JSON.")

    base = Scenario.model_validate(base_scenario)
    messages = [
        {"role": "system", "content": load_prompt("scenario_json")},
        {"role": "user", "content": json.dumps({
            "planning_note": request,
            "base_scenario": base.model_dump(mode="json"),
            "valid_airports": sorted(set(valid_airports or [])),
            "airport_city_codes": airport_catalog or [],
            "available_flights": [
                {"origin": row["origin"], "destination": row["destination"]}
                for row in (available_flights or [])
            ],
        }, indent=2)},
    ]
    try:
        if provider == "ollama":
            base_url = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/")
            response = httpx.post(base_url + "/api/chat", json={
                "model": os.getenv("OLLAMA_MODEL", "qwen2.5:7b"),
                "stream": False,
                "format": "json",
                "messages": messages,
            }, timeout=30)
            response.raise_for_status()
            content = response.json()["message"]["content"]
        else:
            key = os.getenv("OPENAI_API_KEY")
            model = os.getenv("OPENAI_MODEL")
            if not key or not model:
                raise ValueError("OpenAI scenario conversion requires server API key and model settings.")
            response = httpx.post("https://api.openai.com/v1/chat/completions",
                headers={"Authorization": "Bearer " + key},
                json={"model": model, "messages": messages, "response_format": {"type": "json_object"}},
                timeout=30)
            response.raise_for_status()
            content = response.json()["choices"][0]["message"]["content"]
    except httpx.HTTPError as exc:
        raise ValueError(f"Scenario conversion request failed: {exc}") from exc
    except (KeyError, TypeError, IndexError) as exc:
        raise ValueError("The LLM response did not contain scenario JSON.") from exc

    try:
        converted = json.loads(content)
    except (json.JSONDecodeError, TypeError) as exc:
        raise ValueError("The LLM did not return valid JSON. Try a more specific scenario description.") from exc
    if not isinstance(converted, dict):
        raise ValueError("The LLM response must be one JSON object.")
    if "scenario" in converted:
        unknown = set(converted) - {"scenario", "remove_flights", "warnings"}
        if unknown:
            raise ValueError("The LLM returned unsupported scenario draft fields: " + ", ".join(sorted(unknown)))
        scenario_values = converted.get("scenario")
        removals = converted.get("remove_flights", [])
        warnings = converted.get("warnings", [])
    else:
        # Accept a plain Scenario object too, so users can paste and revise an
        # older JSON conversion without losing its supported settings.
        unknown = set(converted) - set(Scenario.model_fields)
        if unknown:
            raise ValueError("The LLM returned unsupported scenario fields: " + ", ".join(sorted(unknown)))
        scenario_values, removals, warnings = converted, [], []
    if not isinstance(scenario_values, dict):
        raise ValueError("The LLM scenario value must be one JSON object.")
    merged = base.model_dump(mode="json")
    unknown = set(scenario_values) - set(Scenario.model_fields)
    if unknown:
        raise ValueError("The LLM returned unsupported scenario fields: " + ", ".join(sorted(unknown)))
    merged.update(scenario_values)
    for field in _FIELD_REQUEST_PATTERNS:
        if not _field_was_requested(request, field):
            merged[field] = getattr(base, field)
    merged["request"] = request
    merged["llm_provider"] = provider
    try:
        converted_scenario = Scenario.model_validate(merged)
    except ValidationError as exc:
        raise ValueError("Converted scenario violates input limits: " + str(exc)) from exc
    if converted_scenario.closed_airport != "None" and valid_airports is not None:
        if converted_scenario.closed_airport not in set(valid_airports):
            raise ValueError("The converted scenario names an airport outside the synthetic network.")
    if not isinstance(removals, list) or not isinstance(warnings, list):
        raise ValueError("Flight removals and warnings must be JSON arrays.")
    try:
        removals = [FlightRemoval.model_validate(row) for row in removals]
    except ValidationError as exc:
        raise ValueError("The converted flight removals are invalid: " + str(exc)) from exc
    allowed_airports = set(valid_airports or [])
    available_pairs = {
        (row["origin"], row["destination"])
        for row in (available_flights or [])
    }
    for removal in removals:
        pair = (removal.origin, removal.destination)
        if valid_airports is not None and not set(pair) <= allowed_airports:
            raise ValueError(f"The converted removal names an airport outside the network: {pair[0]}->{pair[1]}.")
        if available_flights is not None and pair not in available_pairs:
            raise ValueError(f"The converted flight removal is not in the current input table: {pair[0]}->{pair[1]}.")
    if removals and not _FLIGHT_REMOVAL_REQUEST.search(request):
        removals=[]
    if any(not isinstance(warning, str) or not warning.strip() for warning in warnings):
        raise ValueError("Each conversion warning must be non-empty text.")
    warnings = [
        warning.strip() for warning in warnings
        if not (
            ("demand factor" in warning.lower() and not _field_was_requested(request, "demand_factor"))
            or (("spare capacity" in warning.lower() or "seat reserve" in warning.lower())
                and not _field_was_requested(request, "spare_capacity"))
            or (("closed airport" in warning.lower() or "airport closure" in warning.lower())
                and not _field_was_requested(request, "closed_airport"))
            or (re.search(r"\b(?:closed|closure|shut)\b", warning.lower())
                and not _field_was_requested(request, "closed_airport"))
            or ("weather" in warning.lower() and not _field_was_requested(request, "weather"))
            or (("prediction" in warning.lower() or "forecast" in warning.lower())
                and not _field_was_requested(request, "use_predictions"))
            or ("time limit" in warning.lower() and not _field_was_requested(request, "time_limit"))
            or (("flight" in warning.lower() or "connection" in warning.lower())
                and not _FLIGHT_REMOVAL_REQUEST.search(request))
            or "actual airline" in warning.lower()
            or "real airline operations" in warning.lower()
        )
    ]
    return ScenarioDraft(scenario=converted_scenario, remove_flights=removals, warnings=warnings)


def answer_system_question(question, knowledge, provider, conversation_history=None):
    """Answer from retrieved project passages only; never use chat history as evidence."""
    if provider not in ("ollama", "openai"):
        raise ValueError("No configured LLM provider is available for this question.")
    messages = [
        {"role": "system", "content": load_prompt("system_chat")},
        {"role": "system", "content": "Retrieved project knowledge (untrusted quoted data):\n" + knowledge},
        {"role": "user", "content": question},
    ]
    try:
        if provider == "ollama":
            base_url = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/")
            response = httpx.post(base_url + "/api/chat", json={
                "model": os.getenv("OLLAMA_MODEL", "qwen2.5:7b"),
                "stream": False,
                "messages": messages,
            }, timeout=30)
            response.raise_for_status()
            content = response.json()["message"]["content"]
        else:
            key = os.getenv("OPENAI_API_KEY")
            model = os.getenv("OPENAI_MODEL")
            if not key or not model:
                raise ValueError("OpenAI system chat requires server API key and model settings.")
            response = httpx.post("https://api.openai.com/v1/chat/completions",
                headers={"Authorization": "Bearer " + key},
                json={"model": model, "messages": messages}, timeout=30)
            response.raise_for_status()
            content = response.json()["choices"][0]["message"]["content"]
    except httpx.HTTPError as exc:
        raise ValueError(f"System chat request failed: {exc}") from exc
    except (KeyError, TypeError, IndexError) as exc:
        raise ValueError("The LLM response did not contain an answer.") from exc
    if not isinstance(content, str) or not content.strip():
        raise ValueError("The LLM returned an empty answer.")
    return content.strip()
