"""Substitui marcadores como ``${UNIQUE_EMAIL}`` pelos valores da execução."""
from __future__ import annotations

from uuid import uuid4

from infrastructure.browser.preconditions import scenario_email, scenario_password


def materialize_action(action: dict, scenario: dict) -> dict:
    """Devolve a ação com os marcadores de dados resolvidos no momento da execução."""
    runtime = scenario.setdefault("_runtime_data", {})
    if "unique_email" not in runtime:
        runtime["unique_email"] = f"cen-{scenario['id'].lower()}-{uuid4().hex[:10]}@example.com"

    replacements = {
        "${SCENARIO_EMAIL}": scenario_email(scenario),
        "${SCENARIO_PASSWORD}": scenario_password(scenario),
        "${BASE_TEST_EMAIL}": "teste@example.com",
        "${UNIQUE_EMAIL}": runtime["unique_email"],
    }

    def replace(value):
        if isinstance(value, str):
            for source, target in replacements.items():
                value = value.replace(source, target)
            return value
        if isinstance(value, list):
            return [replace(item) for item in value]
        if isinstance(value, dict):
            return {key: replace(item) for key, item in value.items()}
        return value

    return replace(action)
