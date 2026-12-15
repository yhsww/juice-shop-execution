"""Exporta cenários e passos para CSV: ``python -m interfaces.cli.export_csv``."""
from __future__ import annotations

import argparse
from pathlib import Path

from config.settings import ROOT
from infrastructure.reports.csv_writer import SCENARIO_COLUMNS, STEP_COLUMNS, build_rows, write_csv
from infrastructure.storage.scenario_repository import JsonScenarioRepository


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Exporta cenários e passos para CSV.")
    parser.add_argument("--scenarios", type=Path, default=ROOT / "scenarios")
    parser.add_argument("--executions", type=Path, default=ROOT / "reports" / "executions")
    parser.add_argument("--humanized", type=Path, default=ROOT / "reports" / "humanized")
    parser.add_argument("--output", type=Path, default=ROOT / "reports" / "csv")
    args = parser.parse_args(argv)

    scenario_rows, step_rows = build_rows(
        JsonScenarioRepository(args.scenarios).load_all(), args.executions, args.humanized
    )
    write_csv(args.output / "cenarios.csv", SCENARIO_COLUMNS, scenario_rows)
    write_csv(args.output / "passos.csv", STEP_COLUMNS, step_rows)
    print(f"[CSV] {len(scenario_rows)} cenários e {len(step_rows)} passos exportados em {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
