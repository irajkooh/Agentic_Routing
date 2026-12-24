import json
from pathlib import Path

from Agents.tools import solve_routing
from Backend.schemas import Scenario
from Helpers.data_loader import load_inputs
from Helpers.scenario_profiles import (
    SCENARIO_DIR,
    list_scenario_profiles,
    load_scenario_profile,
    scenario_control_values,
    save_scenario_profile,
)


def test_all_editable_scenarios_validate_and_exercise_agent_modes():
    assert SCENARIO_DIR == Path(__file__).resolve().parents[1] / "Scenarios"
    names = list_scenario_profiles()
    assert set([
        "atlanta_closure_partial",
        "baseline",
        "high_demand_weekend",
        "weather_disruption",
    ]).issubset(names)
    profiles = {name: load_scenario_profile(name) for name in names}
    assert all(isinstance(profile["scenario"], Scenario) for profile in profiles.values())
    assert all(set(profile["scenario"].model_fields) == set(Scenario.model_fields) for profile in profiles.values())
    assert all(set(profile["field_guide"]) == set(Scenario.model_fields) for profile in profiles.values())
    raw_airports, raw_flights, raw_demand = load_inputs()
    assert profiles["baseline"]["input_data"]["flights"] == raw_flights.to_dict("records")
    assert profiles["baseline"]["input_data"]["demand"] == raw_demand.to_dict("records")
    assert profiles["baseline"]["scenario"].request == "Minimize routing cost, travel time and delay risk."
    assert profiles["high_demand_weekend"]["scenario"].use_predictions
    assert profiles["high_demand_weekend"]["scenario"].allow_partial
    assert profiles["weather_disruption"]["scenario"].allow_partial
    assert profiles["atlanta_closure_partial"]["scenario"].closed_airport == "ATL"


def test_profile_controls_match_ui_units_and_count():
    controls = scenario_control_values("high_demand_weekend")
    assert len(controls) == 19
    assert controls[4] == 5.0  # spare capacity is shown as percent in the UI
    assert controls[10] == 1.2  # demand multiplier
    assert controls[12] is True  # predictive models enabled


def test_unknown_or_unsafe_profile_name_is_rejected():
    for name in ("missing", "../.env", "baseline.json"):
        try:
            load_scenario_profile(name)
        except ValueError:
            continue
        raise AssertionError(f"invalid scenario profile unexpectedly loaded: {name}")


def test_dashboard_created_profile_saves_full_settings_and_inputs(tmp_path, monkeypatch):
    from Helpers import scenario_profiles

    baseline = load_scenario_profile("baseline")
    monkeypatch.setattr(scenario_profiles, "SCENARIO_DIR", tmp_path)
    (tmp_path / "baseline.json").write_text(
        (SCENARIO_DIR / "baseline.json").read_text(encoding="utf-8"), encoding="utf-8"
    )
    saved = save_scenario_profile(
        " My Custom Case.json ", baseline["scenario"],
        baseline["input_data"]["flights"], baseline["input_data"]["demand"],
    )
    result = json.loads((tmp_path / f"{saved}.json").read_text(encoding="utf-8"))
    assert saved == "my_custom_case"
    assert set(result["scenario"]) == set(Scenario.model_fields)
    assert result["input_data"]["flights"] == baseline["input_data"]["flights"]
    assert result["input_data"]["demand"] == baseline["input_data"]["demand"]
    try:
        save_scenario_profile("my_custom_case", baseline["scenario"], [], [])
    except ValueError as exc:
        assert "already exists" in str(exc)
    else:
        raise AssertionError("saving a preset must not overwrite an existing scenario")


def test_editable_profiles_run_through_agent_workflow():
    expected_agents = (
        "Supervisor:", "Network:", "Demand:", "Risk:", "Cost:",
        "Routing:", "Optimization:", "Validation:",
    )
    for name in list_scenario_profiles():
        result = solve_routing(load_scenario_profile(name)["scenario"],
                               scenario_profile={"name": name, "matches_preset": True},
                               save_outputs=False)
        assert result["validation"]["valid"], name
        assert all(any(line.startswith(agent) for line in result["execution_log"])
                   for agent in expected_agents), name
