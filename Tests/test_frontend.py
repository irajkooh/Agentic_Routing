from Frontend.gradio_ui import create_ui
from Frontend.callbacks import run_routing, require_scenario_apply, partial_service_guidance, automatic_prediction_mode, automatic_prediction_toggle, begin_optimization, prepare_prediction_models, balance_objective_weights
from Frontend.workflow_view import diagram_markup
from Helpers.data_loader import load_inputs
from Helpers.mermaid_utils import mermaid_source
from Helpers.config import ROOT
from Frontend.system_chat import FAQS
from pathlib import Path
import json
import pytest

def test_mermaid():
    source=mermaid_source()
    assert "supervisor" in source and "disruption" in source
    assert (ROOT/"Frontend/workflow.mmd").read_text()==source
    assert "<svg" in diagram_markup()

def test_app_ui_starts_without_optimized_runs_directory(tmp_path,monkeypatch):
    from Frontend import gradio_ui
    missing_runs=tmp_path/"Optimized_Runs"
    monkeypatch.setattr(gradio_ui,"OPTIMIZED_RUNS_ROOT",missing_runs)
    monkeypatch.setattr(gradio_ui,"list_saved_runs",lambda:[])
    demo=create_ui()
    assert demo is not None
    assert not missing_runs.exists()

def test_app_ui_starts_without_scenarios_or_optimized_runs(tmp_path,monkeypatch):
    from Frontend import gradio_ui
    from Helpers import scenario_profiles
    monkeypatch.setattr(scenario_profiles,"SCENARIO_DIR",tmp_path/"Scenarios")
    monkeypatch.setattr(gradio_ui,"list_scenario_profiles",lambda:[])
    monkeypatch.setattr(gradio_ui,"OPTIMIZED_RUNS_ROOT",tmp_path/"Optimized_Runs")
    monkeypatch.setattr(gradio_ui,"list_saved_runs",lambda:[])
    demo=create_ui()
    assert demo is not None
    assert not (tmp_path/"Scenarios").exists()
    assert not (tmp_path/"Optimized_Runs").exists()

def test_gradio_controls():
    demo=create_ui()
    cfg=demo.config
    components=cfg["components"]
    main_tabs=next(c for c in components if c["props"].get("elem_id")=="main-tabs")
    toggle=next(c for c in components if c["props"].get("elem_id")=="workflow-toggle")
    panel=next(c for c in components if c["props"].get("elem_id")=="workflow-panel")
    profile=next(c for c in components if c["props"].get("elem_id")=="scenario-profile")
    scenario_json=next(c for c in components if c["props"].get("elem_id")=="scenario-json-editor")
    chat=next(c for c in components if c["props"].get("elem_id")=="system-help-chat")
    chat_submit=next(d for d in cfg["dependencies"] if d.get("api_name")=="begin_chat_question")
    chat_memory=next(c for c in components if c["type"]=="state" and c["id"] in chat_submit["inputs"])
    chat_question=next(c for c in components if c["props"].get("elem_id")=="chat-question-input")
    copy_chat=next(c for c in components if c["props"].get("elem_id")=="copy-conversation-button")
    report_view=next(c for c in components if c["props"].get("elem_id")=="run-report-view")
    scenario_view=next(c for c in components if c["props"].get("elem_id")=="run-scenario-view")
    validation_view=next(c for c in components if c["props"].get("label")=="Independent validation and metrics")
    log_view=next(c for c in components if c["props"].get("elem_id")=="run-log-view")
    provider=next(c for c in components if c["props"].get("label","").startswith("LLM provider"))
    prediction_feedback=next(c for c in components if c["props"].get("elem_id")=="prediction-feedback")
    save_scenario=next(c for c in components if c["props"].get("elem_id")=="save-scenario-button")
    apply_scenario=next(c for c in components if c["props"].get("value")=="Apply JSON to controls")
    stop_conversion=next(c for c in components if c["props"].get("elem_id")=="stop-scenario-conversion")
    workspace_context=next(c for c in components if c["props"].get("value","").startswith("### Scenario workspace"))
    settings_context=next(c for c in components if str(c["props"].get("value","" )).startswith("No saved run is selected"))
    save_help=next(c for c in components if isinstance(c["props"].get("value"),str)
                   and c["props"]["value"].startswith("Save the current settings"))
    assert toggle["props"]["value"] is True
    assert main_tabs["type"]=="tabs"
    assert report_view["type"]==scenario_view["type"]=="code"
    assert report_view["props"]["language"]==scenario_view["props"]["language"]=="json"
    assert validation_view["type"]=="code" and validation_view["props"]["language"]=="json"
    assert report_view["props"]["interactive"] is False
    assert scenario_view["props"]["interactive"] is False
    assert log_view["type"]=="code"
    assert log_view["props"]["interactive"] is False
    assert not any(c["props"].get("elem_id") in {"dashboard-run-plots", "dashboard-run-select",
                                                    "dashboard-plot-select", "dashboard-plot-file"}
                   for c in components)
    styles=(ROOT/"Frontend/styles.css").read_text()
    assert '#main-tabs > [role="tabpanel"]' in styles
    assert 'width: min(1320px, calc(100vw - 48px))' in styles
    assert 'width: 100% !important;' in styles
    assert 'height: auto !important;' in styles and 'overflow: visible !important;' in styles
    assert "#chat-question-input input:disabled" in styles and "#2563eb" in styles
    assert panel["props"]["visible"] is True
    run=next(c for c in components if c["props"].get("value")=="Optimize routing")
    assert run["props"]["interactive"] is False
    assert "Save the current settings and Inputs tables at any time" in save_help["props"]["value"]
    assert save_scenario["props"]["interactive"] is True
    assert apply_scenario["props"]["interactive"] is False
    assert prediction_feedback["props"].get("value") in (None, "")
    assert "date/time and UTC offset" in save_help["props"]["value"]
    assert any(d.get("inputs")==[toggle["id"]] and d.get("outputs")==[panel["id"]] for d in cfg["dependencies"])
    run_picker=next(c for c in components if c["props"].get("elem_id")=="saved-run-selector")
    delete_confirmation=next(c for c in components
                             if c["props"].get("label","").startswith("I understand this deletes the selected runs"))
    preset_event=next(d for d in cfg["dependencies"]
                      if (profile["id"],"select") in d.get("targets",[]))
    assert preset_event.get("inputs")==[profile["id"],delete_confirmation["id"]]
    assert (profile["id"],"select") in preset_event.get("targets",[])
    assert len(preset_event.get("outputs",[]))==33
    assert preset_event.get("api_name")=="load_selected_scenario_preset"
    assert provider["id"] not in preset_event.get("outputs",[])
    assert run["id"] in preset_event.get("outputs",[])
    assert run_picker["id"] in preset_event.get("outputs",[])
    network=next(c for c in components if c["props"].get("label")=="Routing network")
    assert network["id"] in preset_event.get("outputs",[])
    preset_workspace=next(d for d in cfg["dependencies"] if d.get("trigger_after")==preset_event["id"])
    assert preset_workspace.get("api_name")=="load_run_selection"
    assert len(preset_workspace["outputs"])==65
    assert any(scenario_json["id"] in d.get("outputs",[]) for d in cfg["dependencies"])
    conversion_status=next(c for c in components if c["props"].get("value")=="Conversion status appears here.")
    convert_button=next(c for c in components if c["props"].get("value")=="Convert text to scenario JSON")
    convert_event=next(d for d in cfg["dependencies"] if (convert_button["id"],"click") in d.get("targets",[]))
    assert convert_event.get("queue") is not False
    assert conversion_status["id"] in convert_event.get("outputs",[])
    assert run["id"] in convert_event.get("outputs",[])
    assert apply_scenario["id"] in convert_event.get("outputs",[])
    stop_event=next(d for d in cfg["dependencies"]
                    if (stop_conversion["id"],"click") in d.get("targets",[]) and d.get("cancels"))
    assert convert_event["id"] in stop_event.get("cancels",[])
    stop_feedback_event=next(d for d in cfg["dependencies"]
                             if (stop_conversion["id"],"click") in d.get("targets",[])
                             and d.get("outputs"))
    assert conversion_status["id"] in stop_feedback_event.get("outputs",[])
    scenario_apply=next(d for d in cfg["dependencies"]
                        if scenario_json["id"] in d.get("inputs",[]) and len(d.get("outputs",[]))==28)
    assert provider["id"] not in scenario_apply.get("outputs",[])
    assert run["id"] in scenario_apply.get("outputs",[])
    assert apply_scenario["id"] in scenario_apply.get("outputs",[])
    assert len([c for c in components if c["props"].get("elem_id","").startswith("system-faq-")])==10
    assert any(c["props"].get("label")=="Scenario field guide" for c in components)
    assert chat["props"]["type"]=="messages"
    assert chat_memory["id"] in chat_submit["inputs"]
    assert chat["id"] not in chat_submit["inputs"]
    assert chat_memory["id"] in chat_submit["outputs"]
    copy_event=next(d for d in cfg["dependencies"] if (copy_chat["id"],"click") in d.get("targets",[]))
    assert copy_event.get("inputs")==[chat["id"]]
    assert "navigator.clipboard.writeText(transcript)" in copy_event.get("js","")
    assert "Copied ${messages?.length || 0} messages." in copy_event.get("js","")
    assert provider["props"].get("value") is None
    save_event=next(d for d in cfg["dependencies"] if d.get("api_name")=="save_dashboard_scenario")
    assert (save_scenario["id"],"click") in save_event.get("targets",[])
    assert len(save_event.get("outputs",[]))==11
    assert run_picker["id"] not in save_event.get("outputs",[])
    assert not any(d.get("trigger_after")==save_event["id"] for d in cfg["dependencies"])
    assert any((run["id"],"click") in d.get("targets",[]) for d in cfg["dependencies"])
    assert any((scenario_json["id"],"change") in d.get("targets",[]) and run["id"] in d.get("outputs",[])
               for d in cfg["dependencies"])
    request=next(c for c in components if c["props"].get("label")=="Routing request / planning note")
    assert any((request["id"],"input") in d.get("targets",[]) and run["id"] in d.get("outputs",[])
               for d in cfg["dependencies"])
    tabs=[c["props"]["label"] for c in components if c["type"]=="tabitem"]
    assert tabs[0:4]==["Workflow","Optimize","Results","Chat"] and "Runs" in tabs
    assert tabs.index("Chat")==tabs.index("Results")+1
    assert not any(c["props"].get("label")=="Delete all saved runs" for c in components)
    assert run_picker["props"].get("multiselect") is False
    assert "select multiple or All saved runs to delete" in run_picker["props"].get("label","")
    prediction_step=next(d for d in cfg["dependencies"] if (run["id"],"click") in d.get("targets",[]))
    optimize_step=next(d for d in cfg["dependencies"] if d.get("trigger_after")==prediction_step["id"])
    run_step=next(d for d in cfg["dependencies"] if d.get("trigger_after")==optimize_step["id"])
    assert prediction_feedback["id"] in prediction_step.get("outputs",[])
    scenario_input_ids={c["id"] for c in components if c["props"].get("label") in {
        "Weekend demand forecast", "Weather severity", "Congestion", "Fuel price index"}}
    prediction_toggle_id=next(c["id"] for c in components
                              if c["props"].get("label")=="Use synthetic demand, risk and cost predictions (automatic)")
    change_events=[event for event in cfg["dependencies"]
                   if any(target[0] in scenario_input_ids and target[1]=="change"
                          for target in event.get("targets",[]))]
    assert len(change_events)==4
    assert all(event.get("outputs")==[prediction_toggle_id] for event in change_events)
    assert run["id"] in prediction_step.get("outputs",[])
    assert "button.disabled = true" in prediction_step.get("js","")
    assert optimize_step.get("api_name")=="prepare_prediction_models"
    model_progress=next(c for c in components if c["props"].get("elem_id")=="model-preparation-feedback")
    assert model_progress["id"] in prediction_step.get("outputs",[])
    assert model_progress["id"] in optimize_step.get("outputs",[])
    assert run_step.get("api_name") is False
    assert run_picker["id"] in run_step.get("outputs",[])
    delete_mode=next(d for d in cfg["dependencies"]
                     if (delete_confirmation["id"],"change") in d.get("targets",[]))
    assert delete_mode.get("api_name")=="update_run_delete_mode"
    assert run_picker["id"] in delete_mode.get("outputs",[])
    runs_tab=next(c for c in components if c["type"]=="tabitem" and c["props"].get("label")=="Runs")
    tab_reset=next(d for d in cfg["dependencies"]
                   if (runs_tab["id"],"select") in d.get("targets",[]))
    assert tab_reset.get("api_name","").startswith("reset_run_selection")
    assert delete_confirmation["id"] in tab_reset.get("outputs",[])
    workspace_event=next(d for d in cfg["dependencies"] if d.get("inputs")==[run_picker["id"],profile["id"]])
    assert workspace_event.get("api_name")=="load_run_selection" and len(workspace_event["outputs"])==65
    assert profile["props"].get("value") is None
    assert run_picker["props"].get("value") is None
    plot_picker=next(c for c in components if c["props"].get("label")=="Select plot")
    assert plot_picker["props"].get("value") is None
    provider_picker=next(c for c in components if c["props"].get("label","").startswith("LLM provider"))
    assert provider_picker["props"].get("value") is None
    assert next(c for c in components if c["props"].get("label")=="Airport closure")["props"].get("value") is None
    workflow_context=next(c for c in components if str(c["props"].get("value","")).startswith("### Scenario workspace"))
    chat_context=next(c for c in components if c["type"]=="markdown" and "Independent of the selected optimization run" in str(c["props"].get("value","")))
    assert chat_context["id"] not in workspace_event["outputs"]
    chat_send=next(c for c in components if c["props"].get("value")=="Ask")
    chat_send_event=next(d for d in cfg["dependencies"] if (chat_send["id"],"click") in d.get("targets",[]))
    assert chat_send_event.get("api_name").startswith("begin_chat_question")
    assert chat_send_event.get("queue") is False
    assert "field.value = \"Thinking...\"" in chat_send_event.get("js", "")
    assert "dispatchEvent" not in chat_send_event.get("js", "")
    assert "field.disabled" not in chat_send_event.get("js", "")
    assert chat["id"] in chat_send_event["outputs"]
    assert chat_memory["id"] in chat_send_event["outputs"]
    assert chat_question["id"] in chat_send_event["outputs"]
    chat_submit_event=next(d for d in cfg["dependencies"] if (chat_question["id"],"submit") in d.get("targets",[]))
    assert "field.value = \"Thinking...\"" in chat_submit_event.get("js", "")
    assert not any(c["props"].get("elem_id")=="chat-thinking-status" for c in components)
    answer_event=next(d for d in cfg["dependencies"] if d.get("trigger_after")==chat_send_event["id"])
    assert answer_event.get("api_name").startswith("stream_finish_chat_question")
    assert answer_event.get("queue") is True
    assert chat_memory["id"] in answer_event["outputs"]
    assert chat_question["id"] in answer_event["outputs"]
    finish_event=next(d for d in cfg["dependencies"] if d.get("trigger_after")==answer_event["id"])
    assert finish_event.get("api_name").startswith("finish_chat_display")
    assert finish_event.get("queue") is False
    assert finish_event.get("outputs")==[chat_question["id"],chat_send["id"]]
    # A full Gradio progress overlay hides the textbox even while its value
    # is still "Thinking...". Check every way of asking a question.
    triggers = [(chat_question["id"], "submit"), (chat_send["id"], "click")]
    triggers.extend((c["id"], "click") for c in components
                    if c["props"].get("elem_id", "").startswith("system-faq-"))
    for trigger in triggers:
        start = next(d for d in cfg["dependencies"] if trigger in d["targets"])
        stream = next(d for d in cfg["dependencies"] if d.get("trigger_after") == start["id"])
        finish = next(d for d in cfg["dependencies"] if d.get("trigger_after") == stream["id"])
        for event in (start, stream, finish):
            assert event["show_progress"] == "hidden", (trigger, event["api_name"])
    clear_chat=next(c for c in components if c["props"].get("value")=="Clear conversation")
    clear_event=next(d for d in cfg["dependencies"] if (clear_chat["id"],"click") in d.get("targets",[]))
    assert chat["id"] in clear_event.get("outputs",[])
    assert chat_memory["id"] in clear_event.get("outputs",[])
    chat_help=next(c for c in components if c["type"]=="markdown" and "Chat remembers recent messages" in str(c["props"].get("value","")))
    assert "short-lived answer cache" in chat_help["props"]["value"]
    for component_id in (workflow_context["id"],workspace_context["id"],settings_context["id"],report_view["id"],
                         scenario_view["id"],log_view["id"]):
        assert component_id in workspace_event["outputs"]
    plot_picker=next(c for c in components if c["props"].get("label")=="Select plot")
    plot_event=next(d for d in cfg["dependencies"] if (plot_picker["id"],"input") in d.get("targets",[]))
    assert "window.open" in plot_event.get("js","")
    assert "runIds.length === 1 ? runIds[0]" in plot_event.get("js","")
    assert ": runIds;" in plot_event.get("js","")
    assert "font-weight: 700" in styles
    assert '#main-tabs button[role="tab"]' in styles
    assert "color: #0f766e !important" in styles
    assert "/gradio_api/file=" in plot_event.get("js","")


def test_pending_plain_language_scenario_disables_optimize_but_keeps_save_available():
    run_update,save_update,message,readiness,apply_update=require_scenario_apply()
    assert run_update["interactive"] is False
    assert save_update["interactive"] is True
    assert apply_update["interactive"] is False
    assert "Preset saving is available at any time" in message
    assert "Not ready" in readiness


def test_optimize_click_immediately_locks_button_until_scenario_is_applied():
    prediction_toggle,prediction_status,prediction_notice,run_update,model_feedback,model_status=begin_optimization(False,.3,.3,1.0)
    assert prediction_toggle["value"] is False
    assert "Prediction mode: OFF" in prediction_status
    assert "Prediction decision: OFF" in prediction_notice
    assert run_update["interactive"] is False
    assert model_status == {}
    assert model_feedback == ""


def test_objective_weight_inputs_stay_balanced_to_one_hundred_percent():
    cost,time,risk=balance_objective_weights("cost",60,30,10)
    assert (cost,time,risk)==(60,30,10)
    assert cost+time+risk==100
    cost,time,risk=balance_objective_weights("time",50,50,0)
    assert (cost,time,risk)==(50,50,0)
    assert cost+time+risk==100
    cost,time,risk=balance_objective_weights("cost",40,0,0)
    assert (cost,time,risk)==(40,30,30)
    assert cost+time+risk==100


def test_model_preparation_status_streams_model_specific_actions(monkeypatch):
    import Frontend.callbacks as callbacks
    monkeypatch.setattr(callbacks,"load_artifact",lambda name:object())
    monkeypatch.setattr(callbacks,"model_details",lambda name:({}, {"release_id":f"release-{name}"}, {}))
    drift={"available":True,"columns_match":True,"previous_rows":100,"current_rows":100,
           "row_count_change_fraction":0.0,"changed_row_fraction":0.08,
           "stats":{"base":{"mean_shift_old_std":0.25,"std_change_fraction":0.1}}}
    stable={**drift,"changed_row_fraction":0.0,
            "stats":{"base":{"mean_shift_old_std":0.0,"std_change_fraction":0.0}}}
    monkeypatch.setattr(callbacks,"preview_model_action",lambda name:
                        ("train","more than 5% of training rows changed",drift) if name=="Demand"
                        else ("load","training data unchanged or within drift thresholds",stable))
    monkeypatch.setattr(callbacks,"ensure_demand_model",lambda:{"action":"trained","reason":"more than 5% of training rows changed","release_id":"release-Demand"})
    monkeypatch.setattr(callbacks,"ensure_cost_model",lambda:{"action":"loaded","reason":"training data unchanged or within drift thresholds","release_id":"release-Cost"})
    monkeypatch.setattr(callbacks,"ensure_risk_model",lambda:{"action":"loaded","reason":"training data unchanged or within drift thresholds","release_id":"release-Risk"})
    updates=list(prepare_prediction_models(True))
    assert len(updates)==9
    assert "Demand drift values" in updates[0][0]
    assert "8.0% row contents changed" in updates[0][0]
    assert "base: mean shift 0.250 prior SD" in updates[0][0]
    assert "Demand: retraining started" in updates[1][0]
    assert "Demand model trained and verified" in updates[2][0]
    assert "Risk model loaded and verified" in updates[-1][0]
    assert updates[-1][1]["Demand"]["action"]=="trained"
    assert updates[-1][1]["Cost"]["action"]=="loaded"


def test_model_preparation_status_clears_when_predictions_are_off():
    assert list(prepare_prediction_models(False)) == [("",{})]


@pytest.mark.parametrize("weekend,weather,congestion,fuel,expected", [
    (False,.3,.3,1.0,False),
    (True,.3,.3,1.0,True),
    (False,.8,.3,1.0,True),
    (False,.3,.1,1.0,True),
    (False,.3,.3,1.2,True),
])
def test_prediction_mode_is_automatic_from_scenario_model_inputs(weekend,weather,congestion,fuel,expected):
    toggle,message,notice=automatic_prediction_mode(weekend,weather,congestion,fuel)
    assert toggle["value"] is expected
    assert ("Prediction mode: ON" in message) is expected
    assert ("Prediction decision: ON" in notice) is expected
    if expected:
        assert "synthetic models estimate demand, cost, and risk" in message
    else:
        assert "editable table values directly" in message
        assert "demand multiplier still applies" in message


def test_prediction_status_explains_which_scenario_setting_enabled_models():
    _,message,notice=automatic_prediction_mode(False,.8,.3,1.0)
    assert "weather severity is 0.8 (default 0.3)" in message
    assert "Prediction decision: ON" in notice


def test_prediction_input_changes_only_update_the_automatic_checkbox():
    assert automatic_prediction_toggle(False,.8,.3,1.0)["value"] is True


def test_scenario_conversion_failure_is_shown_inline_and_keeps_optimize_disabled(monkeypatch):
    from Frontend import callbacks, settings
    _,flights,_=load_inputs()
    monkeypatch.setattr(settings,"allowed_providers",lambda:["none","ollama"])
    monkeypatch.setattr(callbacks,"scenario_json_from_text",
        lambda *args,**kwargs: (_ for _ in ()).throw(ValueError("Ollama timed out; check the model.")))
    result=callbacks.convert_request_to_scenario_json(
        "Weekend demand",50,30,20,0,1,12,1,"None",100,1,False,False,
        False,.3,.3,1,15,"ollama",flights,
    )
    assert result[0]=="" and result[1] is False
    assert "Ollama timed out" in result[2]
    assert result[3]["interactive"] is False


def test_scenario_conversion_uses_only_configured_provider_when_picker_is_blank(monkeypatch):
    from Frontend import callbacks, settings
    _,flights,_=load_inputs()
    selected=[]
    monkeypatch.setattr(settings,"allowed_providers",lambda:["none","ollama"])
    monkeypatch.setattr(callbacks,"scenario_json_from_text",
        lambda request,base,provider,*args,**kwargs: selected.append(provider) or base)
    result=callbacks.convert_request_to_scenario_json(
        "Weekend demand",50,30,20,0,1,12,1,None,100,1,False,False,
        False,.3,.3,1,15,None,flights,
    )
    assert selected==["ollama"]
    assert result[1] is True
    assert "Conversion complete" in result[2]


def test_stop_scenario_conversion_returns_recoverable_disabled_state():
    from Frontend.callbacks import stop_scenario_conversion

    result=stop_scenario_conversion()
    assert result[1] is False
    assert "Conversion stopped" in result[2]
    assert result[3]["interactive"] is False
    assert "conversion was stopped" in result[4]
    assert result[5]["interactive"] is False
    assert "Not ready" in result[4]


def test_optimize_callback_rejects_unapplied_scenario():
    _,flights,demand=load_inputs()
    with pytest.raises(Exception,match="review it, and apply it"):
        run_routing("Test",demand,flights,50,30,20,0,1,12,1,"None",100,1,False,False,False,.3,.3,1,15,"none")


def test_infeasible_full_service_report_suggests_explicit_partial_recovery():
    from Backend.schemas import Scenario
    message=partial_service_guidance(Scenario(closed_airport="SEA"),"INFEASIBLE")
    assert "You can turn on **Allow partial service** in the Simulation tab and optimize again" in message
    assert "because closing SEA" in message
    assert partial_service_guidance(Scenario(allow_partial=True),"INFEASIBLE")==""
    assert partial_service_guidance(Scenario(),"OPTIMAL")==""


def test_dashboard_preset_can_be_saved_before_scenario_apply(monkeypatch):
    from Frontend import callbacks
    _,flights,demand=load_inputs()
    saved={}
    timestamped_name="scenario_1 20261226 114500-UTC offset -0600 7b5a19ce"
    monkeypatch.setattr(callbacks,"save_scenario_profile",
        lambda name,scenario,flight_rows,demand_rows: saved.update(name=name) or timestamped_name)
    monkeypatch.setattr(callbacks,"list_scenario_profiles",lambda:["baseline 20261224 112426-UTC offset -0600 1a2b3c4d",timestamped_name])
    result=callbacks.save_dashboard_scenario(
        "scenario_1","Weather note",50,30,20,0,1,12,1,"None",100,1,False,False,
        False,.2,.2,1,15,"none",demand,flights,False,
    )
    assert saved["name"]=="scenario_1"
    assert timestamped_name in result[1]
    assert result[2]["interactive"] is False
    assert result[4]=="scenario_1"
    assert result[5]=="" and result[6] is False
    assert len(result)==11


def test_selecting_scenario_preset_clears_previous_conversion_draft(monkeypatch):
    from Frontend import callbacks
    from Backend.schemas import Scenario

    scenario=Scenario(request="Weather note")
    monkeypatch.setattr(callbacks,"load_scenario_profile",lambda name:{
        "scenario":scenario,
        "input_data":{"demand":[{"origin":"ORD","destination":"ATL","passengers":8}],
                      "flights":[{"origin":"ORD","destination":"ATL","capacity":10,"cost":100,"hours":2,"risk":.2}]},
    })
    monkeypatch.setattr(callbacks,"latest_run_for_scenario",lambda name:None)
    monkeypatch.setattr(callbacks,"list_saved_runs",lambda:[])
    values=callbacks.load_scenario_preset("weather preset")
    assert len(values)==32
    assert values[28]==""
    assert "fresh JSON draft" in values[29]
    assert values[30] is None and values[31]["value"] is None


def test_stale_deleted_scenario_selection_is_cleared(monkeypatch):
    from Frontend import callbacks
    monkeypatch.setattr(callbacks,"list_scenario_profiles",lambda:["scenario_1"])
    values=callbacks.load_selected_scenario_preset("scenario_6 deleted preset")
    assert len(values)==33
    assert values[-1]["choices"]==["scenario_1"]
    assert values[-1]["value"] is None

def test_dashboard_preset_validation_is_inline_and_provider_optional(monkeypatch):
    from Frontend import callbacks
    _,flights,demand=load_inputs()
    called=[]
    timestamped_name="scenario_2 20261226 114501-UTC offset -0600 8c4f21b6"
    monkeypatch.setattr(callbacks,"save_scenario_profile",
        lambda *args: called.append(args) or timestamped_name)
    monkeypatch.setattr(callbacks,"list_scenario_profiles",lambda:["baseline 20261224 112426-UTC offset -0600 1a2b3c4d",timestamped_name])
    blank=callbacks.save_dashboard_scenario(
        "   ","Weather note",50,30,20,0,1,12,1,"None",100,1,False,False,
        False,.2,.2,1,15,"none",demand,flights,False,
    )
    assert "Enter a scenario name" in blank[1]
    assert not called
    saved=callbacks.save_dashboard_scenario(
        "scenario_2","Weather note",50,30,20,0,1,12,1,"None",100,1,False,False,
        False,.2,.2,1,15,"none",demand,flights,False,
    )
    assert len(called)==1
    assert called[0][1].llm_provider=="none"
    assert f"Saved `Scenarios/{timestamped_name}.json`" in saved[1]


def test_saved_run_loads_its_scenario_inputs_and_outputs_across_workspace(monkeypatch):
    import json
    import pandas as pd
    import gradio as gr
    from Frontend import callbacks
    from Backend.schemas import Scenario

    scenario=Scenario(request="Run specific scenario",demand_factor=1.25,weekend=True,weather=.8,
                      llm_provider="none")
    allocations=pd.DataFrame([{
        "Origin":"ORD","Destination":"ATL","Path":"ORD → ATL","Passengers":8,
        "Cost/person":100.0,"Hours/person":2.0,"Expected delayed legs/person":.2,
    }])
    report={
        "final_report":"### Validated saved result",
        "plan":"Saved run plan",
        "execution_log":["Saved agent event"],
        "solution":{"status":"OPTIMAL"},
        "validation":{"valid":True,"served":8,"demand":8,"total_cost":800,
                      "mean_hours":2.0,"capacity":[]},
    }
    snapshot={"scenario":scenario.model_dump(mode="json"),"input_data":{
        "demand":[{"origin":"ORD","destination":"ATL","passengers":8}],
        "flights":[{"origin":"ORD","destination":"ATL","capacity":10,"cost":100,"hours":2,"risk":.2}],
    }}
    details=("Run summary",allocations,json.dumps(report),json.dumps(snapshot),"Saved agent event\n",
             ["/tmp/route_allocations.csv","/tmp/routing_report.json","/tmp/plots.zip",
              "/tmp/execution.log","/tmp/scenario.json"],
             gr.update(choices=["01_network.html"],value="01_network.html"),"/tmp/01_network.html")
    monkeypatch.setattr(callbacks,"load_run_details",lambda run_id: details)

    values=callbacks.load_run_workspace("run-id")
    assert len(values)==65
    assert "run-id" in values[0]
    assert "run-id" in values[3]
    assert "run-id" in values[5]
    assert values[8]=="### Validated saved result"
    assert values[10]=="Saved run plan" and values[11]=="Saved agent event"
    assert json.loads(values[15])==report["validation"]
    assert "\n  \"capacity\": [" in values[15] and "root=" not in values[15]
    assert values[26]=="Run specific scenario"
    assert values[36]==1.25
    assert values[44].iloc[0].passengers==8
    assert values[45].iloc[0].origin=="ORD"
    assert values[46]==""
    assert values[47] is False
    assert values[51]["interactive"] is False
    assert values[56]=="Run summary"
    assert json.loads(values[58])==report
    assert json.loads(values[59])["scenario"]["request"]=="Run specific scenario"
    assert "\n  \"validation\": {" in values[58]
    assert "\n  \"input_data\": {" in values[59]
    assert values[62]["value"] is None and values[63] is None
    assert values[64].startswith("### Active run settings")
    assert "Prediction decision: ON" in values[55]


def test_empty_workspace_has_no_prediction_decision():
    from Frontend import callbacks
    values=callbacks.load_run_workspace(None)
    assert len(values)==65
    assert values[13] is None
    assert values[54]=="" and values[55]==""
    assert values[58]=="" and values[59]==""
    assert values[62]["value"] is None and values[63] is None

def test_callback_and_exports(tmp_path,monkeypatch):
    from Frontend import callbacks
    from Helpers.export_utils import export_solution
    from Helpers.plot_manager import save_run_plots

    output_root=tmp_path/"Optimized_Runs"
    monkeypatch.setattr(callbacks,"OPTIMIZED_RUNS_ROOT",output_root)
    monkeypatch.setattr(callbacks,"export_solution",
        lambda state,output_dir:export_solution(state,output_dir=output_dir))
    monkeypatch.setattr(callbacks,"save_run_plots",
        lambda state,root,run_id:save_run_plots(state,root=root,run_id=run_id))
    monkeypatch.setattr(callbacks,"list_saved_runs",
        lambda:[path.name for path in output_root.iterdir() if path.is_dir()])
    _,flights,demand=load_inputs()
    result=run_routing("Test",demand,flights,50,30,20,0,1,12,1,"None",100,1,False,False,False,.3,.3,1,15,"none",None,True)
    validation=json.loads(result[7])
    assert validation["valid"] and validation["served"]==800
    assert "\n  \"capacity\": [" in result[7] and "root=" not in result[7]
    assert result[8] is not None
    assert len(result[9])==6
    assert result[10] is None
    assert "prediction mode was OFF" in result[11]
    assert Path(result[12]).read_text(encoding="utf-8-sig").startswith("Origin,Destination")
    report=json.loads(Path(result[13]).read_text())
    assert report["validation"]["valid"] and "comparison" in report
    assert Path(result[12]).parent == Path(result[13]).parent == Path(result[15]).parent
    assert Path(result[12]).parent.parent == output_root
    assert "Optimization:" in Path(result[15]).read_text()
    assert "Prediction mode: OFF" in Path(result[15]).read_text()
    snapshot=json.loads(Path(result[16]).read_text())
    assert Path(result[16]).parent == Path(result[12]).parent
    assert Path(result[16]).name == "scenario.json"
    assert snapshot["scenario_profile"]["name"]=="custom"
    assert snapshot["scenario"]["demand_factor"]==1
    assert len(snapshot["input_data"]["flights"])==12
    assert len(snapshot["input_data"]["demand"])==9
    assert Path(result[14]).is_file() and Path(result[14]).name=="plots.zip"
    assert Path(result[14]).parent == Path(result[12]).parent / "plots"


def test_plot_failure_rolls_back_unpaired_output_run(tmp_path,monkeypatch):
    from Frontend import callbacks
    from Helpers.export_utils import export_solution
    _,flights,demand=load_inputs()
    created={}
    output_root=tmp_path/"Optimized_Runs"
    monkeypatch.setattr(callbacks,"OPTIMIZED_RUNS_ROOT",output_root)
    monkeypatch.setattr(callbacks,"export_solution",
        lambda state,output_dir:export_solution(state,output_dir=output_dir))

    def fail_plot_bundle(state,root,run_id):
        created["directory"]=Path(state["exports"]["directory"])
        raise RuntimeError("synthetic plot failure")

    monkeypatch.setattr(callbacks,"save_run_plots",fail_plot_bundle)
    with pytest.raises(RuntimeError,match="synthetic plot failure"):
        run_routing("Test",demand,flights,50,30,20,0,1,12,1,"None",100,1,False,False,False,.3,.3,1,15,"none",None,True)
    assert not created["directory"].exists()
