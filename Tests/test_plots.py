import json
import zipfile
from Agents.tools import solve_routing
from Plots_.plot_manager import save_run_plots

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
