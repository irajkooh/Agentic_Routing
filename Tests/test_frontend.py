from Frontend.gradio_ui import create_ui
from Frontend.callbacks import run_routing
from Frontend.workflow_view import diagram_markup
from Helpers.data_loader import load_inputs
from Helpers.mermaid_utils import mermaid_source
from Helpers.config import ROOT
from pathlib import Path
import json

def test_mermaid():
    source=mermaid_source()
    assert "supervisor" in source and "disruption" in source
    assert (ROOT/"Outputs/Workflows/workflow.mmd").read_text()==source
    assert "<svg" in diagram_markup()

def test_gradio_controls():
    demo=create_ui()
    cfg=demo.config
    components=cfg["components"]
    toggle=next(c for c in components if c["props"].get("elem_id")=="workflow-toggle")
    panel=next(c for c in components if c["props"].get("elem_id")=="workflow-panel")
    assert toggle["props"]["value"] is False
    assert panel["props"]["visible"] is False
    assert any(d.get("inputs")==[toggle["id"]] and d.get("outputs")==[panel["id"]] for d in cfg["dependencies"])
    assert len([c for c in components if c["type"]=="tabitem"])==7

def test_callback_and_exports():
    _,flights,demand=load_inputs()
    result=run_routing("Test",demand,flights,50,30,20,0,1,12,1,"None",100,1,False,False,False,.3,.3,1,"none")
    assert result[7]["valid"] and result[7]["served"]==800
    assert Path(result[8]).read_text().startswith("Origin,Destination")
    assert json.loads(Path(result[9]).read_text())["validation"]["valid"]
    assert Path(result[8]).parent == Path(result[9]).parent == Path(result[11]).parent
    assert Path(result[8]).parent.parent == ROOT/"Outputs"/"Runs"
    assert "Optimization:" in Path(result[11]).read_text()
    assert Path(result[10]).is_file() and Path(result[10]).name=="plots.zip"
    assert Path(result[10]).parent.name == Path(result[8]).parent.name
