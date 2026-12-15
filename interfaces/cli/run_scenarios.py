"""Linha de comando para executar cenários: ``python run.py``."""
from __future__ import annotations

import argparse
import asyncio
import sys

from application.execute_scenario import RunLimits
from application.run_scenarios import run_scenarios
from config.settings import ROOT, settings
from domain.models import ScenarioStatus
from infrastructure.browser.adapter import playwright_browser_factory
from infrastructure.juice_shop_app import compose, ensure_running
from infrastructure.storage.execution_store import FileExecutionStore
from infrastructure.storage.scenario_repository import JsonScenarioRepository

COMPOSE_FILE = ROOT / "juice-shop" / "docker-compose.yml"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Executa cenários do OWASP Juice Shop.")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--scenario", action="append", help="ID do cenário (repetível).")
    group.add_argument("--domain", action="append", help="Domínio: ADM, CAR, CAT, CHK, IDT, PER.")
    group.add_argument("--all", action="store_true", help="Todos os cenários.")
    parser.add_argument("--start-app", action="store_true", help="Sobe o Juice Shop via Docker Compose.")
    parser.add_argument("--wait-app", type=int, default=90, help="Segundos de espera pela aplicação.")
    parser.add_argument("--stop-app", action="store_true", help="Encerra o contêiner ao final.")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.stop_app and not args.start_app:
        parser.error("--stop-app requer --start-app.")

    try:
        ensure_running(settings.base_url, COMPOSE_FILE, args.start_app, args.wait_app)

        results = asyncio.run(
            run_scenarios(
                repository=JsonScenarioRepository(ROOT / "scenarios"),
                open_browser=playwright_browser_factory(settings.base_url, settings.screenshot_dir),
                store=FileExecutionStore(settings.report_dir),
                limits=RunLimits(
                    scenario_timeout_seconds=settings.scenario_timeout_seconds,
                    action_timeout_ms=settings.action_timeout_ms,
                    max_steps=settings.max_steps,
                ),
                ids=None if args.all or args.domain else set(args.scenario or []),
                domains=None if args.all or args.scenario else {d.upper() for d in args.domain or []},
            )
        )

        for result in results:
            print(f"[{result['status']}] {result['scenario_id']}")
        failed = sum(r.get("status") != ScenarioStatus.PASSED for r in results)
        print(f"[summary] {len(results) - failed}/{len(results)} cenários aprovados; {failed} com falha.")
        return 1 if failed else 0

    except (RuntimeError, TimeoutError, FileNotFoundError, ValueError) as exc:
        print(f"[error] {exc}", file=sys.stderr)
        return 2
    finally:
        if args.stop_app:
            try:
                compose(COMPOSE_FILE, "down")
                print("[app] Container Juice Shop encerrado.")
            except RuntimeError as exc:
                print(f"[warning] Não foi possível encerrar o container: {exc}", file=sys.stderr)
