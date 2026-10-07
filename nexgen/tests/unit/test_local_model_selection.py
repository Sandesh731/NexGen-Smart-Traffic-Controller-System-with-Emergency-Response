import os

from app.main import create_agent


def test_create_agent_uses_openai_client_for_local_base_url(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("AZURE_OPENAI_ENDPOINT", raising=False)
    monkeypatch.setenv("OPENAI_BASE_URL", "http://localhost:11434/v1")
    monkeypatch.setenv("OPENAI_MODEL", "llama3.2")

    agent = create_agent()

    assert agent.client is not None
    assert type(agent.client).__name__ == "OpenAIChatClient"
