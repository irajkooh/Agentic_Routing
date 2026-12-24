import csv
import json
from datetime import datetime, timezone
from pathlib import Path

ROUTE_COLUMNS=["Origin","Destination","Path","Passengers","Cost/person",
               "Hours/person","Expected delayed legs/person"]


def export_solution(state, output_dir=None):
    """Save a timestamped routing report and allocation CSV under Outputs/Solutions."""
    repository=Path(__file__).resolve().parents[1]
    directory=Path(output_dir) if output_dir is not None else repository/"Outputs"/"Solutions"
    directory.mkdir(parents=True,exist_ok=True)
    created_at=datetime.now(timezone.utc)
    timestamp=created_at.strftime("%Y%m%dT%H%M%S.%fZ")
    safe_state=state
    if not state.get("validation",{}).get("valid"):
        safe_state={**state,"solution":{**state.get("solution",{}),"allocations":[]}}
    report={key:safe_state[key] for key in
            ("plan","solution","validation","execution_log","final_report")
            if key in safe_state}
    report["created_at_utc"]=created_at.isoformat()
    json_path=directory/f"{timestamp}_routing_report.json"
    csv_path=directory/f"{timestamp}_route_allocations.csv"
    allocations=safe_state.get("solution",{}).get("allocations",[])
    with csv_path.open("x",encoding="utf-8",newline="") as file:
        writer=csv.DictWriter(file,fieldnames=ROUTE_COLUMNS)
        writer.writeheader()
        if safe_state.get("validation",{}).get("valid"):
            for row in allocations:
                writer.writerow({
                    "Origin":row["origin"],
                    "Destination":row["destination"],
                    "Path":" → ".join(row["path"]),
                    "Passengers":row["passengers"],
                    "Cost/person":round(row["cost"],2),
                    "Hours/person":row["hours"],
                    "Expected delayed legs/person":round(row["risk"],4),
                })
    json_path.write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding="utf-8")
    return {"csv":str(csv_path),"json":str(json_path),"created_at_utc":created_at.isoformat()}
