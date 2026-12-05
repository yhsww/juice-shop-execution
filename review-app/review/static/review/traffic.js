// Visualização das chamadas de API de um cenário.
// Nada de HTML dinâmico: todo texto entra por textContent, por causa do Trusted Types (CSP).
(() => {
  const raiz = document.querySelector("[data-traffic-url]");
  if (!raiz) return;

  const estado = raiz.querySelector("[data-traffic-state]");
  const visao = raiz.querySelector(".traffic-view");
  const lista = raiz.querySelector("[data-traffic-list]");
  const detalhe = raiz.querySelector("[data-traffic-detail]");
  const filtro = raiz.querySelector("[data-traffic-filter]");
  const filtroStatus = raiz.querySelector("[data-traffic-status]");

  let chamadas = [];
  let atual = null;
  let aba = "requisicao";

  function el(tag, attrs, ...filhos) {
    const n = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (k === "texto") n.textContent = v;
      else if (k === "classe") n.className = v;
      else n.setAttribute(k, v);
    }
    for (const f of filhos) if (f) n.append(f);
    return n;
  }

  const classeStatus = (s) => (s >= 500 ? "ruim" : s >= 400 ? "alerta" : s >= 200 && s < 300 ? "ok" : "neutro");

  function visiveis() {
    const termo = filtro.value.trim().toLowerCase();
    const grupo = filtroStatus.value;
    return chamadas.filter((c) => {
      const casaTermo = !termo || c.caminho.toLowerCase().includes(termo) || c.metodo.toLowerCase().includes(termo);
      const casaStatus = !grupo || String(Math.floor(c.status / 100)) === grupo;
      return casaTermo && casaStatus;
    });
  }

  function pintarLista() {
    const itens = visiveis();
    if (!itens.length) {
      lista.replaceChildren(el("li", { classe: "muted small", texto: "Nenhuma chamada com esse filtro." }));
      return;
    }
    lista.replaceChildren(...itens.map((c) => el("li", null,
      el("button", {
        type: "button",
        classe: "traffic-item" + (c === atual ? " ativo" : ""),
        "data-n": String(c.n),
        "aria-pressed": String(c === atual),
      },
        el("span", { classe: "traffic-met", texto: c.metodo }),
        el("span", { classe: "traffic-rota", texto: c.caminho, title: c.caminho }),
        el("span", { classe: "traffic-st " + classeStatus(c.status), texto: String(c.status) })
      )
    )));
  }

  // Nó recursivo: objetos e listas viram <details> recolhíveis; valores viram linhas coloridas.
  function noJson(rotulo, valor, prof) {
    const chave = rotulo === null ? null : el("span", { classe: "jk", texto: rotulo });
    if (valor !== null && typeof valor === "object") {
      const ehLista = Array.isArray(valor);
      const itens = ehLista ? valor.map((v, i) => [String(i), v]) : Object.entries(valor);
      const bloco = el("details", { classe: "jn" });
      if (prof < 2) bloco.open = true;
      bloco.append(el("summary", null,
        chave || el("span", { texto: "raiz" }),
        el("span", { classe: "muted small", texto: ehLista ? " [" + itens.length + "]" : " {" + itens.length + "}" })
      ));
      for (const [k, v] of itens) {
        bloco.append(el("div", { classe: "jrecuo" }, noJson(ehLista ? "[" + k + "]" : k, v, prof + 1)));
      }
      return bloco;
    }
    const classe = valor === null ? "jnulo" : typeof valor === "string" ? "jtexto" : typeof valor === "number" ? "jnum" : "jbool";
    const texto = typeof valor === "string" ? JSON.stringify(valor) : String(valor);
    return el("div", { classe: "jlinha" },
      chave, chave ? el("span", { texto: ": " }) : null,
      el("span", { classe: classe, texto: texto })
    );
  }

  function blocoCorpo(parte, titulo) {
    const corpo = parte.corpo;
    if (!corpo) return el("p", { classe: "muted small", texto: "Sem corpo nesta mensagem." });
    const copiavel = corpo.formato === "json" ? JSON.stringify(corpo.dados, null, 2) : corpo.texto;
    const copiar = el("button", { type: "button", classe: "btn secondary small", "data-copiar": "1", texto: "Copiar" });
    copiar.dataset.texto = copiavel;
    const cabeca = el("div", { classe: "traffic-corpo-cabeca" },
      el("span", { classe: "muted small", texto: titulo + " · " + (corpo.formato === "json" ? "JSON" : "texto") }),
      copiar
    );
    const conteudo = corpo.formato === "json"
      ? el("div", { classe: "jraiz" }, noJson(null, corpo.dados, 0))
      : el("pre", { classe: "traffic-texto", texto: corpo.texto });
    const nota = corpo.truncado ? el("p", { classe: "muted small", texto: "Corpo cortado para exibição." }) : null;
    return el("div", null, cabeca, conteudo, nota);
  }

  function tabelaCabecalhos() {
    const grupo = (titulo, lista) => el("div", { classe: "traffic-grupo" },
      el("h3", { texto: titulo }),
      lista.length
        ? el("dl", { classe: "traffic-cabecalhos" }, ...lista.flatMap((h) => [
            el("dt", { texto: h.nome }), el("dd", { texto: h.valor }),
          ]))
        : el("p", { classe: "muted small", texto: "Nenhum cabeçalho." })
    );
    return el("div", null,
      grupo("Requisição", atual.requisicao.cabecalhos),
      grupo("Resposta", atual.resposta.cabecalhos)
    );
  }

  function pintarDetalhe() {
    if (!atual) {
      detalhe.replaceChildren(el("p", { classe: "muted", texto: "Escolha uma chamada à esquerda." }));
      return;
    }
    const abas = [["requisicao", "Requisição"], ["resposta", "Resposta"], ["cabecalhos", "Cabeçalhos"]];
    const barra = el("div", { classe: "traffic-abas", role: "tablist" }, ...abas.map(([id, rotulo]) =>
      el("button", {
        type: "button", role: "tab", classe: "traffic-aba" + (aba === id ? " ativo" : ""),
        "data-aba": id, "aria-selected": String(aba === id), texto: rotulo,
      })
    ));
    const cabeca = el("div", { classe: "traffic-cabeca" },
      el("span", { classe: "traffic-met", texto: atual.metodo }),
      el("span", { classe: "traffic-url", texto: atual.url, title: atual.url }),
      el("span", { classe: "traffic-st " + classeStatus(atual.status), texto: atual.status + " · " + atual.tempo_ms + " ms" })
    );
    let corpo;
    if (aba === "cabecalhos") corpo = tabelaCabecalhos();
    else if (aba === "resposta") corpo = blocoCorpo(atual.resposta, "Resposta " + (atual.resposta.tipo || ""));
    else corpo = blocoCorpo(atual.requisicao, "Requisição");
    detalhe.replaceChildren(cabeca, barra, corpo);
  }

  function resumo() {
    const erros = chamadas.filter((c) => c.status >= 400).length;
    return chamadas.length + " chamadas" + (erros ? " · " + erros + " com erro" : "");
  }

  lista.addEventListener("click", (ev) => {
    const botao = ev.target.closest("button[data-n]");
    if (!botao) return;
    atual = chamadas.find((c) => String(c.n) === botao.dataset.n) || null;
    pintarLista();
    pintarDetalhe();
  });

  lista.addEventListener("keydown", (ev) => {
    if (ev.key !== "ArrowDown" && ev.key !== "ArrowUp") return;
    const botoes = [...lista.querySelectorAll("button[data-n]")];
    const i = botoes.indexOf(document.activeElement);
    if (i < 0) return;
    const proximo = botoes[Math.min(botoes.length - 1, Math.max(0, i + (ev.key === "ArrowDown" ? 1 : -1)))];
    ev.preventDefault();
    proximo.focus();
    proximo.click();
  });

  detalhe.addEventListener("click", (ev) => {
    const abaBotao = ev.target.closest("button[data-aba]");
    if (abaBotao) {
      aba = abaBotao.dataset.aba;
      pintarDetalhe();
      return;
    }
    const copiar = ev.target.closest("button[data-copiar]");
    if (copiar && navigator.clipboard) {
      navigator.clipboard.writeText(copiar.dataset.texto).then(() => {
        copiar.textContent = "Copiado";
        setTimeout(() => { copiar.textContent = "Copiar"; }, 1500);
      });
    }
  });

  filtro.addEventListener("input", pintarLista);
  filtroStatus.addEventListener("change", pintarLista);

  fetch(raiz.dataset.trafficUrl, { credentials: "same-origin", headers: { Accept: "application/json" } })
    .then((r) => {
      if (!r.ok) throw new Error("status " + r.status);
      return r.json();
    })
    .then((dados) => {
      chamadas = dados.chamadas || [];
      estado.textContent = resumo();
      visao.hidden = false;
      atual = chamadas[0] || null;
      pintarLista();
      pintarDetalhe();
    })
    .catch(() => {
      estado.textContent = "Não foi possível carregar as chamadas.";
    });
})();
