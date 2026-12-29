import pandas as pd
import gradio as gr
import shutil
from pathlib import Path
from pydantic import ValidationError
from Backend.schemas import Scenario
from Backend.prediction_policy import prediction_mode_details, prediction_notice, should_use_predictions
from Agents.tools import solve_routing
from Helpers.data_loader import load_inputs
from Helpers.export_utils import export_solution
from Frontend.visualizations import network_plot,capacity_plot
from Helpers.plot_manager import (
    save_run_plots, _comparison_figure, _model_figure, comparison_table_rows,
)
from Backend.baseline_engine import shortest_hop_first, compare_allocations
from Helpers.run_history import (
    OPTIMIZED_RUNS_ROOT, ALL_RUNS_VALUE, list_saved_runs,
    run_management_choices, load_run_details, load_run_plot, latest_run_for_scenario,
)
from Helpers.scenario_profiles import (
    list_scenario_profiles,
    load_scenario_profile,
    scenario_profile_match,
    save_scenario_profile,
    scenario_to_control_values,
)
from Agents.supervisor_agent import scenario_json_from_text
import json
from html import escape
from threading import Lock
from Backend.model_store import load_artifact, model_details
from Helpers.model_trainers import ensure_cost_model, ensure_demand_model, ensure_risk_model
from Helpers.model_trainers.common import (
    MAX_CHANGED_ROW_FRACTION,
    MAX_MEAN_SHIFT_STD,
    MAX_SCALE_SHIFT_FRACTION,
    preview_model_action,
)

ROUTE_COLUMNS=["Origin","Destination","Path","Passengers","Cost/person","Hours/person","Expected delayed legs/person"]
_MODEL_PREPARATION_LOCK = Lock()


def automatic_prediction_mode(weekend, weather, congestion, fuel):
    """Update the displayed prediction mode from current model inputs."""
    details = prediction_mode_details(
        weekend=weekend, weather=weather, congestion=congestion, fuel_index=fuel
    )
    status = "ON" if details["enabled"] else "OFF"
    message = f"**Prediction mode: {status}.** {details['why']} {details['effect']}"
    notice = prediction_notice(
        weekend=weekend,weather=weather,congestion=congestion,fuel_index=fuel
    )
    return gr.update(value=details["enabled"]), message, notice


def automatic_prediction_toggle(weekend, weather, congestion, fuel):
    """Keep the prediction checkbox in sync without presenting a run decision."""
    details = prediction_mode_details(
        weekend=weekend, weather=weather, congestion=congestion, fuel_index=fuel
    )
    return gr.update(value=details["enabled"])


def begin_optimization(weekend, weather, congestion, fuel):
    """Show the prediction choice and lock Optimize before the solver starts."""
    return (*automatic_prediction_mode(weekend, weather, congestion, fuel),
            gr.update(interactive=False), "", {})


def balance_objective_weights(changed, cost, time, risk):
    """Keep UI objective percentages integer-valued and summing to exactly 100."""
    values = {"cost": int(round(cost)), "time": int(round(time)), "risk": int(round(risk))}
    changed_value = max(0, min(100, values[changed]))
    others = [name for name in ("cost", "time", "risk") if name != changed]
    remaining = 100 - changed_value
    prior = [max(0, values[name]) for name in others]
    prior_total = sum(prior)
    if prior_total:
        proportional = [remaining * value / prior_total for value in prior]
        allocations = [int(value) for value in proportional]
        left = remaining - sum(allocations)
        order = sorted(range(2), key=lambda index: proportional[index] - allocations[index], reverse=True)
        for index in order[:left]:
            allocations[index] += 1
    else:
        allocations = [remaining // 2, remaining // 2]
        allocations[0] += remaining % 2
    values[changed] = changed_value
    values.update(zip(others, allocations))
    return values["cost"], values["time"], values["risk"]


def balance_cost_weight(cost, time, risk):
    return tuple(gr.update(value=value) for value in balance_objective_weights("cost", cost, time, risk))


def balance_time_weight(cost, time, risk):
    return tuple(gr.update(value=value) for value in balance_objective_weights("time", cost, time, risk))


def balance_risk_weight(cost, time, risk):
    return tuple(gr.update(value=value) for value in balance_objective_weights("risk", cost, time, risk))


def prepare_prediction_models(predictions):
    """Check training-data drift and load or retrain prediction models before solving."""
    if not predictions:
        yield "", {}
        return
    models = (
        ("Demand", ensure_demand_model),
        ("Cost", ensure_cost_model),
        ("Risk", ensure_risk_model),
    )
    lines = []
    preparation = {}

    def render():
        entries = "".join(f"<li>{escape(line)}</li>" for line in lines)
        return ("<div role='status' style='color:#176b9b;background:#eaf6ff;border-left:5px solid "
                "#2586b5;padding:12px 16px;border-radius:7px;margin:8px 0'>"
                "<b>Prediction model preparation</b><ul style='margin:6px 0 0;padding-left:22px'>"
                f"{entries}</ul></div>")

    def drift_summary(name, drift):
        if not drift.get("available"):
            return (f"{name} drift values: unavailable ({drift.get('reason', 'no prior profile')}); "
                    f"current rows {drift.get('current_rows', 'unknown')}.")
        pieces = [
            f"rows {drift['previous_rows']} -> {drift['current_rows']} "
            f"({drift['row_count_change_fraction']:.1%} count change)",
            f"{drift['changed_row_fraction']:.1%} row contents changed "
            f"(limit {MAX_CHANGED_ROW_FRACTION:.0%})",
        ]
        pieces.append("column schema " + ("matches" if drift.get("columns_match") else "changed"))
        for column, values in drift.get("stats", {}).items():
            pieces.append(
                f"{column}: mean shift {values['mean_shift_old_std']:.3f} prior SD; "
                f"std change {values['std_change_fraction']:.1%}"
            )
        pieces.append(
            f"thresholds: mean shift > {MAX_MEAN_SHIFT_STD:.0%} SD or "
            f"std change > {MAX_SCALE_SHIFT_FRACTION:.0%} retrains"
        )
        return f"{name} drift values: " + "; ".join(pieces) + "."

    for name, ensure_model in models:
        try:
            with _MODEL_PREPARATION_LOCK:
                decision, reason, drift = preview_model_action(name)
                lines.append(drift_summary(name, drift))
                preparation[name] = {"model": name, "action": "drift_checked",
                                     "reason": reason, "drift": drift}
                yield render(), dict(preparation)
                if decision == "train":
                    action_verb = "training" if any(token in reason.lower() for token in ("missing", "invalid")) else "retraining"
                    conclusion = f"{name}: {action_verb} started because {reason}."
                    preparation[name] = {"model": name, "action": "training",
                                         "reason": reason, "drift": drift, "phase": "started"}
                else:
                    conclusion = f"{name}: no retraining; data is within drift limits, so the model will be reused."
                    preparation[name] = {"model": name, "action": "loading",
                                         "reason": reason, "drift": drift, "phase": "started"}
                lines.append(conclusion)
                yield render(), dict(preparation)
                result = ensure_model()
                # Trainer loads the complete bundle after this callback. Clear any
                # prior process cache if one or more artifacts were just replaced.
                if result["action"] == "trained":
                    from Backend.model_store import load_models
                    load_models.cache_clear()
                load_artifact(name)
                _, metadata, _ = model_details(name)
                result = {"model": name, "action": result["action"],
                          "reason": result["reason"], "release_id": metadata["release_id"],
                          "drift": drift}
                preparation[name] = result
                verb = "trained and verified" if result["action"] == "trained" else "loaded and verified"
                lines[-1] = f"{name} model {verb} (release {result['release_id']})."
                yield render(), dict(preparation)
        except Exception as exc:
            lines.append(f"{name} model preparation failed: {exc}")
            preparation[name] = {"model": name, "action": "failed", "reason": str(exc)}
            yield render(), dict(preparation)
            raise gr.Error(f"{name} model preparation failed: {str(exc)[:500]}") from exc


def _with_automatic_prediction_mode(scenario):
    enabled = should_use_predictions(
        weekend=scenario.weekend, weather=scenario.weather,
        congestion=scenario.congestion, fuel_index=scenario.fuel_index,
    )
    return scenario.model_copy(update={"use_predictions": enabled})


def partial_service_guidance(scenario,solver_status):
    """Explain explicit partial recovery when strict full service is infeasible."""
    if solver_status!="INFEASIBLE" or scenario.allow_partial:
        return ""
    reason="the current network, capacity, or route limits leave some demand without a feasible route."
    if scenario.closed_airport!="None":
        reason=(f"closing {scenario.closed_airport}, together with current network and capacity limits, "
                "leaves some demand without a feasible route.")
    return (
        "\n\n**What you can do:** You can turn on **Allow partial service** in the Simulation tab "
        "and optimize again, because "+reason+
        " This explicitly lets the solver look for a validated plan that serves as many passengers as possible."
    )


def require_scenario_apply(conversion_ready=False):
    """Gate optimization while a text/JSON draft is unapplied."""
    return (
        gr.update(interactive=False),
        gr.update(interactive=True),
        "Convert the planning note, review the JSON, then apply it before optimizing. Preset saving is available at any time.",
        "🔒 **Not ready:** convert the planning note, review the JSON, then apply it.",
        gr.update(interactive=conversion_ready is True),
    )


def invalidate_scenario_conversion():
    """Require a fresh conversion after the user's planning note changes."""
    return (
        gr.update(interactive=False),gr.update(interactive=True),
        "Convert the planning note, review the JSON, then apply it before optimizing. Preset saving is available at any time.",
        "🔒 **Not ready:** convert the planning note, review the JSON, then apply it.",
        gr.update(interactive=False),False,"",
        "Planning note changed. Convert it again to create a fresh JSON draft.",
    )


def convert_request_to_scenario_json(request,cost,time,risk,spare,max_stops,max_hours,connection,
                                     closed,cap_factor,demand_factor,partial,predictions,weekend,
                                     weather,congestion,fuel,time_limit,provider,flights):
    try:
        from Frontend.settings import allowed_providers
        configured=[item for item in allowed_providers() if item != "none"]
        if not provider and len(configured)==1:
            provider=configured[0]
        if provider not in allowed_providers() or provider == "none":
            if not configured:
                raise ValueError("Scenario text conversion needs an LLM. Configure Ollama or OpenAI on this server, then try again.")
            raise ValueError("Scenario text conversion needs an LLM. Select a configured provider in the provider menu beside the Convert button.")
        base=Scenario(request=request,weights=(cost,time,risk),spare_capacity=spare/100,
            max_stops=int(max_stops),max_hours=max_hours,connection_hours=connection,
            closed_airport=closed or "None",capacity_factor=cap_factor/100,demand_factor=demand_factor,
            allow_partial=partial,use_predictions=predictions,weekend=weekend,weather=weather,
            congestion=congestion,fuel_index=fuel,time_limit=time_limit,llm_provider=provider)
        base = _with_automatic_prediction_mode(base)
        airports,_,_=load_inputs()
        airport_catalog=[{"code":row.airport,"city":row.city} for row in airports.itertuples()]
        converted=scenario_json_from_text(
            request,base,provider,airports.airport.tolist(),flights.to_dict("records"),airport_catalog
        )
        return (
            converted.model_dump_json(indent=2),True,
            "✅ Conversion complete. Review the JSON, then click **Apply JSON to controls**.",
            gr.update(interactive=False),
            "🔒 **Not ready:** review the converted JSON and apply it before optimizing.",
            gr.update(interactive=True),
        )
    except (ValueError,ValidationError,TypeError,KeyError) as exc:
        detail=str(exc).replace("\n"," ")[:600]
        return (
            "",False,
            f"⚠️ **Conversion did not complete:** {detail}",
            gr.update(interactive=False),
            "🔒 **Not ready:** conversion did not complete. Retry or choose another configured provider.",
            gr.update(interactive=False),
        )


def stop_scenario_conversion():
    """Show a clean cancelled state after the UI stops a conversion request."""
    return (
        "",False,
        "⏹️ Conversion stopped. You can edit the planning note and try again.",
        gr.update(interactive=False),
        "🔒 **Not ready:** conversion was stopped. Retry, review the JSON, then apply it before optimizing.",
        gr.update(interactive=False),
    )


def _scenario_apply_error(message, conversion_ready):
    """Return an inline error state without raising a Gradio server traceback."""
    detail = str(message).replace("\n", " ")[:600]
    if conversion_ready:
        status = f"⚠️ **Could not apply the scenario JSON:** {detail}"
        readiness = "🔒 **Not ready:** fix the JSON, apply it, then optimize."
    else:
        status = f"⚠️ **Scenario JSON not applied:** {detail}"
        readiness = "🔒 **Not ready:** convert the planning note, review the JSON, then apply it."
    return (
        *[gr.update() for _ in range(20)],
        status,
        gr.update(interactive=False),
        gr.update(interactive=True),
        conversion_ready is True,
        readiness,
        gr.update(),
        gr.update(),
        gr.update(interactive=conversion_ready is True),
    )


def apply_scenario_json(json_text,demand_data=None,flight_data=None,conversion_ready=False):
    try:
        if not isinstance(json_text,str) or not json_text.strip():
            raise ValueError("Scenario JSON is empty. Convert a planning note or paste a complete Scenario JSON object first.")
        if conversion_ready is not True:
            raise ValueError("Click Convert text to scenario JSON first, review the draft, then apply it.")
        data=json.loads(json_text)
        if not isinstance(data,dict):
            raise ValueError("Scenario JSON must be one object.")
        if "scenario" in data:
            unknown=set(data)-{"scenario","remove_flights","warnings"}
            if unknown:
                raise ValueError("Unsupported scenario draft fields: "+", ".join(sorted(unknown)))
            scenario=_with_automatic_prediction_mode(Scenario.model_validate(data["scenario"]))
            removals=data.get("remove_flights",[])
            warnings=data.get("warnings",[])
        else:
            unknown=set(data)-set(Scenario.model_fields)
            if unknown:
                raise ValueError("Unsupported scenario fields: "+", ".join(sorted(unknown)))
            scenario=_with_automatic_prediction_mode(Scenario.model_validate(data))
            removals=[]
            warnings=[]
        if not isinstance(removals,list) or not isinstance(warnings,list):
            raise ValueError("Flight removals and warnings must be JSON arrays.")
        flights=flight_data.copy() if isinstance(flight_data,pd.DataFrame) else load_inputs()[1]
        demand=demand_data.copy() if isinstance(demand_data,pd.DataFrame) else load_inputs()[2]
        available={(row["origin"],row["destination"]) for row in flights.to_dict("records")}
        removal_pairs=[]
        for removal in removals:
            if not isinstance(removal,dict) or set(removal)!={"origin","destination"}:
                raise ValueError("Each flight removal must specify origin and destination airport codes.")
            pair=(removal["origin"],removal["destination"])
            if pair not in available:
                raise ValueError(f"Flight {pair[0]} to {pair[1]} is not in the current Inputs table.")
            removal_pairs.append(pair)
        if len(set(removal_pairs))!=len(removal_pairs):
            raise ValueError("A flight leg was listed for removal more than once.")
        if any(not isinstance(warning,str) or not warning.strip() for warning in warnings):
            raise ValueError("Each warning must be non-empty text.")
        airports,_,_=load_inputs()
        valid_airports=set(airports.airport.tolist())
        if scenario.closed_airport!="None" and scenario.closed_airport not in valid_airports:
            raise ValueError("The closed airport must be one of the airport codes in the synthetic network.")
        if removal_pairs:
            removed=set(removal_pairs)
            flights=flights.loc[~flights.apply(
                lambda row:(row["origin"],row["destination"]) in removed,axis=1
            )].reset_index(drop=True)
            from Backend.schemas import parse_records
            parse_records(flights.to_dict("records"),demand.to_dict("records"),airports.airport.tolist())
        # Applying scenario JSON updates routing settings; the LLM provider is
        # a server setting and stays under the user's separate selection.
        status=["Applied scenario settings."]
        if removal_pairs:
            status.append("Removed flight legs: " + ", ".join(f"{a} → {b}" for a,b in removal_pairs) + ".")
        status.extend("**Review:** " + warning for warning in warnings)
        return (
            *scenario_to_control_values(scenario)[:-1],demand,flights,"\n\n".join(status),
            gr.update(interactive=True),gr.update(interactive=True),True,
            "✅ **Ready to optimize.** The reviewed scenario has been applied.",
            "",
            "",
            gr.update(interactive=True),
        )
    except (ValueError,ValidationError,TypeError,json.JSONDecodeError) as exc:
        return _scenario_apply_error(exc, conversion_ready is True)


def load_scenario_preset(name):
    """Load a preset and select its latest matching saved run, when available."""
    try:
        profile=load_scenario_profile(name)
        input_data=profile["input_data"]
        demand=pd.DataFrame(input_data["demand"],columns=["origin","destination","passengers"])
        flights=pd.DataFrame(input_data["flights"],columns=["origin","destination","capacity","cost","hours","risk"])
        matching_run=latest_run_for_scenario(name)
        # Provider selection is an app/server setting. Presets may contain the
        # field for completeness, but loading a preset must not reset a working
        # provider selection back to "none".
        return (
            *scenario_to_control_values(profile["scenario"])[:-1],demand,flights,
            "Preset loaded. Convert its planning note, review the JSON, and apply it before optimizing.",
            gr.update(interactive=False),gr.update(interactive=True),False,
            "🔒 **Not ready:** convert this preset's planning note, review the JSON, then apply it.",
            "",
            "",
            gr.update(interactive=False),
            "",
            "Preset selected. Convert its planning note to create a fresh JSON draft.",
            None,
            gr.update(choices=run_management_choices(list_saved_runs()),
                      value=matching_run),
        )
    except (ValueError,ValidationError,TypeError,KeyError) as exc:
        raise gr.Error(str(exc)[:600]) from exc


def load_selected_scenario_preset(name,delete_mode=False):
    """Load a preset, or clear a stale browser selection after that file was removed."""
    choices=list_scenario_profiles()
    if name not in choices:
        return (*([gr.update() for _ in range(32)]),
                gr.update(choices=choices,value=None))
    values=list(load_scenario_preset(name))
    matching_run=latest_run_for_scenario(name)
    values[31]=gr.update(
        choices=run_management_choices(list_saved_runs()),
        multiselect=delete_mode is True,
        value=[matching_run] if delete_mode and matching_run else matching_run,
    )
    return (*values,gr.update(choices=choices,value=name))


def save_dashboard_scenario(name,request,cost,time,risk,spare,max_stops,max_hours,connection,
                            closed,cap_factor,demand_factor,partial,predictions,weekend,
                            weather,congestion,fuel,time_limit,provider,demand,flights,conversion_ready=None):
    """Save the current Optimize tab settings and Inputs tables as a new preset."""
    try:
        # Give the user inline feedback for an empty/invalid name instead of
        # raising gr.Error (which also produces a confusing server traceback).
        if not isinstance(name,str) or not any(char.isalnum() for char in name):
            raise ValueError("Enter a scenario name in the New scenario name field (for example, scenario_1).")
        from Frontend.settings import allowed_providers
        provider_for_preset = provider if provider in allowed_providers() else "none"
        scenario=Scenario(request=request,weights=(cost,time,risk),spare_capacity=spare/100,
            max_stops=int(max_stops),max_hours=max_hours,connection_hours=connection,
            closed_airport=closed or "None",capacity_factor=cap_factor/100,demand_factor=demand_factor,
            allow_partial=partial,use_predictions=predictions,weekend=weekend,weather=weather,
            congestion=congestion,fuel_index=fuel,time_limit=time_limit,llm_provider=provider_for_preset)
        scenario = _with_automatic_prediction_mode(scenario)
        saved_name=save_scenario_profile(name,scenario,flights.to_dict("records"),demand.to_dict("records"))
        return (
            gr.update(choices=list_scenario_profiles(),value=saved_name),
            f"Saved `Scenarios/{saved_name}.json`. It is selected; the previous JSON draft was cleared.",
            gr.update(interactive=False),gr.update(interactive=True),name,
            "",False,
            "New preset selected. Convert its planning note to create a fresh JSON draft.",
            "Preset selected. Convert its planning note, review the JSON, and apply it before optimizing.",
            "🔒 **Not ready:** convert the new preset's planning note, review the JSON, then apply it.",
            gr.update(interactive=False),
        )
    except (ValueError,ValidationError,TypeError,KeyError,AttributeError,OSError) as exc:
        return (
            gr.update(),
            f"Could not save this preset: {str(exc)[:500]} Check the name, scenario settings, and Inputs tables, then try again.",
            gr.update(interactive=conversion_ready is True),gr.update(interactive=True),
            name if isinstance(name,str) else "",
            gr.update(),gr.update(),gr.update(),gr.update(),gr.update(),gr.update(),
        )


def load_run_workspace(run_id,selected_profile=None):
    """Load one saved run consistently into every tab that displays its data."""
    if not run_id:
        scenario_choices=list_scenario_profiles()
        active_profile=selected_profile if selected_profile in scenario_choices else None
        if selected_profile:
            context=(f"### Active scenario preset: `{selected_profile}`\n"
                     "No matching saved run exists. Run-specific results, agent details, and the optimized network are clear. Apply this scenario and optimize to create its run.")
            settings_context=(f"### Active scenario preset\n`{selected_profile}` · no saved run is active. "
                              "Model release information below is the deployed inventory.")
        else:
            context=("### Active workspace: baseline preset\nNo saved run is selected. "
                     "Optimize the current scenario to create a run-specific workspace.")
            settings_context="No saved run is active. Model artifacts are ready for the next optimization."
        return (
            context,context,context,context,context,context,context,context,
            "### No saved run selected", "Select a saved run to view its results.", "", "",
            pd.DataFrame(columns=ROUTE_COLUMNS),None,None,"",
        None,pd.DataFrame(columns=["Metric","Baseline","Optimized","Change"]),None,"",
        None,None,None,None,None,
        gr.update(choices=scenario_choices,value=active_profile),*([gr.update() for _ in range(18)]),
        gr.update(),gr.update(),"",False,
        "Select a saved run to view its saved scenario JSON.",
        "🔒 **Not ready:** convert the planning note, review the JSON, then apply it.",
        "No saved run snapshot is applied.",
        gr.update(interactive=False),gr.update(interactive=True),gr.update(interactive=False),
        "", "",
            "No saved run selected.",pd.DataFrame(columns=ROUTE_COLUMNS),"","","",[],
            gr.update(choices=[],value=None),None,
            settings_context,
        )

    details=load_run_details(run_id)
    report_data=json.loads(details[2])
    snapshot=json.loads(details[3])
    scenario=Scenario.model_validate(snapshot["scenario"])
    input_data=snapshot.get("input_data",{})
    demand=pd.DataFrame(input_data.get("demand",[]),columns=["origin","destination","passengers"])
    flights=pd.DataFrame(input_data.get("flights",[]),columns=["origin","destination","capacity","cost","hours","risk"])
    validation=report_data.get("validation",{})
    solution=report_data.get("solution",{})
    comparison=report_data.get("comparison")
    airport_data,_,_=load_inputs()
    loads={row["flight"]:row["used"] for row in validation.get("capacity",[])}
    plan=report_data.get("plan","")
    if not isinstance(plan,str):
        plan=json.dumps(plan,ensure_ascii=False,indent=2)
    events=report_data.get("execution_log",[])
    log="\n".join(events) if isinstance(events,list) else str(events)
    file_by_name={Path(path).name:path for path in details[5]}
    _, prediction_status, prediction_feedback = automatic_prediction_mode(
        scenario.weekend,scenario.weather,scenario.congestion,scenario.fuel_index
    )
    context=(f"### Active run: `{run_id}`\n"
             f"This run's results, reports, agent trace, and saved snapshot stay active until another optimization or a run selection. "
             f"Synthetic predictions were **{'used' if scenario.use_predictions else 'not used'}**. "
             "Editable Optimize, Inputs, and Simulation controls are for the next optimization.")
    settings_context=(f"### Active run settings\nRun `{run_id}` · provider `{scenario.llm_provider}` · "
                      f"predictions **{'ON' if scenario.use_predictions else 'OFF'}** · "
                      f"solver status **{solution.get('status','UNKNOWN')}**. "
                      "Model release information below is the deployed inventory.")
    saved_profile=snapshot.get("scenario_profile",{})
    profile_name=saved_profile.get("name")
    if not saved_profile.get("matches_preset") or latest_run_for_scenario(profile_name)!=run_id:
        profile_name=None
    # The ordering matches `workspace_outputs` in Frontend.gradio_ui.
    return (
        context,context,context,context,context,context,context,context,
        report_data.get("final_report",""),
        (f"### {validation.get('served',0):,} / {validation.get('demand',0):,} served  ·  "
         f"${validation.get('total_cost',0):,.0f} total cost  ·  "
         f"{validation.get('mean_hours',0):.2f} h mean journey" if validation.get("valid")
         else "### No validated allocation released"),
        plan,log,details[1],network_plot(airport_data,flights.to_dict("records"),loads),
        capacity_plot(validation.get("capacity",[])),
        json.dumps(validation,ensure_ascii=False,indent=2),
        _comparison_figure({"comparison":comparison}) if comparison else None,
        pd.DataFrame(comparison_table_rows(comparison),columns=["Metric","Baseline","Optimized","Change"])
        if comparison else pd.DataFrame(columns=["Metric","Baseline","Optimized","Change"]),
        _model_figure({"scenario":scenario}) if scenario.use_predictions else None,
        ("Model performance was not generated because prediction mode was OFF; model checks and evaluation were skipped."
         if not scenario.use_predictions else ""),
        file_by_name.get("route_allocations.csv"),file_by_name.get("routing_report.json"),
        file_by_name.get("plots.zip"),file_by_name.get("execution.log"),file_by_name.get("scenario.json"),
        gr.update(choices=list_scenario_profiles(),value=profile_name),*scenario_to_control_values(scenario)[:-1],
        demand,flights,"",False,
        "Loaded the selected run's scenario snapshot. Convert and apply a fresh draft before optimizing again.",
        "🔒 **Not ready:** review a fresh conversion and apply it before optimizing.",
        "Viewing the selected run snapshot. Convert and apply a fresh draft before optimizing again.",
        gr.update(interactive=False),gr.update(interactive=True),gr.update(interactive=False),
        prediction_status,prediction_feedback,
        details[0],details[1],
        json.dumps(report_data,ensure_ascii=False,indent=2),
        json.dumps(snapshot,ensure_ascii=False,indent=2),
        details[4],details[5],gr.update(choices=details[6]["choices"],value=None),None,
        settings_context,
    )

def load_run_selection(selected_runs,selected_profile=None):
    """Show run details only when exactly one saved run is selected."""
    selected=selected_runs if isinstance(selected_runs,list) else ([selected_runs] if selected_runs else [])
    if len(selected)!=1 or selected[0]==ALL_RUNS_VALUE:
        return load_run_workspace(None,selected_profile)
    return load_run_workspace(selected[0],selected_profile)


def load_selected_run_plot(selected_runs,plot_name):
    selected=selected_runs if isinstance(selected_runs,list) else ([selected_runs] if selected_runs else [])
    if len(selected)!=1 or selected[0]==ALL_RUNS_VALUE:
        return None
    return load_run_plot(selected[0],plot_name)


def run_routing(request,demand,flights,cost,time,risk,spare,max_stops,max_hours,connection,
                closed,cap_factor,demand_factor,partial,predictions,weekend,weather,congestion,fuel,time_limit,provider,
                scenario_profile=None,conversion_ready=False,model_preparation=None):
    try:
        if conversion_ready is not True:
            raise ValueError("Convert the planning note to JSON, review it, and apply it before optimizing.")
        provider = provider or "none"
        scenario=Scenario(request=request,weights=(cost,time,risk),spare_capacity=spare/100,
            max_stops=int(max_stops),max_hours=max_hours,connection_hours=connection,
            closed_airport=closed or "None",capacity_factor=cap_factor/100,demand_factor=demand_factor,
            allow_partial=partial,use_predictions=predictions,weekend=weekend,weather=weather,
            congestion=congestion,fuel_index=fuel,time_limit=time_limit,llm_provider=provider)
        scenario = _with_automatic_prediction_mode(scenario)
        # Server-side authorization of optional paid provider is enforced in UI options and here.
        from Frontend.settings import allowed_providers
        if provider not in allowed_providers():
            raise ValueError("LLM provider is not configured on this server")
        flight_records=flights.to_dict("records")
        demand_records=demand.to_dict("records")
        profile_info=scenario_profile_match(
            scenario_profile,scenario,flight_records,demand_records
        ) if scenario_profile else scenario_profile_match(
            "custom",scenario,flight_records,demand_records
        )
        state=solve_routing(scenario,flight_records,demand_records,
                            scenario_profile=profile_info)
        if state.get("validation",{}).get("valid"):
            baseline_allocations=shortest_hop_first(state["routes"],state["demand"],state["flights"])
            state["comparison"]=compare_allocations(
                state["solution"].get("allocations",[]),baseline_allocations,state["demand"]
            )
        if scenario.use_predictions and isinstance(model_preparation,dict):
            from Backend.model_store import MODEL_SPECS, model_details
            prepared={}
            for name in MODEL_SPECS:
                item=model_preparation.get(name)
                if not isinstance(item,dict) or item.get("action") not in {"trained","loaded"}:
                    continue
                _,metadata,_=model_details(name)
                if item.get("release_id") and item["release_id"]!=metadata["release_id"]:
                    continue
                prepared[name]={"model":name,"action":item["action"],
                                 "reason":item.get("reason","Verified by the UI preparation step."),
                                 "release_id":metadata["release_id"],
                                 "drift":item.get("drift")}
            if len(prepared)==len(MODEL_SPECS):
                state["model_status"]=prepared
                state["execution_log"]=[line for line in state.get("execution_log",[])
                                         if not line.startswith("Trainer:")]
                state["execution_log"][1:1]=[
                    f"Trainer: {name} {item['action']} — {item['reason']} (release {item['release_id']})."
                    for name,item in prepared.items()
                ]
        # Persistence belongs to this UI callback, which is chained only from
        # the Optimize routing button. All other solver entry points are pure.
        state["exports"]=export_solution(state,output_dir=OPTIMIZED_RUNS_ROOT)
        v=state["validation"]
        report=state["final_report"]+partial_service_guidance(scenario,state["solution"].get("status"))
        allocation=state["solution"]["allocations"] if v["valid"] else []
        table=pd.DataFrame([[r["origin"],r["destination"]," → ".join(r["path"]),r["passengers"],
                    round(r["cost"],2),r["hours"],round(r["risk"],4)] for r in allocation],columns=ROUTE_COLUMNS)
        load={r["flight"]:r["used"] for r in v["capacity"]} if v["valid"] else {}
        airports,_,_=load_inputs()
        safe_caps=[{**r,"used":r["used"] if v["valid"] else 0} for r in v["capacity"]]
        csv_path=state["exports"]["csv"]
        json_path=state["exports"]["json"]
        metrics=(f"### {v['served']:,} / {v['demand']:,} served  ·  "
                 f"${v['total_cost']:,.0f} total cost  ·  {v['mean_hours']:.2f} h mean journey"
                 if v["valid"] else "### No validated allocation released")
        try:
            plot_dir, plot_zip = save_run_plots(
                state,root=OPTIMIZED_RUNS_ROOT,run_id=state["exports"]["run_id"]
            )
            required_outputs = (
                state["exports"]["csv"], state["exports"]["json"],
                state["exports"]["log"], state["exports"]["scenario"], str(plot_zip),
            )
            if not all(Path(path).is_file() for path in required_outputs):
                raise ValueError("Some run files disappeared before the optimization finished. Optimize the route again.")
        except Exception:
            # A UI optimization is one paired run. Roll back the just-written
            # outputs if its plot bundle could not be completed.
            shutil.rmtree(state["exports"]["directory"],ignore_errors=True)
            raise
        run_id=state["exports"]["run_id"]
        saved_runs=list_saved_runs()
        comparison=state.get("comparison")
        return (report,metrics,state["plan"],"\n".join(state["execution_log"]),
                table,network_plot(airports,state["flights"],load),capacity_plot(safe_caps),
                json.dumps(v,ensure_ascii=False,indent=2),
                _comparison_figure(state) if comparison else None,
                pd.DataFrame(comparison_table_rows(comparison),columns=["Metric","Baseline","Optimized","Change"])
                if comparison else pd.DataFrame(columns=["Metric","Baseline","Optimized","Change"]),
                _model_figure({"scenario":scenario}) if scenario.use_predictions else None,
                ("Model performance was not generated because prediction mode was OFF; model checks and evaluation were skipped."
                 if not scenario.use_predictions else ""),
                csv_path,json_path,
                str(plot_zip),state["exports"]["log"],state["exports"]["scenario"],
                gr.update(choices=run_management_choices(saved_runs),value=[run_id]))
    except (ValueError,ValidationError,TypeError,KeyError) as exc:
        raise gr.Error(str(exc)[:600]) from exc
