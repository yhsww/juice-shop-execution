"""Entidades do domínio: o que é um resultado de ação e uma evidência de passo.

Nenhum módulo daqui conhece navegador, arquivos ou modelos de linguagem.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from domain.ui_state import UIState


class ScenarioStatus:
    """Resultado final de um cenário."""

    PASSED = "PASSED"                      # todas as ações ocorreram e o critério foi atendido
    FAILED = "FAILED"                      # as ações ocorreram, mas o critério não foi atendido
    AUTOMATION_ERROR = "AUTOMATION_ERROR"  # a automação não conseguiu executar uma ação ou a pré-condição
    TIMEOUT = "TIMEOUT"                    # o tempo do cenário ou de uma ação se esgotou


@dataclass
class ActionResult:
    """O que aconteceu ao executar uma ação do cenário."""

    action: str
    user_action: str
    data: str
    url_before: str
    url_after: str
    observed_result: str
    changed: bool
    success: bool
    messages: tuple[str, ...] = ()
    error: str | None = None
    state_before: UIState | None = None
    state_after: UIState | None = None


@dataclass
class Evidence:
    """Registro de um passo executado, gravado no JSON do cenário."""

    step: int
    action: str
    user_action: str
    data: str
    url_before: str
    url_after: str
    observed_result: str
    changed: bool
    success: bool
    screenshot: str | None
    error: str | None
    timestamp: str
    visible_text_before: str = ""
    visible_text_after: str = ""
    messages: tuple[str, ...] = ()


def utc_timestamp() -> str:
    return datetime.now(timezone.utc).isoformat()
