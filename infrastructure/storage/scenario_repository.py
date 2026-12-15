"""Leitura do catálogo de cenários (JSON)."""
from __future__ import annotations

import json
from pathlib import Path


class JsonScenarioRepository:
    """Lê um arquivo de catálogo ou todos os ``*.json`` de uma pasta.

    Em pasta, os arquivos são lidos em ordem de nome e os que começam com
    ``_`` são ignorados. Assim a execução, os textos e os relatórios enxergam
    exatamente os mesmos cenários.
    """

    def __init__(self, path: Path):
        self._path = path

    def load_all(self) -> list[dict]:
        files = (
            [f for f in sorted(self._path.glob("*.json")) if not f.name.startswith("_")]
            if self._path.is_dir()
            else [self._path]
        )
        scenarios: list[dict] = []
        for file in files:
            payload = json.loads(file.read_text(encoding="utf-8"))
            scenarios.extend(
                payload.get("scenarios", []) if isinstance(payload, dict)
                else payload if isinstance(payload, list) else []
            )

        ids = [item["id"] for item in scenarios]
        duplicates = sorted({item for item in ids if ids.count(item) > 1})
        if duplicates:
            raise ValueError(f"IDs de cenário duplicados: {', '.join(duplicates)}")
        return scenarios
