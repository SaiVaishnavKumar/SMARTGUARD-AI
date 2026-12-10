from types import SimpleNamespace

import httpx
import pytest

from app.rag import engine
from app.api.routes import knowledge_maintenance


class FakeResponse:
    def __init__(self, status_code: int, body: dict):
        self.status_code = status_code
        self._body = body

    def json(self):
        return self._body


def test_openai_provider_returns_generated_text(monkeypatch):
    settings = SimpleNamespace(
        llm_provider="openai",
        openai_api_key="test-key",
        openai_model="test-model",
        gemini_api_key="",
        gemini_model="",
    )
    monkeypatch.setattr(engine, "get_settings", lambda: settings)
    calls = {}

    def fake_post(url, **kwargs):
        calls.update(url=url, **kwargs)
        return FakeResponse(200, {"choices": [{"message": {"content": "Evidence-grounded answer"}}]})

    monkeypatch.setattr(engine.httpx, "post", fake_post)

    result = engine._call_optional_llm("diagnostic prompt")

    assert result == ("OPENAI", "Evidence-grounded answer")
    assert calls["headers"]["Authorization"] == "Bearer test-key"
    assert calls["json"]["model"] == "test-model"


def test_gemini_provider_returns_generated_text(monkeypatch):
    settings = SimpleNamespace(
        llm_provider="gemini",
        openai_api_key="",
        openai_model="",
        gemini_api_key="test-key",
        gemini_model="test-model",
    )
    monkeypatch.setattr(engine, "get_settings", lambda: settings)
    calls = {}

    def fake_post(url, **kwargs):
        calls.update(url=url, **kwargs)
        return FakeResponse(200, {"candidates": [{"content": {"parts": [{"text": "Retrieved guidance"}]}}]})

    monkeypatch.setattr(engine.httpx, "post", fake_post)

    result = engine._call_optional_llm("diagnostic prompt")

    assert result == ("GEMINI", "Retrieved guidance")
    assert calls["headers"]["x-goog-api-key"] == "test-key"
    assert calls["json"]["contents"][0]["parts"][0]["text"] == "diagnostic prompt"


def test_configured_provider_errors_are_not_silently_downgraded(monkeypatch):
    settings = SimpleNamespace(
        llm_provider="openai",
        openai_api_key="test-key",
        openai_model="test-model",
        gemini_api_key="",
        gemini_model="",
    )
    monkeypatch.setattr(engine, "get_settings", lambda: settings)
    monkeypatch.setattr(engine.httpx, "post", lambda *_args, **_kwargs: FakeResponse(401, {}))

    with pytest.raises(engine.LLMProviderError, match="HTTP 401"):
        engine._call_optional_llm("diagnostic prompt")


def test_local_retrieval_mode_does_not_call_provider(monkeypatch):
    settings = SimpleNamespace(llm_provider="fallback")
    monkeypatch.setattr(engine, "get_settings", lambda: settings)
    monkeypatch.setattr(
        engine.httpx,
        "post",
        lambda *_args, **_kwargs: pytest.fail("Fallback mode must not call an external provider"),
    )

    assert engine._call_optional_llm("diagnostic prompt") is None


def test_provider_network_error_is_reported(monkeypatch):
    settings = SimpleNamespace(
        llm_provider="gemini",
        openai_api_key="",
        openai_model="",
        gemini_api_key="test-key",
        gemini_model="test-model",
    )
    monkeypatch.setattr(engine, "get_settings", lambda: settings)
    monkeypatch.setattr(
        engine.httpx,
        "post",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(httpx.ConnectError("offline")),
    )

    with pytest.raises(engine.LLMProviderError, match="Could not connect to GEMINI"):
        engine._call_optional_llm("diagnostic prompt")


@pytest.mark.parametrize(
    ("provider", "expected_mode", "configured"),
    [
        ("fallback", "LOCAL_RETRIEVAL", False),
        ("openai", "LLM", True),
        ("gemini", "CONFIGURATION_REQUIRED", False),
    ],
)
def test_copilot_status_reports_configuration_without_exposing_secrets(
    monkeypatch, provider, expected_mode, configured
):
    settings = SimpleNamespace(
        llm_provider=provider,
        openai_api_key="secret-openai-key" if provider == "openai" else "",
        gemini_api_key="",
    )
    monkeypatch.setattr(knowledge_maintenance, "get_settings", lambda: settings)

    status = knowledge_maintenance.get_copilot_status()

    assert status["mode"] == expected_mode
    assert status["llm_configured"] is configured
    assert "secret-openai-key" not in str(status)
