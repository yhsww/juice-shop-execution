// review-app · comportamento leve, sem bibliotecas.
(function () {
  "use strict";

  // Mantém o título atual junto à marca no cabeçalho compacto.
  const mobilePageTitle = document.querySelector("[data-mobile-page-title]");
  if (mobilePageTitle) {
    const heading = document.querySelector("main h1");
    mobilePageTitle.textContent = (heading && heading.textContent.trim()) || mobilePageTitle.dataset.fallback || "";
  }

  // Busca instantânea na lista de cenários (filtra os cartões já carregados).
  const search = document.querySelector("[data-search]");
  if (search) {
    const rows = Array.from(document.querySelectorAll("[data-row]"));
    const groups = Array.from(document.querySelectorAll("[data-group]"));
    const empty = document.querySelector("[data-empty]");
    const evaluatorFilter = document.querySelector("[data-evaluator-list-filter]");
    const filterRows = () => {
      const q = search.value.trim().toLowerCase();
      const evaluator = evaluatorFilter ? evaluatorFilter.value : "all";
      let shown = 0;
      rows.forEach((row) => {
        const textHit = !q || row.dataset.row.includes(q);
        const hasA = row.dataset.evalA === "1";
        const hasB = row.dataset.evalB === "1";
        const evaluatorHit = evaluator === "all"
          || (evaluator === "a" && hasA)
          || (evaluator === "b" && hasB)
          || (evaluator === "both" && hasA && hasB)
          || (evaluator === "none" && !hasA && !hasB);
        const hit = textHit && evaluatorHit;
        row.hidden = !hit;
        if (hit) shown += 1;
      });
      groups.forEach((group) => {
        group.hidden = !group.querySelector("[data-row]:not([hidden])");
      });
      if (empty) empty.hidden = shown > 0;
    };
    search.addEventListener("input", filterRows);
    if (evaluatorFilter) evaluatorFilter.addEventListener("change", filterRows);
  }

  // Ampliar capturas de tela.
  const dialog = document.querySelector("dialog.lightbox");
  if (dialog) {
    const img = dialog.querySelector("img");
    // Delegado: continua funcionando depois que a moderação troca o cenário sem recarregar.
    document.addEventListener("click", (event) => {
      const button = event.target.closest("[data-zoom]");
      if (!button) return;
      img.src = button.dataset.zoom;
      img.alt = button.querySelector("img")?.alt || "";
      dialog.showModal();
    });
    dialog.addEventListener("click", () => dialog.close());
  }

  // Filtros que se aplicam ao mudar (sem botão "Aplicar"); substitui onchange inline, bloqueado pela CSP.
  document.querySelectorAll("[data-autosubmit]").forEach((field) => {
    field.addEventListener("change", () => field.form && field.form.submit());
  });

  // Abas da tela do moderador (Comparação | Cenário e evidências).
  const tabs = Array.from(document.querySelectorAll("[data-tab]"));
  if (tabs.length) {
    const show = (name) => {
      tabs.forEach((tab) => tab.setAttribute("aria-selected", String(tab.dataset.tab === name)));
      document.querySelectorAll("[data-panel]").forEach((panel) => { panel.hidden = panel.dataset.panel !== name; });
      document.querySelectorAll("[data-only-tab]").forEach((el) => { el.hidden = el.dataset.onlyTab !== name; });
    };
    tabs.forEach((tab) => tab.addEventListener("click", () => {
      show(tab.dataset.tab);
      history.replaceState(null, "", "#" + tab.dataset.tab);
    }));
    // Abre a aba que contém o alvo do link (#passo-3, #ev-2, #resultado…).
    const hashTarget = () => {
      if (location.hash.length < 2) return null;
      try { return document.getElementById(decodeURIComponent(location.hash.slice(1))); } catch (e) { return null; }
    };
    const reveal = () => {
      const target = hashTarget();
      const panel = target ? target.closest("[data-panel]") : null;
      show(panel ? panel.dataset.panel : "comparacao");
      if (target && panel && target !== panel) target.scrollIntoView();
    };
    window.addEventListener("hashchange", reveal);
    reveal();
  }

  // Comparação A | B do moderador: preferências locais, filtros e navegação por passos.
  const comparison = document.querySelector("[data-comparison]");
  if (comparison) {
    const rows = Array.from(comparison.querySelectorAll("[data-compare-step]"));
    const commentFilter = comparison.querySelector("[data-comment-filter]");
    const evidenceFilter = comparison.querySelector("[data-evidence-filter]");
    const stepSearch = comparison.querySelector("[data-step-search]");
    const clearFilters = comparison.querySelector("[data-clear-step-filters]");
    const count = comparison.querySelector("[data-step-count]");
    const empty = comparison.querySelector("[data-compare-empty]");
    const storage = {
      get(key) { try { return localStorage.getItem("review-compare-" + key); } catch (_) { return null; } },
      set(key, value) { try { localStorage.setItem("review-compare-" + key, value); } catch (_) { /* armazenamento opcional */ } },
    };
    const wide = window.matchMedia("(min-width: 1200px)");
    const mobile = window.matchMedia("(max-width: 767px)");
    const controlsMenu = comparison.querySelector(".controls-menu");
    const syncControlsMenu = () => { if (controlsMenu) controlsMenu.open = !mobile.matches; };
    syncControlsMenu();
    mobile.addEventListener?.("change", syncControlsMenu);
    const allowedLayouts = ["lado-a-lado", "empilhado", "so-a", "so-b"];
    const savedLayout = storage.get("layout");
    comparison.dataset.layout = allowedLayouts.includes(savedLayout)
      ? savedLayout : (wide.matches ? "lado-a-lado" : "empilhado");
    comparison.dataset.mobileSide = storage.get("mobile-side") === "b" ? "b" : "a";
    comparison.dataset.density = storage.get("density") === "compacto" ? "compacto" : "confortavel";
    comparison.dataset.differences = storage.get("differences") === "1" ? "1" : "0";
    comparison.dataset.evidenceHidden = storage.get("evidence-hidden") === "1" ? "1" : "0";

    const setLayout = (layout, persist = true) => {
      if (!allowedLayouts.includes(layout)) return;
      comparison.dataset.layout = layout;
      comparison.querySelectorAll("[data-layout-choice]").forEach((button) => {
        button.setAttribute("aria-pressed", String(button.dataset.layoutChoice === layout));
      });
      if (persist) storage.set("layout", layout);
    };
    comparison.querySelectorAll("[data-layout-choice]").forEach((button) => {
      button.addEventListener("click", () => setLayout(button.dataset.layoutChoice));
    });
    comparison.querySelectorAll("[data-mobile-choice]").forEach((button) => {
      button.setAttribute("aria-pressed", String(button.dataset.mobileChoice === comparison.dataset.mobileSide));
      button.addEventListener("click", () => {
        comparison.dataset.mobileSide = button.dataset.mobileChoice;
        comparison.querySelectorAll("[data-mobile-choice]").forEach((choice) => choice.setAttribute("aria-pressed", String(choice === button)));
        storage.set("mobile-side", button.dataset.mobileChoice);
      });
    });
    const setResponsiveLayout = () => {
      if (!storage.get("layout")) setLayout(wide.matches ? "lado-a-lado" : "empilhado", false);
      comparison.dataset.isMobile = String(mobile.matches);
    };
    wide.addEventListener?.("change", setResponsiveLayout);
    mobile.addEventListener?.("change", setResponsiveLayout);
    setResponsiveLayout();

    const clearMarks = (root) => {
      root.querySelectorAll("mark[data-search-mark]").forEach((mark) => mark.replaceWith(document.createTextNode(mark.textContent || "")));
      root.normalize();
    };
    const markText = (root, query) => {
      if (!query) return;
      const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, {
        acceptNode(node) {
          if (!node.nodeValue || !node.nodeValue.toLowerCase().includes(query)) return NodeFilter.FILTER_REJECT;
          if (node.parentElement?.closest("textarea, button, summary, mark")) return NodeFilter.FILTER_REJECT;
          return NodeFilter.FILTER_ACCEPT;
        },
      });
      const textNodes = [];
      while (walker.nextNode()) textNodes.push(walker.currentNode);
      textNodes.forEach((node) => {
        const value = node.nodeValue || "";
        const lower = value.toLowerCase();
        const fragment = document.createDocumentFragment();
        let start = 0;
        let found = lower.indexOf(query, start);
        while (found !== -1) {
          fragment.append(document.createTextNode(value.slice(start, found)));
          const mark = document.createElement("mark");
          mark.dataset.searchMark = "1";
          mark.textContent = value.slice(found, found + query.length);
          fragment.append(mark);
          start = found + query.length;
          found = lower.indexOf(query, start);
        }
        fragment.append(document.createTextNode(value.slice(start)));
        node.replaceWith(fragment);
      });
    };
    const applyStepFilters = () => {
      const commentMode = commentFilter?.value || "all";
      const evidenceMode = evidenceFilter?.value || "all";
      const query = stepSearch?.value.trim().toLocaleLowerCase("pt-BR") || "";
      let visible = 0;
      rows.forEach((row) => {
        clearMarks(row);
        const hasA = row.dataset.hasA === "1";
        const hasB = row.dataset.hasB === "1";
        const commentMatch = commentMode === "all"
          || (commentMode === "a" && hasA)
          || (commentMode === "b" && hasB)
          || (commentMode === "both" && hasA && hasB)
          || (commentMode === "single" && hasA !== hasB)
          || (commentMode === "none" && !hasA && !hasB);
        const evidenceMatch = evidenceMode === "all"
          || (evidenceMode === "screenshot" && row.dataset.hasScreenshot === "1")
          || (evidenceMode === "network" && row.dataset.hasNetwork === "1");
        const textMatch = !query || row.textContent.toLocaleLowerCase("pt-BR").includes(query);
        row.hidden = !(commentMatch && evidenceMatch && textMatch);
        if (!row.hidden) { visible += 1; markText(row, query); }
      });
      const filtering = commentMode !== "all" || evidenceMode !== "all" || Boolean(query);
      if (clearFilters) clearFilters.hidden = !filtering;
      if (count) count.textContent = `${visible} de ${rows.length} passos`;
      if (empty) empty.hidden = visible > 0;
    };
    [commentFilter, evidenceFilter].filter(Boolean).forEach((field) => field.addEventListener("change", applyStepFilters));
    if (stepSearch) stepSearch.addEventListener("input", applyStepFilters);
    clearFilters?.addEventListener("click", () => {
      if (commentFilter) commentFilter.value = "all";
      if (evidenceFilter) evidenceFilter.value = "all";
      if (stepSearch) stepSearch.value = "";
      applyStepFilters();
      stepSearch?.focus();
    });
    applyStepFilters();

    const collapseAll = comparison.querySelector("[data-collapse-all]");
    collapseAll?.addEventListener("click", () => {
      const expand = collapseAll.getAttribute("aria-expanded") !== "true";
      rows.forEach((row) => { row.dataset.collapsed = String(!expand); });
      collapseAll.setAttribute("aria-expanded", String(expand));
      collapseAll.textContent = expand ? "Recolher passos" : "Expandir passos";
    });
    const differences = comparison.querySelector("[data-highlight-differences]");
    differences?.addEventListener("click", () => {
      const active = comparison.dataset.differences !== "1";
      comparison.dataset.differences = active ? "1" : "0";
      differences.setAttribute("aria-pressed", String(active));
      storage.set("differences", active ? "1" : "0");
    });
    if (differences) differences.setAttribute("aria-pressed", String(comparison.dataset.differences === "1"));
    const density = comparison.querySelector("[data-density]");
    density?.addEventListener("click", () => {
      const compact = comparison.dataset.density !== "compacto";
      comparison.dataset.density = compact ? "compacto" : "confortavel";
      density.setAttribute("aria-pressed", String(compact));
      density.textContent = compact ? "Modo confortável" : "Modo compacto";
      storage.set("density", compact ? "compacto" : "confortavel");
    });
    if (density) {
      const compact = comparison.dataset.density === "compacto";
      density.setAttribute("aria-pressed", String(compact));
      density.textContent = compact ? "Modo confortável" : "Modo compacto";
    }
    const evidenceVisibility = comparison.querySelector("[data-evidence-visibility]");
    evidenceVisibility?.addEventListener("click", () => {
      const hidden = comparison.dataset.evidenceHidden !== "1";
      comparison.dataset.evidenceHidden = hidden ? "1" : "0";
      evidenceVisibility.setAttribute("aria-pressed", String(!hidden));
      evidenceVisibility.textContent = hidden ? "Mostrar evidências" : "Ocultar evidências";
      storage.set("evidence-hidden", hidden ? "1" : "0");
    });
    if (evidenceVisibility) {
      const hidden = comparison.dataset.evidenceHidden === "1";
      evidenceVisibility.setAttribute("aria-pressed", String(!hidden));
      evidenceVisibility.textContent = hidden ? "Mostrar evidências" : "Ocultar evidências";
    }
    const expandedButton = comparison.querySelector("[data-expanded-view]");
    const expandedBar = comparison.querySelector("[data-expanded-bar]");
    const setExpanded = (expanded) => {
      comparison.classList.toggle("is-expanded", expanded);
      document.body.classList.toggle("comparison-expanded", expanded);
      if (expandedBar) expandedBar.hidden = !expanded;
      if (expandedButton) {
        expandedButton.setAttribute("aria-pressed", String(expanded));
        expandedButton.textContent = expanded ? "Restaurar" : "Ampliar";
      }
      storage.set("expanded", expanded ? "1" : "0");
    };
    expandedButton?.addEventListener("click", () => setExpanded(!comparison.classList.contains("is-expanded")));
    if (storage.get("expanded") === "1") setExpanded(true);

    const jumpToStep = (direction) => {
      const visibleRows = rows.filter((row) => !row.hidden);
      if (!visibleRows.length) return;
      let activeIndex = visibleRows.findIndex((row) => row.dataset.current === "true");
      if (activeIndex < 0) activeIndex = direction > 0 ? -1 : visibleRows.length;
      activeIndex = Math.max(0, Math.min(visibleRows.length - 1, activeIndex + direction));
      rows.forEach((row) => { row.dataset.current = "false"; });
      visibleRows[activeIndex].dataset.current = "true";
      visibleRows[activeIndex].scrollIntoView({ block: "center", behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
    };
    const shortcutStatus = comparison.querySelector("[data-shortcut-status]");
    document.addEventListener("keydown", (event) => {
      if (isTyping() || event.altKey || event.ctrlKey || event.metaKey) return;
      if (event.key === "j" || event.key === "J") { event.preventDefault(); jumpToStep(1); }
      else if (event.key === "k" || event.key === "K") { event.preventDefault(); jumpToStep(-1); }
      else if (event.key === "f" || event.key === "F") { event.preventDefault(); setExpanded(!comparison.classList.contains("is-expanded")); }
      else if (event.key === "[") { if (pager?.dataset.prev) window.location.href = pager.dataset.prev; }
      else if (event.key === "]") { if (pager?.dataset.next) window.location.href = pager.dataset.next; }
      else if (event.key === "?") {
        const help = comparison.querySelector(".shortcut-help");
        if (help) { help.open = !help.open; help.querySelector("summary")?.focus(); }
        if (shortcutStatus) shortcutStatus.textContent = help?.open ? "Atalhos exibidos." : "Atalhos ocultos.";
      }
      else return;
    });
  }

  // Rolagem sincronizada entre as metades A e B (proporcional).
  const panes = Array.from(document.querySelectorAll("[data-pane] .pane-body"));
  const sync = document.querySelector("[data-sync-scroll]");
  if (panes.length === 2) {
    let lock = false;
    panes.forEach((pane, i) => pane.addEventListener("scroll", () => {
      if (lock || (sync && !sync.checked)) return;
      const other = panes[1 - i];
      const ratio = pane.scrollTop / Math.max(1, pane.scrollHeight - pane.clientHeight);
      lock = true;
      other.scrollTop = ratio * (other.scrollHeight - other.clientHeight);
      requestAnimationFrame(() => { lock = false; });
    }));
  }

  // Navegação J/K entre cenários (fora de campos de texto).
  const pager = document.querySelector("[data-prev], [data-next]");
  const isTyping = () => (
    /^(TEXTAREA|INPUT|SELECT)$/.test(document.activeElement?.tagName || "")
    && document.activeElement.type !== "radio"
  ) || Boolean(document.activeElement?.isContentEditable);

  // Textareas crescem com o conteúdo.
  document.querySelectorAll("textarea").forEach((area) => {
    const fit = () => { area.style.height = "auto"; area.style.height = area.scrollHeight + 2 + "px"; };
    area.addEventListener("input", fit);
    fit();
  });

  // Formulário de avaliação: atalhos e aviso de alterações não salvas.
  const form = document.querySelector("form[data-evaluation]");
  if (!form) {
    if (pager && !comparison) document.addEventListener("keydown", (event) => navigate(event));
    return;
  }
  const saveState = form.querySelector("[data-save-state]");
  const markDirty = () => {
    dirty = true;
    if (saveState) { saveState.textContent = "● Alterações não salvas"; saveState.classList.add("dirty"); }
  };

  let dirty = false;
  form.addEventListener("input", markDirty);
  form.addEventListener("change", markDirty);
  form.addEventListener("submit", () => { dirty = false; });
  window.addEventListener("beforeunload", (event) => {
    if (dirty) { event.preventDefault(); event.returnValue = ""; }
  });

  const radios = Array.from(form.querySelectorAll("input[name=verdict]"));
  const saveNext = form.querySelector("button[name=save_next]");
  document.addEventListener("keydown", (event) => {
    const typing = isTyping();
    if ((event.ctrlKey || event.metaKey) && event.key === "Enter") {
      event.preventDefault();
      if (saveNext) saveNext.click(); else form.requestSubmit();
      return;
    }
    if (typing || event.altKey || event.ctrlKey || event.metaKey) return;
    if (navigate(event)) return;
    const index = ["1", "2", "3"].indexOf(event.key);
    if (index >= 0 && radios[index]) {
      radios[index].checked = true;
      radios[index].dispatchEvent(new Event("change", { bubbles: true }));
    }
  });

  function navigate(event) {
    const current = document.querySelector("[data-prev], [data-next]");  // o atual, mesmo após troca sem recarregar
    if (!current || isTyping() || event.altKey || event.ctrlKey || event.metaKey) return false;
    const target = event.key === "j" ? current.dataset.prev : event.key === "k" ? current.dataset.next : "";
    if (!target) return false;
    if (window.reviewNavigate && window.reviewNavigate(target)) return true;  // moderação: sem sair da tela cheia
    window.location.href = target;  // beforeunload avisa se houver alterações não salvas
    return true;
  }
})();

// Mostrar/ocultar senha enquanto digita: olho aberto/fechado.
(function () {
  var NS = "http://www.w3.org/2000/svg";
  function eye(open) {
    var svg = document.createElementNS(NS, "svg");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("aria-hidden", "true");
    var paths = open
      ? ["M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z", "M12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6z"]
      : ["M3 3l18 18", "M10.6 5.1A10.8 10.8 0 0 1 12 5c6.4 0 10 7 10 7a17.6 17.6 0 0 1-3.2 4.2", "M6.6 6.6C3.9 8.4 2 12 2 12s3.6 7 10 7c1.9 0 3.6-.6 5-1.5", "M9.9 9.9a3 3 0 0 0 4.2 4.2"];
    paths.forEach(function (d) {
      var path = document.createElementNS(NS, "path");
      path.setAttribute("d", d);
      svg.appendChild(path);
    });
    return svg;
  }
  document.querySelectorAll('input[type="password"]').forEach(function (input) {
    var wrap = document.createElement("div");
    wrap.className = "password-wrap";
    input.parentNode.insertBefore(wrap, input);
    wrap.appendChild(input);
    var button = document.createElement("button");
    button.type = "button";
    button.className = "password-toggle";
    button.setAttribute("aria-label", "Mostrar senha");
    button.setAttribute("title", "Mostrar senha");
    button.setAttribute("aria-pressed", "false");
    button.appendChild(eye(false));
    button.addEventListener("click", function () {
      var show = input.type === "password";
      input.type = show ? "text" : "password";
      var label = show ? "Ocultar senha" : "Mostrar senha";
      button.setAttribute("aria-label", label);
      button.setAttribute("title", label);
      button.setAttribute("aria-pressed", show ? "true" : "false");
      button.replaceChildren(eye(show));
      input.focus();
    });
    wrap.appendChild(button);
  });
})();

// Copiar link (convites e redefinição de senha).
(function () {
  document.querySelectorAll("[data-copy-target]").forEach(function (button) {
    button.addEventListener("click", function () {
      var input = document.getElementById(button.getAttribute("data-copy-target"));
      if (!input) return;
      input.select();
      var done = function () { button.textContent = "Copiado"; setTimeout(function () { button.textContent = "Copiar link"; }, 2000); };
      if (navigator.clipboard) navigator.clipboard.writeText(input.value).then(done, function () { document.execCommand("copy"); done(); });
      else { document.execCommand("copy"); done(); }
    });
  });
  document.querySelectorAll("[data-select-on-focus]").forEach(function (input) {
    input.addEventListener("focus", function () { input.select(); });
  });
})();

// Relatório final: abre a janela de impressão do navegador (dali sai o PDF).
(function () {
  document.querySelectorAll("[data-print]").forEach(function (button) {
    button.addEventListener("click", function () { window.print(); });
  });
})();

// Moderação: colunas recolhíveis, tela inteira e troca de cenário sem recarregar
// (anterior/próximo, lista lateral, J/K, Só A/B), para não sair da tela cheia.
(function () {
  var shell = document.querySelector(".mod-review");
  if (!shell) return;
  function stored(key) { try { return localStorage.getItem("review-panel-" + key); } catch (_) { return null; } }
  function store(key, value) { try { localStorage.setItem("review-panel-" + key, value); } catch (_) { /* opcional */ } }
  function focusOn() { return shell.getAttribute("data-focus") === "on"; }

  // Estado dos botões, refeito a cada troca de conteúdo.
  function sync() {
    ["nav", "tools"].forEach(function (key) {
      var closed = shell.getAttribute("data-" + key) === "closed";
      document.querySelectorAll('[data-panel-toggle="' + key + '"]').forEach(function (button) {
        button.setAttribute("aria-expanded", closed ? "false" : "true");
        button.setAttribute("aria-pressed", closed ? "true" : "false");
      });
    });
    document.querySelectorAll("[data-fullscreen]").forEach(function (button) {
      button.setAttribute("aria-pressed", focusOn() ? "true" : "false");
      var label = button.querySelector("[data-fullscreen-label]");
      if (label) label.textContent = focusOn() ? "Sair da tela inteira" : "Tela inteira";
    });
  }
  function setPanel(key, closed) {
    if (closed) { shell.setAttribute("data-" + key, "closed"); } else { shell.removeAttribute("data-" + key); }
  }
  function setFocus(on) {
    if (on) { shell.setAttribute("data-focus", "on"); } else { shell.removeAttribute("data-focus"); }
    document.documentElement.classList.toggle("is-focus", on);
    try { sessionStorage.setItem("review-focus", on ? "on" : "off"); } catch (_) { /* opcional */ }
    sync();
  }
  // Celular e tablet: lista e ferramentas viram painéis que sobem da base da tela.
  var compact = window.matchMedia("(max-width: 980px)");
  var opener = null;
  function sheet() { return shell.getAttribute("data-sheet"); }
  function setSheet(name) {
    if (name && compact.matches) { shell.setAttribute("data-sheet", name); } else { name = null; shell.removeAttribute("data-sheet"); }
    document.documentElement.classList.toggle("has-sheet", !!name);
    document.querySelectorAll(".topbar, .mr-main, .mr-bar").forEach(function (part) { part.inert = !!name; });
    shell.querySelectorAll("[data-sheet-open]").forEach(function (button) {
      button.setAttribute("aria-expanded", button.getAttribute("data-sheet-open") === name ? "true" : "false");
    });
    var panel = name ? document.getElementById("mr-" + name) : null;
    if (panel) {
      panel.scrollTop = 0;
      var current = name === "nav" ? panel.querySelector(".mr-list a[aria-current]") : null;
      if (current) panel.scrollTop = current.offsetTop - panel.clientHeight / 2;
      var close = panel.querySelector("[data-sheet-close]");
      if (close) close.focus({ preventScroll: true });
    } else if (opener) {
      var back = shell.querySelector('[data-sheet-open="' + opener + '"]');
      opener = null;
      if (back && compact.matches) back.focus({ preventScroll: true });
    }
  }
  // Depois de enviar algo das ferramentas, a página volta com o painel aberto no lugar certo.
  function openSheetForHash() {
    var target = location.hash ? document.getElementById(location.hash.slice(1)) : null;
    if (!target || !compact.matches || !target.closest(".mr-tools")) return;
    setSheet("tools");
    target.scrollIntoView({ block: "start" });
  }
  compact.addEventListener("change", function () {
    opener = null;
    setSheet(null);
    if (compact.matches) setFocus(false);
  });
  function currentStep() {
    var rows = shell.querySelectorAll(".mr-step-row");
    for (var i = 0; i < rows.length; i += 1) {
      var box = rows[i].getBoundingClientRect();
      if (box.bottom > 140) return box.top < 160 ? rows[i].getAttribute("data-step") : null;
    }
    return null;
  }

  setPanel("nav", stored("nav") === "closed");
  setPanel("tools", stored("tools") === "closed");
  // Depois de enviar um formulário (a página recarrega), a comparação continua ocupando a janela.
  var keepFocus = false;
  try { keepFocus = sessionStorage.getItem("review-focus") === "on"; } catch (_) { /* opcional */ }
  setFocus(keepFocus && !compact.matches);
  openSheetForHash();

  document.addEventListener("click", function (event) {
    var toggle = event.target.closest("[data-panel-toggle]");
    if (toggle) {
      var key = toggle.getAttribute("data-panel-toggle");
      var closed = shell.getAttribute("data-" + key) !== "closed";
      setPanel(key, closed);
      store(key, closed ? "closed" : "open");
      sync();
      return;
    }
    var open = event.target.closest("[data-sheet-open]");
    if (open) { opener = open.getAttribute("data-sheet-open"); setSheet(opener); return; }
    if (event.target.closest("[data-sheet-close]")) { setSheet(null); return; }
    if (event.target.closest("[data-fullscreen]")) {
      var on = !focusOn();
      setFocus(on);
      if (on && document.documentElement.requestFullscreen) {
        document.documentElement.requestFullscreen().catch(function () { /* fica só o modo foco */ });
      } else if (!on && document.fullscreenElement) {
        document.exitFullscreen();
      }
      return;
    }
    // Links para outro cenário (ou Só A / Só B / domínio) dentro da tela: troca sem recarregar.
    var link = event.target.closest("a[href]");
    if (!link || !shell.contains(link) || event.ctrlKey || event.metaKey || event.shiftKey || event.button !== 0) return;
    var url = new URL(link.href, location.href);
    if (url.origin !== location.origin || !DETAIL.test(url.pathname)) {
      try { sessionStorage.setItem("review-focus", "off"); } catch (_) { /* opcional */ }  // saiu da comparação
      return;
    }
    if (url.pathname === location.pathname && url.search === location.search && url.hash) return;  // âncora na mesma tela
    event.preventDefault();
    load(url.href, true);
  });
  document.addEventListener("fullscreenchange", function () {
    if (!document.fullscreenElement && focusOn()) setFocus(false);
  });
  document.addEventListener("keydown", function (event) {
    if (event.key === "Escape" && sheet()) { setSheet(null); return; }
    if (event.key === "Escape" && focusOn() && !document.fullscreenElement) setFocus(false);
  });

  var DETAIL = /^\/moderacao\/cenarios\/[^/]+\/$/;
  var loading = false;
  var shownPath = location.pathname;
  function load(url, push) {
    if (loading) return;
    loading = true;
    shell.setAttribute("aria-busy", "true");
    var sameScenario = new URL(url).pathname === shownPath;
    var keepStep = compact.matches && sameScenario ? currentStep() : null;
    var request = new XMLHttpRequest();  // responseType "document": o navegador analisa o HTML sem executar scripts
    request.open("GET", url);
    request.responseType = "document";
    request.onload = function () {
      loading = false;
      shell.removeAttribute("aria-busy");
      var doc = request.response;
      var fresh = doc && request.status === 200 ? doc.querySelector(".mod-review") : null;
      if (!fresh) { location.href = url; return; }
      shell.replaceChildren.apply(shell, Array.prototype.map.call(fresh.childNodes, function (node) { return document.importNode(node, true); }));
      document.title = doc.title;
      shownPath = new URL(url).pathname;
      var heading = shell.querySelector("h1");
      var mobileTitle = document.querySelector("[data-mobile-page-title]");
      if (heading && mobileTitle) mobileTitle.textContent = heading.textContent.trim();
      if (push) history.pushState({ moderation: true }, "", url);
      var target = new URL(url).hash;
      var anchor = target ? document.getElementById(target.slice(1)) : null;
      if (anchor) { anchor.scrollIntoView({ block: "start" }); } else { var panes = shell.querySelector(".mr-panes"); if (panes) panes.scrollTop = 0; }
      if (compact.matches) {
        if (sameScenario) { setSheet(sheet()); } else { opener = null; setSheet(null); if (!anchor) window.scrollTo(0, 0); }
        var row = keepStep ? shell.querySelector('.mr-step-row[data-step="' + keepStep + '"]') : null;
        if (row) row.scrollIntoView({ block: "start" });  // mesmo passo ao trocar de avaliador
      }
      sync();
    };
    request.onerror = function () { loading = false; location.href = url; };
    request.send();
  }
  window.reviewNavigate = function (url) { load(new URL(url, location.href).href, true); return true; };
  window.addEventListener("popstate", function () {
    if (DETAIL.test(location.pathname)) load(location.href, false);
  });
  sync();
})();
