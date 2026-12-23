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
Prediction models are linear regression for demand/cost and logistic regression for delay.
Optional MCP: `pip install -r requirements-mcp.txt`, then `python -m Agents.mcp_registry`.
MCP tool runs the same validated synthetic workflow. Configure an MCP client to use stdio.

## Prompt management

System prompts are centralized in Prompts/. Only supervisor_agent.txt is used for live LLM calls.
The remaining agent nodes use deterministic algorithms or approved predictive models. There are
no prompt templates for nodes that do not make LLM calls. See Prompts/README.md for the inventory.

Prediction agents load trusted pre-trained model artifacts from Trained-models/. Offline training is explicit via Helpers.train_models; no training occurs in LangGraph requests.
