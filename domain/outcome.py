"""Regras que decidem o status final de um cenário."""
from __future__ import annotations

from domain.models import ScenarioStatus


def is_functional_assertion(action_type: str) -> bool:
    """Falha em ASSERT_* é falha do cenário, não erro da automação."""
    return str(action_type).upper().startswith("ASSERT_")


def failure_status(action_type: str) -> str:
    """Status provisório quando uma ação termina com erro."""
    if is_functional_assertion(action_type):
        return ScenarioStatus.FAILED
    return ScenarioStatus.AUTOMATION_ERROR


def final_status(*, timed_out: bool, failed_action_status: str | None, criteria_met: bool) -> str:
    """Status final, na ordem: tempo esgotado, ação com erro, critério, aprovado.

    ``failed_action_status`` vem de ``failure_status`` quando alguma ação terminou com erro.
    """
    if timed_out:
        return ScenarioStatus.TIMEOUT
    if failed_action_status:
        return failed_action_status
    if not criteria_met:
        return ScenarioStatus.FAILED
    return ScenarioStatus.PASSED
