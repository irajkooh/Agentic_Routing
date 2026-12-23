#!/usr/bin/env bash
set -euo pipefail

# Always start from the project directory.
cd "$(dirname "$0")"

# Use the project's virtual environment without manual activation.
if [[ ! -x .venv/bin/python ]]; then
    echo "Virtual environment not found. Run this first:" >&2
    echo "  PYTHON=python3.12 bash setup.sh" >&2
    exit 1
fi

if [[ ! -f app.py ]]; then
    echo "Cannot find app.py in the project directory." >&2
    exit 1
fi

# Stop an older copy of this project's app if it is still listening on the
# configured/default port. Leave unrelated programs alone; Gradio can choose
# another available port when this one belongs to something else.
port="${GRADIO_SERVER_PORT:-7860}"
if command -v lsof >/dev/null 2>&1; then
    for pid in $(lsof -tiTCP:"$port" -sTCP:LISTEN 2>/dev/null || true); do
        command_line="$(ps -p "$pid" -o command= 2>/dev/null || true)"
        if [[ "$command_line" == *"$PWD/app.py"* ]]; then
            echo "Stopping previous Agentic_Routing server (PID $pid) on port $port..."
            kill "$pid" 2>/dev/null || true
        fi
    done
fi

echo "Starting Agentic_Routing (Gradio)..."
.venv/bin/python -u "$PWD/app.py" "$@" &
app_pid=$!

quit_browser() {
    if [[ "$(uname -s)" == "Darwin" ]]; then
        pkill -x "Google Chrome" >/dev/null 2>&1 || true
    fi
}

handle_interrupt() {
    trap - INT TERM
    kill -INT "$app_pid" 2>/dev/null || true
    wait "$app_pid" 2>/dev/null || true
    quit_browser
    exit 130
}
trap handle_interrupt INT TERM

status=0
wait "$app_pid" || status=$?
quit_browser
exit "$status"
