import os
import atexit
import signal
import subprocess
import sys
from Frontend.gradio_ui import create_ui
from Agents.tools import solve_routing
from Plots.plot_manager import save_run_plots

demo=create_ui()
_browser_quit_requested = False
_chrome_was_running = False
_browser_url = f"http://127.0.0.1:{os.getenv('GRADIO_SERVER_PORT', '7860')}"

def _close_app_tabs():
    """Close stale tabs from this app without touching other Chrome pages."""
    url = _browser_url.replace('"', '')
    script = "\n".join([
        'tell application id "com.google.Chrome"',
        'repeat with w in windows',
        'repeat with t in (tabs of w)',
        f'if (URL of t) starts with "{url}" then close t',
        'end repeat',
        'end repeat',
        'end tell',
    ])
    return subprocess.run(
        ["osascript", "-e", script], check=False,
        capture_output=True, text=True, timeout=5,
    )

def _quit_browser_on_exit():
    """Close this app's browser tab and preserve any pre-existing Chrome session."""
    global _browser_quit_requested
    if _browser_quit_requested:
        return
    _browser_quit_requested = True
    if sys.platform != "darwin":
        return
    try:
        if _chrome_was_running:
            # Close only the Gradio tab; leave the user's existing windows and tabs alone.
            result = _close_app_tabs()
        else:
            # Chrome was launched by this app, so it has no user session to preserve.
            result = subprocess.run(
                ["pkill", "-x", "Google Chrome"],
                check=False, capture_output=True, text=True, timeout=5,
            )
        if result.returncode not in (0, 1):
            print(f"Could not close the app browser tab: {result.stderr.strip()}", file=sys.stderr, flush=True)
    except (OSError, subprocess.TimeoutExpired) as exc:
        print(f"Could not quit Google Chrome: {exc}", file=sys.stderr, flush=True)


def _handle_interrupt(signum, frame):
    _quit_browser_on_exit()
    raise KeyboardInterrupt


if __name__=="__main__":
    atexit.register(_quit_browser_on_exit)
    signal.signal(signal.SIGINT, _handle_interrupt)
    _chrome_was_running = subprocess.run(
        ["pgrep", "-x", "Google Chrome"], check=False, capture_output=True,
    ).returncode == 0 if sys.platform == "darwin" else False
    plot_dir, _ = save_run_plots(solve_routing(), kind="startup")
    print(f"Baseline plots saved to {plot_dir}", flush=True)
    try:
        if _chrome_was_running:
            # Remove leftover app tabs from an earlier interrupted run so this run opens one.
            _close_app_tabs()
        launch_result = demo.queue(default_concurrency_limit=2).launch(
            server_name=os.getenv("GRADIO_SERVER_NAME","0.0.0.0" if os.getenv("SPACE_ID") else "127.0.0.1"),
            server_port=int(os.environ["GRADIO_SERVER_PORT"]) if os.getenv("GRADIO_SERVER_PORT") else None,
            share=False, show_error=True, inbrowser=True)
        if isinstance(launch_result, tuple) and len(launch_result) > 1 and launch_result[1]:
            _browser_url = launch_result[1]
    finally:
        _quit_browser_on_exit()
