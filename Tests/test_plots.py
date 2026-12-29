import json
import ast
import inspect
import shutil
import zipfile
from pathlib import Path
from Agents.tools import solve_routing
import Helpers.plot_manager as plot_manager
from Helpers.plot_manager import FIGURE_NAMES, save_run_plots
from Helpers.plot_manager import _network_figure

def test_plots_per_run(tmp_path):
    s=solve_routing()
    runs=tmp_path/"Optimized_Runs"
    assert not runs.exists()
    d1,z1=save_run_plots(s,root=runs)
    d2,z2=save_run_plots(s,root=runs,kind="startup")
    assert runs.is_dir()
    assert d1 != d2
    assert d1.name == d2.name == "plots"
    assert d1.parent.parent == d2.parent.parent == runs
    for d,z in ((d1,z1),(d2,z2)):
        m=json.loads((d/"manifest.json").read_text())
        assert len(m["figures"])==9
        assert len(m["previews"])==9
        assert m["validated"]
        assert "request" not in m["scenario"]
        assert (d/"plotly.min.js").stat().st_size>10000
        assert all((d/name).exists() for name in m["figures"])
        assert all((d/name).exists() for name in m["previews"])
        for name in m["figures"]:
            html=(d/name).read_text()
            assert '"zoomIn2d"' in html
            assert '"zoomOut2d"' in html
            assert '"resetScale2d"' in html
        for name in m["previews"]:
            svg=(d/name).read_text()
            assert 'id="plot-zoom-controls"' not in svg
            assert 'aria-label="Zoom in"' not in svg
            assert 'aria-label="Zoom out"' not in svg
            assert 'aria-label="Reset zoom"' not in svg
            if name == "01_network.svg":
                assert "Toggle ' + name" in svg
                assert "legend.addEventListener('click', toggle)" in svg
        with zipfile.ZipFile(z) as archive:
            assert archive.testzip() is None
            assert "plotly.min.js" in archive.namelist()
            assert len([n for n in archive.namelist() if n.endswith(".html")])==9


def test_solver_is_pure_and_run_export_helpers_require_explicit_destinations():
    from Helpers.export_utils import export_solution
    state=solve_routing()
    assert "exports" not in state
    assert "save_outputs" not in inspect.signature(solve_routing).parameters
    assert inspect.signature(export_solution).parameters["output_dir"].default is inspect.Parameter.empty
    assert inspect.signature(save_run_plots).parameters["root"].default is inspect.Parameter.empty


def test_optional_mcp_solver_does_not_persist_runs():
    source=Path(__file__).resolve().parents[1]/"Agents/mcp_registry.py"
    text=source.read_text(encoding="utf-8")
    assert "save_run_plots" not in text
    assert "export_solution" not in text
    assert "save_outputs" not in text

def test_app_startup_does_not_create_run_plots():
    source=Path(__file__).resolve().parents[1]/"app.py"
    tree=ast.parse(source.read_text())
    calls={node.func.id for node in ast.walk(tree)
           if isinstance(node,ast.Call) and isinstance(node.func,ast.Name)}
    assert "save_run_plots" not in calls


def test_network_plot_places_airports_and_flight_legs_on_us_map():
    state=solve_routing()
    figure=_network_figure(state)
    assert figure.layout.geo.scope=="usa"
    assert figure.layout.title.text.startswith("Synthetic US airport network")
    assert len(figure.data)==len(state["flights"])+3
    assert all(trace.type=="scattergeo" for trace in figure.data)
    airport_trace=next(trace for trace in figure.data if trace.name=="Source")
    assert set(airport_trace.text)=={"ORD","JFK","BOS"}
    assert set(airport_trace.lon)=={-87.9048,-73.7781,-71.0096}
    assert all(not trace.showlegend for trace in figure.data[3:])

def test_comparison_plot_includes_optimizer_and_baseline_values(tmp_path):
    state=solve_routing()
    directory,_=save_run_plots(state,root=tmp_path)
    manifest=json.loads((directory/"manifest.json").read_text())
    assert "09_optimizer_vs_baseline.html" in manifest["figures"]
    assert not any("model_performance" in name for name in manifest["figures"])
    html=(directory/"09_optimizer_vs_baseline.html").read_text()
    assert "Optimizer vs shortest-hop-first baseline" in html
    assert "Exact KPI values" in html

def test_model_performance_is_saved_for_prediction_enabled_run(tmp_path, monkeypatch):
    state=solve_routing()
    state={**state,"scenario":state["scenario"].model_copy(update={"use_predictions":True})}
    model_root=tmp_path/"Trained-models"
    for name,metrics in (("Demand",{"mae":1.2}),
                         ("Cost",{"mae":2.3}),
                         ("Risk",{"roc_auc":0.81})):
        folder=model_root/name
        folder.mkdir(parents=True)
        (folder/"metrics.json").write_text(json.dumps(metrics))
    monkeypatch.setattr(plot_manager,"MODEL_ROOT",model_root)
    directory,_=save_run_plots(state,root=tmp_path/"runs")
    manifest=json.loads((directory/"manifest.json").read_text())
    assert len(manifest["figures"])==10
    assert "10_model_performance.html" in manifest["figures"]
    html=(directory/"10_model_performance.html").read_text()
    assert "Held-out model metrics" in html
    assert "MAE" in html and "ROC-AUC" in html

def test_infeasible_plot_bundle(tmp_path):
    s=solve_routing({"closed_airport":"ATL"})
    d,_=save_run_plots(s,root=tmp_path)
    manifest=json.loads((d/"manifest.json").read_text())
    assert not manifest["validated"]
    assert manifest["solver_status"]=="INFEASIBLE"
    assert "no validated allocation" in (d/"04_route_allocations.html").read_text().lower()

def test_plot_bundle_rebuilds_if_run_directory_disappears(tmp_path, monkeypatch):
    s=solve_routing()
    write_bundle=plot_manager._write_bundle
    removed=False

    def remove_once_then_write(directory, figures):
        nonlocal removed
        if not removed:
            removed=True
            shutil.rmtree(directory)
            raise FileNotFoundError(directory)
        return write_bundle(directory, figures)

    monkeypatch.setattr(plot_manager, "_write_bundle", remove_once_then_write)
    directory, archive=save_run_plots(s,root=tmp_path)

    assert removed
    assert all((directory/name).is_file() for name in [*plot_manager.FIGURE_NAMES, *plot_manager.PREVIEW_NAMES])
    assert (directory/"manifest.json").is_file()
    assert archive.is_file()

def test_plots_are_saved_only_in_run_folder(tmp_path):
    s=solve_routing()
    directory,_=save_run_plots(s,root=tmp_path,run_id="test-run")
    assert directory==tmp_path/"test-run"/"plots"
    assert not (Path(__file__).resolve().parents[1]/"Plots").exists()
    assert all((directory/name).is_file() for name in FIGURE_NAMES)
    assert (directory/"plotly.min.js").is_file()
