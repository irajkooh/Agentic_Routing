# Architecture

Gradio UI → scenario validation → compiled LangGraph → backend tools → independently validated
report and exports. No API key required. The parallel preparation nodes own distinct keys in
RoutingState; execution_log alone uses an additive reducer. The join waits for all four nodes.
The conditional validation edge either reports, fails, or invokes a single opt-in recovery.
Only the supervisor optionally calls an LLM. All numeric scenario fields are explicit and authoritative.

The package includes an MCP stdio server exposing a synthetic solver tool; it is not a remote
registry service or automatic discovery of external MCP servers. Hugging Face uses a single
Gradio process; no separate FastAPI server is needed.
