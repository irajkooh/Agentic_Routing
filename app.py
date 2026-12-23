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

def _quit_browser_on_exit():
    """Quit the default local browser after the macOS app server exits."""
    global _browser_quit_requested
    if _browser_quit_requested:
        return
    _browser_quit_requested = True
    if sys.platform != "darwin":
        return
    try:
        print("Closing Google Chrome...", flush=True)
        result = subprocess.run(
            ["pkill", "-x", "Google Chrome"],
            check=False, capture_output=True, text=True, timeout=5,
        )
        if result.returncode not in (0, 1):
            print(f"Could not quit Google Chrome: {result.stderr.strip()}", file=sys.stderr, flush=True)
    except (OSError, subprocess.TimeoutExpired) as exc:
        print(f"Could not quit Google Chrome: {exc}", file=sys.stderr, flush=True)


def _handle_interrupt(signum, frame):
    _quit_browser_on_exit()
    raise KeyboardInterrupt


if __name__=="__main__":
    atexit.register(_quit_browser_on_exit)
    signal.signal(signal.SIGINT, _handle_interrupt)
    plot_dir, _ = save_run_plots(solve_routing(), kind="startup")
    print(f"Baseline plots saved to {plot_dir}", flush=True)
    try:
        demo.queue(default_concurrency_limit=2).launch(
            server_name=os.getenv("GRADIO_SERVER_NAME","0.0.0.0" if os.getenv("SPACE_ID") else "127.0.0.1"),
            server_port=int(os.environ["GRADIO_SERVER_PORT"]) if os.getenv("GRADIO_SERVER_PORT") else None,
            share=False, show_error=True, inbrowser=True)
    finally:
        _quit_browser_on_exit()
