# Juice Shop Execution

[![Testes](https://github.com/yhsww/juice-shop-execution/actions/workflows/tests.yml/badge.svg)](https://github.com/yhsww/juice-shop-execution/actions/workflows/tests.yml)

Automação de cenários funcionais do [OWASP Juice Shop](https://github.com/juice-shop/juice-shop) para recuperação de requisitos por engenharia reversa. O Juice Shop é tratado como uma loja virtual de sucos; os desafios de segurança ficam fora do escopo.

Cada cenário é executado na interface real. A execução decide se passou ou falhou e registra, passo a passo, a captura de tela, a evidência estruturada e o tráfego de API. Um modelo de linguagem redige a documentação a partir dessa evidência, sem alterar o resultado.

## Sumário

- [Resultado](#resultado)
- [Como funciona](#como-funciona)
- [Cenários](#cenários)
- [Ambiente](#ambiente)
- [Como executar](#como-executar)
- [Saídas](#saídas)
- [Testes](#testes)
- [Organização](#organização)
- [Documentação](#documentação)
- [Ferramenta de avaliação](#ferramenta-de-avaliação)

## Resultado

Execução de referência em 28/11/2026, no Juice Shop v20.3.0: **140 de 140 cenários aprovados**, Em 05/12/2026, 19 cenários receberam verificações mais rígidas e foram executados de novo, também aprovados. O conjunto atual tem 759 passos e 5.008 requisições de API registradas.

A aprovação mostra que o comportamento descrito no catálogo é reproduzível. Ela não substitui a validação humana de que o comportamento corresponde a um requisito correto.

## Como funciona

```text
catálogo de cenários → execução (Playwright) → evidências → texto (LLM) → DOCX e CSV
```

1. **Catálogo:** cada cenário declara ator, pré-condição, ações e critério esperado.
2. **Execução:** o Playwright realiza as ações no navegador.
3. **Validação:** o critério esperado é comparado com o que a interface apresentou.
4. **Evidências:** por passo, captura PNG, registro JSON/Markdown e tráfego em HAR 1.2, com senhas e tokens mascarados.
5. **Texto:** o modelo recebe a ficha do cenário e a evidência textual já mascarada. Nenhum provedor de LLM recebe imagens, para reduzir custo: as capturas servem à revisão humana.
6. **Relatórios:** DOCX por domínio, relatório geral e CSV, montados a partir dos textos já gravados.

Cada relatório aponta para o texto que o gerou, e cada texto para a evidência do passo.

## Cenários

78 cenários-base e 62 complementares, estes com fluxos alternativos, ação sem login, dados inválidos e comportamentos incoerentes com uma loja de sucos.

| Domínio | Base | Complementares | Total |
|---|---:|---:|---:|
| Administração (ADM) | 3 | 5 | 8 |
| Carrinho (CAR) | 7 | 8 | 15 |
| Catálogo (CAT) | 17 | 12 | 29 |
| Checkout e pedidos (CHK) | 28 | 16 | 44 |
| Identidade e usuários (IDT) | 17 | 11 | 28 |
| Perfil (PER) | 6 | 10 | 16 |
| **Total** | **78** | **62** | **140** |

## Ambiente

Versões da execução de referência:

| Componente | Versão |
|---|---|
| OWASP Juice Shop | v20.3.0 (Docker, `127.0.0.1:3000`) |
| Sistema | Windows 11 Pro |
| Python | 3.13 |
| Playwright / Chromium | 1.65.0 / 158.0.8127.18 |
| Janela do navegador | 1440 × 900 |

Os textos entregues foram gerados com o identificador `claude-sonnet-5`: 121 com a versão 4 do prompt e os 19 reexecutados em 05/12/2026 com a versão 5. Novas gerações usam Claude Sonnet 5.5 (`claude-sonnet-5-5`) e a versão 5, sem instruções sobre imagens.

## Como executar

Requer Python 3.12+ e Docker.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m playwright install chromium
Copy-Item .env.example .env
```

Executar os cenários:

```powershell
python run.py --start-app --all                      # os 140
python run.py --start-app --domain CHK               # um domínio
python run.py --start-app --scenario CEN-CAR-03      # um cenário
```

Gerar textos e relatórios:

```powershell
python -m reporting.humanizer --all                  # só gera o que falta; requer chave no .env
python -m reporting.docx_generator
python -m reporting.csv_export
```

Os textos e DOCX da execução de referência já estão no repositório. Não é preciso executar nada para consultá-los.

## Saídas

| Pasta | Conteúdo |
|---|---|
| `reports/executions/` | evidências por cenário: JSON, Markdown, PNG e HAR |
| `reports/humanized/` | texto de cada cenário, um JSON por cenário |
| `reports/docx/` | seis relatórios por domínio e o relatório geral |
| `reports/csv/` | `cenarios.csv` e `passos.csv` |

## Testes

```powershell
python -m pytest -q
```

Rodam no GitHub Actions a cada push na `main` e em pull requests. A execução dos 140 cenários no navegador roda sob demanda, em **Actions → Testes → Run workflow**.

## Organização

```text
automation/    navegador, ações, pré-condições, rede e validação
reporting/     evidências, geração de texto (LLM), DOCX e CSV
scenarios/     catálogos de cenários
reports/       resultados da execução
juice-shop/    Docker Compose da aplicação, com versão fixada
tests/         testes da automação
tools/         gerador dos cenários complementares
run.py         ponto de entrada
```

## Documentação

- [Guia da automação](docs/guia-automacao.md): configuração, formato das evidências e opções dos comandos.
- [Fichas dos cenários complementares](docs/fichas_cenarios_alternativos.md).
- [Seção de método](docs/metodo-verificacao-automatizada.tex): verificação automatizada e papel dos avaliadores.
- [Estado da pesquisa](docs/relatorio-estado.md): itens resolvidos e pendentes.

## Ferramenta de avaliação

A avaliação humana dos textos usa um site auxiliar, mantido em [juice-shop-review](https://github.com/yhsww/juice-shop-review), que lê os resultados deste repositório.

## Aviso

O Juice Shop é vulnerável de propósito. Rode-o apenas em ambiente local e não o exponha na internet.
