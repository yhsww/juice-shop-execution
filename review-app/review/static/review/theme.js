// Aplica o tema salvo antes da pintura (evita piscar). Sem escolha salva,
// segue o sistema operacional. Carregado de forma síncrona no <head>.
(function () {
  "use strict";
  var KEY = "review-theme";
  var root = document.documentElement;
  root.classList.add("js");  // painéis móveis só se escondem quando há script para abri-los
  var saved = null;
  try { saved = localStorage.getItem(KEY); } catch (e) { /* armazenamento indisponível */ }
  var system = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  root.setAttribute("data-theme", saved === "dark" || saved === "light" ? saved : system);

  document.addEventListener("click", function (event) {
    var button = event.target.closest && event.target.closest("[data-theme-toggle]");
    if (!button) return;
    var next = root.getAttribute("data-theme") === "dark" ? "light" : "dark";
    root.setAttribute("data-theme", next);
    try { localStorage.setItem(KEY, next); } catch (e) { /* ok */ }
    button.setAttribute("aria-label", next === "dark" ? "Usar tema claro" : "Usar tema escuro");
  });
})();
