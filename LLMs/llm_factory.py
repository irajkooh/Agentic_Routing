"""Optional LLMs: summarize intent without altering explicit validated inputs."""
import os
import httpx
from Prompts import load_prompt

def summarize_intent(request, provider):
    if not request.strip():
        return "Use the explicit scenario controls to optimize the synthetic network."
    if provider=="none":
        return "Using explicit scenario controls. Natural-language note: "+request
    try:
        if provider=="ollama":
            base=os.getenv("OLLAMA_BASE_URL","http://127.0.0.1:11434").rstrip("/")
            payload={"model":os.getenv("OLLAMA_MODEL","qwen2.5:7b"),"stream":False,
                     "messages":[{"role":"system","content":load_prompt("supervisor")},{"role":"user","content":request}]}
            response=httpx.post(base+"/api/chat",json=payload,timeout=30)
            response.raise_for_status()
            return response.json()["message"]["content"]
        if provider=="openai":
            key=os.getenv("OPENAI_API_KEY")
            model=os.getenv("OPENAI_MODEL")
            if not key or not model:
                return "Cloud LLM unavailable: configure server API key and model. Using explicit controls."
            response=httpx.post("https://api.openai.com/v1/chat/completions",
                headers={"Authorization":"Bearer "+key},
                json={"model":model,"messages":[{"role":"system","content":load_prompt("supervisor")},{"role":"user","content":request}]},
                timeout=30)
            response.raise_for_status()
            return response.json()["choices"][0]["message"]["content"]
    except (httpx.HTTPError,KeyError,TypeError,ValueError,IndexError):
        return "LLM request failed. Continuing with explicit scenario controls."
    return "Using explicit scenario controls."
