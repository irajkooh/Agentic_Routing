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
    assert "Custom scenario" in summary
    assert "**Prediction data:** **NOT USED**" in summary
    assert "editable table demand, cost, and risk values" in summary
    assert routes.empty and json.loads(report)["solution"]["status"]=="OPTIMAL"
    assert json.loads(scenario)["run_id"]==run_id and log=="Optimization complete\n"
    assert report.startswith('{\n  "created_at_utc"') and scenario.startswith('{\n  "run_id"')
    assert len(files)==7 and plots["value"] is None
    assert plots["choices"]==["01_network.html","01_network.svg"]
    assert plot is None
    assert run_history.load_run_plot(run_id,"01_network.html").endswith("01_network.html")
    assert run_history.load_run_plot(run_id,"01_network.svg").endswith("01_network.svg")
    with pytest.raises(ValueError,match="HTML or SVG"):
        run_history.load_run_plot(run_id,"plots.zip")


def test_run_choices_show_preset_source_and_local_timestamp(tmp_path,monkeypatch):
    run_id="20261229 105016-UTC offset -0600-optimization 00f11a96"
    _write_run(tmp_path,run_id)
    snapshot_path=tmp_path/run_id/"scenario.json"
    snapshot=json.loads(snapshot_path.read_text())
    snapshot["scenario_profile"]={"name":"scenario_1","matches_preset":False,
                                  "settings_match_preset":False,"inputs_match_preset":True}
    snapshot_path.write_text(json.dumps(snapshot))
    monkeypatch.setattr(run_history,"OPTIMIZED_RUNS_ROOT",tmp_path)
    assert run_history.run_dropdown_choices()==[
        (f"scenario_1 · edited settings · {run_id}",run_id)
    ]
    summary,*_=run_history.load_run_details(run_id)
    assert "Edited from preset `scenario_1`; scenario settings differed." in summary


def test_run_dropdown_is_single_select_unless_delete_confirmation_is_checked(tmp_path,monkeypatch):
    ids=["20261229 105016-UTC offset -0600-optimization 00f11a96",
         "20261229 105116-UTC offset -0600-optimization 00f11a97"]
    for run_id in ids:
        _write_run(tmp_path,run_id)
    monkeypatch.setattr(run_history,"OPTIMIZED_RUNS_ROOT",tmp_path)
    enabled,button=run_history.update_run_delete_mode(True,ids[0])
    assert enabled["multiselect"] is True and enabled["value"]==[ids[0]]
    assert button["interactive"] is True
    disabled,button=run_history.update_run_delete_mode(False,ids)
    assert disabled["multiselect"] is False and disabled["value"]==ids[0]
    assert button["interactive"] is False
    reset,confirm,button=run_history.reset_run_selection(ids)
    assert reset["multiselect"] is False and reset["value"]==ids[0]
    assert confirm["value"] is False and button["interactive"] is False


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
        run_history.delete_saved_runs([first],False)
    result=run_history.delete_saved_runs([first],True)
    assert len(result)==12
    assert not (tmp_path/first).exists() and (tmp_path/second).exists()
    assert result[0]["choices"]==[
        (f"Custom scenario · {second}",second),
        ("All saved runs",run_history.ALL_RUNS_VALUE),
    ]
    run_history.delete_saved_runs([run_history.ALL_RUNS_VALUE],True)
    assert run_history.list_saved_runs()==[]


def test_run_deletion_removes_user_preset_only_after_its_last_run(tmp_path,monkeypatch):
    from Helpers import scenario_profiles
    run_id_a="20261224T180000Z-optimization-run00001"
    run_id_b="20261224T190000Z-optimization-run00002"
    preset_name="scenario_1 20261224 120000-UTC offset -0600 abcdef01"
    preset_dir=tmp_path/"Scenarios"
    preset_dir.mkdir()
    preset_path=preset_dir/f"{preset_name}.json"
    preset_path.write_text(json.dumps({
        "name":"scenario_1","description":"User-created scenario: scenario_1.",
        "scenario":{},"input_data":{},
    }))
    for run_id in (run_id_a,run_id_b):
        _write_run(tmp_path,run_id)
        snapshot_path=tmp_path/run_id/"scenario.json"
        snapshot=json.loads(snapshot_path.read_text())
        snapshot["scenario_profile"]={"name":preset_name}
        snapshot_path.write_text(json.dumps(snapshot))
    monkeypatch.setattr(run_history,"OPTIMIZED_RUNS_ROOT",tmp_path)
    monkeypatch.setattr(scenario_profiles,"SCENARIO_DIR",preset_dir)

    run_history.delete_saved_runs([run_id_a],True)
    assert preset_path.is_file()
    result=run_history.delete_saved_runs([run_id_b],True)
    assert not preset_path.exists()
    assert "Deleted 1 now-unused user-created scenario preset." in result[2]


def test_run_deletion_keeps_bundled_preset(tmp_path,monkeypatch):
    from Helpers import scenario_profiles
    run_id="20261224T180000Z-optimization-run00003"
    preset_name="baseline 20261224 112426-UTC offset -0600 0b5ba947"
    preset_dir=tmp_path/"Scenarios"
    preset_dir.mkdir()
    preset_path=preset_dir/f"{preset_name}.json"
    preset_path.write_text(json.dumps({
        "name":"Baseline","description":"Default synthetic network scenario.",
        "is_default":True,"scenario":{},"input_data":{},
    }))
    _write_run(tmp_path,run_id)
    snapshot_path=tmp_path/run_id/"scenario.json"
    snapshot=json.loads(snapshot_path.read_text())
    snapshot["scenario_profile"]={"name":preset_name}
    snapshot_path.write_text(json.dumps(snapshot))
    monkeypatch.setattr(run_history,"OPTIMIZED_RUNS_ROOT",tmp_path)
    monkeypatch.setattr(scenario_profiles,"SCENARIO_DIR",preset_dir)

    run_history.delete_saved_runs([run_id],True)
    assert preset_path.is_file()


def test_deleting_preset_removes_all_associated_runs(tmp_path,monkeypatch):
    from Helpers import scenario_profiles
    scenario_name="scenario_1 20261224 120000-UTC offset -0600 abcdef01"
    preset_dir=tmp_path/"Scenarios"
    preset_dir.mkdir()
    preset_path=preset_dir/f"{scenario_name}.json"
    preset_path.write_text("{}",encoding="utf-8")
    first="scenario_1 20261224 121000-UTC offset -0600-optimization 00000001"
    second="scenario_1 20261224 122000-UTC offset -0600-optimization 00000002"
    unrelated="custom 20261224 123000-UTC offset -0600-optimization 00000003"
    for run_id in (first,second,unrelated):
        _write_run(tmp_path,run_id)
    for run_id in (first,second):
        path=tmp_path/run_id/"scenario.json"
        snapshot=json.loads(path.read_text())
        snapshot["scenario_profile"]={"name":scenario_name}
        path.write_text(json.dumps(snapshot))
    monkeypatch.setattr(scenario_profiles,"SCENARIO_DIR",preset_dir)
    monkeypatch.setattr(run_history,"OPTIMIZED_RUNS_ROOT",tmp_path)

    result=run_history.delete_scenario_and_runs(scenario_name,True)

    assert not preset_path.exists()
    assert not (tmp_path/first).exists() and not (tmp_path/second).exists()
    assert (tmp_path/unrelated).exists()
    assert "Deleted scenario preset" in result[3] and "2 associated runs" in result[3]
    assert result[4]["value"]=="scenario_1"


def test_in_progress_run_is_not_listed_or_deleted_until_plot_bundle_finishes(tmp_path,monkeypatch):
    run_id="20261224T200000-0600-optimization-running0001"
    _write_run(tmp_path,run_id)
    (tmp_path/run_id/"plots"/"plots.zip").unlink()
    monkeypatch.setattr(run_history,"OPTIMIZED_RUNS_ROOT",tmp_path)

    assert run_history.list_saved_runs()==[]
    with pytest.raises(Exception,match="Select one or more runs"):
        run_history.delete_saved_runs([run_history.ALL_RUNS_VALUE],True)
    assert (tmp_path/run_id/"routing_report.json").is_file()


def test_run_history_rejects_path_traversal(tmp_path,monkeypatch):
    monkeypatch.setattr(run_history,"OPTIMIZED_RUNS_ROOT",tmp_path)
    with pytest.raises(ValueError,match="Choose a saved run"):
        run_history.load_run_details("../outside")
