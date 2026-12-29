from pathlib import Path
import re
import csv
import json

from Backend.schemas import Scenario
from Helpers.export_utils import export_solution


def test_export_solution_creates_missing_runs_folder(tmp_path):
    runs_root = tmp_path / "Optimized_Runs"
    state = {
        "plan": "Test plan",
        "solution": {"allocations": []},
        "validation": {"valid": True},
        "execution_log": [],
        "final_report": "Test report",
        "scenario": Scenario(),
        "scenario_profile": {"name": "test", "matches_preset": False},
        "model_status": {"Demand": {"action": "skipped", "reason": "prediction mode is OFF"}},
        "raw_flights": [],
        "raw_demand": [],
    }

    exports = export_solution(state, output_dir=runs_root)
    run_directory = Path(exports["directory"])

    assert runs_root.is_dir()
    assert run_directory.parent == runs_root
    assert re.match(r"^test \d{8} \d{6}-UTC offset [+-]\d{4}-optimization [0-9a-f]{8}$", run_directory.name)
    assert Path(exports["scenario"]) == run_directory / "scenario.json"
    assert Path(exports["csv"]).is_file()
    assert Path(exports["json"]).is_file()
    assert Path(exports["log"]).is_file()
    report=json.loads(Path(exports["json"]).read_text())
    snapshot=json.loads(Path(exports["scenario"]).read_text())
    assert report["model_preparation"]["Demand"]["action"]=="skipped"
    assert snapshot["model_preparation"]["Demand"]["reason"]=="prediction mode is OFF"


def test_run_id_uses_requested_readable_local_time_format():
    from datetime import datetime, timedelta, timezone
    from Helpers.run_ids import create_run_id

    local = datetime(2026, 12, 26, 11, 6, 50, tzinfo=timezone(timedelta(hours=-6)))
    assert create_run_id("optimization", now=local, suffix="ccb27512") == (
        "20261226 110650-UTC offset -0600-optimization ccb27512"
    )
    assert create_run_id("optimization", now=local, suffix="ccb27512", scenario_name="Scenario 1") == (
        "scenario_1 20261226 110650-UTC offset -0600-optimization ccb27512"
    )


def test_downloaded_csv_preserves_unicode_route_arrows(tmp_path):
    state = {
        "solution": {"allocations": [{
            "origin": "ORD", "destination": "LAX", "path": ["ORD", "ATL", "LAX"],
            "passengers": 10, "cost": 200, "hours": 6, "risk": 0.5,
        }]},
        "validation": {"valid": True},
        "scenario": Scenario(),
        "raw_flights": [],
        "raw_demand": [],
    }

    exports = export_solution(state, output_dir=tmp_path / "Runs")
    csv_path = Path(exports["csv"])

    assert csv_path.read_bytes().startswith(b"\xef\xbb\xbf")
    with csv_path.open(encoding="utf-8-sig", newline="") as file:
        row = next(csv.DictReader(file))
    assert row["Path"] == "ORD → ATL → LAX"
