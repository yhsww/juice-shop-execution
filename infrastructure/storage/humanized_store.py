"""Textos gerados pelo modelo, um JSON por cenário em ``reports/humanized/``."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any


class FileHumanizedStore:
    def __init__(self, folder: Path):
        self._folder = folder

    def load(self, scenario_id: str) -> dict[str, Any] | None:
        """Registro já gravado, ou None se não existe ou está inválido."""
        try:
            cached = json.loads((self._folder / f"{scenario_id}.json").read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None
        if not isinstance(cached, dict) or not isinstance(cached.get("content"), dict):
            return None
        return cached

    def save(self, scenario_id: str, record: dict[str, Any]) -> None:
        self._folder.mkdir(parents=True, exist_ok=True)
        (self._folder / f"{scenario_id}.json").write_text(
            json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8"
        )
