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
LangGraph coordinates ten agent nodes, including a deterministic Trainer; NetworkX enumerates candidate paths, OR-Tools CP-SAT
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
The main tabs are **Workflow**, **Optimize**, **Results**, **Chat**, **Inputs**, **Agents**, **Runs**,
**Simulation**, and **Settings**. **Workflow** opens first and shows the agent workflow by default.
All tab labels use the same bold teal style. The Inputs tab keeps Cost, Journey Time, and Delay
Risk objective weights balanced to exactly 100%; changing one redistributes the remaining share
between the other two. The optimizer uses the equivalent normalized fractions summing to 1.
Its included SVG is rendered with Mermaid from
the compiled LangGraph and checked against its current source. The accordion exposes the Mermaid
source. It needs no internet at runtime.

### Data and AI
All flight connections, costs, flight times, probabilities and historic rows are invented.
Real airport codes identify geographic examples only. Demand, Cost, and Risk use separate fitted
approved synthetic ML models stored under `Trained-models/`. When prediction is ON, Optimize checks
each saved training-data profile before solving. Models are reused when data is within drift
thresholds; missing, invalid, or significantly drifted models are trained and verified before
prediction. `python -m Helpers.train_models` remains available for an explicit offline three-model
release. When prediction is OFF, Trainer skips all model checks and does not create
`Trained-models/`. The models use synthetic data only and are not suitable for real aviation.
Do not use their predictions for real aviation decisions.
The default supervisor is deterministic. With a configured Ollama/OpenAI provider, users can
describe a disruption in ordinary language; the Optimize tab proposes validated settings, removes
named directed flight legs, and shows warnings for approximations before applying it.
The Chat tab retrieves current passages from `Data/` and every PDF in `Docs/` using the persistent
Chroma vector store at `Docs/chroma_vector_store/`. It hashes source files to confirm whether the
saved index is current and reuses it directly when nothing changed; PDF extraction and vector
rebuilding happen only after a source change. A configured provider answers from retrieved passages,
cites the source files, and says when the knowledge base does not contain the answer. Chat is
independent of run selection. It keeps recent conversation context in the
current UI session to understand follow-up questions; that history is not used as evidence. A
process-local answer cache reuses matching answers for five minutes, up to 128 entries. **Clear
conversation** clears the visible conversation and this process's answer cache. If exactly one LLM
provider is configured, Chat selects it automatically; when more than one is configured, choose one
in the Optimize tab. The Chat tab follows Results in the main tab bar.
The LLM does not calculate allocations or validation results.
The graph assumes flight legs rather than actual flight-instance schedules, with a fixed connection time.
It is not a booking, dispatch, air traffic control, or aircraft rotation system.

### Automatic prediction mode
Prediction mode is selected from the applied scenario. It turns on when `weekend` is true,
`weather` or `congestion` differs from `0.3`, or `fuel_index` differs from `1.0`. Otherwise, the
optimizer uses the editable table values directly. `demand_factor` applies in both modes. The
prediction decision and its reason appear when **Optimize routing** is clicked, before the solver
starts, and when a saved run is selected. Startup, preset selection, and scenario edits do not show a
run decision. The automatic prediction checkbox still tracks edits to the scenario inputs. Each scenario JSON exposes the effective
`scenario.use_predictions` value and explains it in `field_guide`; each saved run summarizes
whether predictions were used, which data source supplied demand/cost/risk, and why.

### Editable scenario presets
Edit a JSON preset before launching, or adjust the Optimize tab settings and Inputs tables and choose
**Save current scenario as preset** to create a new one. Selecting a preset loads its settings and
input rows. New preset filenames start with the entered name, then use the run-style local timestamp
and UTC offset with a unique suffix and no optimization label. The original name and both local and
UTC creation times stay in the JSON. Reusing a name creates another timestamped preset instead of
replacing the earlier one. The exact effective
scenario and submitted flight and demand inputs are saved to `Optimized_Runs/<run-id>/scenario.json`.
Use the field guide in [Scenarios/README.md](Scenarios/README.md) for units, ranges, and examples,
or describe the scenario in plain language in the Optimize tab and convert it to reviewable JSON. Time-window
airport closures are applied as full-scenario closures with a clear warning because this pilot has
no flight-instance timetable. Editing the planning note or JSON disables optimization until the
draft is reviewed and applied. Saving the current settings and input tables as a preset remains
available at any time. Every optimization, including one using a saved
preset, requires this Convert → review → Apply sequence. Selecting a preset loads its data but
does not enable optimization; convert its planning note, review the JSON, and apply it first.
Ollama scenario conversion allows 180 seconds by default for a local model response. Set
`OLLAMA_TIMEOUT_SECONDS` in `.env` if the selected local model needs more time.

### Model release and plots
The Settings tab displays each model version and held-out metrics after a prediction-enabled run.
After **Optimize routing** is clicked, a colored status directly below the prediction decision
shows each model's measured row and feature drift values first, then reports whether it is being
reused or retrained and why. Newly trained artifacts are
evaluated, integrity-checked, and loaded before prediction starts. Per-model actions, reasons, and
release IDs are included in the run log. `python -m Helpers.train_models` remains available for an
explicit offline three-model release.
Each new routing report and scenario snapshot includes a `model_preparation` object recording the
model action, reason, and release for each agent, or `skipped` when prediction was OFF.

The **Results** tab compares the optimized allocation with a deterministic shortest-hop-first
baseline. It assigns each demand row to its fewest-leg routes in row order and shares flight
capacity across origin-destination pairs. Both results use the same prepared demand, routes, costs,
risk values, and scenario constraints. The comparison shows passengers served, service rate, total
cost, mean journey time, expected delayed legs, and the weighted objective. The interactive chart
shows change from the baseline with hover details, and an adjacent table lists exact values. A
positive chart value means improvement; service is shown in percentage points and the other chart
values are percent reductions. Model held-out metrics remain available in the Settings inventory
and in a separate model-performance plot when prediction mode is ON. When prediction mode is OFF,
that plot is not generated and Results explains that model checks and evaluation were skipped.

The app starts without creating run or plot files. Only clicking **Optimize routing** creates a
timestamped `Optimized_Runs/<run-id>/` folder, after the scenario JSON has been reviewed and applied.
Preset saves, startup, solver calls from agents, and the optional MCP solver tool do not persist runs.
Each completed optimization creates the allocation, report, log, scenario snapshot, and a `plots/`
subfolder containing nine core interactive HTML reports and nine SVG previews. Prediction-enabled
runs add a tenth HTML report and SVG preview for model performance. Open the HTML or SVG
files in that run's `plots/` folder. With the recommended VS Code extension installed, HTML reports
open in Chrome on a single click. Use the **Runs** tab to browse prior timestamped runs, inspect
their reports, scenario snapshots, allocations and logs, and open or download plot files. Select
several runs for deletion or choose **Delete all saved runs**.
The ninth core plot is `09_optimizer_vs_baseline`. Prediction-enabled runs also include
`10_model_performance`; prediction-off runs omit it and show why in Results. Existing saved runs
keep their original plots; create a new run to get these artifacts in that run's bundle.
Run folder names use the computer's local date and time and include the numeric UTC offset, for
example `20261226 110650-UTC offset -0600-optimization ccb27512`. The report and scenario metadata retain an
ISO 8601 UTC creation timestamp.
Downloaded route allocation CSVs use UTF-8 with a BOM so spreadsheet apps display the arrow in
route paths correctly.
See [Docs/PLOT_EXPORTS.pdf](Docs/PLOT_EXPORTS.pdf).

### Learning and production guides
The PDF guides in `Docs/` are the project documentation and the chatbot knowledge source:

- [How it works](Docs/_HowItWorks.pdf)
- [Architecture](Docs/ARCHITECTURE.pdf)
- [Agent design](Docs/AGENT_DESIGN.pdf)
- [Data schema](Docs/DATA_SCHEMA.pdf)
- [Mathematical model](Docs/MATHEMATICAL_MODEL.pdf)
- [Plot exports](Docs/PLOT_EXPORTS.pdf)
- [Verification](Docs/VERIFICATION.pdf)
- [Deployment](Docs/DEPLOYMENT.pdf)
- [Implementation plan](Docs/IMPLEMENTATION_PLAN.pdf)
- [Production readiness](Docs/Production_Readiness.pdf)
- [Production changes reference](Docs/_Changes_to_production.pdf)

The recommended real-airline production changes are not implemented.

### Deployment
See [Docs/DEPLOYMENT.pdf](Docs/DEPLOYMENT.pdf) for GitHub and Hugging Face Spaces.
Tracked source is deployed; local approved model release artifacts are runtime state and are ignored by Git.
Never upload `.venv`, `.env`, or generated plots.
GitHub Actions is configured to test pushes to `main`, then upload tracked source to the Hugging Face
Space using the `HF_TOKEN` Actions secret and `HF_USERNAME`/`DEPLOY_HF` repository variables. A
successful upload also requests a Space restart; Hugging Face may leave the runtime paused if the
account has reached its CPU Basic quota. The scheduled `Keep Hugging Face Space Awake` workflow
pings the configured Space every 10 minutes; see the deployment guide for its best-effort limits.

### Project layout

- Frontend: Gradio, visualization, callback, workflow display.
- Backend: schemas, network, routing, optimizer, predictors, validation.
- Agents: ten LangGraph agents, shared state, tool interface and optional MCP server.
- LLMs: optional local / cloud supervisor summaries, scenario-to-JSON conversion, and grounded
  Chat answers. Chroma stores the searchable Data/Docs index in `Docs/chroma_vector_store/`, which Git ignores. Chat keeps
  recent follow-up context in the current UI session and uses a five-minute, 128-entry process-local
  answer cache.
- Prompts: the optional supervisor system prompt and default UI request. See [Prompts/README.md](Prompts/README.md).
- Data: reproducible synthetic CSV tables and configuration examples.
- Scenarios: editable JSON presets in the project root. Edit them before launch or create a preset
  from the Optimize tab using its current settings and input tables.
- Run outputs: each optimization creates a timestamped folder directly in `Optimized_Runs/` containing its
  allocation CSV, JSON report, execution log, and `scenario.json` with its exact settings and input
  rows. The Runs tab browses these folders and can delete selected runs or all saved runs.
- Run plots: nine core HTML reports and SVG previews in `Optimized_Runs/<run-id>/plots/`, plus a
  model-performance HTML report and SVG preview when prediction mode is ON.
- Route allocation CSV files use UTF-8 with a BOM so spreadsheet apps recognize Unicode arrows.
- Trained models: prediction-enabled optimizations check drift and load or retrain each model as needed. `Trained-models/` can be absent when predictions are off; use `python -m Helpers.train_models` for an explicit offline three-model release.
- Helpers: setup and deployment, export and data tools, and plot generation.
- Docs, Tests: technical documentation and executable acceptance tests.

See [Docs/ARCHITECTURE.pdf](Docs/ARCHITECTURE.pdf),
[Docs/MATHEMATICAL_MODEL.pdf](Docs/MATHEMATICAL_MODEL.pdf),
[Docs/AGENT_DESIGN.pdf](Docs/AGENT_DESIGN.pdf), [Docs/DATA_SCHEMA.pdf](Docs/DATA_SCHEMA.pdf),
and [Docs/IMPLEMENTATION_PLAN.pdf](Docs/IMPLEMENTATION_PLAN.pdf).
