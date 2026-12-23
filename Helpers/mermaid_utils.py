from Agents.workflow import workflow
from Helpers.config import ROOT

def mermaid_source():
    return workflow.get_graph().draw_mermaid()

def export_mermaid():
    path=ROOT/"Outputs"/"Workflows"/"workflow.mmd"
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(mermaid_source(),encoding="utf-8")
    return path

if __name__=="__main__":
    print(export_mermaid())
