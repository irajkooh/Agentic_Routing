# Architecture

Gradio UI → scenario validation → compiled LangGraph → backend tools → independently validated
report and exports. No API key required. The parallel preparation nodes own distinct keys in
RoutingState; execution_log alone uses an additive reducer. The join waits for all four nodes.
The conditional validation edge either reports, fails, or invokes a single opt-in recovery.
The optional LLM features are supervisor summaries, explicit scenario text-to-JSON conversion, and
free-form Chat help. Prompts are loaded from `Prompts/`. Scenario drafts validate settings and
directed flight removals, show approximation warnings, and wait for user review and application
before optimization. The optimizer and validator remain
deterministic and never delegate allocation or validation to an LLM. Chat retrieves text from
`Data/` and `Docs/` using a persistent Chroma vector store, then requires its configured LLM to
answer from retrieved passages with source citations or say it does not know. The index refreshes
when source files change and is stored under ignored `.cache/`.

The main tabs appear in this order: Workflow, Optimize, Results, Chat, Inputs, Agents, Runs,
Simulation, and Settings. Workflow is first and its show-workflow control is on by default. The
Optimize tab holds scenario presets and conversion; Results and Chat follow it directly. Editable preset files
live in the project-root `Scenarios/` folder. Edit a preset before launching or create one from the
Optimize tab using the current settings and input tables. Selecting a preset loads it for optimization.
Each completed optimization saves the exact effective scenario plus the
submitted flight and demand rows to `Outputs/Runs/<run-id>/scenario.json`, alongside solution,
report, and log files. Nine plot reports are saved in that same run's `plots/` subfolder. The plot
folder is created only when needed; there is no separate top-level Plots output folder.

The package includes an MCP stdio server exposing a synthetic solver tool; it is not a remote
registry service or automatic discovery of external MCP servers. Hugging Face uses a single
Gradio process; no separate FastAPI server is needed.
