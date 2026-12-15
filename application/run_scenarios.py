"""Caso de uso: selecionar cenários do catálogo e executá-los em sequência."""
from __future__ import annotations

from typing import Callable

from application.execute_scenario import RunLimits, execute_scenario
from application.ports import BrowserFactory, ExecutionStore, ScenarioRepository
from domain.models import ScenarioStatus


def select_scenarios(
    scenarios: list[dict],
    ids: set[str] | None = None,
    domains: set[str] | None = None,
) -> list[dict]:
    """Filtra por ID e/ou domínio, recusando nomes que não existem no catálogo."""
    wanted_domains = {domain.upper() for domain in domains} if domains else None
    domain_of = lambda s: s.get("domain", s["id"].split("-")[1]).upper()

    if wanted_domains:
        unknown = wanted_domains - {domain_of(s) for s in scenarios}
        if unknown:
            available = ", ".join(sorted({domain_of(s) for s in scenarios}))
            raise ValueError(
                f"Domínios não encontrados: {', '.join(sorted(unknown))}. Disponíveis: {available}"
            )
    if ids:
        missing = ids - {s["id"] for s in scenarios}
        if missing:
            raise ValueError(f"Cenários não encontrados: {', '.join(sorted(missing))}")

    return [
        s for s in scenarios
        if (ids is None or s["id"] in ids)
        and (wanted_domains is None or domain_of(s) in wanted_domains)
    ]


async def run_scenarios(
    repository: ScenarioRepository,
    open_browser: BrowserFactory,
    store: ExecutionStore,
    limits: RunLimits,
    ids: set[str] | None = None,
    domains: set[str] | None = None,
    log: Callable[[str], None] = print,
) -> list[dict]:
    selected = select_scenarios(repository.load_all(), ids, domains)

    results = [
        await execute_scenario(scenario, open_browser, store, limits, log)
        for scenario in selected
    ]

    # Consolidação por domínio só existe para uma execução completa e aprovada;
    # execuções parciais ou com falha ficam como diagnóstico.
    if results and all(item.get("status") == ScenarioStatus.PASSED for item in results):
        store.save_domain_reports(selected, results)
    return results
