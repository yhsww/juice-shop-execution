"""Gera os relatórios DOCX: ``python -m interfaces.cli.export_docx``.

Usa apenas textos já gerados; não chama o modelo de linguagem.
"""
from __future__ import annotations

import argparse
from pathlib import Path

from config.settings import ROOT
from infrastructure.reports.docx_writer import generate_docx_reports, load_environment, load_executions
from infrastructure.storage.humanized_store import FileHumanizedStore
from infrastructure.storage.scenario_repository import JsonScenarioRepository


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Gera os relatórios DOCX por domínio e o geral.")
    parser.add_argument("--scenarios", type=Path, default=ROOT / "scenarios")
    parser.add_argument("--scenario", help="Processa somente o cenário informado pelo ID.")
    parser.add_argument("--executions", type=Path, default=ROOT / "reports" / "executions")
    parser.add_argument("--humanized", type=Path, default=ROOT / "reports" / "humanized")
    parser.add_argument("--environment", type=Path, default=ROOT / ".report-environment.json")
    parser.add_argument("--output", type=Path, default=ROOT / "reports" / "docx")
    args = parser.parse_args(argv)

    scenarios = JsonScenarioRepository(args.scenarios).load_all()
    if args.scenario:
        scenarios = [s for s in scenarios if str(s.get("id") or "") == args.scenario]
        if not scenarios:
            raise SystemExit(f"Cenário não encontrado no catálogo: {args.scenario}")

    valid_ids = {str(s.get("id")) for s in scenarios if s.get("id")}
    executions, extras = load_executions(args.executions, valid_ids)
    env = load_environment(args.environment, ROOT / "juice-shop" / "docker-compose.yml")

    domains = generate_docx_reports(
        scenarios, executions, FileHumanizedStore(args.humanized), env, args.output
    )
    print(f"[DOCX] {domains} relatórios por domínio + 1 relatório geral gerados em {args.output}")
    print(f"[DOCX] evidências válidas encontradas: {len(executions)}/{len(scenarios)} cenários")
    if extras:
        print(f"[DOCX] artefatos extras ignorados: {len(extras)} ({', '.join(extras)})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
