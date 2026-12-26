# Agentic Routing - How It Works

*Code walkthrough for the synthetic passenger-routing pilot. Updated December 26, 2026.*

This application demonstrates routing methods with invented airline data. It does not book,
dispatch, or schedule real flights. The Workflow tab opens first and shows the compiled LangGraph
workflow by default. The tab order is Workflow, Optimize, Results, Chat, Inputs, Agents, Runs,
Simulation, and Settings. Results and Chat follow Optimize directly.

## Current release at a glance

- **Interface:** Gradio 5.50.0. Run `bash run.sh` locally to start the app and open Chrome.
- **Decision engine:** NetworkX enumerates candidate paths; OR-Tools CP-SAT allocates integer
  passenger counts; an independent validator checks the proposed result.
- **AI use:** Optional LLM calls summarize a planning note, convert scenario text into reviewable
  JSON, and answer free-form help questions. Chat uses retrieved project files and the ten common
  questions remain clickable examples.
- **Artifacts:** Each completed optimization saves nine interactive HTML reports and nine SVG
  previews. No run plot directory is required at startup.

## 1. Find the code

| Location | Responsibility |
|---|---|
| `app.py` | Gradio web entry point |
| `Agents/` | Nine LangGraph nodes, typed shared state, graph construction, solver tool |
| `Backend/` | Scenario schemas, synthetic features, path enumeration, integer solver, validation |
| `Frontend/` | Tabs, controls, callbacks, workflow display, chat and visualizations |
| `LLMs/` and `Prompts/` | Optional provider calls and all repository-authored prompt text |
| `Helpers/` | Data loading and generation, offline model training, export and deployment helpers |
| `Data/` and `Trained-models/` | Synthetic inputs and checked, pre-trained model artifacts |
| `Scenarios/` | Editable JSON presets to prepare before launch or create from the Optimize tab |
| `Outputs/Runs/` | Timestamped results, scenario snapshots, and each run's `plots/` bundle |
| `Tests/` and `Docs/` | Automated checks and system guides |

## 2. A route request through the graph

The Gradio callback validates the controls into a typed `Scenario`, turns editable tables into
records, then calls `Agents.tools.solve_routing`. The same backend functions can be exercised
without Gradio.

| Stage | What it does |
|---|---|
| Supervisor | Optionally summarizes the user's note; numeric controls remain authoritative. |
| Preparation | Network, demand, risk, and cost nodes prepare separate state fields. Demand, risk, and cost can use approved synthetic models. |
| Routing | Enumerates candidate simple paths within stop and journey-time limits. |
| Optimization | Assigns integer passenger counts under demand and shared flight-capacity constraints. |
| Validation | Independently checks the allocation against original demand and flight records. |
| Recovery | Runs only if strict service is infeasible and the user explicitly enabled partial service. |
| Report | Returns solver status, validation, metrics, routes, logs, and downloadable exports. |

The supervisor, scenario converter, and Chat can use a configured LLM. The deterministic solver
and validator do not. The scenario converter proposes clearly requested settings, exact directed
flight removals from the current input table, and warnings about approximations. The user reviews
the JSON and applies it to the controls and table before running optimization. It does not invent
flight or demand records or generate a solution.

## 3. What the optimizer decides

For each origin-destination pair, the routing engine finds simple paths allowed by the stop and
hours limits. Every candidate has cost, journey hours, and summed expected delayed passenger-legs.

- A strict solve assigns all requested passengers. Partial recovery may serve fewer passengers
  only after explicit opt-in and only when the strict solve is infeasible.
- For each flight leg, the total passengers assigned to paths containing that leg cannot exceed
  usable integer capacity.
- Each path allocation is a non-negative integer.
- An airport closure removes its incident flight legs.
- The objective is a rounded integer weighted score over cost, hours, and delay exposure. Reports
  show unrounded metric totals separately.
- Solver statuses stay explicit. A feasible result is not described as proven optimal unless the
  solver proves optimality.

A separate validator checks demand, path structure, closure rules, capacity, and reported metrics.
The included baseline is 800 of 800 passengers served, $235,600 total cost, and 8.13 mean journey
hours. Those figures describe only the bundled synthetic sample.

## 4. Predictive models and prompt files

Demand, delay risk, and cost models are fitted offline from synthetic historical tables. Their
approved joblib artifacts, metadata, checksums, and held-out metrics live in `Trained-models/`.
Routing requests load the approved release for inference; they never train or promote models.

All repository-authored prompts and the default example request live in `Prompts/` and load through
`from Prompts import load_prompt`. `supervisor_agent.txt`, `scenario_json.txt`, and `system_chat.txt`
support the three optional LLM experiences. Agent role prompts document responsibilities and
guardrails; deterministic nodes call backend functions and do not send those role prompts to an
LLM. No LLM calculates or validates allocations.

All flight, fare, delay, and historical data are invented. Airport codes are geographic examples;
the project is not an airline decision system.

## 5. Scenario presets and results

Editable synthetic presets are JSON files in the project-root `Scenarios/` folder. Edit a preset
before launching the app, or choose **Save current scenario as preset** on the Optimize tab to create one
from the current settings and input tables. Select a preset to load its settings and optimize
with them. Alternatively, describe the situation in a planning note, choose Ollama or OpenAI in the
Optimize tab provider dropdown, and choose **Convert text to scenario JSON**. The review JSON can
include removed directed flight legs and warnings about approximations. Apply it to update both
settings and the flight table. Applying JSON leaves the selected provider unchanged. Input tables
remain editable in Inputs. Optimize tab includes a collapsed field guide, and `Scenarios/README.md`
explains each value, unit, range, and example in plain language. Users can also avoid editing raw
numbers by describing the desired scenario in text and reviewing the converted JSON. The converter
keeps prediction settings unless the note asks for predictions or a forecast, and ignores any
suggested flight removals unless the note explicitly says flights or connections are unavailable.
Editing the planning note or JSON disables optimization until the draft is applied;
Optimization starts disabled. Every run requires **Convert text to scenario JSON**, review, and
**Apply JSON to controls**. Selecting a preset does not bypass this sequence. Editing the planning
note disables optimization until it has been converted, reviewed, and applied; editing the JSON
disables optimization until the JSON is applied. Saving current settings and input tables as a
preset remains available at any time. The backend also rejects optimization requests without a
successful conversion and apply.

When an optimization completes, its run ID starts with the computer's local date and time in
`YYYYMMDDTHHMMSS±HHMM` form, followed by the optimization label and a unique suffix. For example,
`20261224T153000-0600-optimization-a1b2c3d4` represents 3:30 PM at UTC-06:00. The same run ID
names `Outputs/Runs/<run-id>/` and its `plots/` folder. Reports keep an ISO 8601 UTC creation time.
The folder contains the report, scenario snapshot, execution log, allocation, and a nested `plots/`
folder, so the run's output and plots stay together:

| Location | Contents |
|---|---|
| `Outputs/Runs/<run-id>/` | Solution allocation, JSON report, execution log, and `scenario.json` with effective settings and exact submitted flight and demand rows |
| `Outputs/Runs/<run-id>/plots/` | Nine HTML reports, nine SVG previews, manifest, local Plotly runtime, and ZIP bundle |
| Results tab | CSV, JSON, plot ZIP, log, and scenario snapshot download controls |
| Runs tab | Browse saved run folders, inspect their files, and delete selected or all saved runs |

Run folders are created only when an optimization saves a result. The Chat tab indexes readable
files under `Data/` and `Docs/` in a persistent Chroma vector store under ignored `.cache/`. It
refreshes the index when those files change, then gives retrieved passages to the configured LLM.
Answers cite source files; when the passages do not support an answer, the chatbot says it does not
know based on the project knowledge base. A configured provider is required for Chat answers.

## 6. Verification and limits

The test suite covers optimizer constraints and recovery,
independent validation, model release integrity and inference, prompt loading, scenario presets and
conversion, Chroma knowledge-base extraction and chat grounding, UI callbacks, workflow
consistency, and plot exports.
The latest run reported upstream dependency warnings; warnings did not fail the suite. Re-run with
`python -m pytest Tests -q` in the project virtual environment for the current result.

The graph models directed flight legs and a fixed connection allowance, not flight instances or
changing schedules. The app does not ticket, rebook, dispatch, or control aircraft. Optional LLM
providers and hosted deployment need separate configuration and are not covered by offline tests.
See `ARCHITECTURE.md`, `AGENT_DESIGN.md`, `MATHEMATICAL_MODEL.md`, `DATA_SCHEMA.md`, and
`DEPLOYMENT.md` for details.

## 7. End-to-end: historical data, predictions, and route optimization

This section follows one optimization from the files that provide model history through the
validated saved result. “Historical” here means the bundled synthetic training examples. The app
does not receive real airline history, and it does not retrain a model when a user clicks Optimize.

### A. Build and approve the prediction models (offline release process)

1. `Helpers/data_generator.py` creates reproducible synthetic tables under `Data/`. The three
   model history files have different targets: `historical_bookings.csv` contains a base passenger
   count, a weekend flag, and observed synthetic passenger counts; `historical_delays.csv` contains
   a base delay risk, weather, congestion, and a delayed/not-delayed label; `historical_costs.csv`
   contains a base cost, fuel index, and synthetic cost.
2. `Helpers/train_models.py` sorts each table by its synthetic `day` field and holds out the last
   20% of distinct days for evaluation. It fits on the earlier 80% only. Demand and cost use linear
   regression. Delay risk uses logistic regression and predicts the probability of the positive
   `delayed` class.
3. The helper records held-out metrics, feature and target names, data and artifact checksums,
   package versions, row counts, and a shared release ID in `Trained-models/<Model>/`. It reloads
   each saved artifact and checks inference before promoting the release. These files are reviewed
   and shipped as approved artifacts; model fitting is an explicit offline task.

### B. Prepare the request and exact inputs

4. At app startup, the app reads the synthetic airport, flight, and origin-destination (OD) demand
   tables. The user can edit the demand and flight tables in Inputs. A preset can supply scenario
   controls and table rows. The saved scenario for a run later captures the exact rows submitted,
   so the result can be traced to its input.
5. The user describes any requested disruption in the Optimize tab. A configured LLM may translate
   that text into a proposed Scenario JSON object, including explicit flight-leg removals when the
   note identifies unavailable connections. This step is a text-to-settings adapter: it does not
   estimate passengers, predict delay probabilities, choose routes, or allocate seats.
6. The user reviews the JSON and applies it. The app validates the fields and updates the controls
   and applicable input rows. Optimization stays locked until conversion, review, and apply have
   completed. A preset can still be saved at any time; choosing one does not bypass this run gate.
7. The applied Scenario determines the objective weights, demand and capacity factors, airport
   closure, stop and time limits, connection allowance, partial-service setting, prediction toggle,
   and model features such as weekend, weather, congestion, and fuel index. These controls and the
   current input tables, rather than an LLM response, determine the backend request.

### C. Turn the current inputs into model estimates

8. The supervisor records the request context. The preparation nodes then handle demand, risk, and
   cost independently. If **Use synthetic predictions** is off, the app uses table demand times the
   demand factor (rounded to an integer), the table risk per flight leg, and the table cost per leg.
   No prediction artifact is needed for those values.
9. If predictions are on, the demand model receives one row per current OD pair: `base` is that
   row’s entered passenger count and `weekend` is the scenario flag. Its linear-regression estimate
   is multiplied by the demand factor and rounded to a non-negative integer. This produces the
   optimized demand for that OD pair; it is not an LLM-generated number.
10. The risk model receives one row per current directed flight leg: `base_risk` is the entered
    risk for that leg, with the scenario weather and congestion values. Logistic regression returns
    the estimated probability of a delay, rounded to four decimal places. The path model later sums
    leg probabilities as expected delayed passenger-legs; this sum is not a joint probability that
    the whole itinerary is delayed.
11. The cost model receives one row per flight leg: `base_cost` is its entered per-passenger cost
    and `fuel_index` comes from the scenario. Linear regression returns a non-negative predicted
    per-passenger leg cost, rounded to cents. The model artifacts are checked for compatible
    metadata, package versions, checksums, feature schemas, and a consistent release before use.

### D. Construct available flights and candidate paths

12. The network node computes usable integer seats for every entered leg as
    `floor(capacity × capacity_factor × (1 − reserve_fraction))`. A leg touching the closed airport
    gets zero usable seats. Only positive-capacity legs become directed edges in the NetworkX graph.
13. For every OD pair with positive predicted or entered demand, the routing node enumerates simple
    paths through that directed graph. It respects the maximum number of stops and drops paths
    whose total flight hours plus the connection allowance per transfer exceed the scenario’s
    maximum journey time.
14. For each remaining path it totals per-leg cost, flight plus connection hours, and per-leg risk.
    The three user weights are normalized to sum to one. A route’s ranking score is
    `cost_weight × cost / 500 + time_weight × hours / 12 + risk_weight × risk / 2`. The solver uses
    a rounded integer version of this score for deterministic integer optimization; reports retain
    unrounded cost, hours, and risk totals.

### E. Allocate passengers, validate, and save

15. OR-Tools CP-SAT creates a non-negative integer decision variable for each candidate path. In
    strict mode, allocations across paths for every OD pair must equal its demand. For every flight
    leg, the passengers on all paths using that leg must fit its usable capacity. The solver
    minimizes the sum of allocated passengers multiplied by each path’s weighted score.
16. If strict service is infeasible, the solver releases no allocation unless **Allow partial
    service** was explicitly enabled. In that mode it first maximizes total passengers served,
    fixes that best service count, and then minimizes route score. Solver status and whether an
    optimum was proven remain explicit in the result.
17. An independent validator checks the returned paths, demand totals, leg capacities, closures,
    and reported metrics against the scenario and the submitted input records. A result that fails
    validation is not treated as a released routing solution.
18. For a valid completed run, the app writes one local-time timestamped folder under
    `Outputs/Runs/`. It saves the applied scenario and exact input rows, allocations, report,
    execution log, and nine HTML plus nine SVG plots in that same run. The Results tab displays the
    table, validation metrics, and download controls; the Runs tab can reopen saved run contents.

The entire prediction-to-allocation path is deterministic backend work once the reviewed scenario
and inputs are fixed. LLMs may help interpret text or answer knowledge-base questions, but do not
train the shipped models, calculate predictions, enumerate allocations, or validate solver output.
