"""Safe browsing and deletion helpers for saved optimization runs."""
import json
import re
import shutil
from pathlib import Path

import pandas as pd
import gradio as gr

from Helpers.config import ROOT
from Helpers.export_utils import ROUTE_COLUMNS
from Backend.prediction_policy import prediction_mode_details


OPTIMIZED_RUNS_ROOT = ROOT / "Optimized_Runs"
EMPTY_ROUTES = pd.DataFrame(columns=ROUTE_COLUMNS)
ALL_RUNS_VALUE = "__all_saved_runs__"


def scenario_source_label(profile):
    """Describe whether a run exactly used a named preset or edited a copy."""
    profile = profile if isinstance(profile, dict) else {}
    name = profile.get("name")
    if not isinstance(name, str) or not name or name.lower() == "custom":
        return "Custom scenario"
    display_name = profile.get("display_name")
    if not isinstance(display_name, str) or not display_name:
        display_name = re.sub(r" \d{8} \d{6}-UTC offset [+-]\d{4} [a-f0-9]{8}$", "", name)
    settings_match = profile.get("settings_match_preset")
    inputs_match = profile.get("inputs_match_preset")
    if settings_match is True and inputs_match is True:
        return f"{display_name} · preset unchanged"
    if settings_match is False and inputs_match is False:
        return f"{display_name} · edited settings and inputs"
    if settings_match is False:
        return f"{display_name} · edited settings"
    if inputs_match is False:
        return f"{display_name} · edited inputs"
    if profile.get("matches_preset") is True:
        return f"{display_name} · input match not recorded"
    if profile.get("matches_preset") is False:
        return f"{display_name} · settings edited; inputs unverified"
    return f"{display_name} · legacy match details unavailable"


def _preset_display_name(profile):
    label = scenario_source_label(profile)
    return label.split(" · ", 1)[0]


def scenario_source_summary(profile):
    profile = profile if isinstance(profile, dict) else {}
    label = scenario_source_label(profile)
    if label == "Custom scenario":
        return "Custom scenario; no saved preset was selected."
    if profile.get("settings_match_preset") is True and profile.get("inputs_match_preset") is True:
        return f"Saved preset `{_preset_display_name(profile)}`; scenario settings and input tables matched at run time."
    if profile.get("settings_match_preset") is False and profile.get("inputs_match_preset") is False:
        return f"Edited from preset `{_preset_display_name(profile)}`; scenario settings and input tables differed."
    if profile.get("settings_match_preset") is False:
        return f"Edited from preset `{_preset_display_name(profile)}`; scenario settings differed."
    if profile.get("inputs_match_preset") is False:
        return f"Edited from preset `{_preset_display_name(profile)}`; flight or demand tables differed."
    if profile.get("matches_preset") is True:
        return f"Based on preset `{_preset_display_name(profile)}`; this older run did not record whether input tables matched."
    if profile.get("matches_preset") is False:
        return f"Based on preset `{_preset_display_name(profile)}`; settings differed and this older run did not record whether input tables matched."
    return f"Based on preset `{_preset_display_name(profile)}`; exact preset matches were not recorded for this run."


def run_dropdown_choices(run_ids=None):
    """Show the on-disk run name first, followed by its scenario source."""
    choices = []
    for run_id in (list_saved_runs() if run_ids is None else run_ids):
        try:
            snapshot = json.loads((OPTIMIZED_RUNS_ROOT / run_id / "scenario.json").read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            snapshot = {}
        source = scenario_source_label(snapshot.get("scenario_profile", {}))
        choices.append((f"{source} · {run_id}", run_id))
    return choices


def run_management_choices(run_ids=None):
    """Choices for the single browse/delete dropdown in the Runs tab."""
    run_ids = list_saved_runs() if run_ids is None else run_ids
    return [*run_dropdown_choices(run_ids), ("All saved runs", ALL_RUNS_VALUE)] if run_ids else []


def _selection_values(selected_runs):
    if isinstance(selected_runs, list):
        return selected_runs
    return [selected_runs] if selected_runs else []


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
        f"**Scenario source:** {scenario_source_summary(scenario.get('scenario_profile', {}))}  \n"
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
        gr.update(choices=plots, value=None),
        None,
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


def delete_button_state(selected_runs, confirmed):
    available = set(list_saved_runs())
    selected = _selection_values(selected_runs)
    has_target = bool(available) if ALL_RUNS_VALUE in selected else any(
        run_id in available for run_id in selected
    )
    button_label = "Delete all saved runs" if ALL_RUNS_VALUE in selected else "Delete selected runs"
    return gr.update(interactive=has_target and confirmed is True, value=button_label)


def delete_scenario_and_runs(scenario_name, confirmed):
    """Delete one preset and every saved run whose snapshot references it."""
    if confirmed is not True:
        raise gr.Error("Confirm deletion of the scenario and its associated runs.")
    from Helpers.scenario_profiles import (
        delete_scenario_profile, list_scenario_profiles, load_scenario_profile,
    )

    try:
        replacement_name = load_scenario_profile(scenario_name)["display_name"]
    except ValueError:
        replacement_name = re.sub(r" \d{8} \d{6}-UTC offset [+-]\d{4} [a-f0-9]{8}$", "", scenario_name)

    scenario_runs = []
    if OPTIMIZED_RUNS_ROOT.is_dir():
        for directory in OPTIMIZED_RUNS_ROOT.iterdir():
            if not directory.is_dir() or directory.is_symlink():
                continue
            try:
                snapshot = json.loads((directory / "scenario.json").read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            profile = snapshot.get("scenario_profile", {})
            if isinstance(profile, dict) and profile.get("name") == scenario_name:
                scenario_runs.append(directory)
    delete_scenario_profile(scenario_name)
    for directory in scenario_runs:
        shutil.rmtree(directory)
    removed_runs = len(scenario_runs)
    status = f"Deleted scenario preset `{scenario_name}` and {removed_runs} associated run{'s' if removed_runs != 1 else ''}."
    return (
        gr.update(choices=list_scenario_profiles(), value=None),
        gr.update(value=False),
        gr.update(interactive=False),
        status,
        gr.update(value=replacement_name),
    )


def scenario_delete_button_state(scenario_name, confirmed):
    from Helpers.scenario_profiles import list_scenario_profiles
    return gr.update(interactive=scenario_name in list_scenario_profiles() and confirmed is True)


def refresh_run_choices(selected_runs, delete_mode=False):
    run_ids = list_saved_runs()
    selected = [run_id for run_id in _selection_values(selected_runs)
                if run_id == ALL_RUNS_VALUE or run_id in run_ids]
    if delete_mode:
        value = selected
    else:
        value = next((run_id for run_id in selected if run_id != ALL_RUNS_VALUE),
                     run_ids[0] if run_ids else None)
    return gr.update(choices=run_management_choices(run_ids), multiselect=bool(delete_mode), value=value)


def update_run_delete_mode(delete_mode, selected_runs):
    selection = refresh_run_choices(selected_runs, delete_mode is True)
    selected = selection.get("value")
    button = delete_button_state(selected, delete_mode is True)
    return selection, button


def reset_run_selection(selected_runs):
    selection = refresh_run_choices(selected_runs, False)
    return selection, gr.update(value=False), gr.update(interactive=False, value="Delete selected runs")


def delete_saved_runs(selected_runs, confirmed):
    """Delete selected complete run folders, or all of them after UI confirmation."""
    if confirmed is not True:
        raise gr.Error("Check the confirmation box before deleting saved runs.")
    available = list_saved_runs()
    selected = _selection_values(selected_runs)
    targets = available if ALL_RUNS_VALUE in selected else [
        run_id for run_id in selected if run_id in available
    ]
    if not targets:
        raise gr.Error("Select one or more runs, or choose All saved runs.")
    preset_names = set()
    for run_id in targets:
        try:
            snapshot = json.loads((OPTIMIZED_RUNS_ROOT / run_id / "scenario.json").read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        name = snapshot.get("scenario_profile", {}).get("name")
        if isinstance(name, str) and name and name.lower() != "custom":
            preset_names.add(name)
    for run_id in targets:
        shutil.rmtree(_run_directory(run_id))
    remaining = list_saved_runs()
    remaining_presets = set()
    for run_id in remaining:
        try:
            snapshot = json.loads((OPTIMIZED_RUNS_ROOT / run_id / "scenario.json").read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        name = snapshot.get("scenario_profile", {}).get("name")
        if isinstance(name, str):
            remaining_presets.add(name)
    from Helpers.scenario_profiles import delete_user_scenario_profile, list_scenario_profiles
    deleted_presets = sum(
        delete_user_scenario_profile(name)
        for name in sorted(preset_names - remaining_presets)
    )
    current = remaining[0] if remaining else None
    detail = load_run_details(current)
    message = f"Deleted {len(targets)} run{'s' if len(targets) != 1 else ''}."
    if deleted_presets:
        message += f" Deleted {deleted_presets} now-unused user-created scenario preset{'s' if deleted_presets != 1 else ''}."
    return (
        gr.update(choices=run_management_choices(remaining), value=[]),
        gr.update(interactive=False, value="Delete selected runs"), message,
        gr.update(choices=list_scenario_profiles()),
        *detail,
    )
