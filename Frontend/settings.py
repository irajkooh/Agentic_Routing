import os
def allowed_providers():
    providers=["none"]
    if os.getenv("ENABLE_OLLAMA","false").lower()=="true":
        providers.append("ollama")
    if os.getenv("ENABLE_OPENAI","false").lower()=="true" and os.getenv("OPENAI_API_KEY") and os.getenv("OPENAI_MODEL"):
        providers.append("openai")
    return providers


def default_provider():
    """Prefer the first server-configured LLM, falling back to deterministic mode."""
    return next((provider for provider in allowed_providers() if provider != "none"), "none")
