"""Gera os textos dos cenários com um modelo de linguagem.

Uso: ``python -m interfaces.cli.humanize --all``. Só gera o que ainda não existe.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from application.humanize import humanize_scenario
from config.settings import ROOT
from infrastructure.llm.client import LLMHumanizerError
from infrastructure.llm.generator import LLMTextGenerator
from infrastructure.storage.humanized_store import FileHumanizedStore
from infrastructure.storage.scenario_repository import JsonScenarioRepository


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Humaniza evidências de cenários usando uma LLM.")
    parser.add_argument("--scenario", action="append", help="ID do cenário (repetível).")
    parser.add_argument("--all", action="store_true", help="Todos os cenários.")
    parser.add_argument("--force", action="store_true", help="Regera todos, mesmo os já humanizados.")
    parser.add_argument("--refresh-stale", action="store_true",
                        help="Regera só os cuja evidência ou modelo mudou.")
    parser.add_argument("--scenarios", type=Path, default=ROOT / "scenarios")
    parser.add_argument("--executions", type=Path, default=ROOT / "reports" / "executions")
    parser.add_argument("--output", type=Path, default=ROOT / "reports" / "humanized")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    selected_ids = set(args.scenario or [])
    if not args.all and not selected_ids:
        parser.error("Informe --scenario ID ou --all.")

    scenarios = [
        item for item in JsonScenarioRepository(args.scenarios).load_all()
        if args.all or str(item.get("id")) in selected_ids
    ]
    store = FileHumanizedStore(args.output)
    generator = LLMTextGenerator(require_key=False)

    generated = reused = skipped = failed = 0
    for scenario in scenarios:
        scenario_id = str(scenario.get("id") or "")
        execution_path = args.executions / f"{scenario_id}.json"
        if not execution_path.exists():
            print(f"[LLM] {scenario_id}: execução não encontrada; ignorado.")
            skipped += 1
            continue

        if not args.force and not args.refresh_stale and store.load(scenario_id) is not None:
            reused += 1
            print(f"[LLM] {scenario_id}: já humanizado; reaproveitado (sem custo).")
            continue

        try:
            humanize_scenario(
                scenario,
                json.loads(execution_path.read_text(encoding="utf-8")),
                generator,
                store,
                force=args.force,
                reuse_existing=not args.refresh_stale,
            )
            generated += 1
            print(f"[LLM] {scenario_id}: documentação humanizada pronta.")
        except LLMHumanizerError as exc:
            failed += 1
            print(f"[LLM] {scenario_id}: erro controlado: {exc}")

    print(
        f"[LLM] {generated} humanizados agora; {reused} reaproveitados; "
        f"{skipped} ignorados; {failed} com erro."
    )
    return 0 if failed == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())
