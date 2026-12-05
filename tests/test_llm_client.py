import json

import pytest

from reporting.llm import client

VALID = {
    "flow": "f", "precondition": "p", "observed_result": "o",
    "messages": ["m"], "data": "d",
    "steps": [{"number": 1, "action": "a", "data": "d", "response": "r"}],
}
PAYLOAD = {"catalog": {}, "execution": {}}


def _fake(responses, calls):
    def fake_request(**kwargs):
        calls.append(kwargs["use_schema"])
        return responses.pop(0)
    return fake_request


def test_openai_compatible_returns_parsed_dict(monkeypatch):
    calls = []
    fenced = "```json\n" + json.dumps(VALID) + "\n```"
    monkeypatch.setattr(client, "_request_openai_compatible", _fake([fenced], calls))
    result = client._humanize_openai_compatible(PAYLOAD, "openai", "k", "u", "m")
    assert result == VALID
    assert calls == [True]


def test_openai_compatible_retries_without_schema(monkeypatch):
    calls = []
    monkeypatch.setattr(client, "_request_openai_compatible",
                        _fake(["desculpe, não sei", json.dumps(VALID)], calls))
    assert client._humanize_openai_compatible(PAYLOAD, "groq", "k", "u", "m") == VALID
    assert calls == [True, False]


def test_openai_compatible_raises_controlled_error(monkeypatch):
    calls = []
    monkeypatch.setattr(client, "_request_openai_compatible", _fake(["x", "y"], calls))
    with pytest.raises(client.LLMHumanizerError, match="não retornou JSON válido"):
        client._humanize_openai_compatible(PAYLOAD, "gemini", "k", "u", "m")


# --- fluxo comum: Claude e demais provedores -------------------------------

from types import SimpleNamespace  # noqa: E402

import anthropic  # noqa: E402


def _claude_fake(monkeypatch, replies, calls):
    class FakeMessages:
        def create(self, **kwargs):
            calls.append(kwargs)
            item = replies.pop(0)
            if isinstance(item, Exception):
                raise item
            return SimpleNamespace(content=[SimpleNamespace(type="text", text=item)])

    class FakeAnthropic:
        def __init__(self, **_):
            self.messages = FakeMessages()

    monkeypatch.setattr(anthropic, "Anthropic", FakeAnthropic)


def _claude_settings():
    return client.ProviderSettings(
        name="claude", model="modelo-x", base_url="u", api_key="k", supports_images=False
    )


def test_claude_uses_schema_then_falls_back_to_text_json(monkeypatch):
    calls = []
    _claude_fake(monkeypatch, ["desculpe", json.dumps(VALID)], calls)
    assert client.run(PAYLOAD, _claude_settings()) == VALID
    assert "output_config" in calls[0] and "output_config" not in calls[1]
    assert "RETORNE SOMENTE UM OBJETO JSON" in calls[1]["messages"][0]["content"]


def test_claude_receives_the_text_only_note(monkeypatch):
    calls = []
    _claude_fake(monkeypatch, [json.dumps(VALID)], calls)
    client.run(PAYLOAD, _claude_settings())
    assert "NOTA DE TRANSPORTE" in calls[0]["system"]
    assert "Nenhuma captura de tela" in calls[0]["messages"][0]["content"]


def test_provider_errors_are_reported_the_same_way(monkeypatch):
    monkeypatch.setenv("REPORTING_LLM_PROVIDER", "claude")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "k")
    calls = []
    _claude_fake(monkeypatch, [RuntimeError("falha de rede")], calls)
    with pytest.raises(client.LLMHumanizerError, match=r"Falha ao consultar a LLM \(claude"):
        client.humanize(PAYLOAD)


def test_default_provider_is_claude(monkeypatch):
    monkeypatch.delenv("REPORTING_LLM_PROVIDER", raising=False)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "k")
    assert client.settings().name == "claude"


def test_model_is_resolved_without_api_key(monkeypatch):
    monkeypatch.setenv("REPORTING_LLM_PROVIDER", "claude")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setenv("CLAUDE_LLM_MODEL", "claude-sonnet-5")
    assert client.settings(require_key=False).model == "claude-sonnet-5"


def test_unknown_provider_is_rejected(monkeypatch):
    monkeypatch.setenv("REPORTING_LLM_PROVIDER", "nao-existe")
    with pytest.raises(client.LLMHumanizerError, match="inválido"):
        client.settings(require_key=False)
