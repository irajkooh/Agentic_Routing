import pytest

from Prompts import load_prompt
from LLMs import llm_factory


@pytest.mark.parametrize("name", [
    "supervisor", "network", "demand", "risk", "cost", "routing",
    "optimization", "validation", "disruption", "default_request",
])
def test_prompt_is_available_from_another_cwd(name, monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    assert load_prompt(name).strip()


def test_prompt_loader_rejects_unregistered_path():
    with pytest.raises(ValueError):
        load_prompt("../.env")


@pytest.mark.parametrize("provider", ["ollama", "openai"])
def test_provider_uses_external_prompt(monkeypatch, provider):
    captured = {}

    class Response:
        def raise_for_status(self):
            pass

        def json(self):
            if provider == "ollama":
                return {"message": {"content": "Test summary"}}
            return {"choices": [{"message": {"content": "Test summary"}}]}

    def fake_post(url, **kwargs):
        captured["messages"] = kwargs["json"]["messages"]
        return Response()

    monkeypatch.setattr(llm_factory.httpx, "post", fake_post)
    monkeypatch.setenv("OPENAI_API_KEY", "test-only")
    monkeypatch.setenv("OPENAI_MODEL", "test-model")
    monkeypatch.setattr(llm_factory, "load_prompt", lambda name: f"External {name} prompt")
    assert llm_factory.summarize_intent("User request", provider) == "Test summary"
    assert captured["messages"] == [
        {"role": "system", "content": "External supervisor prompt"},
        {"role": "user", "content": "User request"},
    ]


def test_deterministic_supervisor_does_not_load_prompt(monkeypatch):
    def fail(name):
        raise AssertionError("Deterministic mode must not load an LLM prompt")

    monkeypatch.setattr(llm_factory, "load_prompt", fail)
    assert "Using explicit scenario controls" in llm_factory.summarize_intent("Test", "none")
