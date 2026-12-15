# Juice Shop Scenario Runner

[![Testes](https://github.com/yhsww/juice-shop-execution/actions/workflows/tests.yml/badge.svg)](https://github.com/yhsww/juice-shop-execution/actions/workflows/tests.yml)

Ferramenta de automação de testes funcionais que executa, no navegador, cenários descritos em arquivos JSON contra o [OWASP Juice Shop](https://github.com/juice-shop/juice-shop) e produz evidências e relatórios de cada execução.

Foi criada para apoiar uma pesquisa de recuperação de requisitos por engenharia reversa. O Juice Shop é tratado como uma loja virtual de sucos, e os desafios de segurança ficam fora do escopo.

## O que ela faz

1. **Lê** os cenários da pasta `scenarios/`.
2. **Executa** cada cenário na interface real, com Playwright e Chromium.
3. **Registra** por passo uma captura de tela, um registro estruturado e o tráfego de API, com senhas e tokens mascarados.
4. **Redige** um texto para cada cenário com um modelo de linguagem, a partir da evidência já mascarada. O modelo não imagina o resultado nem recebe imagens.
5. **Gera** relatórios em DOCX e tabelas em CSV.

```text
cenários (JSON) → execução (Playwright) → evidências → texto (LLM) → DOCX e CSV
```

## Requisitos

- Python 3.12 ou superior
- Docker, para executar o Juice Shop
- Chave de API do provedor de modelo, apenas para gerar textos (opcional)

## Instalação

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m playwright install chromium
cp .env.example .env             # Windows: Copy-Item .env.example .env
```

As opções do `.env` (endereço da aplicação, tempos limite, modo sem janela e provedor de modelo) estão comentadas no próprio `.env.example`.

## Como executar

Executar cenários. O `--start-app` sobe o Juice Shop com Docker Compose se ele ainda não estiver rodando:

```bash
python run.py --start-app --all                   # todos os cenários
python run.py --start-app --domain CHK            # um domínio
python run.py --start-app --scenario CEN-CAR-03   # um cenário
```

Gerar textos e relatórios a partir de uma execução já feita:

```bash
python -m interfaces.cli.humanize --all           # só gera o que falta; requer chave no .env
python -m interfaces.cli.export_docx
python -m interfaces.cli.export_csv
```

Se um cenário falhar, repita-o com `--scenario`. Em computadores mais lentos, aumente `JUICE_SHOP_ACTION_TIMEOUT_MS` no `.env`.

Os resultados da execução de referência já estão em `reports/`, então não é preciso executar nada para consultá-los.

### Testes

```bash
python -m pytest -q
```

Os testes rodam no GitHub Actions a cada push na `main` e em pull requests. A execução dos cenários no navegador roda sob demanda, em **Actions → Testes → Run workflow**.

## Saídas

| Pasta | Conteúdo |
|---|---|
| `reports/executions/` | evidências por cenário: JSON, Markdown, PNG e HAR |
| `reports/humanized/` | texto de cada cenário, um JSON por cenário |
| `reports/docx/` | relatórios por domínio e relatório geral |
| `reports/csv/` | `cenarios.csv` e `passos.csv` |

## Organização do código

O código segue uma arquitetura em camadas. As dependências apontam para dentro: `domain` não depende de nenhuma outra camada, `application` depende só de `domain`, e `infrastructure` depende de `domain` e `config`. Quem monta as peças é `interfaces/cli/`. Um teste (`tests/test_architecture.py`) impede que essa regra seja quebrada.

| Pasta | Função |
|---|---|
| `domain/` | Regras puras, sem navegador, arquivos ou rede: modelos, validação do critério, decisão do status, saneamento do texto enviado ao modelo |
| `application/` | Casos de uso que orquestram o trabalho (executar cenários, gerar textos) e as interfaces (`ports.py`) que eles exigem do exterior |
| `infrastructure/` | Tudo que toca o mundo externo, implementando essas interfaces |
| `interfaces/cli/` | Comandos de linha de comando e montagem das peças |
| `config/` | Leitura das configurações do `.env` |

Dentro de `infrastructure/`:

| Pasta | Função |
|---|---|
| `browser/` | Playwright: sessão, localizador de elementos, ações, observador da tela e pré-condições |
| `network/` | Coleta do tráfego de API em HAR, com mascaramento |
| `llm/` | Cliente do provedor de modelo e prompt |
| `storage/` | Leitura do catálogo e gravação de evidências e textos |
| `reports/` | Ficha em Markdown, DOCX e CSV |
| `juice_shop_app.py` | Sobe e verifica o Juice Shop via Docker Compose |

Pastas de dados e apoio:

| Pasta | Função |
|---|---|
| `scenarios/` | Catálogos de cenários em JSON |
| `reports/` | Resultados da execução |
| `juice-shop/` | Docker Compose da aplicação, com versão da imagem fixada |
| `tests/` | Testes automatizados |
| `tools/` | Gerador dos cenários complementares |
| `docs/` | Documentação detalhada |
| `run.py` | Ponto de entrada da execução |

## Documentação

- [Guia da automação](docs/guia-automacao.md): configuração, formato das evidências e opções dos comandos.
- [Fichas dos cenários complementares](docs/fichas_cenarios_alternativos.md).
- [Seção de método](docs/metodo-verificacao-automatizada.tex): verificação automatizada e papel dos avaliadores.
- [Estado da pesquisa](docs/relatorio-estado.md): itens resolvidos e pendentes.

A avaliação humana dos textos usa um site auxiliar, mantido em [juice-shop-review](https://github.com/yhsww/juice-shop-review), que lê os resultados deste repositório.

## Aviso

O Juice Shop é vulnerável de propósito. Rode-o apenas em ambiente local e não o exponha na internet.
