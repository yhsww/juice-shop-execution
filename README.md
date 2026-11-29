<div align="center">

<img src="review-app/review/static/review/mark.svg" alt="" width="72">

# Juice Shop Execution

**Testes funcionais do OWASP Juice Shop executados na interface real, com evidência de cada passo e revisão humana independente.**

[![Testes](https://github.com/yhsww/juice-shop-execution/actions/workflows/tests.yml/badge.svg)](https://github.com/yhsww/juice-shop-execution/actions/workflows/tests.yml)
![Python](https://img.shields.io/badge/python-3.12%20%7C%203.13-3776AB?logo=python&logoColor=white)
![Playwright](https://img.shields.io/badge/Playwright-Chromium-2EAD33?logo=playwright&logoColor=white)
![Django](https://img.shields.io/badge/Django-6.1-0C4B33?logo=django&logoColor=white)
![Cenários](https://img.shields.io/badge/cen%C3%A1rios-140%2F140%20aprovados-F57C00)

</div>

---

## Em uma frase

Um robô executa **140 cenários** na loja de sucos (Juice Shop), guarda prints e chamadas de API de cada passo, uma IA transforma isso em texto legível, e **duas pessoas avaliam cada cenário sem ver a resposta uma da outra**, com uma moderação comparando as duas.

```mermaid
flowchart LR
    A[Catálogo<br/>140 cenários] --> B[Execução real<br/>Playwright + Chromium]
    B --> C[Evidências<br/>JSON · prints · HAR]
    C --> D[Texto legível<br/>LLM só redige]
    D --> E[Relatórios<br/>DOCX · CSV]
    D --> F[Revisão cega<br/>Avaliador A · Avaliador B]
    F --> G[Moderação<br/>compara e decide]
```

## As duas partes do projeto

| | O que é | Para quem | Onde |
|---|---|---|---|
| 🤖 **Automação** | Executa os cenários, coleta evidências e gera os relatórios | Quem roda os testes | [`automation/`](automation), [`reporting/`](reporting), [`run.py`](run.py) |
| 🍊 **Revisão de Cenários** | Site para avaliação cega dos 140 cenários por duas pessoas e uma moderação | Avaliadores, moderação e administração | [`review-app/`](review-app) |

<p align="center">
  <img src="review-app/docs/imagens/comparacao.jpg" alt="Tela de comparação da moderação: avaliações de A e B lado a lado, passo a passo" width="820">
</p>

## Começo rápido

> Pré-requisitos: **Python 3.12+**, **Git** e **Docker Desktop** (só para a automação).

```powershell
git clone https://github.com/yhsww/juice-shop-execution.git
cd juice-shop-execution
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

<details open>
<summary><b>🤖 Rodar os 140 cenários</b></summary>

```powershell
pip install -r requirements.txt
python -m playwright install chromium
Copy-Item .env.example .env          # preencha só se for usar a IA
python run.py --start-app --all      # sobe o Juice Shop no Docker e executa tudo
```

Resultado esperado: `[summary] 140/140 cenários aprovados; 0 com falha.`
Depois: `python -m reporting.humanizer --all` (textos) e `python -m reporting.docx_generator --humanize llm` (DOCX).

➡️ Guia completo: [docs/guia-automacao.md](docs/guia-automacao.md)
</details>

<details open>
<summary><b>🍊 Abrir o site de revisão</b></summary>

```powershell
cd review-app
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_demo           # contas de demonstração (só local)
python manage.py runserver
```

Abra <http://127.0.0.1:8000>. A senha das contas de demonstração aparece no terminal.

➡️ Guia do site: [review-app/README.md](review-app/README.md)
</details>

## Estrutura do repositório

```text
juice-shop-execution/
├── automation/          🤖 navegador, ações e validação dos cenários
├── reporting/           📝 evidências, texto pela IA, DOCX e CSV
├── scenarios/           📋 catálogo: 78 cenários-base + 62 complementares
├── reports/
│   ├── executions/      📸 evidência de cada execução (JSON, MD, PNG, HAR)
│   ├── humanized/       ✍️ texto legível de cada cenário
│   ├── docx/            📄 relatórios finais
│   └── csv/             📊 planilhas de cenários e passos
├── review-app/          🍊 site de revisão cega (Django)
├── juice-shop/          🐳 Docker Compose da aplicação alvo (versão fixada)
├── tests/               ✅ testes da automação (pytest)
├── tools/               🛠️ gerador dos cenários complementares
├── docs/                📚 guias e fichas
└── run.py               ▶️ ponto de entrada da execução
```

## Cobertura

| Domínio | Base | Complementares | Total |
|---|---:|---:|---:|
| ADM — Administração | 3 | 5 | 8 |
| CAR — Carrinho de Compras | 7 | 8 | 15 |
| CAT — Catálogo | 17 | 12 | 29 |
| CHK — Checkout e Pedidos | 28 | 16 | 44 |
| IDT — Identidade e Usuários | 17 | 11 | 28 |
| PER — Perfil | 6 | 10 | 16 |
| **Total** | **78** | **62** | **140** |

Última execução completa: **140/140 aprovados** (Juice Shop v20.3.0, 28/11/2026).

## Princípios

- **A execução decide, não o catálogo.** O status vem do que a aplicação fez de verdade.
- **A IA só redige.** Ela reescreve a evidência em texto; não aprova nem reprova cenário.
- **Tudo é rastreável.** Relatório → texto → evidência (JSON, print, HAR) do mesmo passo.
- **Revisão cega de verdade.** O servidor nunca entrega a avaliação de um avaliador ao outro; há teste automático que prova isso.

## Testes

```powershell
python -m pytest -q                              # automação
cd review-app; python manage.py test review      # site de revisão
```

Os dois rodam no GitHub Actions a cada push e pull request.

## Segurança

- O **Juice Shop é vulnerável de propósito**: rode só em ambiente controlado e nunca o exponha à internet.
- O **site de revisão** foi feito para ir à internet: HTTPS obrigatório, CSP com Trusted Types, bloqueio de pedidos de outros sites, cookies `__Host-`, bloqueio de login após tentativas e auditoria só de inclusão.
- **Nunca versione** `.env`, chaves de API, tokens, bancos `.sqlite3` ou credenciais reais.

## Documentação

| Documento | Conteúdo |
|---|---|
| [docs/guia-automacao.md](docs/guia-automacao.md) | Instalação, execução, evidências, IA, DOCX e CSV em detalhe |
| [docs/fichas_cenarios_alternativos.md](docs/fichas_cenarios_alternativos.md) | Fichas dos 62 cenários complementares |
| [review-app/README.md](review-app/README.md) | Site de revisão: papéis, telas e configuração |

---

<sub>Aplicação alvo: [OWASP Juice Shop](https://github.com/juice-shop/juice-shop).</sub>
