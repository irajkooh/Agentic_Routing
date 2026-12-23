import os
import atexit
import plistlib
import subprocess
import sys
import tempfile
from pathlib import Path
from Frontend.gradio_ui import create_ui
from Agents.tools import solve_routing
from Plots.plot_manager import save_run_plots

demo=create_ui()
_dock_snapshot = None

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


def _remove_new_chrome_dock_entries(prefs, baseline):
    changed = False
    for key, existing_guids in baseline.items():
        kept = []
        for item in prefs.get(key, []):
            data = item.get("tile-data", {}) if isinstance(item, dict) else {}
            is_chrome = data.get("bundle-identifier") == "com.google.Chrome"
            is_new = item.get("GUID") not in existing_guids if isinstance(item, dict) else False
            if is_chrome and is_new:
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


def _remove_app_created_dock_entry():
    """Remove only Chrome Dock entries created during this app run."""
    if sys.platform != "darwin" or _dock_snapshot is None:
        return
    try:
        raw = subprocess.run(
            ["defaults", "export", "com.apple.dock", "-"],
            check=True, capture_output=True,
        ).stdout
        prefs = plistlib.loads(raw)
        if not _remove_new_chrome_dock_entries(prefs, _dock_snapshot):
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


def _handle_interrupt(signum, frame):
    _quit_browser_on_exit()
    raise KeyboardInterrupt


if __name__=="__main__":
    _dock_snapshot = _capture_dock_snapshot()
    atexit.register(_remove_app_created_dock_entry)
    plot_dir, _ = save_run_plots(solve_routing(), kind="startup")
    print(f"Baseline plots saved to {plot_dir}", flush=True)
    demo.queue(default_concurrency_limit=2).launch(
        server_name=os.getenv("GRADIO_SERVER_NAME","0.0.0.0" if os.getenv("SPACE_ID") else "127.0.0.1"),
        server_port=int(os.environ["GRADIO_SERVER_PORT"]) if os.getenv("GRADIO_SERVER_PORT") else None,
        share=False, show_error=True, inbrowser=True)
