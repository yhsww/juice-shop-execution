from __future__ import annotations

import re

from playwright.async_api import Locator, Page


# Papéis Playwright/ARIA que podem ser passados a get_by_role() com segurança.
_VALID_ROLES = {
    "alert", "alertdialog", "application", "article", "banner", "blockquote",
    "button", "caption", "cell", "checkbox", "code", "columnheader", "combobox",
    "complementary", "contentinfo", "definition", "deletion", "dialog", "directory",
    "document", "feed", "figure", "form", "generic", "grid", "gridcell",
    "group", "heading", "img", "insertion", "link", "list", "listbox", "listitem",
    "log", "main", "marquee", "math", "meter", "menu", "menubar", "menuitem",
    "menuitemcheckbox", "menuitemradio", "navigation", "none", "option", "paragraph",
    "presentation", "progressbar", "radio", "radiogroup", "region", "row",
    "rowgroup", "rowheader", "scrollbar", "search", "searchbox", "separator",
    "slider", "spinbutton", "status", "strong", "subscript", "superscript",
    "switch", "tab", "table", "tablist", "tabpanel", "term", "textbox",
    "timer", "toolbar", "tooltip", "tree", "treegrid", "treeitem"
}


def _norm(value: str | None) -> str:
    return re.sub(r"\s+", " ", value or "").strip().casefold()


def _tokens(value: str | None) -> set[str]:
    # Ignora artigos e preposições curtos em inglês na interface, para que rótulos
    # semânticos como "Add New Address" consigam resolver controles expostos como "Add a
    # new address".
    stop_words = {"a", "an", "the", "to", "of", "for", "in", "on"}
    return {
        token
        for token in re.findall(r"[\wÀ-ÿ]+", _norm(value))
        if token not in stop_words
    }


def _semantic_text_match(wanted: str | None, actual: str | None) -> bool:
    wanted_norm = _norm(wanted)
    actual_norm = _norm(actual)
    if not wanted_norm or not actual_norm:
        return False

    if wanted_norm == actual_norm:
        return True

    if wanted_norm in actual_norm or actual_norm in wanted_norm:
        return True

    # Identificadores numéricos sensíveis costumam aparecer mascarados na interface,
    # enquanto o cenário carrega o valor persistido. Aceita, de forma genérica, a
    # correspondência pelo sufixo.
    wanted_digits = re.sub(r"\D", "", wanted_norm)
    actual_digits = re.sub(r"\D", "", actual_norm)
    if (
        len(wanted_digits) >= 4
        and len(actual_digits) >= 4
        and (
            wanted_digits.endswith(actual_digits)
            or actual_digits.endswith(wanted_digits)
        )
    ):
        return True

    wanted_tokens = _tokens(wanted_norm)
    actual_tokens = _tokens(actual_norm)

    return bool(wanted_tokens) and wanted_tokens.issubset(actual_tokens)


async def first_visible(candidates: list[Locator]) -> Locator | None:
    seen: set[str] = set()

    for candidate in candidates:
        try:
            count = await candidate.count()
            for index in range(count):
                item = candidate.nth(index)

                if not await item.is_visible():
                    continue

                # Evita devolver repetidamente o mesmo nó do DOM quando várias
                # estratégias semânticas resolvem para ele.
                try:
                    key = await item.evaluate(
                        "(el) => el.outerHTML.slice(0, 500)"
                    )
                except Exception:
                    key = f"{id(candidate)}:{index}"

                if key in seen:
                    continue

                seen.add(key)
                return item

        except Exception:
            continue

    return None


def _safe_role_candidate(
    page: Page,
    role: str | None,
    name: str | None,
    exact: bool,
) -> list[Locator]:
    if not role or not name:
        return []

    role_normalized = role.lower().strip()

    # Não chama get_by_role() com papéis do cenário que não são papéis ARIA válidos (por
    # exemplo, "text"). Recorre ao texto visível mais abaixo.
    if role_normalized not in _VALID_ROLES:
        return []

    # Prefere uma correspondência exata do nome acessível, mesmo quando o cenário
    # permite correspondência aproximada. Isso evita que alvos como "Back" resolvam para
    # controles sem relação cujo nome acessível apenas contém essa palavra (por exemplo,
    # o botão "Back to homepage" da barra de navegação). A resolução exata pelo nome
    # acessível é a estratégia semântica de maior confiança. Não se coloca uma
    # correspondência aproximada de papel neste conjunto inicial de candidatos: o
    # Playwright escolheria um controle sem relação antes de o resolvedor chegar às
    # alternativas mais precisas de texto visível e atributos.
    candidates = [
        page.get_by_role(role_normalized, name=name, exact=True)
    ]
    # Camadas de tradução e renderização podem expor o mesmo controle semântico com um
    # nome acessível ligeiramente diferente. Mantém a correspondência exata primeiro e
    # depois permite a correspondência semântica por substring do Playwright como
    # alternativa genérica.
    candidates.append(
        page.get_by_role(role_normalized, name=name, exact=False)
    )
    return candidates




async def _visible_menu_item_candidates(page: Page, value: str) -> list[Locator]:
    """Resolve o host real e visível do item de menu do Angular Material.

    O Juice Shop renderiza as entradas de menu como hosts interativos, como <button
    mat-menu-item>, enquanto o rótulo visível e o ícone ficam aninhados dentro desse
    host. Resolve o próprio host para que o clique chegue ao tratador do item de menu do
    Angular Material.
    """
    wanted = _norm(value)
    if not wanted:
        return []

    candidates: list[Locator] = []

    panel_selector = (
        "[role='menu']:visible, "
        ".mat-mdc-menu-panel:visible, "
        ".mat-menu-panel:visible"
    )
    panels = page.locator(panel_selector)

    try:
        panel_count = await panels.count()
    except Exception:
        panel_count = 0

    # Prefere itens que pertencem à sobreposição de menu atualmente aberta. Evita
    # selecionar por engano um menu oculto ou obsoleto em outro ponto do DOM.
    panel_list = [panels.nth(i) for i in range(panel_count)]

    if panel_list:
        host_selector = (
            "button[mat-menu-item]:visible, "
            "a[mat-menu-item]:visible, "
            "[mat-menu-item][role='menuitem']:visible, "
            "[role='menuitem']:visible"
        )

        for panel in panel_list:
            try:
                items = panel.locator(host_selector)
                for index in range(await items.count()):
                    item = items.nth(index)

                    if not await item.is_visible():
                        continue

                    values = [
                        await item.inner_text(),
                        await item.get_attribute("aria-label"),
                        await item.get_attribute("title"),
                    ]

                    if any(
                        _semantic_text_match(wanted, actual)
                        for actual in values
                        if actual
                    ):
                        candidates.append(item)
            except Exception:
                continue

    # Alternativa para o curto intervalo em que a sobreposição do CDK ainda não expôs o
    # contêiner role=menu, mas o host do Angular Material já está visível. Continua
    # genérico e devolve apenas hosts mat-menu-item reais, e não nós aninhados de texto
    # ou ícone.
    if not candidates:
        hosts = page.locator(
            "button[mat-menu-item]:visible, "
            "a[mat-menu-item]:visible, "
            "[mat-menu-item][role='menuitem']:visible"
        )

        try:
            for index in range(await hosts.count()):
                item = hosts.nth(index)

                values = [
                    await item.inner_text(),
                    await item.get_attribute("aria-label"),
                    await item.get_attribute("title"),
                ]

                if any(
                    _semantic_text_match(wanted, actual)
                    for actual in values
                    if actual
                ):
                    candidates.append(item)
        except Exception:
            pass

    # Última alternativa semântica para implementações que expõem apenas role=menuitem.
    if not candidates:
        try:
            items = page.get_by_role("menuitem", name=value, exact=False)
            for index in range(await items.count()):
                item = items.nth(index)
                if not await item.is_visible():
                    continue

                host = item.locator(
                    "xpath=ancestor-or-self::*["
                    "self::button or self::a or "
                    "@mat-menu-item or @role='menuitem'"
                    "][1]"
                )

                if await host.count() and await host.first.is_visible():
                    candidates.append(host.first)
                else:
                    candidates.append(item)
        except Exception:
            pass

    return candidates

async def _angular_material_field(page: Page, label: str) -> Locator | None:
    wanted = _norm(label)
    if not wanted:
        return None

    fields = page.locator("mat-form-field")

    try:
        count = await fields.count()
    except Exception:
        return None

    for index in range(count):
        field = fields.nth(index)

        try:
            if not await field.is_visible():
                continue

            text = _norm(await field.inner_text())
            aria = _norm(await field.get_attribute("aria-label"))

            if wanted not in text and wanted not in aria:
                continue

            controls = field.locator(
                "input, textarea, select, mat-select, "
                "[contenteditable='true'], [role='combobox'], "
                "[role='textbox']"
            )

            control_count = await controls.count()
            for control_index in range(control_count):
                control = controls.nth(control_index)
                if await control.is_visible():
                    return control

        except Exception:
            continue

    return None


async def _associated_field(page: Page, label: str) -> Locator | None:
    wanted = _norm(label)
    if not wanted:
        return None

    # Native <label>.
    labels = page.locator("label")
    try:
        count = await labels.count()
    except Exception:
        count = 0

    for index in range(count):
        current = labels.nth(index)

        try:
            if not await current.is_visible():
                continue

            text = _norm(await current.inner_text())
            aria = _norm(await current.get_attribute("aria-label"))

            if wanted not in text and wanted not in aria:
                continue

            target_id = await current.get_attribute("for")
            if target_id:
                control = page.locator(f"#{target_id}")
                if await control.is_visible():
                    return control

            nested = current.locator(
                "input, textarea, select, mat-select, "
                "[contenteditable='true'], [role='combobox'], "
                "[role='textbox']"
            )
            nested_count = await nested.count()
            for nested_index in range(nested_count):
                control = nested.nth(nested_index)
                if await control.is_visible():
                    return control

        except Exception:
            continue

    # Formulários legados de perfil do Juice Shop expõem o campo semântico por
    # aria-label, mesmo quando a relação com o <label> visível não é exposta de forma
    # consistente pelo Playwright. Compara o rótulo semântico pedido com os metadados
    # acessíveis do controle antes de alternativas mais amplas.
    controls = page.locator("input, textarea, select, [role='textbox'], [role='combobox']")
    try:
        control_count = await controls.count()
    except Exception:
        control_count = 0

    for index in range(control_count):
        control = controls.nth(index)
        try:
            if not await control.is_visible():
                continue
            attrs = [
                await control.get_attribute("aria-label"),
                await control.get_attribute("placeholder"),
                await control.get_attribute("name"),
                await control.get_attribute("id"),
                await control.get_attribute("title"),
            ]
            if any(_semantic_text_match(wanted, attr) for attr in attrs if attr):
                return control
        except Exception:
            continue

    # Os campos do Angular Material podem expor o rótulo por um mat-label.
    labels = page.locator("mat-label")
    try:
        count = await labels.count()
    except Exception:
        count = 0

    for index in range(count):
        current = labels.nth(index)
        try:
            if not await current.is_visible():
                continue
            if wanted not in _norm(await current.inner_text()):
                continue

            parent = current.locator("xpath=ancestor::mat-form-field[1]")
            controls = parent.locator(
                "input, textarea, mat-select, "
                "[role='combobox'], [role='textbox']"
            )

            for control_index in range(await controls.count()):
                control = controls.nth(control_index)
                if await control.is_visible():
                    return control
        except Exception:
            continue

    return None


async def _semantic_control_candidates(page: Page, value: str) -> list[Locator]:
    """Alternativa genérica para controles do Angular Material ou nativos cujo nome
    acessível é gerado a partir de um rótulo ou ícone visível.
    """
    wanted = _norm(value)
    if not wanted:
        return []

    candidates: list[Locator] = []
    controls = page.locator(
        "input, textarea, select, mat-select, "
        "[role='textbox'], [role='combobox'], "
        "[role='radio'], [role='checkbox']"
    )

    try:
        count = await controls.count()
    except Exception:
        count = 0

    for index in range(count):
        control = controls.nth(index)
        try:
            if not await control.is_visible():
                continue

            attrs = [
                await control.get_attribute("aria-label"),
                await control.get_attribute("placeholder"),
                await control.get_attribute("title"),
                await control.get_attribute("name"),
                await control.get_attribute("id"),
            ]

            if any(
                _semantic_text_match(wanted, attr)
                for attr in attrs
                if attr
            ):
                candidates.append(control)
                continue

            parent = control.locator("xpath=ancestor::mat-form-field[1]")
            if await parent.count() and wanted in _norm(await parent.inner_text()):
                candidates.append(control)
                continue

            # Relação genérica de formulário legado ou nativo. Algumas páginas do Juice
            # Shop usam um <label> visível mais um input irmão dentro de um contêiner de
            # campo, em vez do mat-form-field do Angular Material.
            try:
                context_text = await control.evaluate(
                    """(el) => {
                        const labels = Array.from(document.querySelectorAll("label"));
                        const directLabel = el.id
                            ? labels.find(label => label.htmlFor === el.id)
                            : null;
                        const container = el.closest(
                            "form, .form-container, .profile-field, [class*='field'], [class*='form']"
                        );
                        return [
                            directLabel?.textContent || "",
                            container?.textContent || ""
                        ].join(" ");
                    }"""
                )
                if _semantic_text_match(wanted, context_text):
                    candidates.append(control)
                    continue
            except Exception:
                pass

            control_id = await control.get_attribute("id")
            if control_id:
                label = page.locator(f"label[for='{control_id}']")
                if await label.count() and await label.first.is_visible():
                    if wanted in _norm(await label.first.inner_text()):
                        candidates.append(control)
        except Exception:
            continue

    return candidates



async def _table_radio_by_header(page: Page, value: str) -> list[Locator]:
    """Resolve um radio sem nome a partir do cabeçalho de uma coluna da tabela."""
    wanted = _norm(value)
    if not wanted:
        return []

    candidates: list[Locator] = []
    tables = page.locator("table, mat-table")
    try:
        table_count = await tables.count()
    except Exception:
        return []

    for table_index in range(table_count):
        table = tables.nth(table_index)
        try:
            if not await table.is_visible():
                continue

            headers = table.locator("th, mat-header-cell")
            matched_column = None
            for header_index in range(await headers.count()):
                header = headers.nth(header_index)
                if (
                    await header.is_visible()
                    and _semantic_text_match(
                        wanted, _norm(await header.inner_text())
                    )
                ):
                    matched_column = header_index
                    break

            if matched_column is None:
                continue

            rows = table.locator("tbody tr, mat-row, [role='row']")
            for row_index in range(await rows.count()):
                row = rows.nth(row_index)
                if not await row.is_visible():
                    continue

                cells = row.locator("td, mat-cell, [role='cell']")
                if matched_column >= await cells.count():
                    continue

                cell = cells.nth(matched_column)
                radio = await first_visible([
                    cell.locator("mat-radio-button"),
                    cell.locator("[role='radio']"),
                ])
                if radio is not None:
                    candidates.append(radio)

            if candidates:
                break
        except Exception:
            continue

    return candidates

async def _visible_text_row(page: Page, value: str) -> list[Locator]:
    """Resolve linhas interativas parecidas com tabela pelo texto visível completo da linha."""
    wanted = _norm(value)
    if not wanted:
        return []

    candidates: list[Locator] = []
    for selector in ("mat-row", "tr", "[role='row']"):
        rows = page.locator(selector)
        try:
            count = await rows.count()
        except Exception:
            continue

        for index in range(count):
            row = rows.nth(index)
            try:
                if not await row.is_visible():
                    continue
                if _semantic_text_match(wanted, await row.inner_text()):
                    candidates.append(row)
                    continue

                # Algumas tabelas do Angular Material renderizam o valor semântico em
                # uma célula cujo texto normalizado difere do nome acessível exposto da
                # linha. Resolve primeiro a célula e depois sobe até a mesma linha
                # interativa.
                cells = row.locator("td, th, mat-cell, mat-header-cell, [role='cell'], [role='gridcell']")
                for cell_index in range(await cells.count()):
                    cell = cells.nth(cell_index)
                    if not await cell.is_visible():
                        continue
                    if _semantic_text_match(wanted, await cell.inner_text()):
                        candidates.append(row)
                        break
            except Exception:
                continue

    return candidates


async def _visible_text_control(page: Page, value: str) -> list[Locator]:
    """Resolve controles representados por texto visível, incluindo componentes radio e
    checkbox do Angular Material e botões de ícone.
    """
    wanted = _norm(value)
    if not wanted:
        return []

    candidates: list[Locator] = []

    for selector in (
        "mat-radio-button",
        "mat-checkbox",
        "label",
        "[role='radio']",
        "[role='checkbox']",
        "button",
        "a",
        "[role='button']",
        "[role='link']",
        "[mat-menu-item]",
        "mat-menu-item",
        "[role='menuitem']",
    ):
        nodes = page.locator(selector)
        try:
            count = await nodes.count()
        except Exception:
            continue

        for index in range(count):
            node = nodes.nth(index)
            try:
                if not await node.is_visible():
                    continue

                text = _norm(await node.inner_text())
                aria = _norm(await node.get_attribute("aria-label"))
                title = _norm(await node.get_attribute("title"))

                direct_match = (
                    _semantic_text_match(wanted, text)
                    or _semantic_text_match(wanted, aria)
                    or _semantic_text_match(wanted, title)
                )

                # As linhas de entrega do Angular Material expõem o nome da entrega em
                # um mat-cell irmão, enquanto o controle radio em si não tem nome.
                row_match = False
                if selector in ("mat-radio-button", "[role='radio']"):
                    # O XPath exige nomes de elemento ou predicados depois de
                    # ancestor::. Um seletor CSS como [role='row'] não é válido ali e
                    # desativa em silêncio a correspondência semântica de linhas. Mantém
                    # explícitas as três representações de linha aceitas.
                    ancestor_locators = (
                        "xpath=ancestor::mat-row[1]",
                        "xpath=ancestor::*[@role='row'][1]",
                        "xpath=ancestor::tr[1]",
                    )
                    for parent in (node.locator(selector) for selector in ancestor_locators):
                        if await parent.count():
                            row_match = _semantic_text_match(
                                wanted,
                                await parent.inner_text(),
                            )
                            if row_match:
                                break

                if direct_match or row_match:
                    candidates.append(node)
            except Exception:
                continue

    return candidates



async def _row_radio_by_text(page: Page, value: str) -> list[Locator]:
    """Resolve um radio pelo texto semântico da linha interativa da tabela."""
    wanted = _norm(value)
    if not wanted:
        return []

    candidates: list[Locator] = []
    for selector in ("mat-row", "tr", "[role='row']"):
        rows = page.locator(selector)
        try:
            count = await rows.count()
        except Exception:
            continue

        for index in range(count):
            row = rows.nth(index)
            try:
                if not await row.is_visible():
                    continue
                if not _semantic_text_match(wanted, await row.inner_text()):
                    continue

                radio = await first_visible([
                    row.locator("mat-radio-button"),
                    row.locator("[role='radio']"),
                    row.locator("input[type='radio']"),
                ])
                if radio is not None:
                    candidates.append(radio)
            except Exception:
                continue

        if candidates:
            break

    return candidates

async def _resolve_once(page: Page, target: dict) -> Locator | None:
    """Resolve um alvo de cenário no DOM real do Juice Shop.

    O resolvedor prefere de propósito locators semânticos do Playwright, mas tem
    alternativas genéricas para Angular Material, rótulos traduzidos, aria-labels,
    atributos title e controles cujo nome acessível difere um pouco do texto do cenário.

    É compartilhado por todos os cenários e não pode conter seletores específicos de
    cenário.
    """
    role = target.get("role")
    name = target.get("name")
    label = target.get("label")
    text = target.get("text")
    css = target.get("css")
    placeholder = target.get("placeholder")
    exact = bool(target.get("exact", True))

    candidates: list[Locator] = []

    # 1. Semantic ARIA role.
    role_normalized = str(role or "").casefold()
    menu_value = name or text
    if menu_value and role_normalized == "menuitem":
        candidates.extend(await _visible_menu_item_candidates(page, str(menu_value)))
    candidates.extend(_safe_role_candidate(page, role, name, exact))

    # Um alvo por rótulo é especialmente comum nos formulários nativos e legados do
    # Juice Shop. A busca do topo é exceção: o input visível dela fica dentro do
    # app-mat-search-bar personalizado e deve prevalecer sobre as heurísticas genéricas
    # de rótulo.
    if label and _norm(str(label)) == "search":
        candidates.extend([
            page.locator("#searchQuery input:visible"),
            page.locator("app-mat-search-bar input:visible"),
            page.locator("input[type='search']:visible"),
        ])

    if label:
        associated = await _associated_field(page, str(label))
        if associated is not None:
            candidates.insert(0, associated)

    # 2. Label-based controls.

    if label:
        if _norm(str(label)) == "search":
            candidates.extend([
                page.get_by_role("searchbox", name=label, exact=exact),
                page.get_by_role("textbox", name=label, exact=exact),
                page.locator("input[aria-label*='Search' i]:visible"),
                page.locator("input[placeholder*='Search' i]:visible"),
            ])
        candidates.append(page.get_by_label(label, exact=exact))
        if exact:
            candidates.append(page.get_by_label(label, exact=False))

    # 3. Placeholder.
    if placeholder:
        candidates.append(
            page.get_by_placeholder(placeholder, exact=exact)
        )
        if exact:
            candidates.append(
                page.get_by_placeholder(placeholder, exact=False)
            )

    # 4. Texto visível e controles semânticos de tabela. Alguns controles do Angular
    # Material não expõem o rótulo visível como nome acessível. Por exemplo, o radio de
    # endereço do checkout não tem nome, e o rótulo semântico dele vem do cabeçalho da
    # coluna da tabela. Resolve esses controles semanticamente antes de recorrer ao
    # texto genérico.
    if text or name:
        wanted_text = text or name
        role_normalized = str(role or "").casefold()

        # Radios sem nome do Angular Material podem expor a identidade semântica apenas
        # pelo texto da linha da tabela que os contém (por exemplo, um endereço, uma
        # forma de entrega ou o número de um cartão). Prefere o resolvedor semântico por
        # linha antes de recorrer à semântica do cabeçalho de coluna.
        if role_normalized == "radio":
            candidates.extend(
                await _row_radio_by_text(page, str(wanted_text))
            )
            candidates.extend(
                await _visible_text_control(page, str(wanted_text))
            )
            candidates.extend(
                await _table_radio_by_header(page, str(wanted_text))
            )
        elif role and role_normalized not in _VALID_ROLES:
            candidates.extend(
                await _table_radio_by_header(page, str(wanted_text))
            )

        # Os itens de menu do Angular Material podem expor um aria-label que difere de
        # propósito do texto visível traduzido. Por exemplo, o Juice Shop renderiza o
        # Login como aria-label="Go to login page" enquanto o item de menu visível diz
        # "Login". Quando o cenário pede explicitamente um menuitem pelo nome visível ao
        # usuário, resolve o controle renderizado pelo próprio texto como alternativa
        # semântica.
        if role_normalized == "menuitem" and name:
            candidates.extend(await _visible_menu_item_candidates(page, str(name)))

        # Para alvos só com texto, prefere um controle interativo de verdade a um <span>
        # aninhado. Os botões do Angular Material costumam expor o rótulo como um span
        # filho, e get_by_text() devolveria esse span.
        if not role_normalized:
            candidates.extend(
                await _visible_text_control(page, str(wanted_text)
                )
            )

        if role_normalized == "row":
            candidates.extend(
                await _visible_text_row(page, str(wanted_text))
            )

        # Um alvo só com texto pode descrever de propósito uma linha interativa da
        # tabela (por exemplo, um endereço). Resolve essa linha antes de get_by_text(),
        # porque get_by_text() costuma devolver o mat-cell ou span aninhado, e não a
        # linha que detém o tratador de seleção do Angular.
        if not role_normalized and text:
            candidates.extend(
                await _visible_text_row(page, str(wanted_text))
            )

        # Não usa locators de texto visível puro para alvos radio ou checkbox pedidos
        # explicitamente. Se o controle semântico ainda não foi renderizado,
        # get_by_text() pode resolver um botão sem relação, como "Add New Address", e o
        # clique navegaria para fora do checkout. O resolvedor tenta de novo, então é
        # mais seguro esperar pelo controle real.
        if role_normalized not in {"radio", "checkbox"}:
            candidates.append(page.get_by_text(wanted_text, exact=exact))
            if exact:
                candidates.append(page.get_by_text(wanted_text, exact=False))

    # 5. Alternativa genérica de controle semântico. É independente dos IDs de cenário e
    # complementa a busca principal por ARIA e rótulo. Para alvos radio ou checkbox, não
    # mistura texto genérico de botão ou link ao conjunto de candidatos. Algumas tabelas
    # do Juice Shop têm um botão visível "Add ..." cujo texto inclui a mesma palavra da
    # coluna de seleção (por exemplo, "Address"). Misturar esses controles pode fazer um
    # alvo radio resolver para o botão de navegação em vez do controle de seleção.
    control_role = str(role or "").lower()
    for value in (label, placeholder, name, text):
        if value:
            candidates.extend(
                await _semantic_control_candidates(page, str(value))
            )
            if control_role not in {"radio", "checkbox"}:
                candidates.extend(
                    await _visible_text_control(page, str(value))
                )

    # 5. Explicit CSS.
    if css:
        try:
            candidates.append(page.locator(css))
        except Exception:
            pass

    # 6. Alternativas semânticas comuns do Angular Material e nativas. Para alvos radio
    # ou checkbox explícitos, NUNCA adiciona botões ou links que apenas contenham o
    # mesmo texto. O checkout usa um radio cujo rótulo semântico é o cabeçalho de tabela
    # "Address", enquanto a página também tem um botão "Add New Address". Misturar esses
    # controles pode navegar para /#/address/create.
    if name and control_role not in {"radio", "checkbox"}:
        # Os itens de menu do Angular Material às vezes são renderizados como um botão
        # ou mat-menu-item sem um papel acessível confiável no curto intervalo após a
        # sobreposição abrir. Mantém a resolução de menuitem semântica e genérica para
        # qualquer framework.
        if control_role == "menuitem":
            candidates.extend([
                page.locator("mat-menu-item").filter(has_text=name),
                page.locator("[role='menuitem']").filter(has_text=name),
                page.locator("button").filter(has_text=name),
            ])

        # Botões e links costumam ter um rótulo visível, mas nenhum nome acessível
        # estável por causa de ícones aninhados.
        candidates.extend([
            page.locator("button").filter(has_text=name),
            page.locator("[role='button']").filter(has_text=name),
            page.locator("a").filter(has_text=name),
            page.locator("[role='link']").filter(has_text=name),
        ])

        # Valores de atributo podem conter aspas ou caracteres significativos em CSS.
        # Evita interpolar o texto do cenário em seletores CSS brutos; a varredura
        # genérica de atributos mais abaixo resolve aria-label e title com segurança.
        # Aqui se preferem os locators semânticos do Playwright. A correspondência de
        # atributos é tratada de propósito pela varredura do DOM abaixo, para que um
        # texto de alvo malformado não gere "Unexpected token while parsing css
        # selector".
        candidates.extend([
            page.get_by_title(name, exact=exact),
        ])
        if exact:
            candidates.append(page.get_by_title(name, exact=False))

    if label:
        angular = await _angular_material_field(page, label)
        if angular is not None:
            candidates.append(angular)

        associated = await _associated_field(page, label)
        if associated is not None:
            candidates.append(associated)

    # 6b. Alternativa semântica de atributos, sem diferenciar maiúsculas e minúsculas,
    # para controles cujo nome acessível difere apenas por caixa ou pontuação, ou é
    # exposto por aria-label ou title em vez do texto interno. É especialmente
    # importante para botões de apenas ícone do Angular Material, como "Print order
    # confirmation".
    if role and name:
        role_tag_map = {
            "button": "button,[role='button']",
            "link": "a,[role='link']",
            "menuitem": "mat-menu-item,[role='menuitem'],button",
            "radio": "mat-radio-button,[role='radio']",
            "checkbox": "mat-checkbox,[role='checkbox']",
        }
        selector = role_tag_map.get(str(role).casefold())
        if selector:
            nodes = page.locator(selector)
            try:
                for index in range(await nodes.count()):
                    node = nodes.nth(index)
                    if not await node.is_visible():
                        continue
                    attrs = [
                        await node.get_attribute("aria-label"),
                        await node.get_attribute("title"),
                        await node.get_attribute("name"),
                    ]
                    if any(
                        _semantic_text_match(str(name), attr)
                        for attr in attrs
                        if attr
                    ):
                        candidates.append(node)
            except Exception:
                pass

    # 7. Alternativas genéricas de atributos do DOM para controles legados ou do
    # Angular. Esses atributos são metadados semânticos estáveis, e não seletores
    # específicos de cenário. Telas legadas do Juice Shop podem expor inputs nativos por
    # id/name enquanto a relação com o rótulo não é reconhecida pelo get_by_label() do
    # Playwright.
    for value in (name, label, text, placeholder):
        if not value:
            continue
        wanted = _norm(str(value))
        if not wanted:
            continue

        # Atributos semânticos exatos primeiro. É genérico e derivado do alvo do
        # cenário, e não de algum ID de cenário.
        for attr in ("name", "id", "formcontrolname"):
            try:
                candidates.append(
                    page.locator(
                        f"input[{attr}='{str(value)}'], "
                        f"textarea[{attr}='{str(value)}'], "
                        f"select[{attr}='{str(value)}']"
                    )
                )
            except Exception:
                pass

        nodes = page.locator(
            "input, textarea, select, mat-select, "
            "[role='textbox'], [role='combobox']"
        )
        try:
            count = await nodes.count()
        except Exception:
            count = 0

        for index in range(count):
            node = nodes.nth(index)
            try:
                if not await node.is_visible():
                    continue

                attrs = [
                    await node.get_attribute("id"),
                    await node.get_attribute("name"),
                    await node.get_attribute("formcontrolname"),
                    await node.get_attribute("aria-label"),
                    await node.get_attribute("placeholder"),
                    await node.get_attribute("title"),
                ]
                if any(_semantic_text_match(wanted, attr) for attr in attrs if attr):
                    candidates.append(node)
                    break
            except Exception:
                continue

    # Algumas telas do Juice Shop expõem inputs nativos com id/name, mas sem um rótulo
    # acessível que o Playwright consiga resolver diretamente.
    for value in (name, label, text, placeholder):
        if not value:
            continue
        wanted = _norm(str(value))
        if not wanted:
            continue

        nodes = page.locator("input, textarea, select, mat-select, [role='textbox'], [role='combobox']")
        try:
            count = await nodes.count()
        except Exception:
            continue

        for index in range(count):
            node = nodes.nth(index)
            try:
                if not await node.is_visible():
                    continue

                attrs = [
                    await node.get_attribute("id"),
                    await node.get_attribute("name"),
                    await node.get_attribute("formcontrolname"),
                    await node.get_attribute("aria-label"),
                    await node.get_attribute("placeholder"),
                    await node.get_attribute("title"),
                ]
                if any(_semantic_text_match(wanted, attr) for attr in attrs if attr):
                    candidates.append(node)
                    break
            except Exception:
                continue

    # 8. Alternativa de formulário nativo usando a relação entre rótulo e controle.
    # Trabalha de propósito a partir do texto do alvo, e não de IDs de cenário, e também
    # cobre páginas legadas em que o get_by_label() do Playwright não infere a
    # associação de forma confiável.
    for value in (label, name, text):
        if not value:
            continue
        wanted = _norm(str(value))
        if not wanted:
            continue

        inputs = page.locator("input, textarea, select")
        try:
            count = await inputs.count()
        except Exception:
            count = 0

        for index in range(count):
            control = inputs.nth(index)
            try:
                if not await control.is_visible():
                    continue

                control_id = await control.get_attribute("id")
                control_name = await control.get_attribute("name")
                placeholder_value = await control.get_attribute("placeholder")

                # Atributos semânticos têm prioridade.
                if any(
                    _semantic_text_match(wanted, candidate)
                    for candidate in (control_id, control_name, placeholder_value)
                    if candidate
                ):
                    candidates.append(control)
                    continue

                # Relação explícita label[for] -> controle.
                if control_id:
                    linked_label = page.locator(
                        f"label[for='{control_id}']"
                    )
                    if await linked_label.count():
                        label_text = _norm(
                            await linked_label.first.inner_text()
                        )
                        if _semantic_text_match(wanted, label_text):
                            candidates.append(control)
                            continue

                # Relação de rótulo irmão ou ancestral, usada por formulários legados.
                parent = control.locator(
                    "xpath=ancestor::*[self::form or contains(@class, 'field')][1]"
                )
                if await parent.count():
                    parent_text = _norm(await parent.inner_text())
                    if _semantic_text_match(wanted, parent_text):
                        candidates.append(control)
                        continue
            except Exception:
                continue

    # 8. Última alternativa genérica de associação no DOM. Alguns formulários legados do
    # Juice Shop expõem um input nativo real cuja relação com o rótulo está presente no
    # DOM, mas não é exposta de forma consistente pelo mecanismo de nome acessível do
    # Playwright. Resolve a partir do contexto do DOM renderizado, sem codificar nenhum
    # ID de cenário nem rota de página.
    for value in (label, name, text):
        if not value:
            continue
        wanted = _norm(str(value))
        if not wanted:
            continue

        # Alternativa direta por id/name semântico. Continua genérico: um alvo
        # "Username" pode resolver um input com id/name "username".
        for candidate in (str(value), wanted.replace(" ", "-")):
            try:
                for selector in (
                    f"input[id='{candidate}'], textarea[id='{candidate}'], select[id='{candidate}']",
                    f"input[name='{candidate}'], textarea[name='{candidate}'], select[name='{candidate}']",
                ):
                    nodes = page.locator(selector)
                    for index in range(await nodes.count()):
                        node = nodes.nth(index)
                        if await node.is_visible():
                            candidates.append(node)
            except Exception:
                continue

        # Alternativa de associação no nível do DOM. Trata label[for], labels aninhados
        # e contêineres de formulário legados, sempre derivando a correspondência do
        # alvo da ação fornecido pelo cenário.
        try:
            selectors = await page.locator(
                "input:not([type='hidden']), textarea, select"
            ).evaluate_all(
                """(controls, wanted) => controls.map((el) => {
                    const visible = !!(
                        el.offsetWidth || el.offsetHeight || el.getClientRects().length
                    );
                    if (!visible) return null;

                    const own = [
                        el.id,
                        el.name,
                        el.getAttribute('aria-label'),
                        el.getAttribute('placeholder'),
                        el.getAttribute('title')
                    ].filter(Boolean).join(' ');

                    const labels = Array.from(document.querySelectorAll('label'))
                        .filter(label => label.htmlFor === el.id || label.contains(el))
                        .map(label => label.textContent || '')
                        .join(' ');

                    const container = el.closest(
                        'form, .profile-field, .field, [class*="field"], [class*="form"]'
                    );

                    const context = [
                        own,
                        labels,
                        container ? container.textContent || '' : ''
                    ].join(' ').toLowerCase();

                    const tokens = wanted.split(/\\s+/).filter(Boolean);
                    if (!tokens.length || !tokens.every(token => context.includes(token))) {
                        return null;
                    }

                    if (el.id) {
                        return '#' + CSS.escape(el.id);
                    }

                    if (el.name) {
                        return el.tagName.toLowerCase() +
                            '[name="' + CSS.escape(el.name) + '"]';
                    }

                    return null;
                }).filter(Boolean)""",
                wanted,
            )

            for selector in selectors:
                try:
                    node = page.locator(str(selector)).first
                    if await node.is_visible():
                        candidates.append(node)
                except Exception:
                    continue
        except Exception:
            pass

    # 8. Alternativas por atributos para controles gerados pelo Angular.

    # has_text() inspeciona descendentes, e não valores de atributo, então aria-label e
    # title precisam ser verificados explicitamente.
    for value in (name, label, text):
        if not value:
            continue
        wanted = _norm(str(value))
        if not wanted:
            continue

        for selector, attr_name in (
            ("[aria-label]", "aria-label"),
            ("[title]", "title"),
        ):
            nodes = page.locator(selector)
            try:
                count = await nodes.count()
            except Exception:
                continue

            for index in range(count):
                node = nodes.nth(index)
                try:
                    if not await node.is_visible():
                        continue
                    attr = await node.get_attribute(attr_name)
                    normalized_attr = _norm(attr)
                    if _semantic_text_match(wanted, normalized_attr):
                        candidates.append(node)
                except Exception:
                    continue

    # 9. Controles do Angular Material só com ícone. O Juice Shop usa de propósito
    # elementos mat-icon-button cujo nome acessível pode estar vazio, porque a ação
    # visível é representada apenas por um ícone do Font Awesome (mais, menos, lixeira
    # etc.). O cenário continua nomeando a ação do usuário de forma semântica. Mapeia
    # essa intenção para os metadados do ícone, em vez de codificar um seletor de página
    # ou de cenário.
    if role and role.lower() in {"button", "link"} and name:
        wanted = _norm(str(name))
        icon_patterns: list[tuple[tuple[str, ...], str]] = [
            (("print", "printer", "printing"),
             "fa-print, print, printer"),
            (("increase", "increment", "plus", "add"),
             "fa-plus-square, fa-plus, fa-circle-plus, mat-icon"),
            (("decrease", "decrement", "minus", "subtract"),
             "fa-minus-square, fa-minus, fa-circle-minus, mat-icon"),
            (("remove", "delete", "trash", "discard"),
             "fa-trash-alt, fa-trash, fa-trash-can, delete, trash"),
        ]

        for keywords, icon_selector in icon_patterns:
            if not any(keyword in wanted for keyword in keywords):
                continue

            icon_nodes = page.locator(
                "button, a, [role='button'], [role='link']"
            )
            try:
                count = await icon_nodes.count()
            except Exception:
                count = 0

            for index in range(count):
                node = icon_nodes.nth(index)
                try:
                    if not await node.is_visible():
                        continue
                    html = (await node.inner_html()).casefold()
                    classes = (await node.get_attribute("class") or "").casefold()
                    aria = _norm(await node.get_attribute("aria-label"))
                    title = _norm(await node.get_attribute("title"))
                    icon_blob = " ".join((html, classes, aria, title))
                    if any(token in icon_blob for token in icon_selector.split(", ")):
                        candidates.append(node)
                except Exception:
                    continue

            break

    # 10. Controles radio sem nome acessível. O Angular Material renderiza o próprio
    # radio sem nome acessível em várias tabelas do Juice Shop. Associa-o ao texto
    # semântico da linha que o contém, para que alvos como "Address", "Standard" ou o
    # sufixo de um cartão continuem genéricos e não dependam da posição na tabela.
    if role and role.lower() == "radio" and name:
        wanted = _norm(str(name))
        radio_nodes = page.locator("mat-radio-button, [role='radio']")
        try:
            count = await radio_nodes.count()
        except Exception:
            count = 0

        for index in range(count):
            radio = radio_nodes.nth(index)
            try:
                if not await radio.is_visible():
                    continue

                own = " ".join(filter(None, [
                    await radio.get_attribute("aria-label"),
                    await radio.get_attribute("title"),
                ]))
                if _semantic_text_match(wanted, _norm(own)):
                    candidates.append(radio)
                    continue

                row = radio.locator(
                    "xpath=ancestor::*[self::mat-row or self::tr or @role='row'][1]"
                )
                if await row.count():
                    row_text = _norm(await row.first.inner_text())
                    if _semantic_text_match(wanted, row_text):
                        candidates.append(radio)
                        continue

                    cells = row.first.locator(
                        "td, mat-cell, [role='cell'], [role='gridcell']"
                    )
                    for cell_index in range(await cells.count()):
                        cell = cells.nth(cell_index)
                        if await cell.is_visible() and _semantic_text_match(
                            wanted, await cell.inner_text()
                        ):
                            candidates.append(radio)
                            break
            except Exception:
                continue

    # As tabelas do Angular Material podem expor radios sem nome cujo significado
    # semântico vem do cabeçalho da coluna, e não do próprio radio. Resolve primeiro a
    # coluna pedida e depois seleciona um radio da primeira linha de dados visível nessa
    # mesma coluna. É genérico para endereço, entrega, pagamento e qualquer seleção
    # futura apoiada em tabela.
    if role and role.lower() == "radio" and name and not candidates:
        wanted = _norm(str(name))
        tables = page.locator("table, mat-table")
        try:
            table_count = await tables.count()
        except Exception:
            table_count = 0

        for table_index in range(table_count):
            table = tables.nth(table_index)
            try:
                if not await table.is_visible():
                    continue

                headers = table.locator("th, mat-header-cell")
                header_count = await headers.count()
                matched_column = None

                for header_index in range(header_count):
                    header = headers.nth(header_index)
                    if not await header.is_visible():
                        continue
                    if _semantic_text_match(wanted, _norm(await header.inner_text())):
                        matched_column = header_index
                        break

                if matched_column is None:
                    continue

                rows = table.locator("tbody tr, mat-row, [role='row']")
                row_count = await rows.count()
                for row_index in range(row_count):
                    row = rows.nth(row_index)
                    if not await row.is_visible():
                        continue

                    cells = row.locator("td, mat-cell, [role='cell']")
                    cell_count = await cells.count()
                    if matched_column >= cell_count:
                        continue

                    cell = cells.nth(matched_column)
                    radios = cell.locator("mat-radio-button, [role='radio']")
                    radio = await first_visible([radios])
                    if radio is not None:
                        candidates.append(radio)
                        break

                if candidates:
                    break
            except Exception:
                continue

        # Não recorre a um radio visível qualquer só porque existe um cabeçalho
        # correspondente. A tabela de endereços pode ser renderizada antes de as linhas
        # de dados estarem disponíveis, e outro radio em qualquer ponto da página não
        # prova que o controle semântico pedido existe. Essa distinção é importante para
        # as pré-condições do checkout: resolver um radio "Address" fantasma faria a
        # preparação parecer válida e deixaria o cenário seguir até o Checkout
        # redirecionar para /#/address/create.

    result = await first_visible(candidates)
    if result is not None:
        return result

    # Última tentativa para formulários nativos legados cujos atributos do DOM são
    # normalizados de forma diferente da redação do cenário (por exemplo, Username ->
    # username).
    values = [label, name, text]
    for value in values:
        if not value:
            continue
        wanted = _norm(str(value))
        if not wanted:
            continue
        try:
            controls = page.locator("input, textarea, select")
            for index in range(await controls.count()):
                control = controls.nth(index)
                if not await control.is_visible():
                    continue
                attrs = [
                    await control.get_attribute("id"),
                    await control.get_attribute("name"),
                    await control.get_attribute("aria-label"),
                    await control.get_attribute("placeholder"),
                ]
                if any(_semantic_text_match(wanted, attr) for attr in attrs if attr):
                    return control
        except Exception:
            continue

    return None


async def resolve(page: Page, target: dict) -> Locator | None:
    """Resolve um alvo com novas tentativas curtas, sempre sobre um DOM atual.

    A diferença importante em relação à implementação anterior é que cada nova tentativa
    reconstrói o conjunto de candidatos semânticos. O Angular pode substituir controles
    após a navegação, o carregamento de dados ou a detecção de mudanças; manter a lista
    original de Locators pode, portanto, continuar procurando em uma representação
    obsoleta do DOM.
    """
    # Visões da SPA/Angular apoiadas em dados podem ficar semanticamente disponíveis
    # depois que a rota já mudou. Mantém limitado o orçamento de novas tentativas, mas
    # dá à interface tempo suficiente para hidratar antes de declarar um locator
    # indisponível.
    attempts = 16
    for attempt in range(attempts):
        result = await _resolve_once(page, target)
        if result is not None:
            return result
        if attempt < attempts - 1:
            await page.wait_for_timeout(150)

    return None
