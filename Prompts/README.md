# Prompts

Repository-authored prompt text lives here and is loaded with `from Prompts import load_prompt`.
The loader accepts only registered names and reads UTF-8 files relative to this package.

| File | Registered name | Purpose |
|---|---|---|
| supervisor_agent.txt | supervisor | Optional Ollama/OpenAI summary of the user's planning note |
| network_agent.txt | network | Network preparation role and constraints |
| demand_agent.txt | demand | Demand preparation role and constraints |
| risk_agent.txt | risk | Delay risk preparation role and constraints |
| cost_agent.txt | cost | Incremental cost preparation role and constraints |
| routing_agent.txt | routing | Feasible path enumeration role and constraints |
| optimization_agent.txt | optimization | Integer optimization role and constraints |
| validation_agent.txt | validation | Independent solution validation role and constraints |
| disruption_agent.txt | disruption | Explicitly authorized partial-service recovery role |
| default_request.txt | default_request | Initial request shown in the Gradio UI |

Load any registered prompt with `from Prompts import load_prompt`, for example
`load_prompt("optimization")`. These role prompts document agent responsibilities and guardrails;
the deterministic agents continue to call independently testable backend functions. Only the
supervisor prompt is sent to an LLM today. A fresh provider call reads the current supervisor
prompt; restart the app to refresh the default request in the UI. Never put API keys or private
data in prompt files. The user's request is passed separately as a user message at runtime.
