import csv
import json
from datetime import datetime, timezone
from pathlib import Path
from Helpers.run_ids import create_run_id

ROUTE_COLUMNS=["Origin","Destination","Path","Passengers","Cost/person",
               "Hours/person","Expected delayed legs/person"]


def export_solution(state, output_dir):
    """Save outputs under an explicit destination chosen by the caller."""
    output_root=Path(output_dir)
    created_at=datetime.now(timezone.utc)
    profile=state.get("scenario_profile",{})
    scenario_name=profile.get("display_name") or profile.get("name")
    if isinstance(scenario_name,str) and scenario_name.lower()=="custom":
        scenario_name="custom"
    run_id=create_run_id("optimization",scenario_name=scenario_name)
    directory=output_root/run_id
    directory.mkdir(parents=True,exist_ok=False)
    safe_state=state
    if not state.get("validation",{}).get("valid"):
        safe_state={**state,"solution":{**state.get("solution",{}),"allocations":[]}}
    report={key:safe_state[key] for key in
            ("plan","solution","validation","execution_log","final_report","comparison")
            if key in safe_state}
    report["created_at_utc"]=created_at.isoformat()
    report["run_id"]=run_id
    scenario = safe_state.get("scenario", {})
    scenario_data = scenario.model_dump(mode="json") if hasattr(scenario,"model_dump") else dict(scenario)
    report["scenario"]=scenario_data
    report["scenario_profile"]=safe_state.get("scenario_profile",{"name":"custom","matches_preset":False})
    report["model_preparation"]=safe_state.get("model_status",{})
    json_path=directory/"routing_report.json"
    csv_path=directory/"route_allocations.csv"
    log_path=directory/"execution.log"
    scenario_path=directory/"scenario.json"
    allocations=safe_state.get("solution",{}).get("allocations",[])
    # The UTF-8 BOM lets spreadsheet apps identify the encoding when opening
    # the downloaded CSV directly, preserving the Unicode route arrow.
    with csv_path.open("x",encoding="utf-8-sig",newline="") as file:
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
    scenario_snapshot={"run_id":run_id,"created_at_utc":created_at.isoformat(),
                       "scenario_profile":report["scenario_profile"],"scenario":scenario_data,
                       "model_preparation":report["model_preparation"],
                       "input_data":{"flights":safe_state.get("raw_flights",[]),
                                     "demand":safe_state.get("raw_demand",[])}}
    scenario_path.write_text(json.dumps(scenario_snapshot,indent=2,ensure_ascii=False),encoding="utf-8")
    log_lines=[f"Routing optimization {run_id} created at {created_at.isoformat()}",
               *safe_state.get("execution_log",[])]
    log_path.write_text("\n".join(log_lines)+"\n",encoding="utf-8")
    return {"run_id":run_id,"directory":str(directory),"csv":str(csv_path),"json":str(json_path),
            "log":str(log_path),"scenario":str(scenario_path),
            "created_at_utc":created_at.isoformat()}
