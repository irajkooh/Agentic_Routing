"""Load editable, synthetic routing scenario profiles from Scenarios/."""
import json
import re
from datetime import datetime, timezone
from pathlib import Path

from Backend.schemas import Scenario, parse_records
from Backend.prediction_policy import should_use_predictions
from Helpers.config import ROOT
from Helpers.data_loader import load_inputs
from Prompts import load_prompt
from Helpers.run_ids import create_scenario_id

SCENARIO_DIR = ROOT / "Scenarios"
_PROFILE_LABEL = re.compile(r"^[a-z0-9][a-z0-9_-]*$", re.IGNORECASE)
_PROFILE_NAME = re.compile(
    r"^[a-z0-9][a-z0-9_-]* \d{8} \d{6}-UTC offset [+-]\d{4} [a-f0-9]{8}$",
    re.IGNORECASE,
)


def list_scenario_profiles():
    """Return profile names in stable order without loading profile contents."""
    if not SCENARIO_DIR.is_dir():
        return []
    return sorted(path.stem for path in SCENARIO_DIR.glob("*.json") if _PROFILE_NAME.fullmatch(path.stem))


def default_scenario_profile_name():
    """Find the editable preset marked as the application default."""
    if SCENARIO_DIR.is_dir():
        for path in sorted(SCENARIO_DIR.glob("*.json")):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            if data.get("is_default") is True and _PROFILE_NAME.fullmatch(path.stem):
                return path.stem
    raise ValueError("Scenarios/ must contain one preset marked as the default scenario.")


def load_default_scenario_profile():
    """Load the saved default, or build the baseline in memory when presets are absent."""
    try:
        return load_scenario_profile(default_scenario_profile_name())
    except ValueError:
        airports, flights, demand = load_inputs()
        scenario = Scenario(request=load_prompt("default_request"))
        parsed_flights, parsed_demand = parse_records(
            flights.to_dict("records"), demand.to_dict("records"), airports.airport.tolist()
        )
        return {
            "name": "baseline (built-in)",
            "display_name": "Baseline (built-in)",
            "description": "Runtime fallback used when Scenarios/ has no default preset.",
            "scenario": scenario,
            "input_data": {"flights": parsed_flights, "demand": parsed_demand},
            "field_guide": {},
        }


def load_scenario_profile(name):
    """Load one complete editable preset, including its raw table defaults."""
    if not isinstance(name, str) or not _PROFILE_NAME.fullmatch(name):
        raise ValueError("Choose a valid synthetic scenario profile")
    path = SCENARIO_DIR / f"{name}.json"
    if not path.is_file():
        raise ValueError(f"Unknown synthetic scenario profile: {name}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        scenario_data = dict(data["scenario"])
        if not scenario_data.get("request"):
            scenario_data["request"] = load_prompt("default_request")
        scenario = Scenario.model_validate(scenario_data)
        airports, default_flights, default_demand = load_inputs()
        input_data = data.get("input_data", {})
        raw_flights = input_data.get("flights", default_flights.to_dict("records"))
        raw_demand = input_data.get("demand", default_demand.to_dict("records"))
        flights, demand = parse_records(raw_flights, raw_demand, airports.airport.tolist())
    except (OSError, json.JSONDecodeError, KeyError, TypeError) as exc:
        raise ValueError(f"Could not load scenario profile {name}: {exc}") from exc
    return {"name": name, "display_name": str(data.get("name", name)),
            "description": str(data.get("description", "")),
            "scenario": scenario, "input_data": {"flights": flights, "demand": demand},
            "field_guide": data.get("field_guide", {})}


def scenario_profile_match(name, scenario, flights, demand):
    """Record whether run settings and both input tables match a saved preset."""
    try:
        profile = load_scenario_profile(name)
    except ValueError:
        return {"name": name or "custom", "matches_preset": False,
                "settings_match_preset": False, "inputs_match_preset": False}
    settings_match = (
        scenario.model_dump(mode="json", exclude={"llm_provider"})
        == profile["scenario"].model_dump(mode="json", exclude={"llm_provider"})
    )
    inputs_match = (
        flights == profile["input_data"]["flights"]
        and demand == profile["input_data"]["demand"]
    )
    return {
        "name": name,
        "display_name": profile.get("display_name", name),
        "matches_preset": settings_match and inputs_match,
        "settings_match_preset": settings_match,
        "inputs_match_preset": inputs_match,
    }


def save_scenario_profile(name, scenario, flights, demand):
    """Save a validated user-created scenario without replacing an existing preset."""
    if not isinstance(name, str):
        raise ValueError("Enter a name for the new scenario.")
    display_name = name.strip()
    if display_name.lower().endswith(".json"):
        display_name = display_name[:-5].strip()
    base_name = re.sub(r"[^a-z0-9_-]+", "_", display_name.lower()).strip("_-")
    if not base_name or not _PROFILE_LABEL.fullmatch(base_name):
        raise ValueError("Enter a scenario name in the New scenario name field. Use at least one letter or number.")
    scenario = Scenario.model_validate(scenario)
    airports, _, _ = load_inputs()
    validated_flights, validated_demand = parse_records(
        flights, demand, airports.airport.tolist()
    )
    if not SCENARIO_DIR.is_dir():
        SCENARIO_DIR.mkdir(parents=True)
    default_profile = load_default_scenario_profile()
    created_local = datetime.now().astimezone()
    created_utc = created_local.astimezone(timezone.utc)
    name = create_scenario_id(base_name, now=created_local)
    path = SCENARIO_DIR / f"{name}.json"
    while path.exists():
        name = create_scenario_id(base_name, now=created_local)
        path = SCENARIO_DIR / f"{name}.json"
    data = {
        "name": display_name,
        "description": f"User-created scenario: {display_name}.",
        "created_at_local": created_local.isoformat(timespec="seconds"),
        "created_at_utc": created_utc.isoformat(timespec="seconds"),
        "scenario": scenario.model_dump(mode="json"),
        "field_guide": default_profile["field_guide"],
        "input_data": {
            "source": "Saved from the Optimize tab using the current editable inputs.",
            "flights": validated_flights,
            "demand": validated_demand,
        },
    }
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return name


def delete_user_scenario_profile(name):
    """Delete only a timestamped user-created preset, never a bundled preset."""
    if not isinstance(name, str) or not _PROFILE_NAME.fullmatch(name):
        return False
    path = SCENARIO_DIR / f"{name}.json"
    if path.is_symlink() or not path.is_file():
        return False
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return False
    if data.get("is_default") is True or not str(data.get("description", "")).startswith("User-created scenario:"):
        return False
    path.unlink()
    return True


def delete_scenario_profile(name):
    """Delete a selected saved preset, including the bundled default preset."""
    if not isinstance(name, str) or not _PROFILE_NAME.fullmatch(name):
        raise ValueError("Choose a saved scenario preset to delete.")
    path = SCENARIO_DIR / f"{name}.json"
    if path.is_symlink() or not path.is_file():
        raise ValueError("That scenario preset no longer exists. Refresh the preset list.")
    path.unlink()
    return True


def scenario_to_control_values(scenario):
    """Return UI controls from a validated Scenario model."""
    total_weight = sum(scenario.weights)
    normalized_weights = [weight / total_weight * 100 for weight in scenario.weights]
    weight_floor = [int(value) for value in normalized_weights]
    remainder = 100 - sum(weight_floor)
    order = sorted(range(3), key=lambda index: normalized_weights[index] - weight_floor[index], reverse=True)
    for index in order[:remainder]:
        weight_floor[index] += 1
    predictions = should_use_predictions(
        weekend=scenario.weekend, weather=scenario.weather,
        congestion=scenario.congestion, fuel_index=scenario.fuel_index,
    )
    return (
        scenario.request,
        *weight_floor,
        scenario.spare_capacity * 100,
        scenario.max_stops,
        scenario.max_hours,
        scenario.connection_hours,
        scenario.closed_airport,
        scenario.capacity_factor * 100,
        scenario.demand_factor,
        scenario.allow_partial,
        predictions,
        scenario.weekend,
        scenario.weather,
        scenario.congestion,
        scenario.fuel_index,
        scenario.time_limit,
        scenario.llm_provider,
    )


def scenario_control_values(name):
    """Return controls in the order used by the Gradio scenario preset event."""
    return scenario_to_control_values(load_scenario_profile(name)["scenario"])
