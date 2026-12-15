from __future__ import annotations

from dataclasses import dataclass
from time import monotonic

from playwright.async_api import Page, TimeoutError as PlaywrightTimeoutError

from infrastructure.browser.interactions import click, click_target, fill, scroll_into_view, select_option
from infrastructure.browser.locator import resolve
from infrastructure.browser.text import normalize_text
from domain.ui_state import UIState, describe_change, meaningful_change
from infrastructure.browser.observer import observe, wait_for_stable_ui
from config.settings import settings


@dataclass
class ActionResult:
    action: str
    user_action: str
    data: str
    url_before: str
    url_after: str
    observed_result: str
    changed: bool
    success: bool
    messages: tuple[str, ...] = ()
    error: str | None = None
    state_before: UIState | None = None
    state_after: UIState | None = None


def text_mismatch(page_text: str, contains: list[str], not_contains: list[str]) -> str:
    """Diferenças entre o texto da tela e o esperado; vazio quando confere."""
    shown = normalize_text(page_text)
    problems = [f"texto ausente: '{item}'" for item in contains if normalize_text(item) not in shown]
    problems += [f"texto presente: '{item}'" for item in not_contains if normalize_text(item) in shown]
    return "; ".join(problems)


async def _assert_text(page: Page, action: dict, timeout_s: float = 6.0) -> None:
    """Confere o texto visível agora, na página ou no trecho indicado por `target.css`.

    Diferente do critério final, não considera o que apareceu em passos
    anteriores: só vale o que está na tela neste momento.
    """
    css = (action.get("target") or {}).get("css") or "body"
    deadline = monotonic() + timeout_s
    while True:
        try:
            shown = await page.locator(css).first.inner_text(timeout=500)
            problem = text_mismatch(shown, action.get("contains", []), action.get("not_contains", []))
        except PlaywrightTimeoutError:
            problem = f"área não encontrada: {css}"
        if not problem:
            return
        if monotonic() >= deadline:
            raise AssertionError(problem)
        await page.wait_for_timeout(150)


def _user_action(action: dict) -> str:
    explicit = action.get("user_action")
    if explicit:
        return explicit

    kind = action["type"].upper()
    target = action.get("target", {})
    name = target.get("name") or target.get("label") or target.get("text") or ""
    if kind == "ASSERT_TEXT":
        parts = [f'"{item}" aparece' for item in action.get("contains", [])]
        parts += [f'"{item}" não aparece' for item in action.get("not_contains", [])]
        return "Conferir que " + "; ".join(parts)
    if kind == "NAVIGATE":
        return f"Abrir a rota {action.get('route', '')}".strip()
    if kind == "CLICK":
        return f'Clicar em "{name}"' if name else "Clicar no elemento"
    if kind == "FILL":
        return f'Preencher "{name}"'
    if kind == "SELECT":
        return f'Selecionar "{name}"'
    if kind == "PRESS":
        return f'Pressionar {action.get("key", "Enter")}'
    if kind == "CHECK":
        return f'Marcar "{name}"'
    if kind == "UNCHECK":
        return f'Desmarcar "{name}"'
    if kind == "WAIT":
        return "Aguardar a atualização da interface"
    return kind


def _action_data(action: dict) -> str:
    if "data" in action:
        return str(action["data"])
    if action["type"].upper() == "FILL":
        return str(action.get("value", ""))
    if action["type"].upper() == "SELECT":
        return str(action.get("value", ""))
    if action["type"].upper() == "NAVIGATE":
        return str(action.get("route", ""))
    return ""


async def _safe_observe(page: Page, fallback: UIState) -> UIState:
    deadline = monotonic() + 1.8
    while monotonic() < deadline:
        try:
            return await observe(page)
        except Exception:
            await page.wait_for_timeout(80)
    return fallback




async def _install_mutation_observer(page: Page) -> None:
    """Instala um registrador de mutações de curta duração, genérico para qualquer página.

    O coletor é independente de framework de propósito. Registra o texto visível dos nós
    alterados e de seus ancestrais visíveis próximos, de modo que o retorno renderizado
    pelo Angular Material/CDK seja capturado mesmo quando a mensagem é inserida em um
    contêiner de sobreposição existente, em vez de chegar como um novo nó de nível
    superior.
    """
    try:
        await page.evaluate("""
            () => {
                if (window.__juiceShopMutationObserver) {
                    try { window.__juiceShopMutationObserver.disconnect(); } catch (_) {}
                }

                window.__juiceShopMutationBuffer = [];
                const normalize = (value) =>
                    String(value || '').replace(/\\s+/g, ' ').trim();

                const visible = (el) => {
                    if (!el || el.nodeType !== Node.ELEMENT_NODE) return '';
                    try {
                        const style = window.getComputedStyle(el);
                        if (
                            style.display === 'none' ||
                            style.visibility === 'hidden' ||
                            style.opacity === '0'
                        ) {
                            return '';
                        }
                        const rect = el.getBoundingClientRect();
                        if (rect.width === 0 || rect.height === 0) return '';
                    } catch (_) {}
                    return normalize(el.innerText || el.textContent);
                };

                const push = (value) => {
                    const text = normalize(value);
                    if (!text || text.length > 1600) return;
                    if (!window.__juiceShopMutationBuffer.includes(text)) {
                        window.__juiceShopMutationBuffer.push(text);
                    }
                    if (window.__juiceShopMutationBuffer.length > 120) {
                        window.__juiceShopMutationBuffer.shift();
                    }
                };

                const captureContext = (node) => {
                    let current =
                        node && node.nodeType === Node.ELEMENT_NODE
                            ? node
                            : node && node.parentElement;

                    let depth = 0;
                    while (current && depth < 5) {
                        const text = visible(current);
                        if (text) push(text);

                        const role = String(current.getAttribute?.('role') || '').toLowerCase();
                        const ariaLive = String(current.getAttribute?.('aria-live') || '').toLowerCase();
                        const className = String(current.className || '').toLowerCase();

                        if (
                            role === 'alert' ||
                            role === 'status' ||
                            ariaLive === 'assertive' ||
                            ariaLive === 'polite' ||
                            /snack|toast|notification|alert|error/.test(className)
                        ) {
                            break;
                        }

                        current = current.parentElement;
                        depth += 1;
                    }
                };

                const observer = new MutationObserver((records) => {
                    for (const record of records) {
                        captureContext(record.target);

                        // Parte do retorno do Angular Material aparece por uma
                        // transição de classe ou estilo em um nó de sobreposição já
                        // montado. Captura o texto visível atual do documento, de forma
                        // limitada, como sinal suplementar sempre que o DOM muda.
                        if (document.body) {
                            push(document.body.innerText || document.body.textContent);
                        }

                        for (const node of record.addedNodes) {
                            captureContext(node);
                        }

                        if (record.type === 'characterData') {
                            captureContext(record.target);
                        }
                    }
                });

                observer.observe(document.documentElement, {
                    subtree: true,
                    childList: true,
                    characterData: true,
                    attributes: true,
                    attributeFilter: ['class', 'style', 'aria-live', 'role'],
                });

                window.__juiceShopMutationObserver = observer;
            }
        """)
    except Exception:
        pass


async def _collect_mutation_text(page: Page) -> list[str]:
    try:
        values = await page.evaluate("""
            () => {
                const values = Array.isArray(window.__juiceShopMutationBuffer)
                    ? window.__juiceShopMutationBuffer.slice()
                    : [];
                try { window.__juiceShopMutationObserver?.disconnect(); } catch (_) {}
                window.__juiceShopMutationObserver = null;
                window.__juiceShopMutationBuffer = [];
                return values;
            }
        """)
        return [str(v).strip() for v in values if str(v).strip()]
    except Exception:
        return []


async def _post_action_settle(page: Page, kind: str) -> None:
    """Aplica apenas a sincronização adequada à ação concluída.

    As ações WAIT do cenário já são pontos de sincronização explícitos e não devem ser
    seguidas de outra espera de carga ou prontidão. Para ações parecidas com navegação,
    permite uma curta janela até o DOM ficar pronto; para interações comuns, um ciclo de
    renderização basta. Assim a observação não consome o orçamento de tempo da ação.
    """
    if kind == "WAIT":
        return

    if kind == "NAVIGATE":
        try:
            await page.wait_for_load_state("domcontentloaded", timeout=700)
        except PlaywrightTimeoutError:
            pass
        await page.wait_for_timeout(60)
        return

    if kind == "CLICK":
        try:
            await page.wait_for_load_state("domcontentloaded", timeout=700)
        except PlaywrightTimeoutError:
            pass

    await page.wait_for_timeout(60)

async def execute(page: Page, action: dict) -> ActionResult:
    before = await observe(page)
    await _install_mutation_observer(page)
    kind = action["type"].upper()
    data = _action_data(action)
    error: str | None = None

    try:
        if kind == "NAVIGATE":
            route = str(action["route"])
            target_url = f"{settings.base_url}{route}"

            # O Juice Shop é uma SPA em Angular. Para rotas com hash, evita uma
            # navegação completa do documento: a atividade de rede não é a condição de
            # navegação e pode causar timeouts falsos no Playwright.
            app_origin = settings.base_url.rstrip("/")
            current_origin = page.url.split("#", 1)[0].rstrip("/")
            if route.startswith("/#") and current_origin == app_origin:
                target_hash = "#" + route.split("#", 1)[1]
                await page.evaluate(
                    "(hash) => { if (window.location.hash !== hash) window.location.hash = hash; }",
                    target_hash,
                )
                await page.wait_for_timeout(180)
            else:
                await page.goto(
                    target_url,
                    wait_until="domcontentloaded",
                    timeout=settings.navigation_timeout_ms,
                )
        elif kind == "CLICK":
            target = action.get("target", {})

            if action.get("expect_new_page"):
                # "Resultado externo" é de propósito mais amplo que "nova aba": ações do
                # navegador podem gerar um popup, um download ou uma navegação na
                # própria página. Observa os três sem alterar a ação de interface em si.
                original_url = page.url
                pages_before = set(page.context.pages)
                downloads: list = []
                pdf_responses: list = []

                def on_download(download):
                    downloads.append(download)

                async def inspect_pdf_response(response):
                    try:
                        content_type = (response.headers.get("content-type") or "").casefold()
                        url = response.url.casefold()
                        if ".pdf" in url or "application/pdf" in content_type:
                            pdf_responses.append(response)
                    except Exception:
                        pass

                page.on("download", on_download)
                page.on("response", inspect_pdf_response)
                try:
                    await click_target(page, target)
                    await page.wait_for_timeout(1200)

                    if pdf_responses:
                        action["_new_page_url"] = pdf_responses[-1].url

                    new_pages = [
                        candidate for candidate in page.context.pages
                        if candidate not in pages_before
                    ]
                    if pdf_responses:
                        # Prefere uma resposta PDF observada a popups sem relação (por
                        # exemplo, uma aba de ajuda ou tutorial aberta pela interface).
                        action["_new_page_url"] = pdf_responses[-1].url
                    elif new_pages:
                        new_page = new_pages[-1]
                        try:
                            await new_page.wait_for_load_state(
                                "domcontentloaded",
                                timeout=settings.navigation_timeout_ms,
                            )
                        except Exception:
                            pass
                        await new_page.wait_for_timeout(150)
                        action["_new_page_url"] = new_page.url
                    elif downloads:
                        # URLs de download são resultados reais, observáveis pelo
                        # navegador, e são evidência válida mesmo quando o Chromium
                        # nunca abre um PDF em outra aba.
                        action["_new_page_url"] = downloads[-1].url
                        action["_download_filename"] = downloads[-1].suggested_filename
                    elif page.url != original_url:
                        action["_new_page_url"] = page.url
                    else:
                        # Não fabrica uma navegação. Mantém o clique como bem-sucedido e
                        # deixa o validador do cenário decidir se o resultado observável
                        # declarado foi de fato atendido.
                        action["_external_outcome_observed"] = False
                finally:
                    try:
                        page.remove_listener("download", on_download)
                    except Exception:
                        pass
                    try:
                        page.remove_listener("response", inspect_pdf_response)
                    except Exception:
                        pass
            else:
                await click_target(page, target)

        elif kind == "CLICK_ALL":
            # Mutação repetida da interface (por exemplo, remover todos os itens da
            # cesta). Resolve o controle atual diretamente, para que as novas
            # renderizações do Angular não deixem um Locator já resolvido obsoleto nem
            # consumam o timeout da ação procurando em um grande conjunto de candidatos
            # semânticos.
            max_clicks = max(1, min(int(action.get("max_clicks", 20)), 100))
            target = action.get("target", {})
            wanted = str(
                target.get("name")
                or target.get("label")
                or target.get("text")
                or ""
            ).strip().casefold()
            clicked = 0

            if not wanted:
                raise RuntimeError(
                    "A ação CLICK_ALL não possui um alvo semântico."
                )

            async def _click_live_match() -> bool:
                try:
                    return bool(
                        await page.evaluate(
                            """
                            (wanted) => {
                                const normalize = value =>
                                    String(value || "")
                                        .replace(/\\s+/g, " ")
                                        .trim()
                                        .toLowerCase();

                                const visible = el => {
                                    if (!el) return false;
                                    const style = getComputedStyle(el);
                                    if (
                                        style.display === "none" ||
                                        style.visibility === "hidden" ||
                                        style.opacity === "0"
                                    ) return false;
                                    const rect = el.getBoundingClientRect();
                                    return rect.width > 0 && rect.height > 0;
                                };

                                const semantic = el => normalize([
                                    el.getAttribute?.("aria-label"),
                                    el.getAttribute?.("title"),
                                    el.getAttribute?.("mattooltip"),
                                    el.className,
                                    el.innerText,
                                    el.textContent,
                                    ...Array.from(el.querySelectorAll?.("*") || [])
                                        .slice(0, 8)
                                        .map(child => [
                                            child.getAttribute?.("aria-label"),
                                            child.getAttribute?.("title"),
                                            child.getAttribute?.("mattooltip"),
                                            child.className,
                                            child.innerText,
                                            child.textContent
                                        ].filter(Boolean).join(" "))
                                ].filter(Boolean).join(" "));

                                const semanticMatches = (value, wanted) => {
                                    if (value.includes(wanted)) return true;

                                    // A interface da cesta expõe a ação de remover como
                                    // um ícone de lixeira sem rótulo de texto
                                    // acessível. Mantém o mapeamento semântico e
                                    // genérico, para que CLICK_ALL se recupere de
                                    // controles só com ícone sem usar um seletor
                                    // específico de cenário.
                                    const aliases = {
                                        remove: ["delete", "trash", "trash-alt"],
                                        delete: ["remove", "trash", "trash-alt"],
                                        trash: ["remove", "delete", "trash-alt"]
                                    };

                                    return (aliases[wanted] || []).some(alias =>
                                        value.includes(alias)
                                    );
                                };

                                // Inspeciona tanto os hosts interativos quanto os
                                // descendentes, como elementos de ícone. Quando o
                                // rótulo é exposto por um ícone filho, clica no
                                // controle real mais próximo.
                                const nodes = Array.from(
                                    document.querySelectorAll(
                                        "button,a,[role='button'],[role='link'],"
                                        + "mat-icon,i,[aria-label],[title],[mat-icon-button]"
                                    )
                                );

                                // Alguns controles do Angular Material não expõem
                                // nenhum texto nem nome acessível. Para um alvo de
                                // remoção, o host acionável ainda pode ser identificado
                                // por um ícone descendente cuja classe significa
                                // semanticamente lixeira ou exclusão. Isso é resolvido
                                // a partir do DOM atual, e não de um caminho CSS
                                // específico de cenário.
                                if (
                                    ["remove", "delete", "trash", "trash-alt"].includes(wanted)
                                ) {
                                    const iconButtons = Array.from(
                                        document.querySelectorAll(
                                            "button, [role='button'], [mat-icon-button]"
                                        )
                                    );

                                    for (const button of iconButtons) {
                                        if (!visible(button)) continue;

                                        const descendants = Array.from(
                                            button.querySelectorAll("i,mat-icon,svg,[class]")
                                        );
                                        const iconText = normalize(
                                            [
                                                button.getAttribute?.("class"),
                                                ...descendants.flatMap(el => [
                                                    el.getAttribute?.("class"),
                                                    el.getAttribute?.("aria-label"),
                                                    el.getAttribute?.("title"),
                                                    el.textContent
                                                ].filter(Boolean))
                                            ].join(" ")
                                        );

                                        if (
                                            /trash|trash-alt|delete|remove/.test(iconText)
                                        ) {
                                            button.scrollIntoView({
                                                block: "center",
                                                inline: "nearest"
                                            });
                                            button.click();
                                            return true;
                                        }
                                    }
                                }

                                for (const node of nodes) {
                                    if (!visible(node)) continue;

                                    const value = semantic(node);
                                    if (!semanticMatches(value, wanted)) continue;

                                    let control = node;
                                    if (!/^(BUTTON|A|MAT-ICON-BUTTON)$/.test(control.tagName)
                                        && control.getAttribute("role") !== "button") {
                                        control = node.closest(
                                            "button,a,[role='button'],[mat-icon-button]"
                                        ) || node;
                                    }

                                    if (!visible(control)) continue;

                                    control.scrollIntoView({
                                        block: "center",
                                        inline: "nearest"
                                    });
                                    control.click();
                                    return true;
                                }

                                return false;
                            }
                            """,
                            wanted,
                        )
                    )
                except Exception:
                    return False

            for _ in range(max_clicks):
                before = await observe(page)

                if not await _click_live_match():
                    break

                clicked += 1
                await page.wait_for_timeout(180)

                after = await _safe_observe(page, before)
                if not meaningful_change(before, after):
                    break

                await page.wait_for_timeout(120)

            if clicked == 0:
                raise RuntimeError(
                    "Nenhum elemento correspondente à ação repetitiva foi encontrado."
                )
        elif kind == "FILL":
            locator = None

            # As páginas do Angular podem expor a rota antes de os controles do
            # formulário terminarem de renderizar. Resolve de forma genérica, com uma
            # curta janela de novas tentativas, em vez de embutir esperas específicas de
            # página ou cenário nos cenários.
            for attempt in range(40):
                locator = await resolve(page, action.get("target", {}))
                if locator is not None:
                    break
                await page.wait_for_timeout(250)

            if locator is None:
                raise RuntimeError("Campo alvo não encontrado ou não visível.")

            fill_error: Exception | None = None
            for attempt in range(3):
                try:
                    await fill(locator, str(action["value"]))
                    fill_error = None
                    break
                except Exception as exc:
                    fill_error = exc
                    # O Angular pode substituir um controle de formulário durante a
                    # detecção de mudanças. Resolve de novo o mesmo alvo semântico antes
                    # de tentar outra vez, em vez de manter uma instância de Locator
                    # obsoleta.
                    if attempt < 2:
                        await page.wait_for_timeout(120)
                        fresh = await resolve(
                            page,
                            action.get("target", {}),
                        )
                        if fresh is not None:
                            locator = fresh

            if fill_error is not None:
                raise fill_error
        elif kind == "SELECT":
            locator = await resolve(page, action.get("target", {}))
            if locator is None:
                raise RuntimeError("Select alvo não encontrado ou não visível.")
            await select_option(locator, str(action["value"]))
        elif kind == "CHECK":
            locator = await resolve(page, action.get("target", {}))
            if locator is None:
                raise RuntimeError("Controle alvo não encontrado ou não visível.")
            await scroll_into_view(locator)
            await locator.check(timeout=settings.action_timeout_ms)
        elif kind == "UNCHECK":
            locator = await resolve(page, action.get("target", {}))
            if locator is None:
                raise RuntimeError("Controle alvo não encontrado ou não visível.")
            await scroll_into_view(locator)
            await locator.uncheck(timeout=settings.action_timeout_ms)
        elif kind == "PRESS":
            locator = await resolve(page, action.get("target", {}))
            if locator is None:
                raise RuntimeError("Elemento alvo não encontrado ou não visível.")
            await scroll_into_view(locator)
            try:
                await locator.press(
                    action.get("key", "Enter"),
                    timeout=settings.action_timeout_ms,
                )
            except Exception:
                await click(locator)
                await locator.press(
                    action.get("key", "Enter"),
                    timeout=settings.action_timeout_ms,
                )
        elif kind == "ASSERT_ENABLED":
            locator = await resolve(page, action.get("target", {}))
            if locator is None:
                raise RuntimeError("Elemento alvo não encontrado para ASSERT_ENABLED.")
            deadline = monotonic() + 2500 / 1000
            while monotonic() < deadline:
                try:
                    if await locator.is_enabled():
                        break
                except Exception:
                    pass
                await page.wait_for_timeout(100)
                fresh = await resolve(page, action.get("target", {}))
                if fresh is not None:
                    locator = fresh
            else:
                raise AssertionError("O controle deveria estar habilitado, mas está desabilitado.")
        elif kind == "ASSERT_DISABLED":
            locator = await resolve(page, action.get("target", {}))
            if locator is None:
                raise RuntimeError("Elemento alvo não encontrado para ASSERT_DISABLED.")
            if await locator.is_enabled():
                raise AssertionError("O controle deveria estar desabilitado, mas está habilitado.")
        elif kind == "ASSERT_SELECTED":
            target = action.get("target", {})
            locator = await resolve(page, target)

            if locator is None and target.get("role") == "radio":
                name = str(target.get("name") or target.get("text") or "").strip()
                if name:
                    rows = page.locator(
                        "mat-row, tr, [role='row'], "
                        ".mat-mdc-list-item, .mat-mdc-radio-button"
                    )
                    for index in range(await rows.count()):
                        row = rows.nth(index)
                        try:
                            if not await row.is_visible():
                                continue
                            row_text = " ".join((await row.inner_text()).split())
                            if name.casefold() not in row_text.casefold():
                                continue
                            radio = row.locator(
                                "[role='radio'], input[type='radio'], mat-radio-button"
                            )
                            if await radio.count():
                                locator = radio.first
                                break
                        except Exception:
                            continue

            if locator is None:
                raise RuntimeError("Elemento alvo não encontrado para ASSERT_SELECTED.")

            selected = (await locator.get_attribute("aria-checked") or "").casefold()
            if selected != "true":
                try:
                    checked = await locator.is_checked()
                except Exception:
                    checked = False

                # Os radios do Angular Material podem expor o estado selecionado na
                # classe do elemento host ou no input nativo oculto, em vez de
                # aria-checked. Lê todas as representações semânticas antes de declarar
                # o controle como não selecionado.
                if not checked:
                    try:
                        classes = (
                            await locator.get_attribute("class") or ""
                        ).casefold()
                        checked = "mat-radio-checked" in classes
                    except Exception:
                        checked = False

                if not checked:
                    try:
                        native = locator.locator(
                            "input[type='radio'], input[type='checkbox']"
                        ).first
                        if await native.count():
                            checked = await native.is_checked()
                    except Exception:
                        checked = False

                if not checked:
                    raise AssertionError("O controle deveria estar selecionado.")
        elif kind == "ASSERT_TEXT":
            await _assert_text(page, action)
        elif kind == "WAIT":
            await page.wait_for_timeout(int(action.get("milliseconds", 500)))
        else:
            raise ValueError(f"Tipo de ação não suportado: {kind}")

        await _post_action_settle(page, kind)

    except Exception as exc:
        error = str(exc)

    # Captura a evidência transitória antes que a estabilização possa apagá-la. Além dos
    # instantâneos semânticos da interface, um MutationObserver de curta duração
    # registra o texto que apareceu e sumiu entre os instantâneos.
    immediate_states: list[UIState] = []
    first_after = await _safe_observe(page, before)
    immediate_states.append(first_after)

    # WAIT já é um ponto de sincronização deliberado e explícito, então a coleta de
    # evidência fica leve para ele. As demais ações mantêm a curta janela de captura
    # transitória necessária para snackbars, toasts e o retorno do Angular. Para ações
    # de interação a captura dura um pouco mais, porque o retorno do Angular/Material
    # pode ser renderizado de forma assíncrona depois do evento de clique. Isso é
    # genérico de propósito: nenhum cenário nem texto de mensagem recebe tratamento
    # especial. A janela de evidência é limitada, mas longa o bastante para cobrir o
    # retorno assíncrono renderizado após o clique inicial. É um orçamento de
    # observação, e não um timeout de ação.
    transient_window = 0.08 if kind == "WAIT" else 1.5
    transient_deadline = monotonic() + transient_window
    while monotonic() < transient_deadline:
        await page.wait_for_timeout(60)
        snapshot = await _safe_observe(page, before)
        immediate_states.append(snapshot)
        if snapshot.messages:
            break

    mutation_text = await _collect_mutation_text(page)

    after = await wait_for_stable_ui(
        page,
        initial=immediate_states[-1],
        timeout_ms=180 if kind == "WAIT" else 320,
        sample_interval_ms=80,
    )

    transient_messages: list[str] = []
    transient_text: list[str] = []
    for snapshot in immediate_states:
        for message in snapshot.messages:
            if message and message not in transient_messages:
                transient_messages.append(message)
        if snapshot.visible_text and snapshot.visible_text not in transient_text:
            transient_text.append(snapshot.visible_text)

    observed = describe_change(before, after)
    if mutation_text:
        observed = (
            observed + " "
            + "Texto transitório capturado: "
            + " | ".join(mutation_text[-5:])[:1200]
        )
        for item in mutation_text:
            if item not in transient_messages:
                transient_messages.append(item)
    if transient_messages:
        observed = (
            observed + " "
            + "Mensagem transitória: "
            + " | ".join(transient_messages[:5])
        )
    elif transient_text:
        # Mantém um sinal compacto de texto transitório para o retorno renderizado fora
        # dos seletores padrão de alerta e snackbar.
        observed = (
            observed + " "
            + "Texto observado durante a ação: "
            + " | ".join(transient_text[-2:])[:900]
        )

    url_after = str(action.get("_new_page_url") or after.url)

    return ActionResult(
        action=kind,
        user_action=_user_action(action),
        data=data,
        url_before=before.url,
        url_after=url_after,
        observed_result=observed,
        changed=meaningful_change(before, after),
        success=error is None,
        error=error,
        messages=tuple(transient_messages[:20]),
        state_before=before,
        state_after=after,
    )
