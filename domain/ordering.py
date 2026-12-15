"""Ordenação natural dos cenários."""
from __future__ import annotations

import re
from typing import Any


def scenario_order(scenario: dict[str, Any]) -> tuple[str, int, str]:
    """Chave de ordenação: domínio e número do cenário (CEN-CHK-07 -> CHK, 7)."""
    scenario_id = str(scenario.get("id") or "")
    match = re.search(r"([A-Z]+)-(\d+)$", scenario_id)
    if not match:
        return (scenario_id, 0, scenario_id)
    return (match.group(1), int(match.group(2)), scenario_id)
