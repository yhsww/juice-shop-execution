"""Estado observável da tela e regras puras para compará-lo.

Não depende de navegador: recebe e devolve apenas dados.
"""
from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class UIState:
    url: str
    title: str
    visible_text: str
    body_hash: str
    messages: tuple[str, ...] = ()
    headings: tuple[str, ...] = ()
    controls: tuple[str, ...] = ()


def meaningful_change(before: UIState, after: UIState) -> bool:
    return (
        before.url != after.url
        or before.body_hash != after.body_hash
        or before.title != after.title
        or before.messages != after.messages
        or before.headings != after.headings
        or before.controls != after.controls
    )


def _new_text(before: str, after: str, limit: int = 700) -> str:
    if not after:
        return ""
    if not before:
        return after[:limit]
    before_tokens = set(re.findall(r"\S+", before))
    chunks = []
    for sentence in re.split(r"(?<=[.!?])\s+|\s{2,}", after):
        tokens = set(re.findall(r"\S+", sentence))
        if sentence and tokens and len(tokens - before_tokens) >= max(1, min(4, len(tokens) // 3)):
            chunks.append(sentence.strip())
    return " | ".join(chunks)[:limit]


def _changed_controls(before: UIState, after: UIState, limit: int = 8) -> str:
    added = sorted(set(after.controls) - set(before.controls))
    removed = sorted(set(before.controls) - set(after.controls))
    parts: list[str] = []
    if added:
        parts.append("adicionados: " + " | ".join(added[:limit]))
    if removed:
        parts.append("removidos/ocultados: " + " | ".join(removed[:limit]))
    return " ".join(parts)[:900]


def describe_change(before: UIState, after: UIState) -> str:
    parts: list[str] = []
    if before.url != after.url:
        parts.append(f"URL: {before.url} → {after.url}")
    new_messages = [m for m in after.messages if m not in before.messages]
    if new_messages:
        parts.append("Mensagem: " + " | ".join(new_messages[:3]))
    control_change = _changed_controls(before, after)
    if control_change:
        parts.append("Controles: " + control_change)
    new_text = _new_text(before.visible_text, after.visible_text)
    if new_text:
        parts.append("Texto visível: " + new_text)
    if not parts:
        if before.body_hash != after.body_hash or before.headings != after.headings or before.controls != after.controls:
            parts.append("Conteúdo/estrutura visível da página foi alterado.")
        else:
            parts.append("Nenhuma mudança visual relevante detectada.")
    return " ".join(parts)[:1200]
