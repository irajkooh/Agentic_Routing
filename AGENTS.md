# Coding instructions

Keep the nine capitalized master folders. Frontend and LangGraph agents are adapters;
Backend functions must remain independently testable. Never use an LLM to calculate or validate
allocations. Use synthetic fixtures, type-safe shared state, integer constraints, and explicit
solver status. Do not silently relax hard constraints or publish user credentials. On changes
run `python -m pytest Tests -q` in the project virtual environment. If the compiled graph changes,
regenerate both Mermaid source and SVG (Docs/DEPLOYMENT.md). Do not commit .env or .venv.

All repository-authored LLM prompts and default example requests belong in Prompts/; use
`from Prompts import load_prompt`. Do not hard-code prompt text inside agents or provider code.

Use approved pre-trained model artifacts at inference; never train during a routing request.
Offline training goes through Helpers.train_models. Preserve release metadata and evaluation.
Save nine run-specific plots via Plots.plot_manager; do not commit generated Plots/Runs/.
