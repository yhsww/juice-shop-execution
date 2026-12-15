from __future__ import annotations

import asyncio
from hashlib import sha256
import re

from playwright.async_api import Page

from domain.ui_state import UIState


MESSAGE_SELECTORS = (
    '[role="alert"]:visible',
    '[aria-live]:visible',
    '[role="status"]:visible',
    '.mat-mdc-snack-bar-label:visible',
    '.mat-snack-bar-container:visible',
    '.mat-mdc-form-field-error:visible',
    'mat-error:visible',
    '.mat-error:visible',
    '.cdk-overlay-container [role="status"]:visible',
    '.cdk-overlay-container [role="alert"]:visible',
    '[class*="snack"]:visible',
    '[class*="toast"]:visible',
    '[class*="notification"]:visible',
)

HEADING_SELECTORS = "h1,h2,h3,h4,[role='heading']"

CONTROL_SELECTORS = (
    "button", "a", "input", "textarea", "select", "mat-select",
    "mat-radio-button", "mat-checkbox", "[role='button']",
    "[role='link']", "[role='radio']", "[role='checkbox']",
    "[role='option']", "[role='tab']",
)


async def _texts(page: Page, selector: str) -> list[str]:
    """Lê o texto visível em uma única ida ao DOM.

    O observador é chamado antes e depois de cada ação. Percorrer os locators do
    Playwright nó a nó pode gastar todo o orçamento da ação esperando por nós que o
    Angular está substituindo. Uma única avaliação no DOM mantém a observação limitada e
    a torna apenas diagnóstica, e não uma fonte de falhas de automação.
    """
    try:
        values = await page.locator(selector).evaluate_all(
            """nodes => nodes
                .filter(node => {
                    const style = window.getComputedStyle(node);
                    return style.display !== 'none' &&
                           style.visibility !== 'hidden' &&
                           !!(node.offsetWidth || node.offsetHeight ||
                              node.getClientRects().length);
                })
                .map(node => (node.innerText || node.textContent || '')
                    .replace(/\\s+/g, ' ').trim())
                .filter(Boolean)""",
            timeout=500,
        )
        return [str(value) for value in values if str(value).strip()]
    except Exception:
        return []


async def _controls(page: Page) -> tuple[str, ...]:
    """Captura uma impressão digital semântica e compacta dos controles interativos
    visíveis.

    Usa uma avaliação no DOM por seletor, em vez de várias chamadas do Playwright por
    controle. Isso é crítico porque a observação roda em torno de toda interação e
    precisa continuar mais barata que a ação observada.
    """
    values: list[str] = []
    for selector in CONTROL_SELECTORS:
        try:
            items = await page.locator(selector).evaluate_all(
                """nodes => nodes.map(node => {
                    const style = window.getComputedStyle(node);
                    const visible = style.display !== 'none' &&
                                    style.visibility !== 'hidden' &&
                                    !!(node.offsetWidth || node.offsetHeight ||
                                       node.getClientRects().length);
                    if (!visible) return null;

                    const text = (node.innerText || node.textContent || '')
                        .replace(/\\s+/g, ' ').trim();
                    const aria = (node.getAttribute('aria-label') || '')
                        .replace(/\\s+/g, ' ').trim();
                    const title = (node.getAttribute('title') || '')
                        .replace(/\\s+/g, ' ').trim();
                    const attrValue = (node.getAttribute('value') || '')
                        .replace(/\\s+/g, ' ').trim();

                    let liveValue = attrValue;
                    if (!liveValue && ('value' in node)) {
                        liveValue = String(node.value || '').replace(/\\s+/g, ' ').trim();
                    }

                    const checked = node.getAttribute('aria-checked');
                    const disabled = node.getAttribute('disabled');
                    const label = text || aria || title || attrValue ||
                                  node.getAttribute('id') || '';
                    if (!label) return null;

                    const state = [];
                    if (liveValue && liveValue.toLowerCase() !== label.toLowerCase()) {
                        state.push('value=' + liveValue.toLowerCase());
                    }
                    if (checked !== null) state.push('checked=' + checked);
                    if (disabled !== null) state.push('disabled');

                    return selector + ':' + label.toLowerCase() + ':' + state.join('|');
                }).filter(Boolean)""",
                timeout=500,
            )
            values.extend(str(item) for item in items)
        except Exception:
            continue

    # Captura o status de entrega semântico quando a página expõe o estado de
    # rastreamento do Juice Shop pelo ícone de confirmação. O seletor principal segue a
    # estrutura do componente; a alternativa baseada em classes tolera reestruturações
    # inofensivas do DOM e continua sendo uma observação de caixa-preta da interface
    # renderizada.
    status_selectors = (
        ".delivery-status .confirmation",
        ".delivery-status [class*='fa-truck-loading'], "
        ".delivery-status [class*='fa-truck'], "
        ".delivery-status [class*='fa-warehouse'], "
        ".delivery-status [class*='fa-home']",
        "[class*='fa-truck-loading']:visible, "
        "[class*='fa-truck']:visible, "
        "[class*='fa-warehouse']:visible, "
        "[class*='fa-home']:visible",
    )
    try:
        status = []
        for selector in status_selectors:
            items = await page.locator(selector).evaluate_all(
                """nodes => nodes.map(node => {
                    const classes = String(node.getAttribute('class') || node.className || '').toLowerCase();
                    const icon = String(
                        node.getAttribute('data-icon') ||
                        node.getAttribute('aria-label') ||
                        ''
                    ).toLowerCase();
                    if (classes.includes('fa-truck-loading') || icon.includes('truck-loading')) return 'status=packing';
                    if (classes.includes('fa-truck') || icon === 'truck') return 'status=transit';
                    if (classes.includes('fa-warehouse') || icon.includes('warehouse')) return 'status=new';
                    if (classes.includes('fa-home') || icon === 'home') return 'status=delivered';
                    return null;
                }).filter(Boolean)""",
                timeout=500,
            )
            status.extend(str(item) for item in items)
            if status:
                break

        # O template atual de resultado do rastreamento do Juice Shop coloca o estado no
        # próprio ícone de confirmação renderizado. Mantém uma alternativa no nível do
        # DOM que inspeciona todo elemento visível dentro do componente de status de
        # entrega, inclusive pares <span>/<i> aninhados e contêineres de SVG/ícone. Isso
        # continua independente de framework e não depende de IDs de cenário nem de
        # texto literal da interface.
        if not status:
            items = await page.locator(
                ".delivery-status svg, .delivery-status i, " +
                ".delivery-status [data-icon], " +
                "svg[data-icon='truck-loading'], svg.fa-truck-loading"
            ).evaluate_all(
                """nodes => nodes.map(node => {
                    const classes = String(node.getAttribute('class') || node.className || '').toLowerCase();
                    const icon = String(
                        node.getAttribute('data-icon') ||
                        node.getAttribute('aria-label') ||
                        ''
                    ).toLowerCase();
                    if (classes.includes('fa-truck-loading') || icon.includes('truck-loading')) return 'status=packing';
                    if (classes.includes('fa-truck') || icon === 'truck') return 'status=transit';
                    if (classes.includes('fa-warehouse') || icon.includes('warehouse')) return 'status=new';
                    if (classes.includes('fa-home') || icon === 'home') return 'status=delivered';
                    return null;
                }).filter(Boolean)""",
                timeout=500,
            )
            status.extend(str(item) for item in items)

        # As páginas de histórico de pedidos e de resultado do rastreamento também
        # mostram o estado logístico como texto legível. O ícone não está garantido em
        # todas as versões do Juice Shop, então o estado semântico é derivado do texto
        # de status de entrega renderizado, como alternativa de caixa-preta.
        if not status:
            try:
                route = str(page.url).casefold()
                if "/#/track-result" in route or "/#/order-history" in route:
                    body_text = await page.locator("body").inner_text(timeout=500)
                    normalized = " ".join(str(body_text or "").split()).casefold()
                    text_statuses = (
                        (r"\bin\s+transit\b", "status=transit"),
                        (r"\bpacking\b", "status=packing"),
                        (r"\bdelivered\b", "status=delivered"),
                        (r"\bshipped\b", "status=transit"),
                        (r"\border\s+placed\b", "status=new"),
                    )
                    for pattern, semantic in text_statuses:
                        if re.search(pattern, normalized):
                            status.append(semantic)
                            break
            except Exception:
                pass

        if not status:
            items = await page.locator(".delivery-status:visible").evaluate_all(
                """nodes => nodes.flatMap(root => Array.from(
                    root.querySelectorAll("*")
                ).map(node => {
                    const classes = String(node.getAttribute('class') || node.className || '').toLowerCase();
                    if (classes.includes('fa-truck-loading')) return 'status=packing';
                    if (classes.includes('fa-truck')) return 'status=transit';
                    if (classes.includes('fa-warehouse')) return 'status=new';
                    if (classes.includes('fa-home')) return 'status=delivered';
                    return null;
                }).filter(Boolean))""",
                timeout=500,
            )
            status.extend(str(item) for item in items)

        if status:
            values.extend(status)
    except Exception:
        pass

    return tuple(sorted(set(values))[:200])


async def _read_body_text(page: Page, timeout_ms: int = 500) -> str:
    """Lê o documento atual sem deixar que uma navegação transitória derrube a observação.

    O Angular pode substituir o document/body enquanto o Playwright resolve um locator.
    O observador é infraestrutura de diagnóstico, então tenta a leitura de novo em vez
    de tratar essa condição transitória como falha de automação.
    """
    body = page.locator("body")
    try:
        return (await body.inner_text(timeout=timeout_ms)).strip()
    except Exception:
        # Um locator ligado ao DOM pode perder o documento durante a navegação da SPA.
        # Ler o documento atual pelo contexto da página dá ao observador um segundo
        # caminho, independente de framework.
        try:
            value = await page.evaluate(
                "() => document.body ? document.body.innerText : ''"
            )
            return str(value or "").strip()
        except Exception:
            raise


async def _read_page_title(page: Page) -> str:
    """Lê o título da página sem usar um argumento de timeout que o Playwright não suporta."""
    try:
        return await page.title()
    except Exception:
        try:
            value = await page.evaluate("() => document.title || ''")
            return str(value or "")
        except Exception:
            return ""


async def observe(page: Page) -> UIState:
    last_error: Exception | None = None
    text = ""
    for _ in range(4):
        try:
            text = await _read_body_text(page)
            # Um body vazio costuma ser um estado transitório de navegação ou
            # renderização. Dá ao Angular um ciclo de renderização antes de aceitá-lo
            # como instantâneo.
            if text or page.url:
                break
        except Exception as exc:
            last_error = exc
            try:
                await page.wait_for_timeout(80)
            except Exception:
                break

    if last_error is not None and not text:
        raise RuntimeError(
            f"Não foi possível observar a página de forma estável: {last_error}"
        ) from last_error

    normalized = " ".join(text.split())
    messages: list[str] = []
    for selector in MESSAGE_SELECTORS:
        messages.extend(await _texts(page, selector))
    # O retorno do Angular Material/CDK pode ser montado em uma sobreposição fora da
    # árvore normal de conteúdo da página. Mantém um conjunto pequeno e semântico de
    # mensagens em vez de depender de uma implementação específica de snackbar.
    messages = list(dict.fromkeys(messages))
    headings = list(dict.fromkeys(await _texts(page, HEADING_SELECTORS)))
    return UIState(
        url=page.url,
        title=await _read_page_title(page),
        visible_text=normalized[:12000],
        body_hash=sha256(normalized.encode("utf-8")).hexdigest(),
        messages=tuple(messages[:20]),
        headings=tuple(headings[:20]),
        controls=await _controls(page),
    )


async def safe_observe(
    page: Page,
    fallback: UIState | None = None,
    timeout_ms: int = 1800,
) -> UIState:
    """Limite de observação de melhor esforço, usado nos caminhos de recuperação de timeout
    e erro.

    A observação nunca deve transformar um timeout de ação já classificado em uma queda
    do processo. Quando a página está temporariamente indisponível, devolve o último
    estado conhecido para que a execução preserve a evidência de diagnóstico.
    """
    deadline = __import__("time").monotonic() + timeout_ms / 1000
    while __import__("time").monotonic() < deadline:
        try:
            return await observe(page)
        except Exception:
            try:
                await page.wait_for_timeout(80)
            except Exception:
                break
    if fallback is not None:
        return fallback

    # Não existe instantâneo anterior (por exemplo, o cenário falhou na primeira ação).
    # Devolve um instantâneo de diagnóstico explicitamente vazio, em vez de deixar que a
    # infraestrutura de observação encerre a suíte inteira.
    try:
        url = page.url
    except Exception:
        url = ""
    return UIState(
        url=url,
        title="",
        visible_text="",
        body_hash="",
    )


async def wait_for_stable_ui(page: Page, initial: UIState | None = None, timeout_ms: int = 1200, sample_interval_ms: int = 120) -> UIState:
    """Espera até que dois instantâneos consecutivos da interface sejam idênticos."""
    deadline = __import__("time").monotonic() + timeout_ms / 1000
    previous = initial or await observe(page)
    stable_samples = 0
    while __import__("time").monotonic() < deadline:
        await page.wait_for_timeout(sample_interval_ms)
        try:
            current = await asyncio.wait_for(observe(page), timeout=1.5)
        except Exception:
            continue
        if current == previous:
            stable_samples += 1
            if stable_samples >= 2:
                return current
        else:
            stable_samples = 0
            previous = current
    return previous
