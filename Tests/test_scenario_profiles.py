import json
import re
from pathlib import Path

from Agents.tools import solve_routing
from Backend.schemas import Scenario
from Helpers.data_loader import load_inputs
from Helpers.scenario_profiles import (
    SCENARIO_DIR,
    default_scenario_profile_name,
    list_scenario_profiles,
    load_scenario_profile,
    scenario_profile_match,
    scenario_control_values,
    save_scenario_profile,
)


def test_preset_match_requires_settings_and_both_input_tables(monkeypatch):
    scenario=Scenario(request="Exact preset")
    flights=[{"origin":"ORD","destination":"ATL","capacity":10,"cost":100,"hours":2,"risk":.2}]
    demand=[{"origin":"ORD","destination":"ATL","passengers":8}]
    profile={"scenario":scenario,"input_data":{"flights":flights,"demand":demand}}
    monkeypatch.setattr("Helpers.scenario_profiles.load_scenario_profile",lambda name:profile)

    exact=scenario_profile_match("preset",scenario,flights,demand)
    assert exact["matches_preset"] and exact["settings_match_preset"] and exact["inputs_match_preset"]

    changed_flights=[{**flights[0],"capacity":9}]
    edited_input=scenario_profile_match("preset",scenario,changed_flights,demand)
    assert not edited_input["matches_preset"]
    assert edited_input["settings_match_preset"] and not edited_input["inputs_match_preset"]

    edited_settings=scenario_profile_match(
        "preset",scenario.model_copy(update={"weather":.8}),flights,demand
    )
    assert not edited_settings["matches_preset"]
    assert not edited_settings["settings_match_preset"] and edited_settings["inputs_match_preset"]


def test_all_editable_scenarios_validate_and_exercise_agent_modes():
    assert SCENARIO_DIR == Path(__file__).resolve().parents[1] / "Scenarios"
    names = list_scenario_profiles()
    assert all(re.fullmatch(
        r"[a-z0-9][a-z0-9_-]* \d{8} \d{6}-UTC offset [+-]\d{4} [a-f0-9]{8}",
        name,
    ) for name in names)
    profiles = {name: load_scenario_profile(name) for name in names}
    by_display_name = {profile["display_name"]: profile for profile in profiles.values()}
    assert all(isinstance(profile["scenario"], Scenario) for profile in profiles.values())
    assert all(set(profile["scenario"].model_fields) == set(Scenario.model_fields) for profile in profiles.values())
    assert all(set(profile["field_guide"]) == set(Scenario.model_fields) for profile in profiles.values())
    raw_airports, raw_flights, raw_demand = load_inputs()
    default_name = default_scenario_profile_name()
    assert profiles[default_name]["display_name"] == "Baseline"
    assert by_display_name["Baseline"]["input_data"]["flights"] == raw_flights.to_dict("records")
    assert by_display_name["Baseline"]["input_data"]["demand"] == raw_demand.to_dict("records")
    assert by_display_name["Baseline"]["scenario"].request == "Minimize routing cost, travel time and delay risk."
    assert by_display_name["High demand weekend"]["scenario"].use_predictions
    assert by_display_name["High demand weekend"]["scenario"].allow_partial
    assert by_display_name["Weather disruption"]["scenario"].allow_partial
    assert by_display_name["Atlanta closure with partial service"]["scenario"].closed_airport == "ATL"


def test_profile_controls_match_ui_units_and_count():
    high_demand_name = next(
        name for name in list_scenario_profiles()
        if load_scenario_profile(name)["display_name"] == "High demand weekend"
    )
    controls = scenario_control_values(high_demand_name)
    assert len(controls) == 19
    assert controls[4] == 5.0  # spare capacity is shown as percent in the UI
    assert controls[10] == 1.2  # demand multiplier
    assert controls[12] is True  # predictive models enabled
    assert sum(controls[1:4]) == 100


def test_unknown_or_unsafe_profile_name_is_rejected():
    for name in ("missing", "../.env", "baseline.json"):
        try:
            load_scenario_profile(name)
        except ValueError:
            continue
        raise AssertionError(f"invalid scenario profile unexpectedly loaded: {name}")


def test_dashboard_created_profile_saves_full_settings_and_inputs(tmp_path, monkeypatch):
    from Helpers import scenario_profiles

    default_name = default_scenario_profile_name()
    default_file = SCENARIO_DIR / f"{default_name}.json"
    baseline = load_scenario_profile(default_name)
    monkeypatch.setattr(scenario_profiles, "SCENARIO_DIR", tmp_path)
    (tmp_path / default_file.name).write_text(
        default_file.read_text(encoding="utf-8"), encoding="utf-8"
    )
    saved = save_scenario_profile(
        " My Custom Case.json ", baseline["scenario"],
        baseline["input_data"]["flights"], baseline["input_data"]["demand"],
    )
    result = json.loads((tmp_path / f"{saved}.json").read_text(encoding="utf-8"))
    assert re.fullmatch(
        r"my_custom_case \d{8} \d{6}-UTC offset [+-]\d{4} [a-f0-9]{8}",
        saved,
    )
    assert result["name"] == "My Custom Case"
    assert result["created_at_utc"].endswith("+00:00")
    assert set(result["scenario"]) == set(Scenario.model_fields)
    assert result["input_data"]["flights"] == baseline["input_data"]["flights"]
    assert result["input_data"]["demand"] == baseline["input_data"]["demand"]
    second = save_scenario_profile(
        "My Custom Case", baseline["scenario"], baseline["input_data"]["flights"],
        baseline["input_data"]["demand"],
    )
    assert second != saved
    assert (tmp_path / f"{second}.json").is_file()


def test_editable_profiles_run_through_agent_workflow(tmp_path, monkeypatch):
    from Backend import model_store
    from Helpers.train_models import train_release
    train_release(tmp_path)
    monkeypatch.setattr(model_store, "MODEL_ROOT", tmp_path)
    model_store.load_models.cache_clear()
    expected_agents = (
        "Supervisor:", "Network:", "Demand:", "Risk:", "Cost:",
        "Routing:", "Optimization:", "Validation:",
    )
    for name in list_scenario_profiles():
        result = solve_routing(load_scenario_profile(name)["scenario"],
                               scenario_profile={"name": name, "matches_preset": True})
        assert result["validation"]["valid"], name
        assert all(any(line.startswith(agent) for line in result["execution_log"])
                   for agent in expected_agents), name
    model_store.load_models.cache_clear()
