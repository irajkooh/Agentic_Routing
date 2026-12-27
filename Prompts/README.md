# Prompts

Repository-authored prompt text lives here and is loaded with `from Prompts import load_prompt`.
The loader accepts only registered names and reads UTF-8 files relative to this package.

| File | Registered name | Purpose |
|---|---|---|
| supervisor_agent.txt | supervisor | Optional Ollama/OpenAI summary of the user's planning note |
| scenario_json.txt | scenario_json | Optional LLM conversion of plain-language disruptions into reviewable settings, flight removals, and warnings |
| system_chat.txt | system_chat | Grounded answers to free-form questions about the pilot |
| network_agent.txt | network | Network preparation role and constraints |
| demand_agent.txt | demand | Demand preparation role and constraints |
| risk_agent.txt | risk | Delay risk preparation role and constraints |
| cost_agent.txt | cost | Incremental cost preparation role and constraints |
| routing_agent.txt | routing | Feasible path enumeration role and constraints |
| optimization_agent.txt | optimization | Integer optimization role and constraints |
| validation_agent.txt | validation | Independent solution validation role and constraints |
| disruption_agent.txt | disruption | Explicitly authorized partial-service recovery role |
| default_request.txt | default_request | Fallback request used when an editable scenario profile omits one |

Load any registered prompt with `from Prompts import load_prompt`, for example
`load_prompt("optimization")`. These role prompts document agent responsibilities and guardrails;
the deterministic agents continue to call independently testable backend functions. The
supervisor prompt is used for optional summaries; `scenario_json.txt` is used only when the user
explicitly requests scenario conversion; and `system_chat.txt` grounds free-form system help.
`default_request.txt` is the fallback request for editable scenario files that omit one.
Never put API keys or private data in prompt files. The user's request is passed separately as a
user message at runtime. Editable JSON scenario presets are stored in the project-root `Scenarios/`
folder. The Optimize tab loads and creates presets. A converted draft can update settings and remove
named directed legs, with warnings shown before application. Effective scenario settings and input
rows are saved in that optimization's `Optimized_Runs/<run-id>/scenario.json` file.

The prediction mode is selected deterministically from the applied scenario, not by an LLM: it is
enabled for weekend scenarios or when weather/congestion differs from `0.3` or fuel index differs
from `1.0`. The Optimize tab shows the mode and reason immediately when optimization is clicked,
before solving. The same run-specific decision appears when a saved run is selected. Startup, preset
selection, and scenario edits do not show a prediction decision because no optimization run is
active. The automatic prediction checkbox still tracks scenario input edits. Saved run summaries and
logs record whether synthetic model estimates or editable table values were used for demand, cost,
and risk.

## Chat memory and response cache

`system_chat.txt` is used by the independent Chat tab. The UI supplies recent messages only to help
resolve follow-up references; retrieved passages from `Data/` and `Docs/` remain the factual source.
The current process keeps a bounded answer cache for five minutes (up to 128 entries), keyed by the
question, provider, retrieved knowledge, and relevant follow-up context. Clearing the conversation
also clears this process-local cache. Neither chat history nor cached answers are saved in run
folders or scenario presets.

## Model preparation agent

The deterministic `Trainer` node runs before Network, Demand, Risk, and Cost only when the applied
scenario enables prediction. With prediction OFF, it records that model checks were skipped and does
not create `Trained-models/`. With prediction ON, it verifies and loads each approved model artifact.
Fitting and promotion are offline tasks through `python -m Helpers.train_models`; a routing request
never trains or promotes a model. Missing or invalid artifacts stop the prediction run with a clear
error. Prompt files are not used to fit or validate estimators. The Optimize tab streams a colored
status below the prediction explanation while each approved artifact loads and verifies. Run reports
and scenario snapshots record each model action, reason, and release ID, or record skipped checks
when prediction was OFF.
