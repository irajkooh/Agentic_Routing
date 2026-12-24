import json
import ast
import shutil
import zipfile
from pathlib import Path
from Agents.tools import solve_routing
import Plots.plot_manager as plot_manager
from Plots.plot_manager import FIGURE_NAMES, save_run_plots

def test_plots_per_run(tmp_path):
    s=solve_routing()
    runs=tmp_path/"Plots"/"Runs"
    assert not runs.exists()
    d1,z1=save_run_plots(s,root=runs)
    d2,z2=save_run_plots(s,root=runs,kind="startup")
    assert runs.is_dir()
    assert d1 != d2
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

def test_app_startup_does_not_create_run_plots():
    source=Path(__file__).resolve().parents[1]/"app.py"
    tree=ast.parse(source.read_text())
    calls={node.func.id for node in ast.walk(tree)
           if isinstance(node,ast.Call) and isinstance(node.func,ast.Name)}
    assert "save_run_plots" not in calls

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

def test_latest_contains_interactive_plots():
    s=solve_routing()
    save_run_plots(s)
    latest=Path(__file__).resolve().parents[1]/"Plots"
    latest_html=latest/"html"
    assert all((latest_html/name).is_file() for name in FIGURE_NAMES)
    assert (latest_html/"plotly.min.js").is_file()
    index=(latest/"index.html").read_text()
    for name in FIGURE_NAMES:
        html=(latest_html/name).read_text()
        assert f'href="html/{name}"' in index
        assert '"zoomIn2d"' in html
        assert '"zoomOut2d"' in html
        assert '"resetScale2d"' in html
