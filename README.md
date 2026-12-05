# Juice Shop Execution

Automação de testes funcionais e revisão cega de resultados, aplicadas ao [OWASP Juice Shop](https://github.com/juice-shop/juice-shop), uma aplicação web vulnerável de propósito usada em segurança e QA.

O projeto tem duas partes que se complementam:

1. **Automação de testes (Python + Playwright):** executa 140 cenários de ponta a ponta na interface real, com captura de tela e registro das chamadas de API de cada passo, e gera relatórios rastreáveis.
2. **Site de revisão (Django):** duas pessoas avaliam cada cenário sem ver a resposta uma da outra, e uma moderação compara as duas avaliações lado a lado.

![Comparação das avaliações A e B na tela da moderação](https://raw.githubusercontent.com/yhsww/juice-shop-execution/main/review-app/docs/imagens/entrar-novo.png)

## Destaques técnicos

- **Evidência antes de conclusão.** Cada cenário guarda captura, HAR e JSON do passo. O relatório aponta para o texto que o gerou, e o texto aponta para a evidência original. Quem decide se um cenário passou é a execução, não a LLM.
- **LLM só para redigir.** Um modelo de linguagem transforma a evidência em texto legível. Ele não decide aprovação, o que evita resultados gerados sem base.
- **Revisão cega com métrica de concordância.** As avaliações A e B não se veem. A moderação acompanha a concordância entre elas com o kappa de Cohen.
- **Trilha de auditoria à prova de alteração.** Cada mudança numa avaliação vira uma revisão numerada, e um registro de auditoria é protegido por triggers no próprio SQLite.
- **Segurança desde o início.** Cabeçalhos de segurança, limite de tentativas de login, proteção contra requisições de outros sites e checagem de deploy (`check --deploy`) no CI.
- **Testes automatizados no CI.** O GitHub Actions roda a suíte de testes da automação e do site a cada push na `main` e em cada pull request. Os 140 cenários no navegador rodam sob demanda.

## Resultado

Na última execução completa (Juice Shop v20.3.0), todos os **140/140 cenários foram aprovados**.

## Stack

| Área | Tecnologias |
|---|---|
| Automação | Python 3.12+, Playwright, pytest |
| Relatórios | python-docx, CSV, geração de texto com LLM |
| Site de revisão | Python 3.13, Django 6.1, SQLite |
| Infraestrutura | Docker Compose (Juice Shop com versão fixada), GitHub Actions |

## Cenários

São 78 cenários-base e 62 complementares. Os complementares cobrem fluxos alternativos, como formulário incompleto, ação sem login e dados inválidos, e comportamentos fora do caminho feliz.

| Domínio | Base | Complementares | Total |
|---|---:|---:|---:|
| Administração (ADM) | 3 | 5 | 8 |
| Carrinho (CAR) | 7 | 8 | 15 |
| Catálogo (CAT) | 17 | 12 | 29 |
| Checkout e pedidos (CHK) | 28 | 16 | 44 |
| Identidade e usuários (IDT) | 17 | 11 | 28 |
| Perfil (PER) | 6 | 10 | 16 |
| **Total** | **78** | **62** | **140** |

## Como rodar a automação

Precisa de Python 3.12+ e Docker.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m playwright install chromium
python run.py --start-app --all
```

Também dá para rodar um cenário (`--scenario CEN-CAR-03`) ou um domínio (`--domain CHK`).

Para gerar os textos e relatórios a partir das evidências:

```powershell
python -m reporting.humanizer --all                  # precisa de chave da LLM no .env
python -m reporting.docx_generator                   # usa os textos já gerados
python -m reporting.csv_export
```

Detalhes de configuração, formato das evidências e opções de cada comando estão em [docs/guia-automacao.md](docs/guia-automacao.md).

## Como rodar o site de revisão

```powershell
cd review-app
pip install -r requirements-dev.txt
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

O `seed_demo` cria contas de demonstração e mostra a senha no terminal. Mais sobre o site em [review-app/README.md](review-app/README.md).

## Testes

```powershell
python -m pytest -q
cd review-app; python manage.py test review
```

## Organização

```text
automation/    navegador, ações e validação dos cenários
reporting/     evidências, textos, DOCX e CSV
scenarios/     catálogo dos cenários
reports/       evidências das execuções, textos e relatórios gerados
review-app/    site de revisão (Django)
juice-shop/    docker compose da aplicação testada
tests/         testes da automação
tools/         gerador dos cenários complementares
run.py         ponto de entrada da execução
```

## Aviso

O Juice Shop é vulnerável de propósito. Rode-o apenas em ambiente local e não o exponha na internet.
