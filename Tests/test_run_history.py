import json

import pytest

from Helpers import run_history


def _write_run(root, run_id):
    directory=root/run_id
    (directory/"plots").mkdir(parents=True)
    report={"created_at_utc":"2026-12-24T18:00:00+00:00",
            "solution":{"status":"OPTIMAL"},
            "validation":{"valid":True,"served":12,"demand":12}}
    snapshot={"run_id":run_id,"scenario":{"request":"Example"},
              "input_data":{"flights":[],"demand":[]}}
    (directory/"routing_report.json").write_text(json.dumps(report))
    (directory/"scenario.json").write_text(json.dumps(snapshot))
    (directory/"route_allocations.csv").write_text(
        "Origin,Destination,Path,Passengers,Cost/person,Hours/person,Expected delayed legs/person\n"
    )
    (directory/"execution.log").write_text("Optimization complete\n")
    (directory/"plots"/"01_network.html").write_text("<html></html>")
    (directory/"plots"/"01_network.svg").write_text("<svg></svg>")
    (directory/"plots"/"plots.zip").write_text("zip")


def test_run_history_lists_and_loads_timestamped_artifacts(tmp_path,monkeypatch):
    run_id="20261224T180000Z-optimization-test0001"
    _write_run(tmp_path,run_id)
    monkeypatch.setattr(run_history,"OPTIMIZED_RUNS_ROOT",tmp_path)
    assert run_history.list_saved_runs()==[run_id]
    summary,routes,report,scenario,log,files,plots,plot=run_history.load_run_details(run_id)
    assert run_id in summary and "OPTIMAL" in summary
    assert "**Prediction data:** **NOT USED**" in summary
    assert "editable table demand, cost, and risk values" in summary
    assert routes.empty and json.loads(report)["solution"]["status"]=="OPTIMAL"
    assert json.loads(scenario)["run_id"]==run_id and log=="Optimization complete\n"
    assert report.startswith('{\n  "created_at_utc"') and scenario.startswith('{\n  "run_id"')
    assert len(files)==7 and plots["value"]=="01_network.html"
    assert plots["choices"]==["01_network.html","01_network.svg"]
    assert plot.endswith("01_network.html")
    assert run_history.load_run_plot(run_id,"01_network.html")==plot
    assert run_history.load_run_plot(run_id,"01_network.svg").endswith("01_network.svg")
    with pytest.raises(ValueError,match="HTML or SVG"):
        run_history.load_run_plot(run_id,"plots.zip")


def test_latest_run_for_scenario_requires_current_preset_to_match_saved_snapshot(tmp_path,monkeypatch):
    from Helpers import scenario_profiles
    from Backend.schemas import Scenario

    run_id="20261224T180000Z-optimization-scenario0001"
    _write_run(tmp_path,run_id)
    snapshot_path=tmp_path/run_id/"scenario.json"
    snapshot=json.loads(snapshot_path.read_text())
    snapshot["scenario"]=Scenario(request="Example").model_dump(mode="json")
    snapshot["scenario_profile"]={"name":"weather preset","matches_preset":True}
    snapshot_path.write_text(json.dumps(snapshot))
    monkeypatch.setattr(run_history,"OPTIMIZED_RUNS_ROOT",tmp_path)
    profile={"scenario":Scenario(request="Example"),"input_data":{"flights":[],"demand":[]}}
    monkeypatch.setattr(scenario_profiles,"load_scenario_profile",lambda name:profile)
    assert run_history.latest_run_for_scenario("weather preset")==run_id
    profile["scenario"]=Scenario(request="Changed after this run")
    assert run_history.latest_run_for_scenario("weather preset") is None


def test_run_history_summary_explains_when_synthetic_predictions_were_used(tmp_path,monkeypatch):
    run_id="20261224T180000Z-optimization-predict0001"
    _write_run(tmp_path,run_id)
    scenario_path=tmp_path/run_id/"scenario.json"
    snapshot=json.loads(scenario_path.read_text())
    snapshot["scenario"]={"use_predictions":True,"weekend":False,"weather":.8,
                          "congestion":.3,"fuel_index":1.0}
    scenario_path.write_text(json.dumps(snapshot))
    monkeypatch.setattr(run_history,"OPTIMIZED_RUNS_ROOT",tmp_path)
    summary,*_=run_history.load_run_details(run_id)
    assert "**Prediction data:** **USED**" in summary
    assert "synthetic demand, cost, and risk model estimates" in summary
    assert "weather severity is 0.8 (default 0.3)" in summary


def test_run_history_delete_selected_or_all_requires_confirmation(tmp_path,monkeypatch):
    first="20261224T180000Z-optimization-first0001"
    second="20261224T190000Z-optimization-second001"
    _write_run(tmp_path,first)
    _write_run(tmp_path,second)
    monkeypatch.setattr(run_history,"OPTIMIZED_RUNS_ROOT",tmp_path)
    with pytest.raises(Exception,match="confirmation box"):
        run_history.delete_saved_runs([first],False,False)
    result=run_history.delete_saved_runs([first],False,True)
    assert len(result)==13
    assert not (tmp_path/first).exists() and (tmp_path/second).exists()
    assert result[0]["choices"]==[second]
    run_history.delete_saved_runs([],True,True)
    assert run_history.list_saved_runs()==[]


def test_in_progress_run_is_not_listed_or_deleted_until_plot_bundle_finishes(tmp_path,monkeypatch):
    run_id="20261224T200000-0600-optimization-running0001"
    _write_run(tmp_path,run_id)
    (tmp_path/run_id/"plots"/"plots.zip").unlink()
    monkeypatch.setattr(run_history,"OPTIMIZED_RUNS_ROOT",tmp_path)

    assert run_history.list_saved_runs()==[]
    with pytest.raises(Exception,match="Select one or more runs"):
        run_history.delete_saved_runs([],True,True)
    assert (tmp_path/run_id/"routing_report.json").is_file()


def test_run_history_rejects_path_traversal(tmp_path,monkeypatch):
    monkeypatch.setattr(run_history,"OPTIMIZED_RUNS_ROOT",tmp_path)
    with pytest.raises(ValueError,match="Choose a saved run"):
        run_history.load_run_details("../outside")
