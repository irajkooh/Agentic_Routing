import json
import zipfile
from pathlib import Path
from Agents.tools import solve_routing
from Plots.plot_manager import FIGURE_NAMES, save_run_plots

def test_plots_per_run(tmp_path):
    s=solve_routing()
    d1,z1=save_run_plots(s,root=tmp_path)
    d2,z2=save_run_plots(s,root=tmp_path,kind="startup")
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

def test_infeasible_plot_bundle(tmp_path):
    s=solve_routing({"closed_airport":"ATL"})
    d,_=save_run_plots(s,root=tmp_path)
    manifest=json.loads((d/"manifest.json").read_text())
    assert not manifest["validated"]
    assert manifest["solver_status"]=="INFEASIBLE"
    assert "no validated allocation" in (d/"04_route_allocations.html").read_text().lower()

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
