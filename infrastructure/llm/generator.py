"""Adaptador que liga o caso de uso de humanização ao provedor de LLM configurado."""
from __future__ import annotations

from typing import Any

from infrastructure.llm.client import humanize, settings
from infrastructure.llm.prompt import PROMPT_SHA

PROMPT_VERSION = "6"


class LLMTextGenerator:
    """Provedor, modelo e versão do prompt vêm do ``.env`` e do código do prompt."""

    def __init__(self, require_key: bool = True):
        self._settings = settings(require_key=require_key)
        self.provider = self._settings.name
        self.model = self._settings.model
        self.prompt_version = PROMPT_VERSION
        self.prompt_sha = PROMPT_SHA

    def generate(self, payload: dict[str, Any]) -> dict[str, Any]:
        return humanize(payload)
