// Antes da primeira pintura, para não piscar o tema errado. Fora do HTML porque a política de segurança veda script embutido.
(function () {
  var t = localStorage.getItem("lastro-tema");
  if (t === "light" || t === "dark") document.documentElement.dataset.theme = t;
})();
