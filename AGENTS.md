# Coding instructions

Keep the nine capitalized master folders. Keep editable presets in Scenarios/. Frontend and LangGraph agents are adapters;
Backend functions must remain independently testable. Never use an LLM to calculate or validate
allocations. Use synthetic fixtures, type-safe shared state, integer constraints, and explicit
solver status. Do not silently relax hard constraints or publish user credentials. On changes
run `python -m pytest Tests -q` in the project virtual environment. If the compiled graph changes,
regenerate both Mermaid source and SVG (Docs/DEPLOYMENT.pdf). Do not commit .env or .venv.

All repository-authored LLM prompts and default example requests belong in Prompts/; use
`from Prompts import load_prompt`. Do not hard-code prompt text inside agents or provider code.

Use approved pre-trained model artifacts at inference; never train during a routing request.
Offline training goes through Helpers.train_models. Preserve release metadata and evaluation.
Save nine run-specific plots via Helpers.plot_manager under Optimized_Runs/<run-id>/plots/.
Do not commit generated Optimized_Runs/.
Name each run with the machine's local timestamp and numeric UTC offset
(YYYYMMDD HHMMSS-UTC offset ±HHMM-optimization <suffix>); keep UTC creation metadata in the saved report.

Prediction mode is derived from the applied scenario: enable it for weekend=true, weather or
congestion not equal to 0.3, or fuel_index not equal to 1.0; otherwise use table estimates.
Show the decision and reason immediately on Optimize click before invoking the solver. Record the
effective mode in scenario snapshots, run summaries, and execution logs. Keep demand_factor active
in both modes.

The Chat tab is independent of selected optimization runs. It may use recent conversation context
to resolve follow-up questions, but retrieved Data/Docs passages are the only factual evidence.
Maintain its bounded, short-lived answer cache and keep chat state out of run artifacts.
