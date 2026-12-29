# Editable synthetic scenarios

Each JSON file is one complete, editable scenario. It contains a `scenario` object with every
setting, a `field_guide` with a meaning and allowed range for every setting, and an `input_data`
object containing the flight and demand rows. The input rows start from `Data/Synthetic/*.csv`.
Edit and save any preset in this folder before launching the app. Choose that preset in the Optimize tab
to load its settings and its flight and demand rows into the Inputs tab. Edits made in the app are
used for that optimization; to keep edits as a reusable preset, save them in the JSON file.

You can also create a preset from the Optimize tab: adjust the settings and Inputs tables, enter a
friendly scenario name, then choose **Save current scenario as preset**. The app keeps that name in
the JSON and puts a lowercase version of it at the beginning of a unique filename. The rest uses
the run timestamp and UTC offset format, followed by an eight-character suffix and no optimization
label: `<name> YYYYMMDD HHMMSS-UTC offset ±HHMM <suffix>.json`. For example,
`winter_storm 20261226 114500-UTC offset -0600 ccb27512.json`. Reusing a name creates another
preset. The JSON records both `created_at_local` and `created_at_utc`. The Baseline preset is marked
with `is_default: true`, so its timestamped filename can change without changing which values the
app loads at startup.

If you would rather describe a situation in words, open the Optimize tab, write the whole situation in the
planning note, select Ollama or OpenAI in the nearby provider dropdown, choose **Convert text to
scenario JSON**, review the proposed settings, removed flight legs, and warnings, then choose
**Apply JSON to controls**. The app can map city names to airport codes and remove specified
directed flight legs from the Inputs table. It warns when weather is applied network-wide or a
time-window airport closure must be approximated as a full-scenario closure. Flight removals are
checked against the current directed Inputs rows. If the model reverses a clearly stated city-to-city
direction, the app uses the direction from the note when that row exists; if the requested row does
not exist, it skips removal and adds a review warning instead of failing conversion. This conversion
requires a configured LLM provider. Applying JSON keeps the current provider selection. The field guide is also available
in the Optimize tab.

**Optimize routing** starts disabled. Every optimization requires converting the planning note,
reviewing the JSON, and applying it. Selecting a preset loads its planning note and data but does
not enable optimization; convert, review, and apply that preset before running. Saving current
controls and input tables as a preset is always available.

## Scenario fields in plain language

The preset file has a short description, a `scenario` object, a `field_guide` object, and an
`input_data` object. Edit values inside `scenario` and rows inside `input_data`;
keep the JSON punctuation, quotes, commas, and `true`/`false` values intact. Ranges below match the
the Optimize tab controls.

| Field | Meaning | Example or allowed values |
|---|---|---|
| `request` | A note describing the planning goal. It is summarized for the workflow; solver priorities come from `weights`. | Text, such as `Prioritize low cost but keep trips under 10 hours.` |
| `weights` | Relative importance of cost, journey time, and delay risk, in that order. The Inputs tab balances the three sliders so they always total 100%; the optimizer converts them to fractions summing to 1. | `[50, 30, 20]` means 50% cost, 30% journey time, and 20% delay risk. JSON inputs are normalized by the optimizer. |
| `spare_capacity` | Fraction of seats held back as reserve. | `0.10` holds back 10%; range 0-0.50. |
| `capacity_factor` | Fraction of original seats that remain available before reserve is held back. | `0.80` leaves 80% available; range 0-1. Combined usable capacity is original seats × this factor × (1 - reserve). |
| `demand_factor` | Multiplier applied to passenger demand. | `1.20` increases demand by 20%; `0.90` reduces it by 10%; range 0-3. |
| `max_stops` | Maximum number of intermediate airports in a route. | `0` means direct flights only; range 0-3. |
| `max_hours` | Maximum total journey length for a candidate route. | `12` means at most 12 hours; range 1-24. |
| `connection_hours` | Fixed hours added for each transfer between flights. | `1.0` adds one hour per connection; range 0-4. |
| `closed_airport` | Airport removed from the network, including all flights to and from it. | `None` means no closure; otherwise use a listed airport code such as `ATL`. |
| `allow_partial` | Whether recovery may serve fewer passengers if serving everyone is infeasible. | `true` explicitly allows partial service; `false` requires full service. |
| `use_predictions` | Saved effective mode for demand, cost, and risk. The app sets this automatically. | Predictions turn on when `weekend` is true, `weather` or `congestion` differs from `0.3`, or `fuel_index` differs from `1.0`. Otherwise edited input table estimates are used. |
| `weekend` | Weekend indicator used by the synthetic demand prediction. | `true` for weekend; only affects predicted demand when predictions are enabled. |
| `weather` | Synthetic weather severity used in risk prediction. | `0` is none, `1` is strongest; range 0-1. |
| `congestion` | Synthetic congestion level used in risk prediction. | `0` is none, `1` is strongest; range 0-1. |
| `fuel_index` | Relative synthetic fuel-price input for predicted flight cost. | `1.0` is the reference level; `1.1` is 10% higher; range 0.8-1.3. |
| `llm_provider` | Provider saved alongside the scenario settings. The active provider is controlled by the Optimize tab dropdown beside the text converter. | `none`, `ollama` or `openai`; the provider must be enabled on the server to use it. |
| `time_limit` | Maximum solver time for one optimization stage. | Seconds, from 1 to 60. A time limit may return a feasible result without proving it optimal. |

`scenario.use_predictions` is the current mode indicator in each JSON file: `true` means the Demand,
Cost, and Risk agents use synthetic model estimates; `false` means they use the editable table
values. On preset load and JSON application the app derives this field from the four model inputs
above. Immediately after **Optimize routing** is clicked, the app shows the decision and its reason
before the solver starts. Selecting a saved run shows that run's prediction decision and data source.
Startup, preset selection, and editing scenario inputs do not show a prediction decision because
there is no active run to describe; the automatic prediction checkbox still tracks input edits.
`scenario.json` and `execution.log` retain the prediction mode for each saved run.

Each JSON file includes this field guide under `field_guide`, so the meanings and ranges are visible
beside the values while editing. Flight rows have `origin`, `destination`, `capacity`, `cost`,
`hours`, and `risk`; capacity is an integer from 0 to 100000, cost is 0 to 100000, hours is greater
than 0 to 100, and risk is 0 to 1. Demand rows have `origin`, `destination`, and `passengers`; the
passenger count is an integer from 0 to 100000. Airport codes must exist in
`Data/Synthetic/airports.csv`; each table must have unique origin/destination pairs and at least
one row. `scenario.llm_provider` records the provider used when the preset was saved. The active
provider is selected separately from the dropdown beside the Optimize tab's text-conversion controls.

The selected `Scenario` is shared across the LangGraph workflow. The app automatically enables
predictions when weekend is selected, weather or congestion differs from `0.3`, or fuel index
differs from `1.0`; neutral settings use the editable table estimates. Demand factor applies in
both modes. Network applies closures, capacity and reserve settings; Demand, Risk and Cost use the
effective prediction mode and scenario features; Routing applies stop and time limits and uses cost/risk estimates; Optimization applies
weights and service rules; Validation checks the result; Disruption runs only when partial service
is enabled and strict optimization is infeasible.

Keep the `scenario` object valid under `Backend.schemas.Scenario`. The optional LLM provider is
chosen separately in Settings. Users can also type a planning note, choose **Convert text to
scenario JSON**, review or edit the JSON, then choose **Apply JSON to controls**. This conversion
requires a configured provider. Prompts and role instructions are stored in `Prompts/`.

After each optimization, the app saves the exact effective settings and selected preset name as
`Optimized_Runs/<run-id>/scenario.json`, alongside that run's allocation, report, and execution log.
The run ID begins with a readable scenario name, followed by local date and time and a signed UTC offset
(`<scenario-name> YYYYMMDD HHMMSS-UTC offset ±HHMM-optimization <suffix>`);
the saved metadata also includes the UTC creation time.
The Results tab also provides the snapshot for download. It includes the actual flight and demand
rows submitted for the run, so hand-edited input tables are captured along with the profile
settings. The routing report contains the same scenario provenance.

When the applied scenario enables prediction, Optimize compares each model's saved training-data
profile with the current synthetic training data. It reuses verified models within drift thresholds
and retrains missing, invalid, or significantly drifted models before solving. The Optimize tab
shows measured row and feature drift values before each model's load/retrain decision. Trainer
decisions and release IDs are included in the run log and
Settings. When prediction is off, model checks are skipped and `Trained-models/` is not created.
`python -m Helpers.train_models` remains available for an explicit offline three-model release.
The run's model-performance plot shows held-out Demand/Cost MAE and Risk ROC-AUC, or explains that
preparation was skipped when prediction was OFF.
The saved `routing_report.json` and `scenario.json` also record the per-model preparation action
and reason, along with each loaded model release when prediction is ON.

## Chat knowledge assistant

Chat is separate from scenario and run selection. It retrieves current project passages from `Data/`
and all readable PDFs in `Docs/` and uses a configured Ollama or OpenAI provider to answer with
source citations. Recent conversation messages help interpret follow-up questions but are not
treated as factual evidence. The UI keeps this short-term history for the current session; **Clear
conversation** resets it. Matching answers may be reused from a five-minute process-local cache
(maximum 128 entries). Chat history and its cache are not included in scenario presets or run files.
