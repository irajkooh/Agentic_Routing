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
server_pid=""
cleanup() {
    if [[ -n "$server_pid" ]]; then
        kill "$server_pid" 2>/dev/null || true
        wait "$server_pid" 2>/dev/null || true
        server_pid=""
    fi
    if [[ "$(uname -s)" == "Darwin" ]] && command -v osascript >/dev/null 2>&1; then
        osascript -e 'tell application "Google Chrome" to quit' >/dev/null 2>&1 || true
    fi
}
trap cleanup EXIT INT TERM

.venv/bin/python -u "$PWD/app.py" "$@" &
server_pid=$!
set +e
wait "$server_pid"
status=$?
set -e
server_pid=""
exit "$status"
