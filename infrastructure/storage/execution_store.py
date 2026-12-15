"""Grava as evidências de cada execução em ``reports/executions/``."""
from __future__ import annotations

import json
from pathlib import Path

from infrastructure.reports.markdown_report import save_domain_reports, save_report


class FileExecutionStore:
    """Por cenário: ``CEN-xx.json`` (evidência), ``.md`` (ficha) e ``.har`` (rede)."""

    def __init__(self, folder: Path):
        self._folder = folder

    def har_path(self, scenario_id: str) -> Path:
        return self._folder / f"{scenario_id}.har"

    def save(self, scenario: dict, execution: dict) -> None:
        base = self._folder / scenario["id"]
        base.parent.mkdir(parents=True, exist_ok=True)
        base.with_suffix(".json").write_text(
            json.dumps(execution, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        save_report(base.with_suffix(".md"), scenario, execution)

    def save_domain_reports(self, scenarios: list[dict], executions: list[dict]) -> None:
        save_domain_reports(self._folder, scenarios, executions)
