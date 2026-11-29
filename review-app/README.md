<div align="center">

<img src="review/static/review/mark.svg" alt="" width="64">

# Revisão de Cenários

**Site para avaliar, de forma cega e independente, os 140 cenários de teste do OWASP Juice Shop.**

Duas pessoas avaliam sem ver a resposta uma da outra. A moderação compara as duas lado a lado, comenta e pede revisões.

</div>

<p align="center">
  <img src="docs/imagens/entrar.jpg" alt="Tela de entrada" width="49%">
  <img src="docs/imagens/dashboards.jpg" alt="Dashboards da moderação" width="49%">
</p>

## Como funciona

```mermaid
flowchart LR
    ADM[Administração] -- convida --> MOD[Moderação]
    MOD -- convida e gerencia --> A[Avaliador A]
    MOD -- convida e gerencia --> B[Avaliador B]
    A -- veredito e comentários por passo --> CMP{{Comparação A × B}}
    B -- veredito e comentários por passo --> CMP
    MOD -- compara, comenta evidências, pede revisão --> CMP
```

| Papel | O que faz | O que **não** pode |
|---|---|---|
| **Avaliador A / B** | Vê os 140 cenários com prints e chamadas de API; registra veredito, comentário geral e comentário por passo | Ver qualquer coisa do outro avaliador |
| **Moderação** | Compara A e B passo a passo, comenta prints e endpoints, pede revisões, conversa com cada avaliador em separado, acompanha dashboards e define quem são os avaliadores | Avaliar cenários; acessar o painel de administração |
| **Administração** | Convida a moderação, gera link de nova senha, desativa contas | Avaliar ou moderar |

Vereditos: **Conforme**, **Conforme com ressalvas**, **Não conforme**.

## Começo rápido

```powershell
cd review-app
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_demo      # contas de demonstração: avaliador_a, avaliador_b, moderador
python manage.py runserver
```

Abra <http://127.0.0.1:8000>. A senha das contas de demonstração aparece no terminal. O `seed_demo` só funciona em modo local e **não deve ser usado em produção**.

Para uma conta de administração: `python manage.py createsuperuser` e entre por `/entrar/`.

### HTTPS no seu computador (opcional)

```powershell
python manage.py runhttps       # https://localhost:8443, com certificado local só para localhost
```

## Garantias

- **Avaliação cega no servidor:** toda consulta de avaliação é filtrada pelo próprio usuário; um teste quebra o filtro de propósito e confirma que o vazamento seria detectado.
- **Histórico completo:** cada salvamento gera uma revisão numerada.
- **Auditoria só de inclusão:** login, saída, abertura de cenário, salvamento e acesso negado ficam registrados; alterar ou apagar é recusado pelo código e por gatilhos no banco.
- **Segurança para a internet:** HTTPS obrigatório com HSTS, CSP com Trusted Types, bloqueio de pedidos de outros sites, cookies `__Host-`, admin escondido, bloqueio de login após 10 tentativas e limites de frequência.

## Testes

```powershell
python manage.py test review
```

Cobrem: catálogo, isolamento entre avaliadores, papéis, revisões, auditoria imutável, convites, moderação, cabeçalhos de segurança, pedidos de outros sites, páginas de erro e interface.

## Estrutura

```text
review-app/
├── config/                 configurações, URLs e WSGI
├── review/
│   ├── views.py            telas de avaliação e moderação
│   ├── team.py             gestão dos avaliadores pela moderação
│   ├── chat.py             conversas e notas da moderação
│   ├── catalog.py          leitura dos cenários e evidências do repositório
│   ├── metrics.py, charts.py   dashboards (concordância, kappa)
│   ├── audit.py, throttle.py   auditoria e limites de frequência
│   ├── headers.py, fetch_metadata.py, admin_guard.py   proteções HTTP
│   ├── templates/, static/ telas, estilos e scripts
│   └── tests.py            testes automatizados
└── docs/
    └── imagens/            capturas usadas neste README
```

O site só **lê** os artefatos do repositório (`scenarios/`, `reports/humanized/`, `reports/executions/`); nunca os altera.

## Configuração

Tudo por variáveis de ambiente `REVIEW_*` (chave secreta, domínio, caminho do banco, caminho do admin, HTTPS, limites de sessão e de frequência), lidas em [`config/settings.py`](config/settings.py). Sem configuração, o modo de produção não liga a depuração e exige `REVIEW_SECRET_KEY`.
