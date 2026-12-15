"""Dublês de teste para o caso de uso de humanização."""
from __future__ import annotations

CONTENT = {"flow": "f", "precondition": "p", "observed_result": "o",
           "messages": [], "data": "d", "steps": []}


class FakeGenerator:
    provider = "claude"
    model = "claude-teste"
    prompt_version = "1"
    prompt_sha = "abc"

    def __init__(self, content=None):
        self.sent: list[dict] = []
        self._content = content or dict(CONTENT, flow="novo")

    def generate(self, payload):
        self.sent.append(payload)
        return dict(self._content)
