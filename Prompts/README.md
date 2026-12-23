# Prompts

Repository-authored prompt text lives here and is loaded with `from Prompts import load_prompt`.
The loader accepts only registered names and reads UTF-8 files relative to this package.

| File | Registered name | Purpose |
|---|---|---|
| supervisor_agent.txt | supervisor | Optional Ollama/OpenAI summary of the user's planning note |
| default_request.txt | default_request | Initial request shown in the Gradio UI |

Edit the relevant file directly. A fresh provider call reads the current supervisor prompt;
restart the app to refresh the default request in the UI. Never put API keys or private data in
prompt files. The user's request is passed separately as a user message at runtime.
