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
The main tabs are **Workflow**, **Optimize**, **Inputs**, **Agents**, **Results**, **Chat**, **Runs**,
**Simulation**, and **Settings**. **Workflow** opens first and shows the agent workflow by default.
Its included SVG is rendered with Mermaid from
the compiled LangGraph and checked against its current source. The accordion exposes the Mermaid
source. It needs no internet at runtime.

### Data and AI
All flight connections, costs, flight times, probabilities and historic rows are invented.
Real airport codes identify geographic examples only. Three fitted synthetic ML models are shipped in Trained-models/ and loaded for inference;
they are never trained in a routing request. Held-out metrics and release metadata are included.
Do not use their predictions for real aviation decisions.
The default supervisor is deterministic. With a configured Ollama/OpenAI provider, users can
describe a disruption in ordinary language; the Optimize tab proposes validated settings, removes
named directed flight legs, and shows warnings for approximations before applying it.
The Chat tab retrieves current passages from `Data/` and `Docs/` using a local persistent Chroma
vector store. A configured provider answers from those passages, cites the source files, and says
when the knowledge base does not contain the answer. The index refreshes when source files change.
The Chat tab follows Results in the main tab bar.
The LLM does not calculate allocations or validation results.
The graph assumes flight legs rather than actual flight-instance schedules, with a fixed connection time.
It is not a booking, dispatch, air traffic control, or aircraft rotation system.

### Editable scenario presets
Edit a JSON preset before launching, or adjust the Optimize tab settings and Inputs tables and choose
**Save current scenario as preset** to create a new one. Selecting a preset loads its settings and
input rows. The exact effective
scenario and submitted flight and demand inputs are saved to `Outputs/Runs/<run-id>/scenario.json`.
Use the field guide in [Scenarios/README.md](Scenarios/README.md) for units, ranges, and examples,
or describe the scenario in plain language in the Optimize tab and convert it to reviewable JSON. Time-window
airport closures are applied as full-scenario closures with a clear warning because this pilot has
no flight-instance timetable. Editing the planning note or JSON disables optimization until the
draft is reviewed and applied. Saving the current settings and input tables as a preset remains
available at any time. Every optimization, including one using a saved
preset, requires this Convert → review → Apply sequence. Selecting a preset loads its data but
does not enable optimization; convert its planning note, review the JSON, and apply it first.

### Model release and plots
The Settings tab displays the shipped model versions and held-out metrics. See
[Trained-models/README.md](Trained-models/README.md) for offline training and promotion.
To train a separate candidate: `python -m Helpers.train_models --output-dir Outputs/Models/candidate`.
Serving always loads the approved artifacts; stop the app before any replacement and restart it.

The app starts without creating plot files or requiring a Runs folder. Each completed optimization
creates `Outputs/Runs/<run-id>/` with the allocation, report, log, scenario snapshot, and a `plots/`
subfolder containing nine interactive HTML reports and nine SVG previews. Open the HTML or SVG
files in that run's `plots/` folder. With the recommended VS Code extension installed, HTML reports
open in Chrome on a single click. Use the **Runs** tab to browse prior timestamped runs, inspect
their reports, scenario snapshots, allocations and logs, and open or download plot files. Select
several runs for deletion or choose **Delete all saved runs**.
Run folder names use the computer's local date and time and include the numeric UTC offset, for
example `20261224T153000-0600-optimization-a1b2c3d4`. The report and scenario metadata retain an
ISO 8601 UTC creation timestamp.
Downloaded route allocation CSVs use UTF-8 with a BOM so spreadsheet apps display the arrow in
route paths correctly.
See [Docs/PLOT_EXPORTS.md](Docs/PLOT_EXPORTS.md).

### Learning and production guides
Every Markdown guide in `Docs/` has a matching PDF. The editable Markdown source and PDF are
kept together for each guide:

- [How it works (PDF)](Docs/HowItWorks.pdf) · [source](Docs/HowItWorks.md)
- [Architecture (PDF)](Docs/ARCHITECTURE.pdf) · [source](Docs/ARCHITECTURE.md)
- [Agent design (PDF)](Docs/AGENT_DESIGN.pdf) · [source](Docs/AGENT_DESIGN.md)
- [Data schema (PDF)](Docs/DATA_SCHEMA.pdf) · [source](Docs/DATA_SCHEMA.md)
- [Mathematical model (PDF)](Docs/MATHEMATICAL_MODEL.pdf) · [source](Docs/MATHEMATICAL_MODEL.md)
- [Plot exports (PDF)](Docs/PLOT_EXPORTS.pdf) · [source](Docs/PLOT_EXPORTS.md)
- [Verification (PDF)](Docs/VERIFICATION.pdf) · [source](Docs/VERIFICATION.md)
- [Deployment (PDF)](Docs/DEPLOYMENT.pdf) · [source](Docs/DEPLOYMENT.md)
- [Implementation plan (PDF)](Docs/IMPLEMENTATION_PLAN.pdf) · [source](Docs/IMPLEMENTATION_PLAN.md)
- [Production readiness (PDF)](Docs/Production_Readiness.pdf) · [source](Docs/Production_Readiness.md)

The recommended real-airline production changes are not implemented.

### Deployment
See [Docs/DEPLOYMENT.md](Docs/DEPLOYMENT.md) for GitHub and Hugging Face Spaces.
Tracked source and approved model artifacts are deployed: never upload .venv, .env or generated plots.
The source revision is on GitHub and has been uploaded to the Hugging Face Space. Its Gradio
runtime remains paused while Hugging Face resolves the account's CPU Basic quota. Automatic GitHub
uploads remain off until the `HF_TOKEN` Actions secret is configured; the manual upload helper is
`Helpers/deploy_hf.py`.
The scheduled `Keep Hugging Face Space Awake` workflow pings the configured Space every 10 minutes;
see the deployment guide for its best-effort limits.

### Project layout

- Frontend: Gradio, visualization, callback, workflow display.
- Backend: schemas, network, routing, optimizer, predictors, validation.
- Agents: nine LangGraph agents, shared state, tool interface and optional MCP server.
- LLMs: optional local / cloud supervisor summaries, scenario-to-JSON conversion, and grounded
  Chat answers. Chroma stores the searchable Data/Docs index under ignored `.cache/`.
- Prompts: the optional supervisor system prompt and default UI request. See [Prompts/README.md](Prompts/README.md).
- Data: reproducible synthetic CSV tables and configuration examples.
- Scenarios: editable JSON presets in the project root. Edit them before launch or create a preset
  from the Optimize tab using its current settings and input tables.
- Outputs: each optimization creates a timestamped folder in `Outputs/Runs/` containing its
  allocation CSV, JSON report, execution log, and `scenario.json` with its exact settings and input
  rows. The Runs tab browses these folders and can delete selected runs or all saved runs.
- Run plots: nine HTML reports and SVG previews in `Outputs/Runs/<run-id>/plots/`, beside the other
  artifacts for that optimization.
- Route allocation CSV files use UTF-8 with a BOM so spreadsheet apps recognize Unicode arrows.
- Trained-models: pre-trained joblib models with checksums, metadata and held-out evaluation.
- Helpers: setup and deployment, export and data tools, and plot generation.
- Docs, Tests: technical documentation and executable acceptance tests.

See [Docs/ARCHITECTURE.md](Docs/ARCHITECTURE.md),
[Docs/MATHEMATICAL_MODEL.md](Docs/MATHEMATICAL_MODEL.md),
[Docs/AGENT_DESIGN.md](Docs/AGENT_DESIGN.md), [Docs/DATA_SCHEMA.md](Docs/DATA_SCHEMA.md),
and [Docs/IMPLEMENTATION_PLAN.md](Docs/IMPLEMENTATION_PLAN.md).
