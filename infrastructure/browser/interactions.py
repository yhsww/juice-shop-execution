"""Interações de baixo nível com elementos: clicar, preencher, selecionar.

Cada função trata as particularidades do Angular Material (sobreposições,
menus, campos com máscara) para que a ação do cenário funcione de forma estável.
"""
from __future__ import annotations

from time import monotonic

from playwright.async_api import Page

from config.settings import settings
from infrastructure.browser.locator import resolve
from infrastructure.browser.text import normalize_text


async def scroll_into_view(locator) -> None:
    try:
        await locator.scroll_into_view_if_needed(timeout=1500)
    except Exception:
        pass


async def _dismiss_blocking_overlay(page) -> bool:
    """Dispensa apenas sobreposições conhecidas e claramente não funcionais que bloqueiam a
    entrada.
    """
    cookie_containers = page.locator(
        "[aria-label='cookieconsent']:visible, "
        ".cc-window:visible, .cc-floating:visible, .cc-banner:visible"
    )
    try:
        cookie_count = await cookie_containers.count()
    except Exception:
        cookie_count = 0

    # Os rótulos do CookieConsent são configuráveis e localizados. Prefere o botão de
    # aceite do próprio componente a adivinhar o texto.
    for index in range(cookie_count):
        container = cookie_containers.nth(index)
        try:
            if not await container.is_visible():
                continue
            buttons = container.locator(
                ".cc-btn.cc-allow, .cc-btn.cc-dismiss, "
                ".cc-btn, .cc-compliance button, button, [role='button']"
            )
            for button_index in range(await buttons.count()):
                button = buttons.nth(button_index)
                if await button.is_visible():
                    try:
                        await button.click(timeout=1200)
                    except Exception:
                        await button.click(timeout=1200, force=True)
                    await page.wait_for_timeout(120)
                    return True
        except Exception:
            continue

    # Os diálogos da aplicação só são tratados quando existe uma opção explícita de
    # dispensar ou fechar. Nunca clica em um botão de ação de negócio arbitrário.
    candidates = page.locator(
        "[role='dialog']:visible, [role='alertdialog']:visible, "
        ".cdk-overlay-pane:visible, .mat-mdc-dialog-container:visible"
    )
    try:
        count = await candidates.count()
    except Exception:
        return False

    for index in range(count):
        dialog = candidates.nth(index)
        try:
            if not await dialog.is_visible():
                continue
            close = dialog.get_by_role("button", name="Dismiss", exact=True)
            if not await close.count():
                close = dialog.get_by_role("button", name="Close", exact=True)
            if not await close.count():
                close = dialog.locator(
                    "[aria-label='Dismiss'], [aria-label='Close']"
                )
            if await close.count() and await close.first.is_visible():
                await close.first.click(timeout=1200)
                await page.wait_for_timeout(120)
                return True
        except Exception:
            continue
    return False

async def click(locator) -> None:
    """Clica em um controle com recuperação limitada de acionabilidade.

    Um clique não pode consumir todo o orçamento global da ação só esperando a
    acionabilidade do Playwright. O executor já tem um timeout no nível do cenário,
    então esta primitiva usa um orçamento curto de novas tentativas e só depois aplica
    um clique forçado genérico, e apenas quando nenhum diálogo funcional está
    bloqueando.
    """
    page = locator.page
    await scroll_into_view(locator)

    # Mantém limitada a espera pela acionabilidade do clique. Um alvo bloqueado é
    # recuperável por dispensa de sobreposição ou por uma nova resolução semântica; ele
    # não deve consumir todo o orçamento de 20s da ação antes de esses caminhos de
    # recuperação rodarem.
    click_timeout = min(
        3000,
        max(800, int(settings.action_timeout_ms)),
    )

    await _dismiss_blocking_overlay(page)

    first_error = None
    try:
        await locator.click(timeout=click_timeout)
    except Exception as exc:
        first_error = exc
        # Alguns componentes do Angular expõem a interação do usuário no elemento host,
        # enquanto a verificação de acionabilidade do Playwright é bloqueada por uma
        # camada transparente ou animada. Entrega um clique nativo no DOM antes de
        # tentar os caminhos caros de acionabilidade. É genérico e preserva os
        # tratadores de evento reais do componente.
        try:
            await locator.evaluate("(el) => el.click()")
            return
        except Exception:
            pass
        if await _dismiss_blocking_overlay(page):
            await page.wait_for_timeout(120)
        try:
            await locator.click(timeout=click_timeout)
        except Exception:
            # O CookieConsent é interface de infraestrutura, e não comportamento da
            # aplicação. Se continuar visível após a tentativa de dispensa semântica,
            # força o clique apenas no alvo original do usuário, em vez de deixar uma
            # camada fixa de consentimento transformar uma ação válida em erro de
            # automação. Diálogos funcionais continuam bloqueando a ação.
            cookie_visible = False
            try:
                cookie_visible = await page.locator(
                    "[aria-label='cookieconsent']:visible, "
                    ".cc-window:visible, .cc-floating:visible, .cc-banner:visible"
                ).count() > 0
            except Exception:
                pass

            if cookie_visible:
                try:
                    await locator.click(timeout=1500, force=True)
                    return
                except Exception:
                    pass

            try:
                visible_dialog = page.locator(
                    "[role='dialog']:visible, [role='alertdialog']:visible, "
                    ".cdk-overlay-pane:visible, .mat-mdc-dialog-container:visible"
                )
                if await visible_dialog.count() == 0:
                    await locator.click(timeout=1500, force=True)
                else:
                    raise first_error
            except Exception:
                raise first_error

    # Componentes de radio só devem ser clicados uma vez. A camada de resolução e
    # pré-condição é responsável por localizar o radio semântico; não se deve
    # acrescentar uma segunda interação na linha, que pode alternar o mesmo
    # SelectionModel.

async def _read_control_value(locator) -> str | None:
    """Lê o valor atual de um controle de tipo texto sem supor o tipo do DOM."""
    try:
        tag_name = (await locator.evaluate("(el) => el.tagName")).upper()
    except Exception:
        return None

    if tag_name in {"INPUT", "TEXTAREA", "SELECT"}:
        try:
            return str(await locator.input_value())
        except Exception:
            return None

    try:
        value = await locator.get_attribute("value")
        return str(value) if value is not None else None
    except Exception:
        return None


async def fill(locator, value: str) -> None:
    """Preenche controles de texto nativos e confere se o valor realmente chegou ao
    controle.

    Os formulários do Angular Material podem renderizar de novo um controle durante a
    detecção de mudanças. Uma chamada de preenchimento do Playwright bem-sucedida, por
    si só, não prova que o valor desejado sobreviveu no DOM atual. A primitiva confere o
    valor resultante e tenta de novo por um caminho genérico de foco e digitação quando
    o framework substituiu ou reiniciou o controle.

    As definições de cenário continuam semânticas; nenhum seletor específico de página
    ou cenário é introduzido aqui.
    """
    await scroll_into_view(locator)

    try:
        tag_name = (await locator.evaluate("(el) => el.tagName")).upper()
    except Exception:
        tag_name = ""

    if tag_name == "MAT-SELECT":
        await select_option(locator, value)
        return

    if tag_name == "SELECT":
        try:
            await locator.select_option(value, timeout=settings.action_timeout_ms)
        except Exception:
            await locator.select_option(label=value, timeout=settings.action_timeout_ms)
        return

    async def verified(stable: bool = False) -> bool:
        current = await _read_control_value(locator)
        if current != value:
            return False

        # O Angular pode aceitar a mutação no DOM e depois recriar o controle durante a
        # detecção de mudanças. Uma única leitura imediata, portanto, não prova que o
        # valor sobreviveu. Para uma verificação estável, amostra o locator atual de
        # novo após um curto intervalo de estabilização do framework.
        if stable:
            await locator.page.wait_for_timeout(120)
            current = await _read_control_value(locator)

        return current == value

    try:
        await locator.fill(value, timeout=settings.action_timeout_ms)
        if await verified(stable=True):
            return
    except Exception:
        pass

    # O primeiro preenchimento pode ter atingido uma instância de controle que o Angular
    # substituiu logo após o evento de entrada. Recupera com uma sequência real de
    # teclado no locator atual, para que o Angular receba os mesmos eventos de input e
    # change que um usuário geraria.
    try:
        await click(locator)
        await locator.press("ControlOrMeta+A", timeout=1500)
        await locator.press("Backspace", timeout=1500)
        # Prefere o caminho sequencial de teclado do Playwright, parecido com o de um
        # usuário, para controles que anexam tratadores de entrada personalizados do
        # Angular.
        await locator.press_sequentially(
            value,
            timeout=settings.action_timeout_ms,
        )

        # Alguns controles do Angular substituem o nó nativo durante a detecção de
        # mudanças. Se o caminho de teclado também não sobreviver, atualiza a
        # propriedade do DOM atual pelo setter nativo e emite o ciclo normal de eventos
        # de entrada. Continua genérico e é apenas um caminho de recuperação.
        try:
            await locator.evaluate(
                """(el, nextValue) => {
                    const proto = Object.getPrototypeOf(el);
                    const descriptor =
                        Object.getOwnPropertyDescriptor(proto, 'value') ||
                        Object.getOwnPropertyDescriptor(
                            Object.getPrototypeOf(proto),
                            'value'
                        );
                    if (descriptor && descriptor.set) {
                        descriptor.set.call(el, nextValue);
                    } else {
                        el.value = nextValue;
                    }
                    el.dispatchEvent(new Event('input', { bubbles: true }));
                    el.dispatchEvent(new Event('change', { bubbles: true }));
                    el.dispatchEvent(new Event('blur', { bubbles: true }));
                }""",
                value,
            )
        except Exception:
            pass

        if await verified(stable=True):
            return
    except Exception:
        pass

    current = await _read_control_value(locator)
    raise RuntimeError(
        f"O campo não reteve o valor informado. "
        f"Esperado={value!r}; atual={current!r}."
    )



async def select_option(locator, value: str) -> None:
    """
    Seleciona uma opção de forma compatível com:
    - <select> nativo;
    - Angular Material mat-select / role=combobox.

    Para controles customizados, o valor aceito pelo cenário pode ser
    tanto o value/ID quanto o texto visível da opção.
    """
    tag_name = ""
    role = ""

    try:
        tag_name = (await locator.evaluate("(el) => el.tagName")).upper()
        role = (await locator.get_attribute("role") or "").lower()
    except Exception:
        pass

    if tag_name == "SELECT":
        try:
            await locator.select_option(
                value,
                timeout=settings.action_timeout_ms,
            )
            return
        except Exception as first_error:
            try:
                await locator.select_option(
                    label=value,
                    timeout=settings.action_timeout_ms,
                )
                return
            except Exception:
                raise first_error

    if tag_name == "MAT-SELECT" or role == "combobox":
        options = locator.page.locator(
            "[role='option'], .mat-mdc-option"
        )
        wanted = " ".join(str(value).split()).strip().casefold()

        async def find_visible_option():
            try:
                count = await options.count()
            except Exception:
                return None

            for index in range(count):
                option = options.nth(index)
                try:
                    if not await option.is_visible():
                        continue

                    text = " ".join(
                        (await option.inner_text()).split()
                    ).strip()
                    data_value = await option.get_attribute("data-value")
                    aria_label = await option.get_attribute("aria-label")

                    candidates = {
                        normalize_text(text),
                        normalize_text(data_value),
                        normalize_text(aria_label),
                    }

                    if wanted in candidates or any(
                        wanted and (wanted in candidate or candidate in wanted)
                        for candidate in candidates
                        if candidate
                    ):
                        return option
                except Exception:
                    continue

            return None

        # O Angular Material renderiza as opções do mat-select em uma sobreposição do
        # CDK. Se outra sobreposição já estiver aberta, clicar no gatilho de novo está
        # incorreto: o backdrop intercepta o clique. Reaproveita primeiro uma opção
        # correspondente já visível e só abre o select quando necessário.
        option = await find_visible_option()

        if option is None:
            try:
                await locator.click(timeout=settings.action_timeout_ms)
            except Exception:
                # Uma sobreposição obsoleta ou aberta pode deixar o gatilho sem resposta
                # ao clique. Dá ao Angular uma breve chance de estabilizar e inspeciona
                # a sobreposição de novo antes de falhar a ação inteira.
                await locator.page.wait_for_timeout(150)
                option = await find_visible_option()
                if option is None:
                    try:
                        await locator.press("Escape", timeout=1000)
                    except Exception:
                        pass
                    await locator.page.wait_for_timeout(100)
                    await locator.click(timeout=settings.action_timeout_ms)
                else:
                    pass

        if option is None:
            deadline = monotonic() + settings.action_timeout_ms / 1000
            while monotonic() < deadline:
                option = await find_visible_option()
                if option is not None:
                    break
                await locator.page.wait_for_timeout(100)

        if option is None:
            raise RuntimeError(
                f"Opção de seleção não encontrada: {value!r}"
            )

        await scroll_into_view(option)

        # A opção fica dentro da sobreposição do CDK, e não dentro do elemento
        # mat-select. Clicar na opção é, portanto, o ponto de interação correto e também
        # fecha a sobreposição pelo ciclo normal de seleção do Angular Material.
        await option.click(timeout=settings.action_timeout_ms)
        return

    raise RuntimeError(
        f"Controle não suporta SELECT de forma semântica: "
        f"tag={tag_name!r}, role={role!r}"
    )


async def _click_visible_menuitem_host(page: Page, value: str) -> bool:
    """Clica no host do item de menu atual do Angular Material, sem disputas de locator.

    O Angular Material/CDK pode substituir um item da sobreposição entre a resolução do
    Locator e as verificações de acionabilidade do Playwright. Uma chamada
    Locator.evaluate() pode então esperar por um elemento desanexado até o timeout
    completo. Para itens de menu, resolve o host visível atual diretamente dentro da
    página e dispara o clique nativo no mesmo ciclo do DOM. Continua genérico: o cenário
    fornece apenas o nome semântico do item de menu.
    """
    wanted = normalize_text(value)
    if not wanted:
        return False

    try:
        clicked = await page.evaluate(
            """
            (wanted) => {
                const normalize = (value) =>
                    String(value || '').replace(/\\s+/g, ' ').trim().toLowerCase();

                const tokenSet = (value) =>
                    new Set(
                        normalize(value)
                            .replace(/[^\\p{L}\\p{N}]+/gu, ' ')
                            .split(' ')
                            .filter(Boolean)
                    );

                const matches = (actual) => {
                    const a = normalize(actual);
                    if (!a) return false;
                    if (a === wanted || a.includes(wanted) || wanted.includes(a)) {
                        return true;
                    }

                    const wantedTokens = tokenSet(wanted);
                    const actualTokens = tokenSet(a);
                    if (!wantedTokens.size) return false;

                    for (const token of wantedTokens) {
                        if (!actualTokens.has(token)) return false;
                    }
                    return true;
                };

                const visible = (el) => {
                    if (!el) return false;
                    const style = window.getComputedStyle(el);
                    if (
                        style.display === 'none' ||
                        style.visibility === 'hidden' ||
                        style.pointerEvents === 'none'
                    ) {
                        return false;
                    }
                    const rect = el.getBoundingClientRect();
                    return rect.width > 0 && rect.height > 0;
                };

                const selectors = [
                    "[role='menu']:not([aria-hidden='true']) button[mat-menu-item]",
                    "[role='menu']:not([aria-hidden='true']) a[mat-menu-item]",
                    ".mat-mdc-menu-panel button[mat-menu-item]",
                    ".mat-mdc-menu-panel a[mat-menu-item]",
                    ".mat-menu-panel button[mat-menu-item]",
                    ".mat-menu-panel a[mat-menu-item]",
                    "button[mat-menu-item]",
                    "a[mat-menu-item]",
                    "[mat-menu-item][role='menuitem']",
                    "[role='menuitem']"
                ];

                const seen = new Set();

                for (const selector of selectors) {
                    for (const el of document.querySelectorAll(selector)) {
                        if (seen.has(el) || !visible(el)) continue;
                        seen.add(el);

                        const values = [
                            el.innerText,
                            el.getAttribute('aria-label'),
                            el.getAttribute('title')
                        ];

                        if (values.some(matches)) {
                            el.click();
                            return true;
                        }
                    }
                }

                return false;
            }
            """,
            wanted,
        )
        return bool(clicked)
    except Exception:
        return False


async def click_target(page: Page, target: dict, attempts: int = 5) -> None:
    """Resolve e clica em um alvo semântico, recuperando-se de novas renderizações da SPA.

    Um resolvedor semântico pode legitimamente devolver um label ou span aninhado quando
    o framework ainda não terminou de expor a árvore ARIA final. Antes de clicar,
    normaliza esse resultado para o ancestral interativo mais próximo. É genérico para
    qualquer framework e evita seletores ligados a cenários individuais.
    """
    last_error: Exception | None = None
    requested_role = str(target.get("role") or "").casefold()

    for _ in range(max(1, attempts)):
        # Os itens de menu do Angular Material são hosts transitórios de sobreposição, e
        # algumas definições de cenário os descrevem apenas pelo texto visível, em vez
        # de role=menuitem. Quando um menu está visivelmente aberto, usa o mesmo caminho
        # de host semântico atual para qualquer alvo de clique que informe um valor de
        # texto ou nome. Assim a recuperação continua genérica e evita um seletor ou ID
        # de cenário fixo no código.
        menu_value = str(
            target.get("name") or target.get("text") or target.get("label") or ""
        ).strip()
        if menu_value:
            try:
                visible_menu = page.locator(
                    "[role='menu']:visible, "
                    ".mat-mdc-menu-panel:visible, "
                    ".mat-menu-panel:visible"
                )
                if await visible_menu.count():
                    if await _click_visible_menuitem_host(page, menu_value):
                        return
            except Exception:
                pass

        locator = await resolve(page, target)
        if locator is None:
            await page.wait_for_timeout(150)
            continue

        try:
            if requested_role == "menuitem":
                try:
                    tag = (await locator.evaluate("(el) => el.tagName")).lower()
                except Exception:
                    tag = ""
                if tag not in {"mat-menu-item"}:
                    ancestor = locator.locator(
                        "xpath=ancestor-or-self::*["
                        "self::mat-menu-item or @role='menuitem' or @mat-menu-item"
                        "][1]"
                    )
                    if await ancestor.count() and await ancestor.first.is_visible():
                        locator = ancestor.first

            if requested_role in {"button", "link", "menuitem"}:
                try:
                    tag = (await locator.evaluate("(el) => el.tagName")).lower()
                except Exception:
                    tag = ""

                allowed_tags = {
                    "button",
                    "a",
                    "mat-menu-item",
                }
                if tag not in allowed_tags:
                    ancestor = locator.locator(
                        "xpath=ancestor-or-self::*["
                        "self::button or self::a or self::mat-menu-item "
                        "or @role='button' or @role='link' or @role='menuitem'"
                        "][1]"
                    )
                    if await ancestor.count() and await ancestor.first.is_visible():
                        locator = ancestor.first

            # Nas tabelas de checkout do Juice Shop, a linha é, por si só, um alvo de
            # interação: a aplicação anexa o tratador de seleção ao mat-row/tr. Descer
            # até o radio não é seguro, porque o clique no radio também sobe até a linha
            # e pode alternar o mesmo SelectionModel duas vezes. Mantém a linha
            # semântica como alvo do clique.

            # Ações em radio são intenções de seleção, e não de alternância. Alvos de
            # cenário só com texto, como "0002" ou "Standard Delivery", podem
            # legitimamente resolver direto para um mat-radio-button mesmo sem role
            # declarado. Trata o controle realmente resolvido como radio, para que o
            # ciclo de seleção do Angular seja tratado de forma consistente.
            try:
                resolved_tag = (await locator.evaluate("(el) => el.tagName")).lower()
                resolved_role = (await locator.get_attribute("role") or "").casefold()
            except Exception:
                resolved_tag = ""
                resolved_role = ""
            effective_radio = (
                requested_role == "radio"
                or resolved_tag == "mat-radio-button"
                or resolved_role == "radio"
            )

            # Quando possível, usa o input radio nativo, para que o ciclo de seleção do
            # Angular Material receba o mesmo evento de uma escolha do usuário.
            if effective_radio:
                try:
                    selected = (await locator.get_attribute("aria-checked") or "").casefold()
                except Exception:
                    selected = ""
                # Um radio já selecionado ainda pode exigir um clique para notificar o
                # componente pai. Radios nativos não se desmarcam ao serem clicados
                # quando selecionados, então sempre dispara um clique no host e confere
                # o estado resultante do componente.

                # Os radios do Material não são inputs nativos do ponto de vista do
                # cenário. O Playwright.check() pode atualizar o input aninhado sem
                # disparar o tratador (click) do componente host, que é exatamente como
                # o Juice Shop emite a seleção de pagamento. Prefere o clique no host e
                # depois confere o estado do componente.
                await page.wait_for_timeout(60)
                await click(locator)
                await page.wait_for_timeout(100)

                def _selected_semantically() -> bool:
                    return False

                try:
                    selected = (await locator.get_attribute("aria-checked") or "").casefold()
                except Exception:
                    selected = ""

                if selected == "true":
                    return

                try:
                    classes = (await locator.get_attribute("class") or "").casefold()
                    if "mat-radio-checked" in classes:
                        return
                except Exception:
                    pass

                native_radio = locator.locator("input[type='radio']")
                if await native_radio.count():
                    try:
                        if await native_radio.first.is_checked():
                            return
                    except Exception:
                        pass

                if await native_radio.count() and await native_radio.first.is_visible():
                    try:
                        await native_radio.first.check(timeout=1500)
                        await page.wait_for_timeout(100)
                    except Exception:
                        pass

                try:
                    selected = (await locator.get_attribute("aria-checked") or "").casefold()
                except Exception:
                    selected = ""

                if selected == "true":
                    return

                try:
                    classes = (await locator.get_attribute("class") or "").casefold()
                    if "mat-radio-checked" in classes:
                        return
                except Exception:
                    pass

                if await native_radio.count():
                    try:
                        if await native_radio.first.is_checked():
                            return
                    except Exception:
                        pass

                raise RuntimeError(
                    "O radio foi acionado, mas o estado selecionado não foi refletido no componente."
                )

            # Dá ao Angular um ciclo de renderização antes de interagir. O alvo é
            # resolvido de novo a cada nova tentativa, então isso não é uma espera de
            # cenário.
            await page.wait_for_timeout(80)
            await click(locator)

            if requested_role == "row":
                # As linhas do checkout é que detêm o tratador de seleção do Angular. Se
                # um efeito ripple ou um contêiner traduzido engoliu o evento da linha,
                # recupera apenas quando o radio da própria linha continua não
                # selecionado.
                try:
                    radios = locator.locator(
                        "mat-radio-button, [role='radio'], input[type='radio']"
                    )
                    if await radios.count():
                        radio = radios.first
                        if await radio.is_visible():
                            checked = (
                                await radio.get_attribute("aria-checked") or ""
                            ).casefold()
                            if checked != "true":
                                try:
                                    native_checked = await radio.is_checked()
                                except Exception:
                                    native_checked = False
                                if not native_checked:
                                    await click(radio)
                                    await page.wait_for_timeout(100)
                except Exception:
                    pass

            return
        except Exception as exc:
            last_error = exc

            # As sobreposições do Angular Material/CDK podem fazer a verificação nativa
            # de acionabilidade do Playwright falhar mesmo quando o componente atual
            # está presente e clicável. Para itens de menu semânticos e radios, o clique
            # no DOM do próprio componente é uma alternativa genérica de entrega do
            # evento.
            if requested_role in {"menuitem", "radio", "row", "button"}:
                try:
                    fresh = await resolve(page, target)
                    if fresh is not None and await fresh.is_visible():
                        await fresh.evaluate("(el) => el.click()")
                        if requested_role == "radio":
                            await page.wait_for_timeout(120)
                            selected = (
                                await fresh.get_attribute("aria-checked") or ""
                            ).casefold()
                            if selected == "true":
                                return
                            classes = (
                                await fresh.get_attribute("class") or ""
                            ).casefold()
                            if "mat-radio-checked" in classes:
                                return
                            native = fresh.locator("input[type='radio']")
                            if await native.count():
                                try:
                                    if await native.first.is_checked():
                                        return
                                except Exception:
                                    pass
                        else:
                            return
                except Exception:
                    pass

            if "detached from the DOM" in str(exc).casefold():
                try:
                    fresh = await resolve(page, target)
                    if fresh is not None:
                        await fresh.evaluate("(el) => el.click()")
                        return
                except Exception:
                    pass

            await page.wait_for_timeout(180)

    if last_error is not None:
        raise last_error
    raise RuntimeError("Elemento alvo não encontrado ou não visível.")
