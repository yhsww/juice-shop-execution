from __future__ import annotations

import json
import uuid

from infrastructure.browser.interactions import click, fill, select_option
from infrastructure.browser.locator import resolve
from config.settings import settings



def _normalize_text(value: object) -> str:
    """Normaliza o texto visível da interface para as verificações de pré-condição."""
    return " ".join(str(value or "").split()).strip()


def scenario_email(scenario: dict) -> str:
    """Devolve um e-mail único para esta execução do cenário.

    O dado de execução é de propósito restrito ao objeto do cenário, de modo que um
    cenário nunca reaproveita a conta criada por outro cenário ou por uma execução
    anterior. Isso mantém isolados os testes que dependem de autenticação, sem embutir
    comportamento específico de cenário.
    """
    runtime = scenario.setdefault("_runtime_data", {})
    return runtime.setdefault(
        "scenario_email",
        f"cen-{scenario['id'].lower()}-{uuid.uuid4().hex[:10]}@example.com",
    )


def scenario_password(scenario: dict) -> str:
    return "Teste@12345"


def _auth_mode(scenario: dict) -> str:
    """Estado de acesso explícito: 'none', 'customer', 'admin' ou '' (heurística legada)."""
    return str(scenario.get("auth", "")).strip().casefold()


def needs_authentication(scenario: dict) -> bool:
    mode = _auth_mode(scenario)
    if mode == "none":
        return False
    if mode in {"customer", "admin"}:
        return True
    domain = str(scenario.get("domain", "")).upper()
    precondition = str(scenario.get("precondition", "")).casefold()
    actions = scenario.get("actions", []) or []
    first_route = str(actions[0].get("route", "")).casefold() if actions else ""
    return (
        "autenticad" in precondition
        or domain in {"PER", "CHK"}
        or first_route.startswith(("/#/profile", "/#/privacy-security", "/#/address/", "/#/saved-payment-methods", "/#/order-history", "/#/order-completion", "/#/payment/", "/#/delivery-method"))
    )


async def _register_user(page, email: str, password: str) -> bool:
    await page.goto(f"{settings.base_url}/#/register", wait_until="domcontentloaded")

    fields = [
        ({"label": "Email address", "exact": False}, email),
        ({"label": "Password", "exact": False}, password),
        ({"label": "Repeat Password", "exact": False}, password),
        ({"label": "Answer", "exact": False}, "a"),
    ]
    for target, value in fields:
        locator = await resolve(page, target)
        if locator is None:
            return False
        await fill(locator, value)

    question = await resolve(page, {"label": "Security Question", "exact": False})
    if question is None:
        return False
    await select_option(question, "Your favorite book?")

    register = await resolve(
        page,
        {"role": "button", "name": "Register", "exact": False},
    )
    if register is None:
        return False

    await click(register)
    deadline = __import__("time").monotonic() + settings.action_timeout_ms / 1000

    while __import__("time").monotonic() < deadline:
        if "/#/login" in page.url:
            return True
        await page.wait_for_timeout(100)

    return "/#/login" in page.url


async def _login(page, email: str, password: str) -> bool:
    """Autentica pelo fluxo real de login do Juice Shop.

    A autenticação é validada pela resposta do login e pelo estado da sessão, e não por
    navegar até uma página de perfil específica nem por exigir um locator de perfil.
    Isso mantém a pré-condição independente de mudanças de interface em páginas
    específicas.

    O Juice Shop é uma SPA em Angular apoiada por endpoints REST. O fluxo de login
    documentado usa /#/login e o backend expõe /rest/user/login e /rest/user/whoami. O
    último é útil como sinal de sessão protegida, mas a própria resposta do login é o
    critério principal de sucesso aqui, porque o estado de Authorization da aplicação no
    navegador é gerenciado pelo frontend.
    """
    try:
        await page.goto(
            f"{settings.base_url}/#/login",
            wait_until="domcontentloaded",
            timeout=settings.navigation_timeout_ms,
        )

        email_field = await resolve(
            page, {"label": "Email", "exact": False}
        )
        password_field = await resolve(
            page, {"label": "Password", "exact": False}
        )
        login = await resolve(
            page,
            {"role": "button", "name": "Login", "exact": False},
        )

        if email_field is None or password_field is None or login is None:
            return False

        await fill(email_field, email)
        await fill(password_field, password)

        # A requisição de login é a fronteira autoritativa de autenticação entre a
        # interface e o backend. Não se deve inferir autenticação apenas por uma mudança
        # de URL.
        try:
            async with page.expect_response(
                lambda response: (
                    response.request.method == "POST"
                    and "/rest/user/login" in response.url
                ),
                timeout=settings.action_timeout_ms,
            ) as response_info:
                await click(login)

            response = await response_info.value

            if not response.ok:
                return False

            try:
                payload = await response.json()
            except Exception:
                payload = {}

            # As respostas atuais de login do Juice Shop trazem informações de
            # autenticação e token. Aceita tanto a representação aninhada atual quanto
            # um campo de token simples, para que a pré-condição tolere versões
            # diferentes.
            authentication = (
                payload.get("authentication")
                if isinstance(payload, dict)
                else None
            )
            token = None

            if isinstance(authentication, dict):
                token = authentication.get("token")

            if token is None and isinstance(payload, dict):
                token = payload.get("token")

            if not token:
                return False

        except Exception:
            # Se o observador de respostas perdeu a requisição porque o navegador ou a
            # aplicação local a concluiu antes de ele ser anexado, não se declara a
            # autenticação como bem-sucedida em silêncio. Dá à SPA um curto período de
            # estabilização e verifica o estado autenticado dela.
            await page.wait_for_timeout(250)

            if "/#/login" in page.url:
                return False

            token = await page.evaluate(
                """() => {
                    try {
                        return localStorage.getItem('token') || null;
                    } catch (_) {
                        return null;
                    }
                }"""
            )

            if not token:
                return False

        # Dá ao Angular a chance de terminar de atualizar a sessão autenticada.
        await page.wait_for_timeout(150)

        # /rest/user/whoami é um endpoint autenticado do Juice Shop e serve como
        # verificação secundária de consistência. De propósito, não se exige que a
        # resposta dele seja lida por page.request, porque a aplicação Angular pode
        # adicionar o cabeçalho Authorization por meio de um interceptor. Em vez disso,
        # verifica-se se o navegador tem o token que o frontend guarda após um login
        # bem-sucedido.
        browser_token = await page.evaluate(
            """() => {
                try {
                    return localStorage.getItem('token') || null;
                } catch (_) {
                    return null;
                }
            }"""
        )

        session_token = browser_token or token
        if not session_token:
            return False

        # A SPA em Angular autentica com o bearer token, enquanto a rota legada /profile
        # autentica por req.cookies.token. Faz a ponte entre as duas representações de
        # forma genérica após todo login bem-sucedido, para que os cenários que dependem
        # do perfil não fiquem presos a um momento específico da navegação.
        try:
            await page.context.add_cookies([{
                "name": "token",
                "value": str(session_token),
                "url": settings.base_url,
                "path": "/",
            }])
        except Exception:
            pass

        # Aquece a API protegida com o mesmo token. Nas versões do Juice Shop que mantêm
        # um registro de tokens autenticados em memória, isso dá ao servidor a chance de
        # sincronizar o JWT antes de uma rota legada ser requisitada. A autenticação
        # continua bem-sucedida se o próprio endpoint estiver temporariamente
        # indisponível.
        for _ in range(8):
            try:
                response = await page.request.get(
                    f"{settings.base_url}/rest/user/whoami",
                    headers={"Authorization": f"Bearer {session_token}"},
                    timeout=1000,
                )
                if response.ok:
                    break
            except Exception:
                pass
            await page.wait_for_timeout(100)

        return True

    except Exception:
        return False

async def ensure_user(page, email: str, password: str) -> bool:
    if await _login(page, email, password):
        return True

    registered = await _register_user(page, email, password)
    if not registered:
        return False

    return await _login(page, email, password)


async def _clear_session(page) -> None:
    """Descarta qualquer sessão deixada por um cenário anterior (contexto de navegador
    compartilhado e único).
    """
    await page.context.clear_cookies()
    # Limpar os cookies também traz de volta o banner de boas-vindas e o aviso de
    # cookies, que cobrem os formulários de login e cadastro. Mantém a interface no
    # mesmo estado, com tudo dispensado e em inglês, em que o restante da suíte executa.
    await page.context.add_cookies([
        {"name": name, "value": value, "url": settings.base_url}
        for name, value in (
            ("welcomebanner_status", "dismiss"),
            ("cookieconsent_status", "dismiss"),
            ("language", "en"),
        )
    ])
    await page.goto(f"{settings.base_url}/#/", wait_until="domcontentloaded")
    await page.evaluate("() => { localStorage.clear(); sessionStorage.clear(); }")
    await page.reload(wait_until="domcontentloaded")


async def ensure_authentication(page, scenario: dict) -> bool:
    mode = _auth_mode(scenario)
    if mode == "none":
        await _clear_session(page)
        return True
    if not needs_authentication(scenario):
        return True
    if mode == "customer":
        # Garante uma sessão sem perfil de administrador, mesmo dentro do domínio ADM.
        await _clear_session(page)

    if mode == "admin" or (
        mode != "customer" and str(scenario.get("domain", "")).upper() == "ADM"
    ):
        return await _login(
            page,
            settings.admin_email,
            settings.admin_password,
        )

    actions_text = json.dumps(scenario.get("actions", []), ensure_ascii=False)
    if (
        str(scenario.get("domain", "")).upper() == "IDT"
        and "${SCENARIO_EMAIL}" not in actions_text
    ):
        runtime = scenario.setdefault("_runtime_data", {})
        runtime.setdefault(
            "auth_email",
            f"cen-{scenario['id'].lower()}-{uuid.uuid4().hex[:10]}@example.com",
        )
        return await ensure_user(
            page,
            runtime["auth_email"],
            scenario_password(scenario),
        )

    return await ensure_user(
        page,
        scenario_email(scenario),
        scenario_password(scenario),
    )


async def ensure_base_user(page) -> bool:
    return await ensure_user(
        page,
        settings.user_email,
        settings.user_password,
    )



async def _ensure_card_via_api(page) -> bool:
    """Garante que exista um cartão de teste reutilizável, sem exercitar a interface de
    cadastro de cartão.
    """
    headers = await _auth_headers(page)
    payload = {
        "fullName": "Cliente Teste",
        "cardNum": 4000000000000002,
        "expMonth": 12,
        "expYear": 2090,
    }
    try:
        result = await page.evaluate(
            """async ({ url, payload, headers }) => {
                const request = async (options) => {
                    const controller = new AbortController();
                    const timer = setTimeout(() => controller.abort(), 5000);
                    try {
                        return await fetch(url, {
                            credentials: "include",
                            ...options,
                            signal: controller.signal
                        });
                    } finally {
                        clearTimeout(timer);
                    }
                };

                try {
                    const getResponse = await request({
                        method: "GET",
                        headers
                    });

                    if (getResponse.ok) {
                        const body = await getResponse.json();
                        const cards = body && Array.isArray(body.data) ? body.data : [];
                        if (cards.some(card => String(card.cardNum).endsWith("0002"))) {
                            return { ok: true };
                        }
                    }

                    const postResponse = await request({
                        method: "POST",
                        headers: {
                            ...headers,
                            "Content-Type": "application/json"
                        },
                        body: JSON.stringify(payload)
                    });
                    return { ok: postResponse.ok };
                } catch (_) {
                    return { ok: false };
                }
            }""",
            {
                "url": f"{settings.base_url}/api/Cards/",
                "payload": payload,
                "headers": headers,
            },
        )
        return bool(result and result.get("ok"))
    except Exception:
        return False


async def _auth_headers(page) -> dict:
    token = await page.evaluate(
        """() => localStorage.getItem('token') || null"""
    )
    headers = {}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    email = await page.evaluate(
        """() => localStorage.getItem('email') || null"""
    )
    if email:
        headers["X-User-Email"] = str(email)
    return headers


async def _ensure_address_via_api(
    page,
    required_street: str | None = None,
) -> bool:
    """Garante que exista um endereço persistido para o usuário de teste autenticado.

    A interface de checkout lê os endereços de GET /api/Addresss. A API oficial do Juice
    Shop cria um endereço com POST /api/Addresss e devolve o registro criado com HTTP
    201. Por isso esta preparação só informa sucesso depois de verificar que esse mesmo
    registro persistido pode ser lido de volta pela mesma sessão autenticada do
    navegador.
    """
    headers = await _auth_headers(page)
    street = str(required_street or "Rua Teste, 100").strip()
    payload = {
        "fullName": "Cliente Teste",
        "mobileNum": 8599999999,
        "zipCode": "60000000",
        "streetAddress": street,
        "city": "Fortaleza",
        "state": "CE",
        "country": "Brazil",
    }

    try:
        result = await page.evaluate(
            """async ({ url, payload, headers }) => {
                const request = async (options) => {
                    const controller = new AbortController();
                    const timer = setTimeout(() => controller.abort(), 5000);
                    try {
                        return await fetch(url, {
                            credentials: "include",
                            ...options,
                            signal: controller.signal
                        });
                    } finally {
                        clearTimeout(timer);
                    }
                };

                const readAddresses = async () => {
                    const response = await request({
                        method: "GET",
                        headers
                    });
                    if (!response.ok) {
                        return {
                            ok: false,
                            status: response.status,
                            addresses: []
                        };
                    }

                    let body = null;
                    try {
                        body = await response.json();
                    } catch (_) {}

                    return {
                        ok: true,
                        status: response.status,
                        addresses:
                            body && Array.isArray(body.data)
                                ? body.data
                                : []
                    };
                };

                try {
                    // Reaproveita um endereço já persistido. A pré-condição do checkout
                    // é satisfeita pela existência de pelo menos um endereço
                    // pertencente ao usuário autenticado.
                    const existing = await readAddresses();
                    if (existing.ok && existing.addresses.length > 0) {
                        const normalizedStreet = String(payload.streetAddress || "")
                            .trim()
                            .toLowerCase();

                        const matching = existing.addresses.find(address =>
                            address &&
                            String(address.streetAddress || "")
                                .trim()
                                .toLowerCase() === normalizedStreet
                        );

                        if (matching) {
                            return {
                                ok: true,
                                reused: true,
                                id: matching.id
                            };
                        }
                    }

                    const postResponse = await request({
                        method: "POST",
                        headers: {
                            ...headers,
                            "Content-Type": "application/json"
                        },
                        body: JSON.stringify(payload)
                    });

                    let postBody = null;
                    try {
                        postBody = await postResponse.json();
                    } catch (_) {}

                    // A API de endereços do Juice Shop cria o registro com 201. Uma
                    // resposta 2xx genérica não é evidência suficiente de que o
                    // endereço está disponível para o componente de checkout.
                    if (postResponse.status !== 201) {
                        return {
                            ok: false,
                            status: postResponse.status,
                            body: postBody
                        };
                    }

                    const created =
                        postBody &&
                        postBody.data &&
                        postBody.data.id != null
                            ? postBody.data
                            : null;

                    if (!created) {
                        return {
                            ok: false,
                            status: postResponse.status,
                            body: postBody,
                            error: "A API não retornou o id do endereço criado."
                        };
                    }

                    const createdId = String(created.id);
                    const deadline = Date.now() + 4000;

                    while (Date.now() < deadline) {
                        const verification = await readAddresses();

                        if (verification.ok) {
                            const persisted = verification.addresses.some(
                                address =>
                                    address &&
                                    address.id != null &&
                                    String(address.id) === createdId
                            );

                            if (persisted) {
                                return {
                                    ok: true,
                                    created: true,
                                    id: created.id
                                };
                            }
                        }

                        await new Promise(resolve => setTimeout(resolve, 150));
                    }

                    return {
                        ok: false,
                        status: postResponse.status,
                        body: postBody,
                        error:
                            "O endereço foi aceito pelo POST, mas o mesmo id " +
                            "não apareceu no GET /api/Addresss."
                    };
                } catch (error) {
                    return {
                        ok: false,
                        error: String(error && error.message || error)
                    };
                }
            }""",
            {
                "url": f"{settings.base_url}/api/Addresss/",
                "payload": payload,
                "headers": headers,
            },
        )

        return bool(result and result.get("ok"))
    except Exception:
        return False

async def _add_address_if_needed(
    page,
    required_street: str | None = None,
) -> bool:
    """Garante que exista um endereço persistido para o usuário autenticado atual.

    Este auxiliar prepara apenas a pré-condição de DADOS. De propósito, não exige que o
    radio ou a tabela do checkout estejam renderizados aqui, porque cenários como o
    CHK-03 testam eles mesmos a interface de seleção de endereço. Exigir um radio
    durante a preparação fazia a pré-condição depender de um estado específico de
    renderização do checkout em Angular e podia deixar a SPA em /#/address/create.
    """
    # 1) Prefere a API REST autenticada. Um endereço persistido é a pré-condição de
    # fato; a renderização e a seleção são tratadas depois por ensure_address().
    street = str(required_street or "Rua Teste, 100").strip()

    if await _ensure_address_via_api(page, required_street=street):
        return True

    # 2) Alternativa pela interface, para ambientes em que a preparação por REST não
    # está disponível. O formulário de endereço atual do Juice Shop usa Signal Forms do
    # Angular e o controle de envio é #submitButton. Não se infere sucesso por uma
    # mudança de rota: depois, verifica-se que a API autenticada consegue ler o endereço
    # salvo.
    await page.goto(
        f"{settings.base_url}/#/address/select",
        wait_until="domcontentloaded",
    )

    add = await resolve(
        page,
        {"role": "button", "name": "Add New Address", "exact": False},
    )
    if add is None:
        add = await resolve(
            page,
            {"role": "button", "name": "Add a new address", "exact": False},
        )
    if add is None:
        return False

    await click(add)
    await page.wait_for_timeout(250)

    values = [
        ("Country", "Brazil"),
        ("Name", "Cliente Teste"),
        ("Mobile Number", "8599999999"),
        ("ZIP Code", "60000000"),
        ("Address", street),
        ("City", "Fortaleza"),
        ("State", "CE"),
    ]

    for label, value in values:
        field = await resolve(page, {"label": label, "exact": False})
        if field is None:
            return False
        await fill(field, value)

    submit = await resolve(page, {"css": "#submitButton"})
    if submit is None:
        submit = await resolve(
            page,
            {"role": "button", "name": "Submit", "exact": False},
        )
    if submit is None:
        return False

    deadline = __import__("time").monotonic() + settings.action_timeout_ms / 1000
    clicked = False
    while __import__("time").monotonic() < deadline:
        try:
            if await submit.is_enabled():
                await click(submit)
                clicked = True
                break
        except Exception:
            pass
        await page.wait_for_timeout(100)

    if not clicked:
        return False

    # Os Signal Forms enviam de forma assíncrona por AddressService.save(). Dá à SPA
    # tempo para concluir a requisição e depois verifica a persistência diretamente.
    deadline = __import__("time").monotonic() + settings.action_timeout_ms / 1000
    while __import__("time").monotonic() < deadline:
        if await _ensure_address_via_api(page, required_street=street):
            # O salvamento dos Signal Forms usa Location.back(), mas o histórico do
            # navegador pode deixar a SPA em /#/address/create quando a alternativa foi
            # acionada a partir de um estado de checkout redirecionado. O contrato da
            # preparação é apenas "endereço persistido"; volta explicitamente à rota de
            # seleção do checkout, para que o cenário comece de um estado determinístico
            # da interface, sem depender do comportamento do histórico.
            await page.goto(
                f"{settings.base_url}/#/address/select",
                wait_until="domcontentloaded",
            )
            return True
        await page.wait_for_timeout(150)

    return False

async def ensure_basket(page) -> bool:
    """Garante que o usuário de teste autenticado tenha pelo menos um item na cesta.

    A preparação é idempotente: se a cesta já tem um item, reaproveita o estado atual em
    vez de adicionar outro produto a cada passagem da pré-condição.
    """
    try:
        await page.goto(
            f"{settings.base_url}/#/basket",
            wait_until="domcontentloaded",
        )
        # A cesta é carregada de forma assíncrona; espera o total dela antes de decidir
        # que está vazia, senão uma cesta ainda em carregamento parece vazia.
        try:
            await page.get_by_text("Total Price").first.wait_for(timeout=5000)
            await page.wait_for_timeout(500)
        except Exception:
            pass
        # Só contam as linhas de dados. "[role='row']" também casa com o cabeçalho da
        # tabela ("Product / Quantity / Price"), o que fazia uma cesta vazia parecer
        # preenchida; uma linha de item real sempre mostra um preço em "¤".
        existing_item = page.locator("mat-row, .mat-mdc-row")
        if await existing_item.count():
            for index in range(await existing_item.count()):
                row = existing_item.nth(index)
                if await row.is_visible():
                    text = _normalize_text(await row.inner_text())
                    if text and "¤" in text and "Your Basket" not in text:
                        return True
    except Exception:
        pass

    await page.goto(f"{settings.base_url}/#/", wait_until="domcontentloaded")
    add = await resolve(
        page,
        {"role": "button", "name": "Add to Basket", "exact": False},
    )
    if add is None:
        return False
    await click(add)
    await page.wait_for_timeout(400)
    return True


async def _wait_for_address_option(page, timeout_ms: int | None = None):
    """Espera até que a tabela de endereços do checkout exponha um radio selecionável."""
    timeout = timeout_ms or settings.action_timeout_ms
    deadline = __import__("time").monotonic() + timeout / 1000
    while __import__("time").monotonic() < deadline:
        # O radio real do endereço não tem nome acessível. A identidade dele é a linha
        # do endereço, então resolve o primeiro radio visível da tabela do checkout em
        # vez de inventar um nome a partir do cabeçalho da coluna.
        radios = page.locator(
            "table mat-radio-button, table [role='radio'], "
            "mat-table mat-radio-button, mat-table [role='radio']"
        )
        try:
            for index in range(await radios.count()):
                radio = radios.nth(index)
                if await radio.is_visible():
                    return radio
        except Exception:
            pass
        await page.wait_for_timeout(150)
    return None

async def _restore_address_selection_ui(page) -> bool:
    """Recupera uma opção de endereço ausente no checkout, sem selecioná-la.

    A preparação pela API garante a persistência, mas o componente de checkout ainda
    pode ser renderizado antes de o Angular atualizar a coleção de endereços. Quando
    isso acontece, recarrega a rota real do seletor e espera o estado da interface, em
    vez de supor que o sucesso da API significa que a página está pronta.
    """
    for _ in range(2):
        await page.goto(
            f"{settings.base_url}/#/address/select",
            wait_until="domcontentloaded",
        )
        radio = await _wait_for_address_option(page)
        if radio is not None:
            return True
        await page.reload(wait_until="domcontentloaded")
    return False


async def ensure_address(
    page,
    select: bool = False,
    required_street: str | None = None,
) -> bool:
    await page.goto(
        f"{settings.base_url}/#/address/select",
        wait_until="domcontentloaded",
    )
    if not await _add_address_if_needed(
        page,
        required_street=required_street,
    ):
        return False

    # Um endereço persistido não basta para a automação do checkout: o seletor de
    # endereços do Angular também precisa conseguir renderizá-lo. Esta verificação é de
    # propósito independente dos IDs de cenário e da ação sob teste. Se o seletor ainda
    # estiver vazio, atualiza a rota do seletor, em vez de deixar o Checkout
    # redirecionar depois para /#/address/create.
    if not await _restore_address_selection_ui(page):
        return False

    if not select:
        return True

    # O Angular guarda o ID do endereço selecionado no estado do componente e só
    # habilita o Continue depois que esse estado muda. Prefere o radio real e usa a
    # linha da tabela como alternativa genérica de interação.
    radio = await _wait_for_address_option(page)
    if radio is None:
        return False

    # O Juice Shop liga o tratador autoritativo de seleção do checkout à linha da
    # tabela. Clicar no radio também sobe até essa linha e pode alternar o
    # SelectionModel duas vezes, então a seleção da preparação usa a linha quando há uma
    # disponível.
    row = radio.locator(
        "xpath=ancestor::*[self::mat-row or self::tr or @role='row'][1]"
    )
    if await row.count() and await row.first.is_visible():
        await click(row.first)
    else:
        await click(radio)

    continue_button = None
    for _ in range(20):
        continue_button = await resolve(
            page,
            {"role": "button", "name": "Continue", "exact": False},
        )
        if continue_button is not None:
            try:
                if await continue_button.is_enabled():
                    break
            except Exception:
                pass
        await page.wait_for_timeout(150)

    if continue_button is None:
        return False

    # Sem alternativa pela linha aqui. Se o Continue continua desabilitado, a seleção
    # não chegou ao estado do componente, e informar a pré-condição como indisponível é
    # mais seguro do que alternar a seleção de volta para desmarcada.
    continue_button = await resolve(
        page,
        {"role": "button", "name": "Continue", "exact": False},
    )
    if continue_button is None:
        return False

    try:
        if not await continue_button.is_enabled():
            return False
    except Exception:
        return False

    await click(continue_button)

    deadline = __import__("time").monotonic() + settings.action_timeout_ms / 1000
    while __import__("time").monotonic() < deadline:
        if "/#/delivery-method" in page.url:
            return True
        await page.wait_for_timeout(100)

    return False

async def ensure_delivery(
    page,
    required_street: str | None = None,
) -> bool:
    if not await ensure_address(
        page,
        select=True,
        required_street=required_street,
    ):
        return False

    if "/#/delivery-method" not in page.url:
        return False

    delivery = await resolve(
        page,
        {"role": "radio", "text": "Standard Delivery", "exact": False},
    )
    if delivery is None:
        delivery = await resolve(
            page,
            {"role": "radio", "text": "Standard", "exact": False},
        )
    if delivery is None:
        return False

    # O DeliveryMethodComponent liga a seleção à linha da tabela. Usa a linha como alvo
    # principal da interação, para que o SelectionModel seja alternado exatamente uma
    # vez e o deliveryMethodId seja atualizado pelo mesmo evento.
    row = delivery.locator(
        "xpath=ancestor::*[self::mat-row or self::tr or @role='row'][1]"
    )
    if await row.count() and await row.first.is_visible():
        await click(row.first)
    else:
        await click(delivery)

    continue_button = None
    for _ in range(20):
        continue_button = await resolve(
            page,
            {"role": "button", "name": "Continue", "exact": False},
        )
        if continue_button is not None:
            try:
                if await continue_button.is_enabled():
                    break
            except Exception:
                pass
        await page.wait_for_timeout(150)

    if continue_button is None:
        return False

    # O Angular Material pode renderizar o host do radio antes de o estado de seleção
    # dele chegar ao componente de checkout. Clica de novo na linha apenas quando o
    # Continue continua desabilitado; é um mecanismo genérico de recuperação de estado.
    try:
        if not await continue_button.is_enabled():
            row = delivery.locator(
                "xpath=ancestor::*[self::mat-row or self::tr or @role='row'][1]"
            )
            if await row.count() and await row.first.is_visible():
                await row.first.click(timeout=1500)
                await page.wait_for_timeout(150)
    except Exception:
        pass

    continue_button = await resolve(
        page,
        {"role": "button", "name": "Continue", "exact": False},
    )
    if continue_button is None:
        return False
    try:
        if not await continue_button.is_enabled():
            return False
    except Exception:
        return False

    await click(continue_button)
    deadline = __import__("time").monotonic() + settings.action_timeout_ms / 1000
    while __import__("time").monotonic() < deadline:
        if "/#/payment/shop" in page.url:
            return True
        await page.wait_for_timeout(100)

    return False

async def ensure_card(page) -> bool:
    if "/#/payment/shop" not in page.url:
        return False

    # Prefere uma preparação idempotente pela API para a pré-condição. Isso é
    # infraestrutura de preparação, e não o comportamento sob teste, e evita acoplar
    # todo cenário de pagamento à interface de cadastro de cartão. Se a preparação pela
    # API não estiver disponível, mantém o caminho pela interface como alternativa
    # genérica.
    if await _ensure_card_via_api(page):
        try:
            await page.reload(wait_until="domcontentloaded", timeout=settings.navigation_timeout_ms)
            await page.wait_for_timeout(250)
        except Exception:
            pass

        existing = await resolve(
            page,
            {"role": "radio", "text": "0002", "exact": False},
        )
        if existing is not None:
            return True

    existing = await resolve(
        page,
        {"role": "radio", "text": "0002", "exact": False},
    )
    if existing is not None:
        return True

    add_card = await resolve(
        page,
        {"text": "Add new card", "exact": False},
    )
    if add_card is None:
        add_card = await resolve(
            page,
            {"text": "Add New Card", "exact": False},
        )
    if add_card is None:
        return False

    await click(add_card)
    await page.wait_for_timeout(200)

    values = [
        ("Name", "Cliente Teste"),
        ("Card Number", "4000000000000002"),
    ]
    for label, value in values:
        field = await resolve(page, {"label": label, "exact": False})
        if field is None:
            return False
        await fill(field, value)

    month = await resolve(page, {"label": "Expiry Month", "exact": False})
    year = await resolve(page, {"label": "Expiry Year", "exact": False})
    if month is None or year is None:
        return False

    await select_option(month, "12")
    await select_option(year, "2090")

    submit = await resolve(
        page,
        {"role": "button", "name": "Submit", "exact": False},
    )
    if submit is None:
        return False
    await click(submit)
    await page.wait_for_timeout(700)

    return await resolve(
        page,
        {"role": "radio", "text": "0002", "exact": False},
    ) is not None


async def ensure_payment(page) -> bool:
    if not await ensure_delivery(page):
        return False
    return await ensure_card(page)


async def ensure_order_summary(page) -> bool:
    """Prepara o estado do resumo do pedido sem depender de histórico de checkout obsoleto."""
    if "/#/order-summary" in page.url:
        return True

    if "/#/payment/shop" not in page.url:
        if not await ensure_payment(page):
            try:
                await page.goto(
                    f"{settings.base_url}/#/payment/shop",
                    wait_until="domcontentloaded",
                )
            except Exception:
                return False
            if not await ensure_payment(page):
                return False

    card = await resolve(
        page,
        {"role": "radio", "text": "0002", "exact": False},
    )
    if card is None:
        return False

    try:
        checked = await card.get_attribute("aria-checked")
        if checked != "true":
            await click(card)
    except Exception:
        await click(card)

    continue_button = await resolve(
        page,
        {"role": "button", "name": "Continue", "exact": False},
    )
    if continue_button is None:
        return False

    try:
        if not await continue_button.is_enabled():
            return False
    except Exception:
        return False

    await click(continue_button)

    deadline = __import__("time").monotonic() + settings.action_timeout_ms / 1000
    while __import__("time").monotonic() < deadline:
        if "/#/order-summary" in page.url:
            return True
        await page.wait_for_timeout(100)

    return False

async def ensure_completed_order(page) -> bool:
    """Prepara de forma determinística uma pré-condição de pedido concluído.

    O cenário observa um pedido concluído já existente; ele não deve gastar o orçamento
    do cenário reconstruindo toda a interface de checkout.
    """
    if not await ensure_basket(page):
        return False

    try:
        basket_id = await page.evaluate(
            "() => sessionStorage.getItem('bid') || localStorage.getItem('bid') || null"
        )
    except Exception:
        basket_id = None

    if not basket_id or str(basket_id) == "undefined":
        return False

    headers = await _auth_headers(page)
    headers["Content-Type"] = "application/json"

    try:
        result = await page.evaluate(
            """async ({ url, headers }) => {
                try {
                    const response = await fetch(url, {
                        method: "POST",
                        credentials: "include",
                        headers,
                        body: JSON.stringify({})
                    });
                    let body = null;
                    try {
                        body = await response.json();
                    } catch (_) {}
                    return {
                        ok: response.ok,
                        status: response.status,
                        body
                    };
                } catch (error) {
                    return {
                        ok: false,
                        error: String(error && error.message || error)
                    };
                }
            }""",
            {
                "url": f"{settings.base_url}/rest/basket/{basket_id}/checkout",
                "headers": headers,
            },
        )
    except Exception:
        return False

    if not result or not result.get("ok"):
        return False

    payload = result.get("body")
    return bool(
        isinstance(payload, dict)
        and payload.get("orderConfirmation") is not None
    )




def _required_street_from_precondition(precondition: str) -> str | None:
    """Extrai uma rua obrigatória apenas quando o cenário a declara explicitamente."""
    import re

    match = re.search(
        r"endereço\s+(.+?)\s+cadastrado",
        precondition,
        flags=re.IGNORECASE,
    )
    if not match:
        return None
    value = match.group(1).strip().rstrip(".,;")
    return value or None


async def prepare_precondition(page, scenario: dict) -> tuple[bool, str]:
    """Prepara apenas o estado exigido explicitamente pela pré-condição do cenário.

    As regras são guiadas por metadados (domínio e texto da pré-condição), de modo que
    nenhum ID de cenário é usado como localizador nem como ramificação especial da
    execução.
    """
    if not await ensure_authentication(page, scenario):
        return False, "Pré-condição de autenticação não pôde ser preparada."

    domain = str(scenario.get("domain", "")).upper()
    precondition_raw = str(scenario.get("precondition", ""))
    precondition = precondition_raw.casefold()
    required_street = _required_street_from_precondition(precondition_raw)

    if domain == "IDT" and "e-mail informado" in precondition:
        if not await ensure_base_user(page):
            return False, "Não foi possível preparar o usuário existente exigido pelo cenário."

    if domain == "CAR" and (
        "carrinho" in precondition
        and ("produto" in precondition or "produtos" in precondition)
    ):
        if not await ensure_basket(page):
            return False, "Pré-condição de carrinho não pôde ser preparada."

    if domain == "CHK":
        # As pré-condições de checkout descrevem o estado mínimo necessário para chegar
        # ao cenário. Elas não podem executar o comportamento sob teste. Em especial, um
        # cenário sobre adicionar ou selecionar um cartão não deve criar nem selecionar
        # um cartão em silêncio antes de suas próprias ações rodarem.
        if "carrinho" in precondition or "produto no carrinho" in precondition:
            if not await ensure_basket(page):
                return False, "Pré-condição de carrinho não pôde ser preparada."

        if (
            "há endereço cadastrado" in precondition
            or (
                required_street is not None
                and "endereço" in precondition
                and "cadastrado" in precondition
            )
        ):
            if not await ensure_address(
                page,
                select=False,
                required_street=required_street,
            ):
                return False, "Pré-condição de endereço cadastrado não pôde ser preparada."

        needs_selected_address = (
            "endereço de entrega selecionado" in precondition
            or "endereço selecionado" in precondition
        )
        if needs_selected_address:
            if not await ensure_address(
                page,
                select=True,
                required_street=required_street,
            ):
                return False, "Pré-condição de endereço selecionado não pôde ser preparada."

        needs_delivery = (
            "método de entrega selecionado" in precondition
            or "entrega selecionada" in precondition
            or "checkout acessível" in precondition
            or "checkout na etapa de pagamento" in precondition
            or "etapa de pagamento" in precondition
            or "pagamento acessível" in precondition
            or "seção de outras opções" in precondition
            or "checkout iniciado" in precondition
            or "método de entrega disponível" in precondition
        )
        if needs_delivery:
            if not await ensure_delivery(
                page,
                required_street=required_street,
            ):
                return False, "Pré-condição de entrega/pagamento não pôde ser preparada."

        # Somente os cenários que exigem explicitamente um cartão existente devem
        # preparar a forma de pagamento. Isso preserva o comportamento pretendido do
        # CHK-07 (adicionar cartão) e do CHK-25 (pagamento sem seleção). Aceita as
        # variantes em linguagem natural usadas pelo catálogo de cenários quando a
        # pré-condição exige explicitamente um cartão de teste persistido. A preparação
        # deve deixar o cartão pronto antes da ação de seleção de pagamento do próprio
        # cenário; caso contrário, a página de pagamento legitimamente não expõe nenhum
        # cartão selecionável.
        requires_test_card = (
            "cartão" in precondition
            and "cadastrad" in precondition
            and (
                "teste" in precondition
                or "0002" in precondition
            )
        )
        if requires_test_card:
            if not await ensure_card(page):
                return False, "Pré-condição de cartão cadastrado não pôde ser preparada."

        if (
            "pedido com endereço" in precondition
            or "pedido pronto para confirmação" in precondition
            or "resumo do pedido acessível" in precondition
            or "checkout preparados" in precondition
            or "checkout parcialmente preenchido" in precondition
            or "endereço, entrega e pagamento definidos" in precondition
            or "endereço, entrega e pagamento disponíveis" in precondition
        ):
            if not await ensure_order_summary(page):
                return False, "Pré-condição de resumo do pedido não pôde ser preparada."

        if (
            "pedido concluído" in precondition
            or "pedido no histórico" in precondition
            or "há pelo menos um pedido no histórico" in precondition
        ):
            if not await ensure_completed_order(page):
                return False, "Pré-condição de pedido concluído não pôde ser preparada."
    return True, ""
