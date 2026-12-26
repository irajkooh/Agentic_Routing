from Backend.schemas import Scenario,parse_records
from Agents.workflow import workflow
from Helpers.data_loader import load_inputs
from Helpers.export_utils import export_solution
from Backend.prediction_policy import prediction_mode_details, should_use_predictions

def solve_routing(scenario=None,flights=None,demand=None,scenario_profile=None,save_outputs=False):
    airports,default_flights,default_demand=load_inputs()
    airport_codes=airports.airport.tolist()
    scenario=Scenario.model_validate(scenario or {})
    scenario=scenario.model_copy(update={
        "use_predictions": should_use_predictions(
            weekend=scenario.weekend, weather=scenario.weather,
            congestion=scenario.congestion, fuel_index=scenario.fuel_index,
        )
    })
    if scenario.closed_airport!="None" and scenario.closed_airport not in airport_codes:
        raise ValueError("Unknown closure airport")
    fs,ds=parse_records(default_flights.to_dict("records") if flights is None else flights,
                        default_demand.to_dict("records") if demand is None else demand,airport_codes)
    state=workflow.invoke({"scenario":scenario,"airports":airport_codes,"raw_flights":fs,
                           "raw_demand":ds,"execution_log":[]},config={"recursion_limit":30})
    prediction_details=prediction_mode_details(
        weekend=scenario.weekend,weather=scenario.weather,
        congestion=scenario.congestion,fuel_index=scenario.fuel_index,
    )
    state["execution_log"].insert(0,
        f"Prediction mode: {'ON' if prediction_details['enabled'] else 'OFF'}. "
        f"{prediction_details['why']} {prediction_details['effect']}")
    state["scenario_profile"]=scenario_profile or {"name":"custom","matches_preset":False}
    if save_outputs:
        state["exports"]=export_solution(state)
    return state

def public_result(state):
    return {key:state[key] for key in ("plan","solution","validation","execution_log","final_report")
            if key in state}
