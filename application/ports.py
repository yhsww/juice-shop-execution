"""Contratos que a camada de aplicação exige do mundo externo.

A aplicação orquestra a execução e depende apenas destas interfaces.
O navegador, o disco e a rede são fornecidos pela camada de infraestrutura.
"""
from __future__ import annotations

from contextlib import AbstractAsyncContextManager
from pathlib import Path
from typing import Protocol

from domain.models import ActionResult
from domain.ui_state import UIState


class ScenarioRepository(Protocol):
    def load_all(self) -> list[dict]: ...


class BrowserSession(Protocol):
    """Uma sessão de navegador isolada, dedicada a um cenário."""

    async def prepare(self, scenario: dict) -> tuple[bool, str]:
        """Deixa a aplicação no estado exigido pela pré-condição."""

    async def perform(self, action: dict) -> ActionResult:
        """Executa uma ação do cenário na interface."""

    async def observe(self) -> UIState:
        """Lê o estado atual da tela sem lançar erro."""

    async def screenshot(self, scenario_id: str, step: int) -> str:
        """Grava a captura de tela do passo e devolve o caminho."""

    def mark_step(self, step: int, began_at: float, ended_at: float) -> None:
        """Associa o tráfego de API observado ao passo."""

    def save_network(self, har_path: Path) -> dict[int, list]:
        """Grava o HAR do cenário e devolve as chamadas de API por passo."""


class BrowserFactory(Protocol):
    def __call__(self) -> AbstractAsyncContextManager[BrowserSession]: ...


class ExecutionStore(Protocol):
    """Onde ficam as evidências de cada execução."""

    def har_path(self, scenario_id: str) -> Path: ...

    def save(self, scenario: dict, execution: dict) -> None: ...

    def save_domain_reports(self, scenarios: list[dict], executions: list[dict]) -> None: ...
