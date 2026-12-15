"""Prepara a evidência para o modelo de linguagem e limpa o texto que ele devolve.

Regras puras: removem URLs e rotas, ocultam dados sensíveis (senhas, tokens,
chaves) e limitam o tamanho dos campos. Nada aqui acessa disco ou rede.
"""
from __future__ import annotations

import json
import re
from typing import Any


def normalize(value: Any, limit: int = 1200) -> str:
    text = " ".join(str(value or "").split()).strip()
    return text if len(text) <= limit else text[: limit - 1] + "…"


def safe_text(value: Any, limit: int = 1200) -> str:
    text = normalize(value, limit)
    text = re.sub(r"https?://\S+", "", text)
    text = re.sub(r"(?<!\w)/#/[A-Za-z0-9_./?=&%-]+", "", text)
    text = re.sub(r"\s{2,}", " ", text).strip()
    return normalize(text, limit)


def is_sensitive(target: Any) -> bool:
    raw = json.dumps(target, ensure_ascii=False).casefold()
    return any(
        token in raw
        for token in (
            "password",
            "senha",
            "token",
            "authorization",
            "api_key",
            "secret",
        )
    )


def target_description(target: dict[str, Any]) -> str:
    parts = []
    for key in ("label", "name", "text", "role"):
        value = safe_text(target.get(key), 300)
        if value and value not in parts:
            parts.append(value)

    if target.get("exact") is False:
        parts.append("correspondência parcial")

    return " — ".join(parts)


def prepare_step(step: dict[str, Any]) -> dict[str, Any]:
    action = step.get("action") if isinstance(step.get("action"), dict) else {}
    target = action.get("target") if isinstance(action.get("target"), dict) else {}

    data = step.get("data")
    if is_sensitive(target) or is_sensitive(data):
        data = "[dado sensível omitido]"

    return {
        "number": step.get("step"),
        "user_action": safe_text(step.get("user_action"), 900),
        "action_type": safe_text(action.get("type"), 200),
        "target": target_description(target),
        "target_text": safe_text(
            target.get("text") or target.get("name") or target.get("label"),
            500,
        ),
        "data": safe_text(data, 700),
        "observed_result": safe_text(step.get("observed_result"), 1100),
        "success": step.get("success") is True,
    }


def prepare_execution(execution: dict[str, Any]) -> dict[str, Any]:
    steps = [prepare_step(step) for step in execution.get("steps", [])]
    messages = [
        safe_text(message, 700)
        for message in execution.get("messages", [])
        if safe_text(message, 700)
    ]

    return {
        "scenario_id": safe_text(execution.get("scenario_id"), 100),
        "status": safe_text(execution.get("status"), 50),
        "steps": steps,
        "messages": messages[:12],
        "final_visible_text": safe_text(execution.get("final_visible_text"), 2000),
    }


def prepare_catalog(scenario: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": safe_text(scenario.get("id"), 100),
        "domain": safe_text(scenario.get("domain"), 100),
        "name": safe_text(scenario.get("name"), 300),
        "actor": safe_text(scenario.get("actor"), 200),
        "flow": safe_text(scenario.get("flow"), 1200),
        "precondition": safe_text(scenario.get("precondition"), 1200),
        "data": safe_text(scenario.get("data"), 1200),
    }


def sanitize_output(content: dict[str, Any]) -> dict[str, Any]:
    cleaned = {
        "flow": safe_text(content.get("flow"), 1600),
        "precondition": safe_text(content.get("precondition"), 1400),
        "observed_result": safe_text(content.get("observed_result"), 2000),
        "messages": [
            safe_text(item, 700)
            for item in content.get("messages", [])
        ][:12],
        "data": safe_text(content.get("data"), 1800),
        "steps": [],
    }

    for step in content.get("steps", []):
        cleaned["steps"].append(
            {
                "number": step.get("number"),
                "action": safe_text(step.get("action"), 700),
                "data": safe_text(step.get("data"), 700),
                "response": safe_text(step.get("response"), 900),
            }
        )

    return cleaned
