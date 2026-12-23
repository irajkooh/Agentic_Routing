import os
import atexit
import plistlib
import subprocess
import sys
import tempfile
import threading
from pathlib import Path
from Frontend.gradio_ui import create_ui
from Agents.tools import solve_routing
from Plots.plot_manager import save_run_plots

demo=create_ui()
_dock_snapshot = None
_dock_monitor_stop = None

def _dock_chrome_guids(prefs):
    result = {}
    for key in ("persistent-apps", "persistent-others", "recent-apps"):
        result[key] = {
            item.get("GUID")
            for item in prefs.get(key, [])
            if isinstance(item, dict)
            and item.get("tile-data", {}).get("bundle-identifier") == "com.google.Chrome"
            and item.get("GUID") is not None
        }
    return result


def _remove_new_chrome_dock_entries(prefs, baseline, keep_one=False):
    changed = False
    kept_one = False
    # Keep the temporary app entry in Dock's recent-app area when possible.
    # This leaves the user's pinned-app ordering untouched.
    ordered_keys = ("recent-apps", "persistent-others", "persistent-apps")
    for key in ordered_keys:
        if key not in baseline:
            continue
        existing_guids = baseline[key]
        kept = []
        for item in prefs.get(key, []):
            data = item.get("tile-data", {}) if isinstance(item, dict) else {}
            is_chrome = data.get("bundle-identifier") == "com.google.Chrome"
            is_new = item.get("GUID") not in existing_guids if isinstance(item, dict) else False
            if is_chrome and is_new:
                if keep_one and not kept_one:
                    kept.append(item)
                    kept_one = True
                else:
                    changed = True
            else:
                kept.append(item)
        prefs[key] = kept
    return changed


def _capture_dock_snapshot():
    if sys.platform != "darwin":
        return None
    raw = subprocess.run(
        ["defaults", "export", "com.apple.dock", "-"],
        check=True, capture_output=True,
    ).stdout
    return _dock_chrome_guids(plistlib.loads(raw))


def _remove_app_created_dock_entry(keep_one=False):
    """Remove only Chrome Dock entries created during this app run."""
    if sys.platform != "darwin" or _dock_snapshot is None:
        return
    try:
        raw = subprocess.run(
            ["defaults", "export", "com.apple.dock", "-"],
            check=True, capture_output=True,
        ).stdout
        prefs = plistlib.loads(raw)
        if not _remove_new_chrome_dock_entries(prefs, _dock_snapshot, keep_one=keep_one):
            return
        with tempfile.NamedTemporaryFile(suffix=".plist", delete=False) as file:
            temp_path = Path(file.name)
            plistlib.dump(prefs, file)
        try:
            subprocess.run(["defaults", "import", "com.apple.dock", str(temp_path)], check=True)
        finally:
            temp_path.unlink(missing_ok=True)
        subprocess.run(["killall", "Dock"], check=False, capture_output=True, timeout=5)
    except (OSError, subprocess.SubprocessError, plistlib.InvalidFileException) as exc:
        print(f"Could not remove the app-created Dock entry: {exc}", file=sys.stderr, flush=True)


def _monitor_app_dock_entries(stop_event):
    """Keep at most one new Chrome Dock entry while the app is running."""
    while not stop_event.wait(0.5):
        _remove_app_created_dock_entry(keep_one=True)


def _stop_dock_monitor_and_cleanup():
    if _dock_monitor_stop is not None:
        _dock_monitor_stop.set()
    _remove_app_created_dock_entry()


def _handle_interrupt(signum, frame):
    _quit_browser_on_exit()
    raise KeyboardInterrupt


if __name__=="__main__":
    _dock_snapshot = _capture_dock_snapshot()
    atexit.register(_stop_dock_monitor_and_cleanup)
    if _dock_snapshot is not None:
        _dock_monitor_stop = threading.Event()
        threading.Thread(
            target=_monitor_app_dock_entries,
            args=(_dock_monitor_stop,),
            name="dock-entry-cleanup",
            daemon=True,
        ).start()
    plot_dir, _ = save_run_plots(solve_routing(), kind="startup")
    print(f"Baseline plots saved to {plot_dir}", flush=True)
    demo.queue(default_concurrency_limit=2).launch(
        server_name=os.getenv("GRADIO_SERVER_NAME","0.0.0.0" if os.getenv("SPACE_ID") else "127.0.0.1"),
        server_port=int(os.environ["GRADIO_SERVER_PORT"]) if os.getenv("GRADIO_SERVER_PORT") else None,
        share=False, show_error=True, inbrowser=True)
