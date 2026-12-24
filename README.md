---
title: Agentic Routing
emoji: ✈️
colorFrom: blue
colorTo: green
sdk: gradio
sdk_version: 5.50.0
python_version: "3.12"
app_file: app.py
pinned: false
---

# Agentic_Routing

A modular, synthetic multi-source / multi-destination passenger routing demonstration.
LangGraph coordinates nine agent nodes; NetworkX enumerates candidate paths, OR-Tools CP-SAT
allocates integer passengers while satisfying shared flight capacities, and an independent validator
checks the solution. Gradio includes a show/hide switch for the rendered Mermaid workflow.

## Quick start (Mac Apple Silicon)

Install Python 3.12 (e.g. `brew install python@3.12` if you use Homebrew).
Extract the ZIP under `~/ik/Codex/` so the project is at `~/ik/Codex/Agentic_Routing/`. Back up any existing copy before replacing it. Run the setup once:

```bash
cd ~/ik/Codex/Agentic_Routing
PYTHON=python3.12 bash setup.sh
bash run.sh
```

The launcher stops an older copy of this app on its configured port, then opens the local app in Chrome automatically. It starts at http://127.0.0.1:7860 and moves to another available port if needed. Press Ctrl+C to stop the app; the launcher then quits Chrome, including its other open windows. No API keys needed.
For subsequent launches simply run `bash ~/ik/Codex/Agentic_Routing/run.sh` from any directory.
The launcher uses the local virtual environment without manual activation. The setup creates
`.env` from `.env.example` if missing; the archive contains no credentials or virtual environment.

To run the CLI or development commands after stopping the app:

```bash
cd ~/ik/Codex/Agentic_Routing
source .venv/bin/activate
python -m pytest Tests -v
python -m Helpers.data_generator
```

### Gradio workflow
On **Workflow**, turn on **Show agent workflow**. The included SVG is rendered with Mermaid from
the compiled LangGraph and checked against its current source. The accordion exposes the Mermaid
source. It needs no internet at runtime.

### Data and AI
All flight connections, costs, flight times, probabilities and historic rows are invented.
Real airport codes identify geographic examples only. Three fitted synthetic ML models are shipped in Trained-models/ and loaded for inference;
they are never trained in a routing request. Held-out metrics and release metadata are included.
Do not use their predictions for real aviation decisions.
The default supervisor is deterministic; optional Ollama/OpenAI summarizes the natural-language note.
Numeric controls remain authoritative (the LLM does not invent or silently change constraints).
The graph assumes flight legs rather than actual flight-instance schedules, with a fixed connection time.
It is not a booking, dispatch, air traffic control, or aircraft rotation system.

### Model release and plots
The Settings tab displays the shipped model versions and held-out metrics. See
[Trained-models/README.md](Trained-models/README.md) for offline training and promotion.
To train a separate candidate: `python -m Helpers.train_models --output-dir Outputs/Models/candidate`.
Serving always loads the approved artifacts; stop the app before any replacement and restart it.

The app starts without creating plot files or requiring a `Plots/Runs/` folder. Each completed
optimization creates `Plots/Runs/<timestamp>-<kind>-<id>/` with nine interactive HTML reports and
nine SVG previews; the folder is created automatically when the first run is saved. Click the
current SVGs in `Plots/` from VS Code's Explorer. Current HTML reports are in `Plots/html/`.
Download the interactive bundle from Results or open `Plots/index.html` in a browser.
See [Plots/README.md](Plots/README.md).

### Learning and production guides
Start with [HowItWorks.pdf](Docs/HowItWorks.pdf) for a code walkthrough, then read
[changes_to_production.pdf](Docs/changes_to_production.pdf) for the production readiness plan.
The recommended real-airline production changes are not implemented.

### Deployment
See [Docs/DEPLOYMENT.md](Docs/DEPLOYMENT.md) for GitHub and Hugging Face Spaces.
Tracked source and approved model artifacts are deployed: never upload .venv, .env or generated plots.
CI tests run before opt-in Space uploads; no repository has been published by this project.

### Project layout

- Frontend: Gradio, visualization, callback, workflow display.
- Backend: schemas, network, routing, optimizer, predictors, validation.
- Agents: nine LangGraph agents, shared state, tool interface and optional MCP server.
- LLMs: optional local / cloud supervisor provider.
- Prompts: the optional supervisor system prompt and default UI request. See [Prompts/README.md](Prompts/README.md).
- Data: reproducible synthetic CSV tables and configuration examples.
- Outputs: timestamped routing allocation CSVs and JSON reports in `Outputs/Solutions/` after
  every optimization, plus workflow source and other generated reports.
- Plots: nine HTML reports and SVG previews per optimization; current previews are in `Plots/`.
- Trained-models: pre-trained joblib models with checksums, metadata and held-out evaluation.
- Helpers: setup and deployment, export and data tools.
- Docs, Tests: technical documentation and executable acceptance tests.

See [Docs/ARCHITECTURE.md](Docs/ARCHITECTURE.md),
[Docs/MATHEMATICAL_MODEL.md](Docs/MATHEMATICAL_MODEL.md),
[Docs/AGENT_DESIGN.md](Docs/AGENT_DESIGN.md), [Docs/DATA_SCHEMA.md](Docs/DATA_SCHEMA.md),
and [Docs/IMPLEMENTATION_PLAN.md](Docs/IMPLEMENTATION_PLAN.md).
