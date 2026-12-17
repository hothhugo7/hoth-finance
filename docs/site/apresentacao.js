/* Apresentação do Hoth Finance. Sem JavaScript tudo fica visível: áreas e telas empilhadas, cada print abre a imagem
   grande. Com JavaScript: exploradores com abas (setas ←/→, Home e End) e lista de telas, seções que aparecem ao rolar,
   a navegação marca a seção atual, a janela da abertura inclina seguindo o mouse e o visor mostra a tela em tela cheia.
   Com redução de movimento nada se mexe. Nenhum número muda na tela. */
(() => {
  "use strict";
  const raiz = document.documentElement;
  raiz.classList.add("js");
  const comMovimento = () => matchMedia("(prefers-reduced-motion: no-preference)").matches;

  // ── aparecer ao rolar ───────────────────────────────────────────────────────────────────────────
  const revelar = document.querySelectorAll(".revelar");
  if ("IntersectionObserver" in window) {
    const obs = new IntersectionObserver((entradas) => {
      for (const e of entradas) {
        if (e.isIntersecting) { e.target.classList.add("visivel"); obs.unobserve(e.target); }
      }
    }, { rootMargin: "0px 0px -6% 0px" });
    revelar.forEach((el) => obs.observe(el));
  } else {
    revelar.forEach((el) => el.classList.add("visivel"));
  }

  // ── navegação: marca a seção que está no meio da tela ─────────────────────────────────────────────
  const links = [...document.querySelectorAll('.topo-nav nav a[href^="#"]')];
  const secoes = [...document.querySelectorAll("main > section[id]")];   // seção sem link na barra desmarca todos
  if ("IntersectionObserver" in window && secoes.length) {
    const marcar = (id) => links.forEach((a) => {
      if (a.getAttribute("href") === `#${id}`) a.setAttribute("aria-current", "location");
      else a.removeAttribute("aria-current");
    });
    const meio = { rootMargin: "-45% 0px -50% 0px" };
    const obs = new IntersectionObserver((entradas) => {
      for (const e of entradas) if (e.isIntersecting) marcar(e.target.id);
    }, meio);
    secoes.forEach((s) => obs.observe(s));
    const abertura = document.querySelector(".abertura");
    if (abertura) new IntersectionObserver(([e]) => { if (e.isIntersecting) marcar(""); }, meio).observe(abertura);
  }

  // ── troca suave (esmaecer + leve desfoque) ao mostrar um painel ou uma tela ────────────────────────
  function entrar(el) {
    if (!comMovimento()) return;
    el.classList.remove("entrando");
    void el.offsetWidth;                       // reinicia a animação
    el.classList.add("entrando");
  }
  document.addEventListener("animationend", (ev) => ev.target.classList?.remove("entrando"));
  const rolarAte = (el) => el.scrollIntoView({ block: "nearest", inline: "nearest", behavior: comMovimento() ? "smooth" : "auto" });

  // ── lista de telas de um painel (botões com aria-pressed) ──────────────────────────────────────────
  function montarLista(painel) {
    const botoes = [...painel.querySelectorAll("[data-tela]")];
    const telas = botoes.map((b) => document.getElementById(b.dataset.tela));
    if (!botoes.length || telas.some((t) => !t)) return;
    function escolher(i, anima) {
      botoes.forEach((b, j) => b.setAttribute("aria-pressed", String(i === j)));
      telas.forEach((t, j) => t.classList.toggle("ativa", i === j));
      if (anima) entrar(telas[i]);
    }
    botoes.forEach((b, i) => b.addEventListener("click", () => { escolher(i, true); rolarAte(b); }));
    escolher(Math.max(0, botoes.findIndex((b) => b.getAttribute("aria-pressed") === "true")), false);
  }

  // ── explorador: abas (role=tab) que mostram um painel por vez ─────────────────────────────────────
  function montarExplorador(ex) {
    const abas = [...ex.querySelectorAll('[role="tab"]')];
    const paineis = abas.map((a) => document.getElementById(a.getAttribute("aria-controls")));
    if (!abas.length || paineis.some((p) => !p)) return;
    function ativar(i, { foco = false, anima = true } = {}) {
      abas.forEach((a, j) => {
        const sim = i === j;
        a.setAttribute("aria-selected", String(sim));
        a.tabIndex = sim ? 0 : -1;
        paineis[j].classList.toggle("ativo", sim);
      });
      if (foco) abas[i].focus({ preventScroll: true });
      if (anima) { entrar(paineis[i]); rolarAte(abas[i]); }
    }
    abas.forEach((a, i) => {
      a.addEventListener("click", () => ativar(i));
      a.addEventListener("keydown", (ev) => {
        const n = abas.length;
        const alvo = { ArrowRight: (i + 1) % n, ArrowLeft: (i - 1 + n) % n, Home: 0, End: n - 1 }[ev.key];
        if (alvo === undefined) return;
        ev.preventDefault();
        ativar(alvo, { foco: true });
      });
    });
    paineis.forEach(montarLista);
    ativar(Math.max(0, abas.findIndex((a) => a.getAttribute("aria-selected") === "true")), { anima: false });
  }
  document.querySelectorAll("[data-explorador]").forEach(montarExplorador);

  // ── janela da abertura inclina seguindo o mouse (±6° em volta do repouso), só com mouse e tela larga ─
  const janela = document.querySelector("[data-inclina]");
  const cena = janela?.closest(".abertura");
  const podeInclinar = () => comMovimento() && matchMedia("(hover: hover) and (pointer: fine) and (min-width: 1001px)").matches;
  if (janela && cena) {
    cena.addEventListener("pointermove", (ev) => {
      if (ev.pointerType !== "mouse" || !podeInclinar()) return;
      const r = cena.getBoundingClientRect();
      const x = (ev.clientX - r.left) / r.width - 0.5;
      const y = (ev.clientY - r.top) / r.height - 0.5;
      janela.style.setProperty("--ry", `${(-8 + x * 12).toFixed(2)}deg`);
      janela.style.setProperty("--rx", `${(4 - y * 12).toFixed(2)}deg`);
    });
    cena.addEventListener("pointerleave", () => {
      janela.style.removeProperty("--ry");
      janela.style.removeProperty("--rx");
    });
  }

  // ── visor em tela cheia: Esc fecha, setas trocam dentro do grupo, o foco volta para o print ───────────
  const visor = document.getElementById("visor");
  if (!visor || typeof visor.showModal !== "function") return;   // sem <dialog>: o link abre a imagem
  const img = visor.querySelector("img");
  const legenda = visor.querySelector("figcaption");
  let grupo = [];
  let atual = 0;
  let origem = null;
  const grupoDe = (a) => a.closest("[data-grupo]")?.dataset.grupo || "pagina";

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
      const nome = grupoDe(a);
      grupo = [...document.querySelectorAll("a.ampliar")].filter((x) => grupoDe(x) === nome);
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
