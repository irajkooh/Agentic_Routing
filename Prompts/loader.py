"""Load trusted, repository-owned prompt files relative to this package."""
from pathlib import Path

_PROMPT_DIR = Path(__file__).resolve().parent
_PROMPTS = {
    "supervisor": "supervisor_agent.txt",
    "scenario_json": "scenario_json.txt",
    "system_chat": "system_chat.txt",
    "network": "network_agent.txt",
    "demand": "demand_agent.txt",
    "risk": "risk_agent.txt",
    "cost": "cost_agent.txt",
    "routing": "routing_agent.txt",
    "optimization": "optimization_agent.txt",
    "validation": "validation_agent.txt",
    "disruption": "disruption_agent.txt",
    "default_request": "default_request.txt",
}


def load_prompt(name: str) -> str:
    """Return a named prompt. Reject arbitrary paths and empty prompt files."""
    try:
        filename = _PROMPTS[name]
    except KeyError as exc:
        raise ValueError(f"Unknown prompt: {name!r}") from exc

    text = (_PROMPT_DIR / filename).read_text(encoding="utf-8").strip()
    if not text:
        raise ValueError(f"Prompt {name!r} is empty")
    return text
