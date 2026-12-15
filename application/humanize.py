"""Caso de uso: gerar a documentação textual de um cenário a partir da evidência.

O modelo de linguagem só redige: recebe a ficha do cenário e a evidência já
mascarada e nunca decide se o cenário passou. Textos já gerados são
reaproveitados, para não pagar duas vezes pelo mesmo conteúdo.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Any, Protocol

from domain.sanitization import prepare_catalog, prepare_execution, sanitize_output


class TextGenerator(Protocol):
    """Serviço que redige o texto (um modelo de linguagem)."""

    provider: str
    model: str
    prompt_version: str
    prompt_sha: str

    def generate(self, payload: dict[str, Any]) -> dict[str, Any]: ...


class HumanizedTextStore(Protocol):
    def load(self, scenario_id: str) -> dict[str, Any] | None: ...

    def save(self, scenario_id: str, record: dict[str, Any]) -> None: ...


def fingerprint(catalog: dict, execution: dict, generator: TextGenerator) -> str:
    """Identifica a entrada: muda se o catálogo, a evidência, o prompt ou o modelo mudarem."""
    payload = {
        "prompt_version": generator.prompt_version,
        "prompt_sha": generator.prompt_sha,
        "model": f"{generator.provider}:{generator.model}",
        "catalog": catalog,
        "execution": execution,
    }
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def humanize_scenario(
    scenario: dict[str, Any],
    execution: dict[str, Any],
    generator: TextGenerator,
    store: HumanizedTextStore,
    force: bool = False,
    reuse_existing: bool = True,
) -> dict[str, Any]:
    """Gera (ou reaproveita) o texto de um cenário e devolve o conteúdo.

    - ``reuse_existing=True`` (padrão): se já há texto válido, devolve-o sem
      chamar o modelo, mesmo que modelo ou evidência tenham mudado.
    - ``reuse_existing=False``: regera só quando a impressão digital mudou.
    - ``force=True``: sempre regera.
    """
    catalog = prepare_catalog(scenario)
    # O modelo recebe só texto, com dados sensíveis mascarados. Relatórios
    # brutos e capturas de tela não são enviados.
    evidence = prepare_execution(execution)
    fp = fingerprint(catalog, evidence, generator)
    scenario_id = scenario["id"]

    if not force:
        cached = store.load(scenario_id)
        if cached is not None and (reuse_existing or cached.get("fingerprint") == fp):
            return cached["content"]

    content = sanitize_output(generator.generate({"catalog": catalog, "execution": evidence}))
    store.save(
        scenario_id,
        {
            "scenario_id": scenario_id,
            "fingerprint": fp,
            "provider": generator.provider,
            "model": generator.model,
            "prompt_version": generator.prompt_version,
            "prompt_sha": generator.prompt_sha,
            "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "content": content,
        },
    )
    return content
