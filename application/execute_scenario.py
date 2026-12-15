"""Caso de uso: executar um cenário do início ao fim.

O fluxo é: preparar a pré-condição → executar cada ação coletando evidências →
validar o critério esperado → decidir o status → gravar. O navegador e o disco
chegam por interfaces (``application.ports``).
"""
from __future__ import annotations

import asyncio
import json
import time
from dataclasses import dataclass
from typing import Callable

from application.ports import BrowserFactory, BrowserSession, ExecutionStore
from domain.models import ActionResult, Evidence, ScenarioStatus, utc_timestamp
from domain.outcome import failure_status, final_status
from domain.validation import validate


@dataclass(frozen=True)
class RunLimits:
    """Limites que impedem que um cenário trave a execução inteira."""

    scenario_timeout_seconds: int
    action_timeout_ms: int
    max_steps: int


async def execute_scenario(
    scenario: dict,
    open_browser: BrowserFactory,
    store: ExecutionStore,
    limits: RunLimits,
    log: Callable[[str], None] = print,
) -> dict:
    started = time.monotonic()
    scenario_timeout = max(1, limits.scenario_timeout_seconds)
    scenario_id = scenario["id"]
    execution: dict = {
        "scenario_id": scenario_id,
        "status": "ERROR",
        "steps": [],
        "final_result": "",
        "messages": [],
    }

    async with open_browser() as session:
        # A pré-condição consome o tempo do cenário: um pedido travado não
        # pode bloquear o restante da execução.
        remaining = max(0.5, scenario_timeout - (time.monotonic() - started))
        try:
            prepared, preparation_error = await asyncio.wait_for(
                session.prepare(scenario), timeout=remaining
            )
        except asyncio.TimeoutError:
            prepared = False
            preparation_error = f"Tempo limite de pré-condição atingido ({scenario_timeout}s)."
        except Exception as exc:
            # Falha de pré-condição é problema da automação e não pode
            # derrubar os demais cenários.
            prepared = False
            preparation_error = f"Erro ao preparar pré-condição: {type(exc).__name__}: {exc}"

        if not prepared:
            execution["final_result"] = preparation_error
            execution["status"] = ScenarioStatus.AUTOMATION_ERROR
            log(f"[AUTOMATION_ERROR] {scenario_id} | pré-condição | {preparation_error}")
            _save(session, store, scenario, execution)
            return execution

        log(f"[START] {scenario_id} | limite: {scenario_timeout}s")

        if time.monotonic() - started >= scenario_timeout:
            execution["status"] = ScenarioStatus.TIMEOUT
            execution["final_result"] = (
                f"Tempo limite do cenário atingido ({scenario_timeout}s) durante a pré-condição."
            )
            log(f"[TIMEOUT] {scenario_id} | pré-condição excedeu {scenario_timeout}s.")
            _save(session, store, scenario, execution)
            return execution

        timed_out = await _run_actions(
            scenario, session, execution, limits, started, scenario_timeout, log
        )
        failed_action_status = execution.pop("_failure_status", None)
        if failed_action_status is None and any(not s["success"] for s in execution["steps"]):
            failed_action_status = ScenarioStatus.AUTOMATION_ERROR

        final_state = await session.observe()
        execution["final_url"] = final_state.url
        execution["network_summary"] = "Coleta de rede não habilitada."
        execution["final_visible_text"] = final_state.visible_text

        expected = scenario.get("expected", {})
        valid, message = validate(final_state, expected, evidence=execution["steps"])

        # Algumas ações abrem outra aba (doação, impressão); o critério
        # `external_url_contains` confere a URL dessa aba entre os passos.
        external = expected.get("external_url_contains")
        if valid and external:
            urls = [step.get("url_after", "") for step in execution["steps"]]
            if not any(external.casefold() in str(url).casefold() for url in urls):
                valid = False
                message = (
                    f"Nenhuma nova página/aba observada com URL contendo "
                    f"'{external}'. URLs observadas: {urls}"
                )

        execution["validation"] = {"passed": valid, "message": message}
        if not valid:
            _log_validation_failure(log, scenario_id, message, final_state.url, execution["steps"])

        execution["status"] = final_status(
            timed_out=timed_out,
            failed_action_status=failed_action_status,
            criteria_met=valid,
        )

        if timed_out and not execution["final_result"]:
            execution["final_result"] = f"Tempo limite do cenário atingido ({scenario_timeout}s)."
        elif not execution["final_result"]:
            execution["final_result"] = (
                execution["steps"][-1]["observed_result"] if execution["steps"] else message
            )

        _save(session, store, scenario, execution)
    return execution


async def _run_actions(
    scenario: dict,
    session: BrowserSession,
    execution: dict,
    limits: RunLimits,
    started: float,
    scenario_timeout: int,
    log: Callable[[str], None],
) -> bool:
    """Executa as ações em ordem. Devolve True se o tempo se esgotou."""
    scenario_id = scenario["id"]
    timed_out = False
    previous = None
    repeated = 0

    for number, action in enumerate(scenario.get("actions", []), start=1):
        if time.monotonic() - started >= scenario_timeout:
            timed_out = True
            execution["final_result"] = f"Tempo limite do cenário atingido ({scenario_timeout}s)."
            log(f"[TIMEOUT] {scenario_id} | {scenario_timeout}s atingidos antes do passo {number}.")
            break
        if number > limits.max_steps:
            execution["final_result"] = "Execução interrompida pelo limite máximo de passos."
            log(f"[ERROR] {scenario_id} | limite máximo de passos ({limits.max_steps}) atingido.")
            break

        fingerprint = json.dumps(action, sort_keys=True, ensure_ascii=False)
        repeated = repeated + 1 if fingerprint == previous else 0
        previous = fingerprint
        if repeated >= 2:
            execution["final_result"] = "Execução interrompida por repetição da mesma ação sem progresso."
            log(f"[ERROR] {scenario_id} | passo {number} | repetição da mesma ação sem progresso.")
            break

        # Uma única ação nunca pode consumir o que resta do cenário.
        remaining = scenario_timeout - (time.monotonic() - started)
        budget = min(remaining, max(20.0, limits.action_timeout_ms / 1000 * 2))
        action_started = time.time()
        try:
            result = await asyncio.wait_for(session.perform(action), timeout=max(0.1, budget))
        except asyncio.TimeoutError:
            result = await _timeout_result(session, action, budget)
            timed_out = True

        if time.monotonic() - started >= scenario_timeout:
            timed_out = True

        screenshot = await session.screenshot(scenario_id, number)
        session.mark_step(number, action_started, time.time())
        execution["steps"].append(_step_payload(scenario_id, number, result, screenshot))

        for message in result.messages:
            if message not in execution["messages"]:
                execution["messages"].append(message)

        if result.error:
            # Asserção que não confere é falha do cenário; qualquer outro erro
            # é da automação.
            status = failure_status(action.get("type", ""))
            execution["final_result"] = result.observed_result or result.error
            execution["_failure_status"] = status
            _log_action_error(log, scenario_id, number, status, result, screenshot)
            break

    return timed_out


async def _timeout_result(session: BrowserSession, action: dict, budget: float) -> ActionResult:
    current = await session.observe()
    return ActionResult(
        action=str(action.get("type", "")).upper(),
        user_action=str(action.get("user_action") or action.get("type", "")),
        data=str(action.get("data") or action.get("value") or action.get("route") or ""),
        url_before=current.url,
        url_after=current.url,
        observed_result=f"Tempo limite da ação atingido ({budget:.1f}s).",
        changed=False,
        success=False,
        error=f"Timeout da ação após {budget:.1f}s.",
        state_before=current,
        state_after=current,
    )


def _step_payload(scenario_id: str, number: int, result: ActionResult, screenshot: str) -> dict:
    evidence = Evidence(
        step=number,
        action=result.action,
        user_action=result.user_action,
        data=result.data,
        url_before=result.url_before,
        url_after=result.url_after,
        observed_result=result.observed_result,
        changed=result.changed,
        success=result.success,
        screenshot=screenshot,
        error=result.error,
        timestamp=utc_timestamp(),
        visible_text_before=result.state_before.visible_text if result.state_before else "",
        visible_text_after=result.state_after.visible_text if result.state_after else "",
        messages=result.messages,
    )
    payload = evidence.__dict__.copy()
    payload["action_id"] = f"{scenario_id}-A-{number:02d}"
    payload["network"] = []
    payload["network_summary"] = "Coleta de rede não habilitada."
    # Valores de campos não aparecem no texto da página; o conjunto de
    # controles os preserva como evidência.
    payload["controls"] = list(result.state_after.controls) if result.state_after else []
    return payload


def _save(session: BrowserSession, store: ExecutionStore, scenario: dict, execution: dict) -> None:
    _attach_network(session, store, execution)
    store.save(scenario, execution)


def _attach_network(session: BrowserSession, store: ExecutionStore, execution: dict) -> None:
    """Grava o HAR do cenário e liga as chamadas de API a cada passo."""
    har = store.har_path(execution["scenario_id"])
    try:
        per_step = session.save_network(har)
    except Exception as exc:  # a coleta de rede nunca derruba o cenário
        execution["network_summary"] = f"Falha ao salvar a coleta de rede: {exc}"
        return
    if per_step is None:
        return
    total = sum(len(items) for items in per_step.values())
    for step in execution["steps"]:
        calls = per_step.get(step.get("step"), [])
        step["network"] = calls
        step["network_summary"] = (
            f"{len(calls)} requisição(ões) de API" if calls else "Nenhuma requisição de API."
        )
    execution["network_precondition"] = per_step.get(0, [])
    execution["network_summary"] = (
        f"{total} requisição(ões) de API registradas em {har.name}."
    )


def _log_action_error(log, scenario_id: str, number: int, status: str, result: ActionResult, screenshot: str) -> None:
    log(f"[{status}] {scenario_id} | passo {number} | {result.user_action}")
    log(f"[ERROR] {result.error}")
    log(f"[ERROR] URL antes: {result.url_before}")
    log(f"[ERROR] URL depois: {result.url_after}")
    if result.observed_result:
        log(f"[ERROR] Resultado observado: {result.observed_result}")
    if screenshot:
        log(f"[ERROR] Evidência: {screenshot}")


def _log_validation_failure(log, scenario_id: str, message: str, url: str, steps: list[dict]) -> None:
    """Mostra a evidência completa quando o critério não é atendido."""
    log(f"[VALIDATION] {scenario_id} | {message}")
    log(f"[VALIDATION] URL final: {url}")
    for step in steps:
        log(
            f"[VALIDATION-EVIDENCE] {scenario_id} | passo {step.get('step')} | "
            f"success={step.get('success')} | observado={step.get('observed_result', '')[:1200]}"
        )
        if step.get("messages"):
            log(
                f"[VALIDATION-MESSAGES] {scenario_id} | passo {step.get('step')} | "
                f"{' | '.join(step.get('messages', []))[:1200]}"
            )
