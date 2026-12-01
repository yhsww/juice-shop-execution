# Revisão de Cenários

Site em Django para revisar os 140 cenários de teste do Juice Shop. Duas pessoas avaliam cada cenário sem ver a resposta uma da outra, e uma moderação compara as avaliações passo a passo.

![Tela de entrada](https://raw.githubusercontent.com/yhsww/juice-shop-execution/main/review-app/docs/imagens/entrar-novo.png)

## Como funciona

Cada cenário aparece com o texto, as capturas de tela e as chamadas de API de cada passo. Os avaliadores A e B dão um veredito (conforme, conforme com ressalvas ou não conforme), comentam o cenário e, se quiserem, cada passo. Um não tem acesso ao que o outro escreveu: o filtro é feito no servidor, e há um teste que quebra esse filtro de propósito para garantir que o vazamento seria detectado.

A moderação vê as duas avaliações lado a lado, deixa notas nas capturas e nos endpoints, pede revisões e conversa com cada avaliador separadamente. Também é ela que convida os avaliadores e suspende o acesso quando precisa. A administração só cuida de contas.

Os dashboards mostram o andamento de cada avaliador e a concordância entre eles ao longo do tempo, incluindo o kappa de Cohen.

![Dashboards da moderação](https://raw.githubusercontent.com/yhsww/juice-shop-execution/main/review-app/docs/imagens/dashboards.jpg)

Toda alteração numa avaliação gera uma revisão numerada, e logins, aberturas de cenário e salvamentos ficam num registro de auditoria que o próprio banco (por triggers no SQLite) impede de alterar ou apagar.

## Rodando localmente

```powershell
pip install -r requirements-dev.txt
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

O `seed_demo` cria as contas `avaliador_a`, `avaliador_b` e `moderador` e mostra a senha no terminal. Ele só funciona em modo de desenvolvimento.

O `requirements-dev.txt` inclui o necessário para os testes e para o HTTPS local; no servidor, basta o `requirements.txt`.

Para testar com HTTPS, `python manage.py runhttps` sobe o site em `https://localhost:8443` com um certificado que só vale para localhost.

## Segurança

O site foi pensado para ficar na internet. Em produção ele força HTTPS com HSTS, usa CSP com Trusted Types, recusa requisições vindas de outros sites (Fetch Metadata), usa cookies `__Host-`, esconde o painel de administração, bloqueia o login depois de várias tentativas erradas e limita a frequência de gravações.

As configurações vêm de variáveis de ambiente `REVIEW_*`, lidas em [config/settings.py](https://github.com/yhsww/juice-shop-execution/blob/main/review-app/config/settings.py). Sem elas, o modo de produção se recusa a subir sem uma `REVIEW_SECRET_KEY`.

## Testes

```powershell
python manage.py test review
```

## Código

```text
config/              settings, urls e wsgi
review/views.py      telas de avaliação e moderação
review/team.py       gestão dos avaliadores
review/chat.py       conversas e notas da moderação
review/catalog.py    leitura dos cenários e evidências
review/metrics.py    concordância e kappa
review/audit.py      registro de auditoria
review/templates/    páginas
review/static/       css e js
review/tests.py      testes
```

O site só lê os arquivos de `scenarios/` e `reports/`; nada ali é alterado.
