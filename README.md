# Juice Shop Execution

[![Testes](https://github.com/yhsww/juice-shop-execution/actions/workflows/tests.yml/badge.svg)](https://github.com/yhsww/juice-shop-execution/actions/workflows/tests.yml)

Testes funcionais do [OWASP Juice Shop](https://github.com/juice-shop/juice-shop) executados na interface real, com evidência de cada passo e uma revisão humana dos resultados.

O projeto tem duas partes. A primeira é a automação: ela roda 140 cenários no navegador com Playwright, guarda uma captura de tela e as chamadas de API de cada passo e monta os relatórios. Uma LLM entra só para transformar a evidência em texto legível; quem decide se o cenário passou é a execução.

A segunda parte é o `review-app`, um site onde duas pessoas avaliam cada cenário sem ver a avaliação uma da outra, e uma moderação compara as duas lado a lado.

![Comparação das avaliações A e B na tela da moderação](review-app/docs/imagens/comparacao.jpg)

## Rodando a automação

Precisa de Python 3.12+ e Docker (o Juice Shop sobe num container com versão fixada).

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m playwright install chromium
python run.py --start-app --all
```

No fim aparece o resumo, que na última execução completa (Juice Shop v20.3.0) foi `140/140 cenários aprovados`. Também dá para rodar um cenário (`--scenario CEN-CAR-03`) ou um domínio (`--domain CHK`).

Com as evidências prontas, os textos e os relatórios saem de:

```powershell
python -m reporting.humanizer --all                  # precisa de chave da LLM no .env
python -m reporting.docx_generator --humanize llm
python -m reporting.csv_export
```

Detalhes de configuração, formato das evidências e opções de cada comando estão em [docs/guia-automacao.md](docs/guia-automacao.md).

## Rodando o site de revisão

```powershell
cd review-app
pip install -r requirements-dev.txt
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

O `seed_demo` cria contas de demonstração e mostra a senha no terminal. Mais sobre o site em [review-app/README.md](review-app/README.md).

## Cenários

São 78 cenários-base e 62 complementares, estes últimos cobrindo fluxos alternativos (formulário incompleto, ação sem login, dados inválidos) e comportamentos estranhos para uma loja de sucos.

| Domínio | Base | Complementares | Total |
|---|---:|---:|---:|
| Administração (ADM) | 3 | 5 | 8 |
| Carrinho (CAR) | 7 | 8 | 15 |
| Catálogo (CAT) | 17 | 12 | 29 |
| Checkout e pedidos (CHK) | 28 | 16 | 44 |
| Identidade e usuários (IDT) | 17 | 11 | 28 |
| Perfil (PER) | 6 | 10 | 16 |
| Total | 78 | 62 | 140 |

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

Cada relatório aponta para o texto que o gerou, e cada texto para a evidência original (JSON, captura e HAR do mesmo passo).

## Testes

```powershell
python -m pytest -q
cd review-app; python manage.py test review
```

Os dois estão configurados no GitHub Actions para cada push na `main` e cada pull request. A execução dos 140 cenários no navegador só roda quando pedida na aba Actions.

## Aviso

O Juice Shop é vulnerável de propósito. Rode apenas em ambiente local e não o exponha na internet.
