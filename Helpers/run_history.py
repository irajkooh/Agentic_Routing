"""Safe browsing and deletion helpers for saved optimization runs."""
import json
import shutil
from pathlib import Path

import pandas as pd
import gradio as gr

from Helpers.config import ROOT
from Helpers.export_utils import ROUTE_COLUMNS
from Backend.prediction_policy import prediction_mode_details


OPTIMIZED_RUNS_ROOT = ROOT / "Optimized_Runs"
EMPTY_ROUTES = pd.DataFrame(columns=ROUTE_COLUMNS)


def list_saved_runs():
    """List finished runs only; optimization output is hidden while its plots render."""
    if not OPTIMIZED_RUNS_ROOT.is_dir():
        return []
    required_files = (
        "routing_report.json",
        "scenario.json",
        "route_allocations.csv",
        "execution.log",
        "plots/plots.zip",
    )
    return sorted(
        (path.name for path in OPTIMIZED_RUNS_ROOT.iterdir()
         if path.is_dir() and not path.is_symlink()
         and all((path / relative).is_file() for relative in required_files)),
        reverse=True,
    )


def latest_run_for_scenario(scenario_name):
    """Return the newest saved run made from an unchanged named preset."""
    if not isinstance(scenario_name, str) or not scenario_name:
        return None
    try:
        from Helpers.scenario_profiles import load_scenario_profile
        current=load_scenario_profile(scenario_name)
    except (ValueError, OSError):
        return None
    current_scenario=current["scenario"].model_dump(mode="json",exclude={"llm_provider"})
    current_inputs=current["input_data"]
    for run_id in list_saved_runs():
        try:
            snapshot = json.loads((OPTIMIZED_RUNS_ROOT / run_id / "scenario.json").read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        profile = snapshot.get("scenario_profile", {})
        saved_scenario=snapshot.get("scenario",{})
        saved_scenario.pop("llm_provider",None)
        saved_inputs=snapshot.get("input_data",{})
        if (profile.get("name") == scenario_name and profile.get("matches_preset") is True
                and saved_scenario==current_scenario
                and saved_inputs.get("flights")==current_inputs.get("flights")
                and saved_inputs.get("demand")==current_inputs.get("demand")):
            return run_id
    return None


def _run_directory(run_id):
    if not isinstance(run_id, str) or not run_id or Path(run_id).name != run_id:
        raise ValueError("Choose a saved run from the list.")
    root = OPTIMIZED_RUNS_ROOT.resolve()
    directory = (root / run_id).resolve()
    if directory.parent != root or not directory.is_dir() or run_id not in list_saved_runs():
        raise ValueError("That saved run is no longer available. Refresh the run list.")
    return directory


def load_run_details(run_id):
    """Return all saved run contents for the Runs tab."""
    if not run_id:
        return (
            "No saved runs yet. Optimize a route to create a timestamped run folder.",
            EMPTY_ROUTES.copy(), "{}", "{}", "", [],
            gr.update(choices=[], value=None), None,
        )
    directory = _run_directory(run_id)
    report_path = directory / "routing_report.json"
    scenario_path = directory / "scenario.json"
    allocation_path = directory / "route_allocations.csv"
    log_path = directory / "execution.log"
    report = json.loads(report_path.read_text(encoding="utf-8"))
    scenario = json.loads(scenario_path.read_text(encoding="utf-8"))
    allocation = pd.read_csv(allocation_path) if allocation_path.is_file() else EMPTY_ROUTES.copy()
    log = log_path.read_text(encoding="utf-8") if log_path.is_file() else ""
    validation = report.get("validation", {})
    solution = report.get("solution", {})
    scenario_values = scenario.get("scenario", {})
    prediction_details = prediction_mode_details(
        weekend=scenario_values.get("weekend", False),
        weather=scenario_values.get("weather", .3),
        congestion=scenario_values.get("congestion", .3),
        fuel_index=scenario_values.get("fuel_index", 1.0),
    )
    predictions_used = scenario_values.get("use_predictions")
    if not isinstance(predictions_used, bool):
        predictions_used = prediction_details["enabled"]
    if predictions_used == prediction_details["enabled"]:
        prediction_reason = prediction_details["why"]
    elif predictions_used:
        prediction_reason = "The saved run records synthetic predictions as enabled."
    else:
        prediction_reason = "The saved run records synthetic predictions as disabled."
    prediction_data = (
        "synthetic demand, cost, and risk model estimates"
        if predictions_used else "editable table demand, cost, and risk values"
    )
    summary = (
        f"### `{run_id}`\n"
        f"Created: {report.get('created_at_utc', scenario.get('created_at_utc', 'unknown'))}  ·  "
        f"Solver: **{solution.get('status', 'UNKNOWN')}**  ·  "
        f"Validated: **{'yes' if validation.get('valid') else 'no'}**  ·  "
        f"Passengers served: **{validation.get('served', 0):,} / {validation.get('demand', 0):,}**\n\n"
        f"**Prediction data:** **{'USED' if predictions_used else 'NOT USED'}** · {prediction_data}.  \n"
        f"**Why:** {prediction_reason}"
    )
    files = sorted(str(path) for path in directory.rglob("*") if path.is_file())
    plot_directory = directory / "plots"
    plots = sorted(
        path.name for path in plot_directory.iterdir()
        if path.is_file() and path.suffix.lower() in {".html", ".svg"}
    ) if plot_directory.is_dir() else []
    preferred = next((name for name in plots if name.endswith(".html")), None)
    plot_path = str(plot_directory / preferred) if preferred else None
    return (
        summary,
        allocation,
        json.dumps(report, ensure_ascii=False, indent=2),
        json.dumps(scenario, ensure_ascii=False, indent=2),
        log,
        files,
        gr.update(choices=plots, value=preferred),
        plot_path,
    )


def load_run_plot(run_id, plot_name):
    if not run_id or not plot_name:
        return None
    directory = _run_directory(run_id) / "plots"
    if Path(plot_name).suffix.lower() not in {".html", ".svg"}:
        raise ValueError("Choose an HTML or SVG plot from the selected run.")
    path = (directory / plot_name).resolve()
    if path.parent != directory.resolve() or not path.is_file():
        raise ValueError("Choose a plot file from the selected run.")
    return str(path)


def delete_button_state(selected_runs, delete_all, confirmed):
    available = set(list_saved_runs())
    has_target = bool(available) if delete_all else any(run_id in available for run_id in (selected_runs or []))
    return gr.update(interactive=has_target and confirmed is True)


def refresh_run_choices(current_run, selected_runs):
    choices = list_saved_runs()
    current = current_run if current_run in choices else (choices[0] if choices else None)
    selected = [run_id for run_id in (selected_runs or []) if run_id in choices]
    return (
        gr.update(choices=choices, value=current),
        gr.update(choices=choices, value=selected),
    )


def delete_saved_runs(selected_runs, delete_all, confirmed):
    """Delete selected complete run folders, or all of them after UI confirmation."""
    if confirmed is not True:
        raise gr.Error("Check the confirmation box before deleting saved runs.")
    available = list_saved_runs()
    targets = available if delete_all else [run_id for run_id in (selected_runs or []) if run_id in available]
    if not targets:
        raise gr.Error("Select one or more runs, or choose Delete all saved runs.")
    for run_id in targets:
        shutil.rmtree(_run_directory(run_id))
    remaining = list_saved_runs()
    current = remaining[0] if remaining else None
    detail = load_run_details(current)
    message = f"Deleted {len(targets)} run{'s' if len(targets) != 1 else ''}."
    return (
        gr.update(choices=remaining, value=current),
        gr.update(choices=remaining, value=[]),
        gr.update(value=False), gr.update(interactive=False), message,
        *detail,
    )
