import json
import tempfile
from pathlib import Path
from Agents.tools import public_result

def export_solution(state,table):
    directory=Path(tempfile.mkdtemp(prefix="agentic-routing-"))
    json_path=directory/"routing_report.json"
    csv_path=directory/"route_allocations.csv"
    json_path.write_text(json.dumps(public_result(state),indent=2),encoding="utf-8")
    table.to_csv(csv_path,index=False)
    return str(csv_path),str(json_path)
