/* Apresentação do Hoth Finance: seções que aparecem suaves ao rolar (só sem pedido de menos movimento) e visor de
   telas em tela cheia (Esc fecha, setas trocam, o foco volta para a miniatura). Sem JavaScript, tudo fica visível e
   cada miniatura abre a imagem grande. */
(() => {
  "use strict";
  const raiz = document.documentElement;

  if (matchMedia("(prefers-reduced-motion: no-preference)").matches && "IntersectionObserver" in window) {
    raiz.classList.add("js");
    const observador = new IntersectionObserver((entradas) => {
      for (const e of entradas) {
        if (e.isIntersecting) {
          e.target.classList.add("visivel");
          observador.unobserve(e.target);
        }
      }
    }, { rootMargin: "0px 0px -6% 0px" });
    document.querySelectorAll(".revelar").forEach((el) => observador.observe(el));
  }

  const visor = document.getElementById("visor");
  if (!visor || typeof visor.showModal !== "function") return;   // sem <dialog>: o link abre a imagem
  const img = visor.querySelector("img");
  const legenda = visor.querySelector("figcaption");
  let grupo = [];
  let atual = 0;
  let origem = null;

  function mostrar(i) {
    atual = (i + grupo.length) % grupo.length;
    const a = grupo[atual];
    const miniatura = a.querySelector("img");
    img.src = a.getAttribute("href");
    img.alt = miniatura ? miniatura.alt : "";
    legenda.textContent = a.dataset.legenda || img.alt;
    if (grupo.length > 1) {
      const posicao = document.createElement("span");
      posicao.textContent = `${atual + 1} de ${grupo.length}`;
      legenda.append(posicao);
    }
  }

  document.querySelectorAll("a.ampliar").forEach((a) => {
    a.addEventListener("click", (ev) => {
      if (ev.button !== 0 || ev.metaKey || ev.ctrlKey || ev.shiftKey || ev.altKey) return;
      ev.preventDefault();
      const nome = a.closest("[data-grupo]")?.dataset.grupo || "pagina";
      grupo = [...document.querySelectorAll("a.ampliar")]
        .filter((x) => (x.closest("[data-grupo]")?.dataset.grupo || "pagina") === nome);
      origem = a;
      mostrar(grupo.indexOf(a));
      visor.showModal();
    });
  });

  visor.querySelector(".fechar").addEventListener("click", () => visor.close());
  visor.querySelector(".anterior").addEventListener("click", () => mostrar(atual - 1));
  visor.querySelector(".proxima").addEventListener("click", () => mostrar(atual + 1));
  visor.addEventListener("keydown", (ev) => {
    if (ev.key === "ArrowRight") { ev.preventDefault(); mostrar(atual + 1); }
    else if (ev.key === "ArrowLeft") { ev.preventDefault(); mostrar(atual - 1); }
  });
  visor.addEventListener("click", (ev) => { if (ev.target === visor) visor.close(); });   // clique fora da imagem
  visor.addEventListener("close", () => { if (origem) origem.focus(); });
})();
