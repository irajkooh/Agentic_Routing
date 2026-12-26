from Frontend.gradio_ui import create_ui
from Frontend.callbacks import run_routing, require_scenario_apply, partial_service_guidance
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
    assert (ROOT/"Outputs/Workflows/workflow.mmd").read_text()==source
    assert "<svg" in diagram_markup()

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
    report_view=next(c for c in components if c["props"].get("elem_id")=="run-report-view")
    scenario_view=next(c for c in components if c["props"].get("elem_id")=="run-scenario-view")
    log_view=next(c for c in components if c["props"].get("elem_id")=="run-log-view")
    provider=next(c for c in components if c["props"].get("label","").startswith("LLM provider"))
    save_scenario=next(c for c in components if c["props"].get("elem_id")=="save-scenario-button")
    save_help=next(c for c in components if isinstance(c["props"].get("value"),str)
                   and c["props"]["value"].startswith("Save the current settings"))
    assert toggle["props"]["value"] is True
    assert main_tabs["type"]=="tabs"
    assert report_view["type"]==scenario_view["type"]==log_view["type"]=="code"
    assert report_view["props"]["language"]==scenario_view["props"]["language"]=="json"
    assert report_view["props"]["interactive"] is False
    assert scenario_view["props"]["interactive"] is False
    assert log_view["props"]["interactive"] is False
    assert not any(c["props"].get("elem_id") in {"dashboard-run-plots", "dashboard-run-select",
                                                    "dashboard-plot-select", "dashboard-plot-file"}
                   for c in components)
    styles=(ROOT/"Frontend/styles.css").read_text()
    assert '#main-tabs > [role="tabpanel"]' in styles
    assert 'width: min(1320px, calc(100vw - 48px))' in styles
    assert 'width: 100% !important;' in styles
    assert 'height: auto !important;' in styles and 'overflow: visible !important;' in styles
    assert panel["props"]["visible"] is True
    run=next(c for c in components if c["props"].get("value")=="Optimize routing")
    assert run["props"]["interactive"] is False
    assert "Save the current settings and Inputs tables at any time" in save_help["props"]["value"]
    assert save_scenario["props"]["interactive"] is True
    assert "scenario_1" in save_help["props"]["value"]
    assert any(d.get("inputs")==[toggle["id"]] and d.get("outputs")==[panel["id"]] for d in cfg["dependencies"])
    preset_event=next(d for d in cfg["dependencies"] if d.get("inputs")==[profile["id"]])
    assert (profile["id"],"select") in preset_event.get("targets",[])
    assert len(preset_event.get("outputs",[]))==25
    assert provider["id"] not in preset_event.get("outputs",[])
    assert run["id"] in preset_event.get("outputs",[])
    assert any(scenario_json["id"] in d.get("outputs",[]) for d in cfg["dependencies"])
    scenario_apply=next(d for d in cfg["dependencies"]
                        if scenario_json["id"] in d.get("inputs",[]) and len(d.get("outputs",[]))==25)
    assert provider["id"] not in scenario_apply.get("outputs",[])
    assert run["id"] in scenario_apply.get("outputs",[])
    assert len([c for c in components if c["props"].get("elem_id","").startswith("system-faq-")])==10
    assert any(c["props"].get("label")=="Scenario field guide" for c in components)
    assert chat["props"]["type"]=="messages"
    assert provider["props"]["value"] in [choice[1] for choice in provider["props"]["choices"]]
    assert any((save_scenario["id"],"click") in d.get("targets",[]) and len(d.get("outputs",[]))==4
               for d in cfg["dependencies"])
    assert any((run["id"],"click") in d.get("targets",[]) for d in cfg["dependencies"])
    assert any((scenario_json["id"],"change") in d.get("targets",[]) and run["id"] in d.get("outputs",[])
               for d in cfg["dependencies"])
    request=next(c for c in components if c["props"].get("label")=="Routing request / planning note")
    assert any((request["id"],"input") in d.get("targets",[]) and run["id"] in d.get("outputs",[])
               for d in cfg["dependencies"])
    tabs=[c["props"]["label"] for c in components if c["type"]=="tabitem"]
    assert tabs[0:4]==["Workflow","Optimize","Results","Chat"] and "Runs" in tabs
    assert tabs.index("Chat")==tabs.index("Results")+1
    assert any(c["props"].get("label")=="Delete all saved runs" for c in components)
    assert any(c["props"].get("label")=="Runs to delete (select multiple)" for c in components)
    run_picker=next(c for c in components if c["props"].get("label")=="Saved optimization run")
    delete_picker=next(c for c in components if c["props"].get("label")=="Runs to delete (select multiple)")
    assert any((run["id"],"click") in d.get("targets",[]) and run_picker["id"] in d.get("outputs",[])
               and delete_picker["id"] in d.get("outputs",[]) for d in cfg["dependencies"])
    plot_picker=next(c for c in components if c["props"].get("label")=="Select plot")
    plot_event=next(d for d in cfg["dependencies"] if (plot_picker["id"],"input") in d.get("targets",[]))
    assert "window.open" in plot_event.get("js","")
    assert "/gradio_api/file=" in plot_event.get("js","")


def test_pending_plain_language_scenario_disables_optimize_but_keeps_save_available():
    run_update,save_update,message,readiness=require_scenario_apply()
    assert run_update["interactive"] is False
    assert save_update["interactive"] is True
    assert "Preset saving is available at any time" in message
    assert "Not ready" in readiness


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
    monkeypatch.setattr(callbacks,"save_scenario_profile",
        lambda name,scenario,flight_rows,demand_rows: saved.update(name=name) or name)
    monkeypatch.setattr(callbacks,"list_scenario_profiles",lambda:["baseline","scenario_1"])
    result=callbacks.save_dashboard_scenario(
        "scenario_1","Weather note",50,30,20,0,1,12,1,"None",100,1,False,False,
        False,.2,.2,1,15,"none",demand,flights,False,
    )
    assert saved["name"]=="scenario_1"
    assert "scenario_1" in result[1]
    assert result[2]["interactive"] is False

def test_callback_and_exports():
    _,flights,demand=load_inputs()
    result=run_routing("Test",demand,flights,50,30,20,0,1,12,1,"None",100,1,False,False,False,.3,.3,1,15,"none",None,True)
    assert result[7]["valid"] and result[7]["served"]==800
    assert Path(result[8]).read_text(encoding="utf-8-sig").startswith("Origin,Destination")
    assert json.loads(Path(result[9]).read_text())["validation"]["valid"]
    assert Path(result[8]).parent == Path(result[9]).parent == Path(result[11]).parent
    assert Path(result[8]).parent.parent == ROOT/"Outputs"/"Runs"
    assert "Optimization:" in Path(result[11]).read_text()
    snapshot=json.loads(Path(result[12]).read_text())
    assert Path(result[12]).parent == Path(result[8]).parent
    assert Path(result[12]).name == "scenario.json"
    assert snapshot["scenario_profile"]["name"]=="custom"
    assert snapshot["scenario"]["demand_factor"]==1
    assert len(snapshot["input_data"]["flights"])==12
    assert len(snapshot["input_data"]["demand"])==9
    assert Path(result[10]).is_file() and Path(result[10]).name=="plots.zip"
    assert Path(result[10]).parent == Path(result[8]).parent / "plots"


def test_plot_failure_rolls_back_unpaired_output_run(monkeypatch):
    from Frontend import callbacks
    _,flights,demand=load_inputs()
    created={}

    def fail_plot_bundle(state,run_id):
        created["directory"]=Path(state["exports"]["directory"])
        raise RuntimeError("synthetic plot failure")

    monkeypatch.setattr(callbacks,"save_run_plots",fail_plot_bundle)
    with pytest.raises(RuntimeError,match="synthetic plot failure"):
        run_routing("Test",demand,flights,50,30,20,0,1,12,1,"None",100,1,False,False,False,.3,.3,1,15,"none",None,True)
    assert not created["directory"].exists()
