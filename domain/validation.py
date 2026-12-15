from __future__ import annotations

import re

from domain.ui_state import UIState


def validate(
    state: UIState,
    expected: dict,
    evidence: list[dict] | None = None,
) -> tuple[bool, str]:
    """Valida as expectativas declaradas contra toda a evidência observável.

    Um requisito de interface pode ser satisfeito por um retorno transitório que já não
    está no DOM final (por exemplo, um snackbar como "Invalid coupon"). O estado final
    da interface continua sendo a fonte de verdade para as expectativas de estado final,
    e as observações dos passos bem-sucedidos acrescentam evidência para o texto
    transitório.

    Erros de automação ficam de fora do conjunto de evidências de propósito, para que
    uma asserção não passe apenas porque uma interação que falhou mencionou a frase
    esperada.
    """
    checks: list[tuple[bool, str]] = []

    successful_evidence = [
        item for item in (evidence or [])
        if item.get("success") is not False
    ]

    # Mantém o DOM final e o estado capturado logo após cada ação. Isso é importante
    # para o retorno transitório do Angular/Material, como snackbars, textos de
    # confirmação e controles que somem após uma nova renderização. O estado final
    # estável, sozinho, não basta.
    evidence_text: list[str] = []
    for item in successful_evidence:
        evidence_text.extend([
            str(item.get("observed_result") or ""),
            str(item.get("visible_text_before") or ""),
            str(item.get("visible_text_after") or ""),
            " ".join(str(message) for message in (item.get("messages") or [])),
            " ".join(str(control) for control in (item.get("controls") or [])),
        ])

    observed_text = "\n".join(
        [
            state.visible_text,
            " ".join(state.controls),
            *evidence_text,
        ]
    ).casefold()

    if expected.get("url_contains"):
        ok = expected["url_contains"].casefold() in state.url.casefold()
        checks.append((ok, f"URL contém '{expected['url_contains']}'"))

    for phrase in expected.get("text_contains", []):
        ok = str(phrase).casefold() in observed_text
        checks.append((ok, f"texto contém '{phrase}'"))

    if expected.get("status"):
        expected_status = str(expected["status"]).casefold()
        status_marker = f"status={expected_status}"

        # Estados semânticos, como o status de entrega do Juice Shop, são representados
        # por controles e ícones da interface, e não por texto visível literal.
        # Prefere-se o estado final, mas também se aceita o mesmo marcador semântico
        # capturado por um instantâneo de uma interação bem-sucedida. Continua sendo
        # evidência de caixa-preta: nunca deriva o resultado do ID do cenário nem de
        # detalhes internos da aplicação, e evita que um instantâneo tardio do
        # observador apague um estado que estava visível durante o fluxo bem-sucedido.
        status_controls = [str(control) for control in state.controls]
        for item in successful_evidence:
            status_controls.extend(
                str(control) for control in (item.get("controls") or [])
            )
        ok = any(status_marker in control.casefold() for control in status_controls)

        # Algumas telas do Juice Shop mostram o mesmo estado semântico como texto
        # legível (por exemplo, "In Transit") sem expor o ícone ou controle no
        # instantâneo final. A evidência dos passos bem-sucedidos já faz parte do
        # conjunto observável de caixa-preta, então o vocabulário de entrega conhecido é
        # mapeado para o status semântico como alternativa.
        if not ok:
            status_text_patterns = {
                "new": (r"\border\s+placed\b", r"\bnew\b"),
                "packing": (r"\bpacking\b",),
                "transit": (
                    r"\bin\s+transit\b",
                    r"\bshipped\b",
                    r"\btransit\b",
                ),
                "delivered": (r"\bdelivered\b",),
            }
            patterns = status_text_patterns.get(expected_status, ())
            ok = any(re.search(pattern, observed_text) for pattern in patterns)

        checks.append((ok, f"status semântico = '{expected['status']}'"))

    for phrase in expected.get("text_not_contains", []):
        # Expectativas negativas descrevem o estado final da aplicação, e não as
        # sobreposições transitórias de toast/snackbar. O observador guarda essas
        # mensagens à parte, então o texto exato delas é removido antes de avaliar a
        # ausência. Isso evita que uma asserção de cesta esvaziada falhe porque uma
        # notificação antiga "Placed Apple Juice..." ainda está sendo exibida pela
        # camada global de notificações.
        application_text = state.visible_text
        for message in state.messages:
            if message:
                # Compara também com os espaços normalizados, além da string original. O
                # Angular/CDK pode normalizar o mesmo snackbar de forma diferente em
                # body.inner_text() e no contêiner da mensagem.
                normalized_message = " ".join(str(message).split())
                normalized_application = " ".join(application_text.split())
                if normalized_message:
                    normalized_application = normalized_application.replace(
                        normalized_message,
                        " ",
                    )
                application_text = normalized_application

        # O Juice Shop pode deixar por um instante um snackbar de confirmação da cesta
        # no documento renderizado, mesmo depois de a cesta estar vazia. É retorno da
        # ação anterior, e não um item da cesta.
        application_text = re.sub(
            r"\bplaced\s+.+?\s+into\s+basket\.?(?:\s+x)?",
            " ",
            application_text,
            flags=re.IGNORECASE,
        )

        ok = str(phrase).casefold() not in application_text.casefold()
        checks.append((ok, f"texto não contém '{phrase}'"))

    if not checks:
        return True, "Nenhum critério explícito informado."

    failed = [message for ok, message in checks if not ok]
    if failed:
        return False, "; ".join(failed)

    return True, "Todos os critérios observáveis foram atendidos."
