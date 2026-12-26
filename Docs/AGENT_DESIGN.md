# Agent design

| Node | Input | Output |
|---|---|---|
| Supervisor | User note, scenario | Plan; strict mode |
| Network | Flight records, disruption, reserve | Active graph, available capacities |
| Demand | Baseline/forecast scenario | OD demand counts |
| Risk | Leg records, weather and congestion | Per-leg estimated risk |
| Cost | Leg records, fuel index | Per-leg incremental cost |
| Routing | Graph, metrics, stop/time limits | Candidate simple paths |
| Optimization | Paths, capacities, demand, weights | CP-SAT allocation and status |
| Validation | Proposed allocation, original flight and demand inputs | Independent checks |
| Disruption | Strict infeasibility plus explicit opt-in | One partial-service recovery |

Report/failure are terminal helper nodes, not additional agents.
Prediction models are linear regression for demand/cost and logistic regression for delay. When
synthetic predictions are disabled, Demand and Risk use the input table values (with configured
scenario scaling where applicable). With predictions enabled, Risk estimates each leg's delay
probability from its base-risk value plus scenario weather and congestion.
Optional MCP: `pip install -r requirements-mcp.txt`, then `python -m Agents.mcp_registry`.
MCP tool runs the same validated synthetic workflow. Configure an MCP client to use stdio.

## Prompt management

All repository-authored prompt text and the default request are centralized in Prompts/ and loaded
with `from Prompts import load_prompt`. The optional supervisor summary, scenario text-to-JSON
conversion, and free-form system help can call the configured LLM provider. Their prompts are
`supervisor_agent.txt`, `scenario_json.txt`, and `system_chat.txt`. The other role prompts document
agent responsibilities and guardrails; they are not sent to an LLM. Network, demand, risk, cost,
routing, optimization, validation, and disruption remain backend-driven. An LLM never calculates
or validates passenger allocations. See Prompts/README.md for the full inventory.

Prediction agents load trusted pre-trained model artifacts from Trained-models/. Offline training is explicit via Helpers.train_models; no training occurs in LangGraph requests.
