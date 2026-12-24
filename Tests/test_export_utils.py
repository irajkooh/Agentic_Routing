from pathlib import Path
import re

from Backend.schemas import Scenario
from Helpers.export_utils import export_solution


def test_export_solution_creates_missing_runs_folder(tmp_path):
    runs_root = tmp_path / "Outputs" / "Runs"
    state = {
        "plan": "Test plan",
        "solution": {"allocations": []},
        "validation": {"valid": True},
        "execution_log": [],
        "final_report": "Test report",
        "scenario": Scenario(),
        "scenario_profile": {"name": "test", "matches_preset": False},
        "raw_flights": [],
        "raw_demand": [],
    }

    exports = export_solution(state, output_dir=runs_root)
    run_directory = Path(exports["directory"])

    assert runs_root.is_dir()
    assert run_directory.parent == runs_root
    assert re.match(r"^\d{8}T\d{6}[+-]\d{4}-optimization-[0-9a-f]{8}$", run_directory.name)
    assert Path(exports["scenario"]) == run_directory / "scenario.json"
    assert Path(exports["csv"]).is_file()
    assert Path(exports["json"]).is_file()
    assert Path(exports["log"]).is_file()
