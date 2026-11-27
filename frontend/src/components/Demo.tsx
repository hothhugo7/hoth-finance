import { KeyboardEvent, MouseEvent, ReactNode, useCallback, useId, useLayoutEffect, useRef, useState } from "react";

/** Demonstrativos (DRE, DFC): régua de linha e coluna e navegação pelo teclado.
 *  - Mouse: a coluna sob o mouse fica realçada; clicar numa célula a seleciona.
 *  - Teclado (com a tabela em foco): ↑ ↓ ← → movem a célula; → num grupo fechado (na coluna do nome) abre, ← fecha;
 *    Enter faz o mesmo que o clique (abre/fecha o grupo, abre o detalhe da conta ou do mês); Home/End vão ao primeiro
 *    mês e ao Total; PageUp/PageDown pulam 10 linhas; Esc tira a seleção.
 *  - A tabela rola sozinha para a célula não ficar atrás do nome, do cabeçalho ou do Total fixos.
 *  - `leitura` descreve a célula selecionada (conta · mês · valor · %), para conferir sem procurar o cabeçalho. */
type Cursor = { r: number; c: number } | null;

export function useDemoTabela() {
  const id = "demo-" + useId().replace(/:/g, "");
  const ref = useRef<HTMLTableElement>(null);
  const [hover, setHover] = useState<number | null>(null);
  const [cur, setCur] = useState<Cursor>(null);
  const [leitura, setLeitura] = useState<{ conta: string; coluna: string; valor: string; extra: string } | null>(null);

  const linhas = () => (ref.current ? [...ref.current.tBodies[0]?.rows ?? []] : []);
  const celula = (c: Cursor) => (c ? linhas()[c.r]?.cells[c.c] ?? null : null);

  // mantém a célula visível, descontando o que é fixo (nome à esquerda, Total/% à direita, cabeçalho em cima)
  const mostrar = useCallback((c: Cursor) => {
    const td = celula(c), caixa = ref.current?.parentElement;
    if (!td || !caixa) return;
    const b = caixa.getBoundingClientRect(), r = td.getBoundingClientRect();
    const linha = td.parentElement as HTMLTableRowElement;
    const esq = linha.cells[0]?.getBoundingClientRect().width ?? 0;
    const fixasDir = [...linha.cells].filter((x) => getComputedStyle(x).position === "sticky" && x.cellIndex > 0).reduce((s, x) => s + x.getBoundingClientRect().width, 0);
    const topo = ref.current?.tHead?.getBoundingClientRect().height ?? 0;
    const fixa = getComputedStyle(td).position === "sticky";
    if (!fixa) {
      if (r.left < b.left + esq) caixa.scrollLeft -= b.left + esq - r.left + 8;
      else if (r.right > b.right - fixasDir) caixa.scrollLeft += r.right - (b.right - fixasDir) + 8;
    }
    if (r.top < b.top + topo) caixa.scrollTop -= b.top + topo - r.top + 4;
    else if (r.bottom > b.bottom) caixa.scrollTop += r.bottom - b.bottom + 4;
    // a página também rola (o bloco pode estar fora da tela): ajusta só o necessário, sem encostar na borda
    const pagina = caixa.closest(".conteudo") as HTMLElement | null;
    if (pagina) {
      const r2 = td.getBoundingClientRect();
      if (r2.bottom > window.innerHeight - 48) pagina.scrollTop += r2.bottom - window.innerHeight + 64;
      else if (r2.top < 56) pagina.scrollTop -= 72 - r2.top;
    }
  }, []);   // eslint-disable-line react-hooks/exhaustive-deps

  const ler = useCallback((c: Cursor) => {
    const td = celula(c);
    if (!td || !ref.current) { setLeitura((x) => (x === null ? x : null)); return; }
    const linha = td.parentElement as HTMLTableRowElement;
    const th = ref.current.tHead?.rows[0]?.cells[td.cellIndex];
    const pct = [...linha.cells].find((x) => x.classList.contains("col-pct"));
    const nova = {
      conta: (linha.cells[0]?.getAttribute("title") || linha.cells[0]?.innerText || "").split(" · clique")[0].trim(),
      coluna: td.cellIndex === 0 ? "" : (th?.getAttribute("title") || th?.innerText || "").trim(),
      valor: td.cellIndex === 0 ? "" : td.innerText.trim(),
      extra: pct && td.cellIndex !== pct.cellIndex && td.cellIndex > 0 ? `${pct.innerText.trim().replace("-", "−")} ${ref.current.tHead?.rows[0]?.cells[pct.cellIndex]?.getAttribute("title") ?? ""} no período`.replace("  ", " ") : "",
    };
    // só atualiza se mudou (o efeito roda a cada render: sem isso seria um laço)
    setLeitura((x) => (x && x.conta === nova.conta && x.coluna === nova.coluna && x.valor === nova.valor && x.extra === nova.extra ? x : nova));
  }, []);   // eslint-disable-line react-hooks/exhaustive-deps

  // depois de abrir/fechar um grupo as linhas mudam: mantém o cursor dentro da tabela e atualiza a leitura
  const rolar = useRef(false);
  useLayoutEffect(() => {
    if (!cur) return;
    const n = linhas().length;
    if (cur.r >= n && n) { setCur({ r: n - 1, c: cur.c }); return; }
    if (rolar.current) { rolar.current = false; mostrar(cur); }
    ler(cur);
  });

  const mover = (c: Cursor) => { rolar.current = true; setCur(c); };

  const onKeyDown = (e: KeyboardEvent<HTMLTableElement>) => {
    const ls = linhas();
    if (!ls.length) return;
    const c = cur ?? { r: 0, c: 1 };
    const ultimaCol = (r: number) => (ls[r]?.cells.length ?? 1) - 1;
    const tr = ls[c.r];
    const grupo = tr?.classList.contains("linha-grupo");
    const aberto = tr?.classList.contains("aberto");
    let n: Cursor = null;
    switch (e.key) {
      case "ArrowDown": n = { r: Math.min(ls.length - 1, c.r + 1), c: c.c }; break;
      case "ArrowUp": n = { r: Math.max(0, c.r - 1), c: c.c }; break;
      case "PageDown": n = { r: Math.min(ls.length - 1, c.r + 10), c: c.c }; break;
      case "PageUp": n = { r: Math.max(0, c.r - 10), c: c.c }; break;
      case "ArrowRight":
        if (c.c === 0 && grupo && !aberto) { tr.click(); n = c; break; }
        n = { r: c.r, c: Math.min(ultimaCol(c.r), c.c + 1) }; break;
      case "ArrowLeft":
        if (c.c === 0 && grupo && aberto) { tr.click(); n = c; break; }
        n = { r: c.r, c: Math.max(0, c.c - 1) }; break;
      case "Home": n = { r: e.ctrlKey ? 0 : c.r, c: e.ctrlKey ? c.c : 1 }; break;
      case "End": {
        const total = [...(tr?.cells ?? [])].find((x) => x.classList.contains("col-total"));
        n = { r: e.ctrlKey ? ls.length - 1 : c.r, c: e.ctrlKey ? c.c : total ? total.cellIndex : ultimaCol(c.r) }; break;
      }
      case "Enter": case " ": (celula(c) ?? tr)?.click(); n = c; break;
      case "Escape": setCur(null); setLeitura(null); return;
      default: return;
    }
    e.preventDefault();
    if (n) mover({ r: n.r, c: Math.min(n.c, ultimaCol(n.r)) });
  };

  const onClickCapture = (e: MouseEvent<HTMLTableElement>) => {
    const td = (e.target as HTMLElement).closest("tbody td") as HTMLTableCellElement | null;
    if (!td) return;
    const r = linhas().indexOf(td.parentElement as HTMLTableRowElement);
    setCur({ r, c: td.cellIndex });
    ref.current?.focus({ preventScroll: true });
  };

  const onMouseOver = (e: MouseEvent<HTMLTableElement>) => {
    const cel = (e.target as HTMLElement).closest("td, th") as HTMLTableCellElement | null;
    const i = cel ? cel.cellIndex : -1;
    setHover(i > 0 ? i : null);
  };

  const col = hover ?? (cur && cur.c > 0 ? cur.c : null);
  const regras: string[] = [];
  if (col !== null) regras.push(`.${id} td:nth-child(${col + 1}), .${id} th:nth-child(${col + 1}) { --tom-col: var(--realce-col); }`,
    `.${id} th:nth-child(${col + 1}) { color: var(--texto); }`);
  if (cur) regras.push(`.${id} tbody tr:nth-child(${cur.r + 1}) td { --tom-linha: var(--realce-sel); color: var(--texto); }`,
    `.${id}:focus tbody tr:nth-child(${cur.r + 1}) td:nth-child(${cur.c + 1}) { outline: 1.5px solid var(--serie); outline-offset: -2px; }`,
    `.${id}:not(:focus) tbody tr:nth-child(${cur.r + 1}) td:nth-child(${cur.c + 1}) { outline: 1px solid var(--borda-forte); outline-offset: -2px; }`);
  const estilo = regras.length ? <style>{regras.join("\n")}</style> : null;

  const rodape: ReactNode = (
    <div className="demo-leitura" aria-live="polite">
      {leitura ? (
        <>
          <strong>{leitura.conta}</strong>
          {leitura.coluna && <><span className="demo-leitura-sep">·</span><span>{leitura.coluna}</span></>}
          {leitura.valor && <><span className="demo-leitura-sep">·</span><span className="demo-leitura-valor">{leitura.valor}</span></>}
          {leitura.extra && <><span className="demo-leitura-sep">·</span><span className="mudo">{leitura.extra}</span></>}
        </>
      ) : <span className="mudo">Clique numa célula e use as setas ↑ ↓ ← → · Enter abre · → / ← abre e fecha o grupo · Home/End: 1º mês / Total · Esc limpa</span>}
    </div>
  );

  return {
    tabela: { ref, tabIndex: 0, className: `tabela ${id}`, onMouseOver, onMouseLeave: () => setHover(null), onKeyDown, onClickCapture,
      "aria-label": "Tabela navegável pelas setas do teclado" },
    estilo, leitura: rodape,
  };
}

/** Compatibilidade: só a régua do mouse (sem teclado). */
export const useColunaAtiva = useDemoTabela;
