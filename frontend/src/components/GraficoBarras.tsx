import { ReactNode, useEffect, useId, useRef, useState } from "react";
import { Modal } from "./ui";
import { curva } from "./Grafico";

/** Gráficos de barras no desenho do Hoth: SVG próprio, grade fina, cores neutras do tema (--cor-1..4).
 *  Barras com degradê suave (como a área do gráfico do Painel), sobem "como prédio" ao entrar na tela, e clicar
 *  no gráfico abre o detalhe em barras. Mês anterior = mesma cor, translúcida. */

export const CORES_SETOR: Record<string, string> = {
  "Mercado": "var(--cor-1)", "Açougue": "var(--cor-2)", "Hortifrúti": "var(--cor-3)", "Padaria": "var(--cor-4)",
};

export function useLargura() {
  const ref = useRef<HTMLDivElement>(null);
  const [largura, setLargura] = useState(0);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    setLargura(Math.round(el.getBoundingClientRect().width));   // já na montagem, sem esperar o observador
    const obs = new ResizeObserver(([e]) => setLargura(Math.round(e.contentRect.width)));
    obs.observe(el);
    return () => obs.disconnect();
  }, []);
  return [ref, largura] as const;
}

export function marcas(minimo: number, maximo: number, partes = 4) {
  const bruto = (maximo - minimo || Math.abs(maximo) || 1) / partes;
  const pot = 10 ** Math.floor(Math.log10(bruto));
  const f = bruto / pot;
  const passo = (f <= 1 ? 1 : f <= 2 ? 2 : f <= 2.5 ? 2.5 : f <= 5 ? 5 : 10) * pot;
  const de = Math.floor(minimo / passo) * passo, ate = Math.ceil(maximo / passo) * passo;
  const m: number[] = [];
  for (let v = de; v <= ate + passo / 2; v += passo) m.push(+v.toFixed(10));
  return { de, ate, m };
}

export type SerieBarra = { nome: string; valores: (number | null)[]; tom?: "atual" | "anterior"; cor?: string };

/** Colunas agrupadas por categoria. Cor: a da série, senão a da categoria (setor), senão --cor-1. */
export function Colunas({ categorias, series, formato, eixo = formato, rotulo = eixo, altura = 220, titulo = "Detalhe", cores }: {
  categorias: string[]; series: SerieBarra[]; formato: (v: number) => string; eixo?: (v: number) => string; rotulo?: (v: number) => string; altura?: number;
  titulo?: string; cores?: string[];
}) {
  const [ref, largura] = useLargura();
  const [sobre, setSobre] = useState<number | null>(null);
  const [detalhe, setDetalhe] = useState(false);
  const id = useId().replace(/:/g, "");
  const todos = series.flatMap((s) => s.valores.filter((v): v is number => v !== null));
  const { de, ate, m } = marcas(Math.min(0, ...todos), Math.max(0, ...todos) * 1.14 || 1);
  const esq = 58, dir = 8, topo = 20, base = 24;
  const passo = categorias.length ? Math.max(0, largura - esq - dir) / categorias.length : 0;
  const larguraBarra = Math.min(34, (passo * 0.5) / series.length);
  const vao = series.length > 1 ? Math.max(4, larguraBarra * 0.45) : 0;   // espaço entre as barras do grupo (rótulos não encostam)
  const y = (v: number) => topo + ((ate - v) * (altura - topo - base)) / (ate - de || 1);
  const cor = (s: SerieBarra, i: number) => s.cor ?? cores?.[i] ?? "var(--cor-1)";
  const coresUsadas = [...new Set(categorias.flatMap((_, i) => series.map((s) => cor(s, i))))];
  return (
    <>
      <div ref={ref} className="grafico clicavel" style={{ height: altura }} onMouseLeave={() => setSobre(null)}
           onClick={() => setDetalhe(true)} title="Clique para ver o detalhe">
        {largura > 0 && (
          <svg width={largura} height={altura} role="img" aria-label={`${titulo}: ${series.map((s) => s.nome).join(" e ")}`}>
            <defs>
              {coresUsadas.map((c, k) => (
                <linearGradient key={c} id={`${id}-g${k}`} x1="0" x2="0" y1="0" y2="1">
                  <stop offset="0" stopColor={c} stopOpacity="0.95" />
                  <stop offset="1" stopColor={c} stopOpacity="0.55" />
                </linearGradient>
              ))}
            </defs>
            {m.map((v) => (
              <g key={v}>
                <line x1={esq} x2={largura - dir} y1={y(v)} y2={y(v)} stroke={v === 0 ? "var(--borda-forte)" : "var(--grade)"} />
                <text x={esq - 8} y={y(v) + 3.5} textAnchor="end" className="grafico-eixo">{eixo(v)}</text>
              </g>
            ))}
            {categorias.map((c, i) => {
              const centro = esq + passo * (i + 0.5);
              const inicio = centro - (larguraBarra * series.length + vao * (series.length - 1)) / 2;
              return (
                <g key={c} onMouseEnter={() => setSobre(i)}>
                  <rect x={esq + passo * i} y={topo} width={passo} height={altura - topo - base} fill={sobre === i ? "var(--faixa)" : "transparent"} rx={4} />
                  {series.map((s, j) => {
                    const v = s.valores[i];
                    if (v === null) return null;
                    const x = inicio + j * (larguraBarra + vao);
                    const y0 = y(Math.max(0, v)), h = Math.max(Math.abs(y(v) - y(0)), 0.5);
                    const anterior = s.tom === "anterior";
                    const preenchimento = v < 0 ? "var(--erro)" : `url(#${id}-g${coresUsadas.indexOf(cor(s, i))})`;
                    return (
                      <g key={s.nome}>
                        <path className="barra-anima" style={{ animationDelay: `${i * 70 + j * 35}ms`, transformOrigin: `${x}px ${y(0)}px` }}
                              d={v >= 0
                                ? `M${x} ${y0 + h}V${y0 + 3}Q${x} ${y0} ${x + 3} ${y0}H${x + larguraBarra - 3}Q${x + larguraBarra} ${y0} ${x + larguraBarra} ${y0 + 3}V${y0 + h}Z`
                                : `M${x} ${y(0)}H${x + larguraBarra}V${y(0) + h}H${x}Z`}
                              fill={preenchimento} opacity={anterior ? 0.32 : 1} />
                        {!anterior && (
                          <text x={x + larguraBarra / 2} y={v < 0 ? y(v) + 12 : y0 - 6} textAnchor="middle" className="grafico-rotulo rotulo-anima"
                                style={{ animationDelay: `${i * 70 + 250}ms` }}>{rotulo(v)}</text>
                        )}
                      </g>
                    );
                  })}
                  <text x={centro} y={altura - 7} textAnchor="middle" className={`grafico-eixo ${sobre === i ? "ativo" : ""}`}>{c}</text>
                </g>
              );
            })}
          </svg>
        )}
        {sobre !== null && largura > 0 && (
          <div className="grafico-tip" style={{ left: Math.max(90, Math.min(largura - 90, esq + passo * (sobre + 0.5))), top: topo + 24 }}>
            <small>{categorias[sobre]}</small>
            {series.map((s) => <span key={s.nome}>{s.nome}: {s.valores[sobre] === null ? "—" : formato(s.valores[sobre]!)}</span>)}
          </div>
        )}
      </div>
      {detalhe && <DetalheBarras titulo={titulo} categorias={categorias} series={series} formato={formato} cor={cor} aoFechar={() => setDetalhe(false)} />}
    </>
  );
}

/** Popup do clique: uma linha por categoria, barras horizontais de cada série e a variação entre as duas. */
function DetalheBarras({ titulo, categorias, series, formato, cor, aoFechar }: {
  titulo: string; categorias: string[]; series: SerieBarra[]; formato: (v: number) => string;
  cor: (s: SerieBarra, i: number) => string; aoFechar: () => void;
}) {
  const maior = Math.max(...series.flatMap((s) => s.valores.map((v) => Math.abs(v ?? 0))), 1);
  const total = (s: SerieBarra) => s.valores.reduce<number>((a, v) => a + (v ?? 0), 0);
  const comparar = series.length === 2;
  return (
    <Modal titulo={titulo} aoFechar={aoFechar} acoes={<button className="botao primario" onClick={aoFechar}>Fechar</button>}>
      <div className="detalhe-barras">
        {categorias.map((c, i) => {
          const [a, b] = series.map((s) => s.valores[i]);
          const varia = comparar && a && b !== null && b !== undefined && series[0].tom === "anterior" ? b / a - 1 : null;
          return (
            <div key={c} className="detalhe-linha">
              <div className="detalhe-nome"><strong>{c}</strong>
                {varia !== null && <span className={varia < 0 ? "erro" : "ok"}>{varia >= 0 ? "+" : "−"}{Math.abs(varia * 100).toFixed(1).replace(".", ",")}%</span>}</div>
              {series.map((s) => {
                const v = s.valores[i] ?? 0;
                return (
                  <div key={s.nome} className="detalhe-serie">
                    <span className="mudo">{s.nome}</span>
                    <span className="detalhe-trilho"><i className="detalhe-barra" style={{ width: `${(Math.abs(v) / maior) * 100}%`, background: v < 0 ? "var(--erro)" : cor(s, i), opacity: s.tom === "anterior" ? 0.4 : 0.9, animationDelay: `${i * 60}ms` }} /></span>
                    <span className="num">{formato(v)}</span>
                  </div>
                );
              })}
            </div>
          );
        })}
        {series.every((s) => !formato(1).includes("%")) && (
          <div className="detalhe-total">{series.map((s) => <span key={s.nome}>{s.nome}: <strong>{formato(total(s))}</strong></span>)}</div>
        )}
      </div>
    </Modal>
  );
}

/** Ranking em barras horizontais finas (padrão das "Maiores despesas" do Dashboard), com a cor do setor. */
export function Ranking({ itens, formato, vazio = "Sem dados." }: {
  itens: { nome: string; detalhe?: string; valor: number; selo?: boolean; cor?: string; aoAbrir?: () => void }[]; formato: (v: number) => string; vazio?: string;
}) {
  const maior = Math.max(...itens.map((i) => Math.abs(i.valor)), 1);
  if (!itens.length) return <p className="nota vazio">{vazio}</p>;
  return (
    <div className="ranking">
      {itens.map((i, n) => (
        <div className={`ranking-linha ${i.aoAbrir ? "clicavel" : ""}`} key={`${i.nome}-${n}`} onClick={i.aoAbrir}
             role={i.aoAbrir ? "button" : undefined} tabIndex={i.aoAbrir ? 0 : undefined} onKeyDown={i.aoAbrir ? (e) => e.key === "Enter" && i.aoAbrir!() : undefined}>
          <span className="ranking-pos">{n + 1}</span>
          <span className="ranking-nome" title={i.nome}>{i.nome}{i.detalhe && <small> · {i.detalhe}</small>}{i.selo && <span className="selo-alerta">Alerta</span>}</span>
          <span className="fio ranking-fio"><i style={{ width: `${(Math.abs(i.valor) / maior) * 100}%`, background: i.valor < 0 ? "var(--erro)" : i.cor ?? "var(--cor-1)", animationDelay: `${n * 35}ms` }} /></span>
          <span className={`num ${i.valor < 0 ? "erro" : ""}`}>{formato(i.valor)}</span>
        </div>
      ))}
    </div>
  );
}

/** Uma barra 100% dividida em partes (participação), com a cor de cada setor: substitui a pizza. */
export function Participacao({ partes, formato }: { partes: { nome: string; valor: number; cor?: string }[]; formato: (v: number) => string }) {
  const total = partes.reduce((s, p) => s + Math.max(0, p.valor), 0) || 1;
  return (
    <div className="participacao">
      <div className="participacao-barra">
        {partes.map((p, i) => (
          <span key={p.nome} title={`${p.nome}: ${formato(p.valor)}`}
                style={{ width: `${(Math.max(0, p.valor) / total) * 100}%`, background: p.cor ?? "var(--cor-1)", animationDelay: `${i * 80}ms` }} />
        ))}
      </div>
      <div className="participacao-legenda">
        {partes.map((p) => (
          <div key={p.nome}>
            <i style={{ background: p.cor ?? "var(--cor-1)" }} />
            <span>{p.nome}</span>
            <strong>{((p.valor / total) * 100).toFixed(1).replace(".", ",")}%</strong>
            <small>{formato(p.valor)}</small>
          </div>
        ))}
      </div>
    </div>
  );
}

/** Curva ABC (Pareto): % da venda acumulada × % dos produtos, com as faixas A (até 50%), B (até 80%) e C. */
export function CurvaAbc({ vendas, altura = 260 }: { vendas: number[]; altura?: number }) {
  const [ref, largura] = useLargura();
  const [sobre, setSobre] = useState<number | null>(null);
  const id = useId().replace(/:/g, "");
  const ordenadas = [...vendas].sort((a, b) => b - a);
  const total = ordenadas.reduce((s, v) => s + v, 0) || 1;
  const n = ordenadas.length;
  const esq = 42, dir = 22, topo = 14, base = 28;
  const x = (f: number) => esq + f * (largura - esq - dir);
  const y = (f: number) => topo + (1 - f) * (altura - topo - base);
  const passo = Math.max(1, Math.floor(n / 300));
  const pontos: [number, number][] = [[0, 0]];
  let acum = 0;
  ordenadas.forEach((v, i) => { acum += v; if (i % passo === 0 || i === n - 1) pontos.push([(i + 1) / n, acum / total]); });
  const corte = (alvo: number) => { let a = 0; for (let i = 0; i < n; i++) { a += ordenadas[i]; if (a / total >= alvo - 1e-9) return (i + 1) / n; } return 1; };
  const c50 = corte(0.5), c80 = corte(0.8);
  // faixas pela venda acumulada (eixo vertical): largas e legíveis mesmo quando A tem poucos produtos
  const faixas = [
    { nome: "A", vde: 0, vate: 0.5, produtos: c50, corte: c50, cor: "var(--cor-1)" },
    { nome: "B", vde: 0.5, vate: 0.8, produtos: c80 - c50, corte: c80, cor: "var(--cor-3)" },
    { nome: "C", vde: 0.8, vate: 1, produtos: 1 - c80, corte: null, cor: "var(--cor-4)" },
  ];
  const pc = (f: number) => `${(f * 100).toFixed(1).replace(".", ",")}%`;
  const linha = pontos.map(([a, b], i) => `${i ? "L" : "M"}${x(a).toFixed(1)} ${y(b).toFixed(1)}`).join(" ");
  const valorEm = (f: number) => { const p = pontos.find(([a]) => a >= f) ?? pontos[pontos.length - 1]; return p[1]; };
  return (
    <div ref={ref} className="grafico" style={{ height: altura }} onMouseLeave={() => setSobre(null)}
         onMouseMove={(e) => { const r = e.currentTarget.getBoundingClientRect(); setSobre(Math.max(0, Math.min(1, (e.clientX - r.left - esq) / (largura - esq - dir)))); }}>
      {largura > 0 && n > 0 && (
        <svg width={largura} height={altura} role="img" aria-label="Curva ABC: venda acumulada por produtos">
          <defs>
            <linearGradient id={`${id}-area`} x1="0" x2="0" y1="0" y2="1">
              <stop offset="0" stopColor="var(--serie)" stopOpacity="0.06" />
              <stop offset="1" stopColor="var(--serie)" stopOpacity="0" />
            </linearGradient>
            <clipPath id={`${id}-revela`}><rect className="revela-anima" x={esq} y={0} width={largura - esq - dir + 2} height={altura} /></clipPath>
          </defs>
          {faixas.map((f) => (
            <g key={f.nome}>
              <rect x={esq} y={y(f.vate)} width={largura - esq - dir} height={y(f.vde) - y(f.vate)} fill={f.cor} opacity={0.06} />
              <rect x={esq} y={y(f.vate)} width={2.5} height={y(f.vde) - y(f.vate)} fill={f.cor} opacity={0.85} />
              <text x={largura - dir - 8} y={(y(f.vate) + y(f.vde)) / 2 + 4} className="grafico-rotulo" textAnchor="end">
                <tspan fontWeight={600} fill={f.cor}>Classe {f.nome}</tspan>
                <tspan className="grafico-eixo"> · {Math.round((f.vate - f.vde) * 100)}% da venda em {pc(f.produtos)} dos produtos</tspan>
              </text>
            </g>
          ))}
          {[0, 0.5, 0.8, 1].map((f) => (
            <g key={f}>
              <line x1={esq} x2={largura - dir} y1={y(f)} y2={y(f)} stroke="var(--grade)" strokeDasharray={f === 0.5 || f === 0.8 ? "2 4" : undefined} />
              <text x={esq - 8} y={y(f) + 3.5} textAnchor="end" className="grafico-eixo">{f * 100}%</text>
            </g>
          ))}
          {[0, 0.25, 0.5, 0.75, 1].map((f) => <text key={f} x={x(f)} y={altura - 9} textAnchor="middle" className="grafico-eixo">{f * 100}%</text>)}
          <g clipPath={`url(#${id}-revela)`}>
            <path d={`${linha} L${x(1)} ${y(0)} L${x(0)} ${y(0)}Z`} fill={`url(#${id}-area)`} />
            <path d={linha} fill="none" stroke="var(--serie)" strokeWidth={1.6} strokeLinejoin="round" />
          </g>
          {faixas.filter((f) => f.corte !== null).map((f) => (
            <g key={`c${f.nome}`} className="rotulo-anima" style={{ animationDelay: "600ms" }}>
              <line x1={x(f.corte!)} x2={x(f.corte!)} y1={y(f.vate)} y2={altura - base} stroke={f.cor} strokeDasharray="2 3" opacity={0.7} />
              <circle cx={x(f.corte!)} cy={y(f.vate)} r={3.5} fill={f.cor} stroke="var(--cartao)" strokeWidth={1.5} />
            </g>
          ))}
          {sobre !== null && (
            <g>
              <line x1={x(sobre)} x2={x(sobre)} y1={topo} y2={altura - base} stroke="var(--borda-forte)" />
              <circle cx={x(sobre)} cy={y(valorEm(sobre))} r={3} fill="var(--serie)" stroke="var(--cartao)" strokeWidth={1.5} />
            </g>
          )}
        </svg>
      )}
      {sobre !== null && largura > 0 && (
        <div className="grafico-tip" style={{ left: Math.max(100, Math.min(largura - 100, x(sobre))), top: y(valorEm(sobre)) }}>
          <small>{(sobre * 100).toFixed(1).replace(".", ",")}% dos produtos ({Math.round(sobre * n)})</small>
          <span>{(valorEm(sobre) * 100).toFixed(1).replace(".", ",")}% da venda</span>
        </div>
      )}
    </div>
  );
}
/** Globo de partículas: milhares de pontos numa esfera que gira devagar e "respira" como uma música — ondas suaves
 *  passam pela superfície e a borda fica levemente irregular. Só enfeite; sempre animado, bem suave. */
export function Globo({ altura }: { altura?: number }) {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const canvas = ref.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    const N = 2400;
    // espiral de Fibonacci com um pouco de ruído, para não ficar "perfeito demais"
    const pts: { x: number; y: number; z: number; fase: number; ruido: number }[] = [];
    let semente = 7;
    const aleatorio = () => ((semente = (semente * 16807) % 2147483647) / 2147483647);
    for (let i = 0; i < N; i++) {
      const yy = 1 - ((i + 0.5) / N) * 2, r = Math.sqrt(1 - yy * yy), t = i * Math.PI * (3 - Math.sqrt(5)) + (aleatorio() - 0.5) * 0.05;
      pts.push({ x: Math.cos(t) * r, y: yy, z: Math.sin(t) * r, fase: aleatorio() * Math.PI * 2, ruido: aleatorio() });
    }
    const corPonto = getComputedStyle(canvas).getPropertyValue("--serie").trim() || "#e6e9ed";
    const corDestaque = getComputedStyle(canvas).getPropertyValue("--cor-1").trim() || "#8aa3c2";
    let quadro = 0;
    const inicio = performance.now();
    const desenhar = (agora: number) => {
      const t = (agora - inicio) / 1000;
      const dpr = window.devicePixelRatio || 1, w = canvas.clientWidth, h = canvas.clientHeight;
      if (canvas.width !== Math.round(w * dpr) || canvas.height !== Math.round(h * dpr)) { canvas.width = Math.round(w * dpr); canvas.height = Math.round(h * dpr); }
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, w, h);
      // "batida" lenta: o globo inteiro respira; ondas percorrem latitude e longitude em ritmos diferentes
      const batida = 1 + 0.018 * Math.sin(t * 1.6) + 0.008 * Math.sin(t * 3.1);
      const R = Math.min(w, h) * 0.43 * batida, cx = w / 2, cy = h / 2;
      const ang = t * 0.12, inc = 0.32 + 0.05 * Math.sin(t * 0.21);
      const ca = Math.cos(ang), sa = Math.sin(ang), ci = Math.cos(inc), si = Math.sin(inc);
      for (const p of pts) {
        const onda = 0.035 * Math.sin(p.y * 7 + t * 1.3) * Math.cos(Math.atan2(p.z, p.x) * 3 - t * 0.9)
          + 0.02 * Math.sin(p.fase + t * 2.2) * p.ruido
          + 0.03 * Math.pow(Math.abs(p.y), 6) * Math.sin(t * 1.8 + p.fase);   // polos mais "agitados", como na referência
        const k = 1 + onda;
        const x1 = (p.x * ca - p.z * sa) * k, z1 = (p.x * sa + p.z * ca) * k, y1 = p.y * k;
        const y2 = y1 * ci - z1 * si, z2 = y1 * si + z1 * ci;
        const frente = (z2 + 1) / 2;                       // 0 = atrás, 1 = na frente
        const borda = 1 - Math.abs(z2);                    // pontos da borda acumulam brilho, como no contorno da imagem
        ctx.globalAlpha = Math.min(1, 0.22 + frente * 0.7 + borda * 0.3);
        ctx.fillStyle = p.ruido > 0.93 ? corDestaque : corPonto;
        const s = 0.9 + frente * 1.1;
        ctx.fillRect(cx + x1 * R - s / 2, cy + y2 * R - s / 2, s, s);
      }
      ctx.globalAlpha = 1;
      quadro = requestAnimationFrame(desenhar);
    };
    quadro = requestAnimationFrame(desenhar);
    return () => cancelAnimationFrame(quadro);
  }, []);
  return <canvas ref={ref} className="globo" style={altura ? { height: altura } : undefined} aria-hidden="true" />;
}

/** Colunas empilhadas (ex.: despesas por grupo em cada mês). Valores em módulo; cada parte com sua cor neutra.
 *  Sobem como as outras barras ao entrar na tela; a dica mostra cada parte e o total do mês. */
export function ColunasEmpilhadas({ categorias, nomes, partes, formato, eixo = formato, altura = 240, rotulo, destaque }: {
  categorias: string[]; nomes?: string[]; partes: { nome: string; valores: number[]; cor: string }[];
  formato: (v: number) => string; eixo?: (v: number) => string; altura?: number;
  rotulo?: (v: number) => string; destaque?: number[];
}) {
  const [ref, largura] = useLargura();
  const [sobre, setSobre] = useState<number | null>(null);
  const totais = categorias.map((_, i) => partes.reduce((s, p) => s + Math.abs(p.valores[i] ?? 0), 0));
  const { ate, m } = marcas(0, Math.max(...totais, 0) * (rotulo ? 1.16 : 1.08) || 1);
  const esq = 58, dir = 8, topo = 12, base = 24;
  const passo = categorias.length ? Math.max(0, largura - esq - dir) / categorias.length : 0;
  const lb = Math.min(30, passo * 0.56);
  const y = (v: number) => topo + ((ate - v) * (altura - topo - base)) / (ate || 1);
  return (
    <div ref={ref} className="grafico" style={{ height: altura }} onMouseLeave={() => setSobre(null)}>
      {largura > 0 && (
        <svg width={largura} height={altura} role="img" aria-label={`Composição: ${partes.map((p) => p.nome).join(", ")}`}>
          {m.map((v) => (
            <g key={v}>
              <line x1={esq} x2={largura - dir} y1={y(v)} y2={y(v)} stroke={v === 0 ? "var(--borda-forte)" : "var(--grade)"} />
              <text x={esq - 8} y={y(v) + 3.5} textAnchor="end" className="grafico-eixo">{eixo(v)}</text>
            </g>
          ))}
          {categorias.map((c, i) => {
            const x = esq + passo * (i + 0.5) - lb / 2;
            let acumulado = 0;
            return (
              <g key={c} onMouseEnter={() => setSobre(i)}>
                <rect x={esq + passo * i} y={topo} width={passo} height={altura - topo - base} fill={sobre === i ? "var(--faixa)" : "transparent"} rx={4} />
                <g className="barra-anima" style={{ animationDelay: `${i * 55}ms`, transformOrigin: `${x}px ${y(0)}px`, opacity: destaque && !destaque.includes(i) ? 0.38 : 1, transition: "opacity .2s" }}>
                  {partes.map((p, j) => {
                    const v = Math.abs(p.valores[i] ?? 0);
                    const y1 = y(acumulado + v), h = y(acumulado) - y1;
                    acumulado += v;
                    const topoBarra = j === partes.length - 1 || partes.slice(j + 1).every((q) => !Math.abs(q.valores[i] ?? 0));
                    return h > 0 ? (
                      <rect key={p.nome} x={x} y={y1} width={lb} height={Math.max(0, h - (topoBarra ? 0 : 1))} fill={p.cor} opacity={0.88} rx={topoBarra ? 2.5 : 0} />
                    ) : null;
                  })}
                </g>
                {rotulo && totais[i] > 0 && <text x={esq + passo * (i + 0.5)} y={y(totais[i]) - 7} textAnchor="middle" className="grafico-rotulo rotulo-anima" style={{ animationDelay: `${i * 55 + 300}ms`, opacity: destaque && !destaque.includes(i) ? 0.5 : 1 }}>{rotulo(totais[i])}</text>}
                <text x={esq + passo * (i + 0.5)} y={altura - 7} textAnchor="middle" className={`grafico-eixo ${sobre === i || destaque?.includes(i) ? "ativo" : ""}`}>{c}</text>
              </g>
            );
          })}
        </svg>
      )}
      {sobre !== null && largura > 0 && (
        <div className={`grafico-tip grafico-tip-lado ${esq + passo * (sobre + 0.5) > largura * 0.62 ? "esquerda" : ""}`}
             style={{ left: esq + passo * (sobre + 0.5) + (esq + passo * (sobre + 0.5) > largura * 0.62 ? -(lb / 2 + 12) : lb / 2 + 12), top: topo }}>
          <small>{nomes?.[sobre] ?? categorias[sobre]} · total {formato(totais[sobre])}</small>
          {[...partes].reverse().map((p) => <span key={p.nome}><i className="ponto-cor" style={{ background: p.cor }} />{p.nome}: {formato(Math.abs(p.valores[sobre] ?? 0))}</span>)}
        </div>
      )}
    </div>
  );
}

/** Variação mês a mês: barras finas e arredondadas que divergem de uma linha zero firme. Sobe = sálvia, cai = argila
 *  (paleta neutra); o número vem colorido (verde/vermelho). `detalhes` aparecem na dica (ex.: valor do mês e do anterior). */
export function VariacaoBarras({ categorias, nomes, valores, formato, eixo = formato, rotulo = formato, detalhes, altura = 230 }: {
  categorias: string[]; nomes?: string[]; valores: (number | null)[]; formato: (v: number) => string; eixo?: (v: number) => string;
  rotulo?: (v: number) => string; detalhes?: (string | null)[]; altura?: number;
}) {
  const [ref, largura] = useLargura();
  const [sobre, setSobre] = useState<number | null>(null);
  const vs = valores.filter((v): v is number => v !== null);
  const lim = Math.max(...vs.map(Math.abs), 0) || 1;
  // escala simétrica e justa: o passo vem de metade do maior valor, então as barras ocupam o espaço
  const t = marcas(0, lim * 1.08, 2);
  const ate = t.ate, de = Math.min(0, ...vs) < 0 ? -t.ate : 0;
  const passoEixo = t.m[1] - t.m[0] || ate;
  const m: number[] = [];
  for (let x = de; x <= ate + passoEixo / 2; x += passoEixo) m.push(+x.toFixed(10));
  const esq = 54, dir = 10, topo = 24, base = 40;   // folga em cima/embaixo para os rótulos não encostarem no eixo
  const passo = categorias.length ? Math.max(0, largura - esq - dir) / categorias.length : 0;
  const lb = Math.max(6, Math.min(14, passo * 0.28));
  const y = (v: number) => topo + ((ate - v) * (altura - topo - base)) / (ate - de || 1);
  return (
    <div ref={ref} className="grafico" style={{ height: altura }} onMouseLeave={() => setSobre(null)}>
      {largura > 0 && (
        <svg width={largura} height={altura} role="img" aria-label="Variação mês a mês">
          {m.map((v) => (
            <g key={v}>
              <line x1={esq} x2={largura - dir} y1={y(v)} y2={y(v)} stroke={v === 0 ? "var(--borda-forte)" : "var(--grade)"} strokeWidth={v === 0 ? 1.2 : 1} />
              <text x={esq - 8} y={y(v) + 3.5} textAnchor="end" className="grafico-eixo">{eixo(v)}</text>
            </g>
          ))}
          {categorias.map((c, i) => {
            const v = valores[i];
            const cx = esq + passo * (i + 0.5);
            return (
              <g key={c} onMouseEnter={() => setSobre(i)}>
                <rect x={esq + passo * i} y={topo} width={passo} height={altura - topo - base} fill={sobre === i ? "var(--faixa)" : "transparent"} rx={4} />
                {v !== null && Math.abs(v) > 0 && (
                  <>
                    <rect className="barra-anima" style={{ animationDelay: `${i * 60}ms`, transformOrigin: `${cx}px ${y(0)}px` }}
                          x={cx - lb / 2} y={Math.min(y(v), y(0))} width={lb} height={Math.max(1, Math.abs(y(v) - y(0)))} rx={lb / 2}
                          fill={v >= 0 ? "var(--cor-3)" : "var(--cor-2)"} opacity={sobre === null || sobre === i ? 0.95 : 0.55} />
                    <text x={cx} y={v >= 0 ? y(v) - 9 : y(v) + 17} textAnchor="middle"
                          className={`grafico-rotulo grafico-rotulo-forte rotulo-anima ${v >= 0 ? "rotulo-pos" : "rotulo-neg"}`}
                          style={{ animationDelay: `${i * 60 + 300}ms` }}>{rotulo(v)}</text>
                  </>
                )}
                <text x={cx} y={altura - 7} textAnchor="middle" className={`grafico-eixo ${sobre === i ? "ativo" : ""}`}>{c}</text>
              </g>
            );
          })}
        </svg>
      )}
      {sobre !== null && largura > 0 && valores[sobre] !== null && (
        <div className="grafico-tip" style={{ left: Math.max(100, Math.min(largura - 100, esq + passo * (sobre + 0.5))), top: Math.max(40, y(Math.max(0, valores[sobre]!))) }}>
          <small>{nomes?.[sobre] ?? categorias[sobre]}</small>
          <span>{formato(valores[sobre]!)}</span>
          {detalhes?.[sobre] && <small>{detalhes[sobre]}</small>}
        </div>
      )}
    </div>
  );
}

/** Colunas (eixo da esquerda, em R$) com uma linha por cima (eixo da direita, em %): ex.: EBITDA e margem EBITDA. */
export function ColunasLinha({ categorias, nomes, colunas, linha, formatoColuna, formatoLinha, eixoColuna = formatoColuna, eixoLinha = formatoLinha, altura = 240 }: {
  categorias: string[]; nomes?: string[]; colunas: { nome: string; valores: number[]; cor: string }; linha: { nome: string; valores: number[]; cor: string };
  formatoColuna: (v: number) => string; formatoLinha: (v: number) => string; eixoColuna?: (v: number) => string; eixoLinha?: (v: number) => string; altura?: number;
}) {
  const [ref, largura] = useLargura();
  const [sobre, setSobre] = useState<number | null>(null);
  const id = useId().replace(/:/g, "");
  const esq = 58, dir = 44, topo = 22, base = 24;
  const c = marcas(Math.min(0, ...colunas.valores), Math.max(0, ...colunas.valores) * 1.15 || 1);
  // a linha flutua na metade de cima, acima das colunas: o eixo dela começa bem abaixo de zero (marcas negativas não aparecem)
  const lmax = Math.max(0.01, ...linha.valores);
  const l = { ...marcas(0, lmax * 1.12, 2), de: -lmax * 1.15 };
  const passo = categorias.length ? Math.max(0, largura - esq - dir) / categorias.length : 0;
  const lb = Math.min(28, passo * 0.5);
  const yc = (v: number) => topo + ((c.ate - v) * (altura - topo - base)) / (c.ate - c.de || 1);
  const yl = (v: number) => topo + ((l.ate - v) * (altura - topo - base)) / (l.ate - l.de || 1);
  const cx = (i: number) => esq + passo * (i + 0.5);
  const caminho = curva(linha.valores.map((v, i): [number, number] => [+cx(i).toFixed(1), +yl(v).toFixed(1)]));   // linha suave, como a do Painel
  return (
    <div ref={ref} className="grafico" style={{ height: altura }} onMouseLeave={() => setSobre(null)}>
      {largura > 0 && (
        <svg width={largura} height={altura} role="img" aria-label={`${colunas.nome} e ${linha.nome}`}>
          <defs>
            <linearGradient id={`${id}-g`} x1="0" x2="0" y1="0" y2="1">
              <stop offset="0" stopColor={colunas.cor} stopOpacity="0.95" />
              <stop offset="1" stopColor={colunas.cor} stopOpacity="0.12" />
            </linearGradient>
            <clipPath id={`${id}-revela`}><rect className="revela-anima" x={0} y={0} width={largura} height={altura} /></clipPath>
          </defs>
          {c.m.map((v) => (
            <g key={v}>
              <line x1={esq} x2={largura - dir} y1={yc(v)} y2={yc(v)} stroke={v === 0 ? "var(--borda-forte)" : "var(--grade)"} />
              <text x={esq - 8} y={yc(v) + 3.5} textAnchor="end" className="grafico-eixo">{eixoColuna(v)}</text>
            </g>
          ))}
          {l.m.filter((v) => v >= 0).map((v) => <text key={v} x={largura - dir + 8} y={yl(v) + 3.5} textAnchor="start" className="grafico-eixo">{eixoLinha(v)}</text>)}
          {categorias.map((cat, i) => {
            const v = colunas.valores[i];
            const y0 = yc(Math.max(0, v)), h = Math.max(1, Math.abs(yc(v) - yc(0)));
            return (
              <g key={cat} onMouseEnter={() => setSobre(i)}>
                <rect x={esq + passo * i} y={topo} width={passo} height={altura - topo - base} fill={sobre === i ? "var(--faixa)" : "transparent"} rx={4} />
                <rect className="barra-anima" style={{ animationDelay: `${i * 60}ms`, transformOrigin: `${cx(i)}px ${yc(0)}px` }}
                      x={cx(i) - lb / 2} y={y0} width={lb} height={h} rx={3} fill={v < 0 ? "var(--cor-2)" : `url(#${id}-g)`} />
                <text x={cx(i)} y={altura - 7} textAnchor="middle" className={`grafico-eixo ${sobre === i ? "ativo" : ""}`}>{cat}</text>
              </g>
            );
          })}
          <g clipPath={`url(#${id}-revela)`}>
            <path d={caminho} fill="none" stroke={linha.cor} strokeWidth={1.6} strokeLinejoin="round" strokeLinecap="round" />
          </g>
          {linha.valores.map((v, i) => (
            <g key={i} className="rotulo-anima" style={{ animationDelay: `${350 + i * 50}ms` }}>
              <circle cx={cx(i)} cy={yl(v)} r={sobre === i ? 3.6 : 2.6} fill="var(--cartao)" stroke={linha.cor} strokeWidth={1.5} />
              <text x={cx(i)} y={yl(v) - 8} textAnchor="middle" className="grafico-rotulo">{formatoLinha(v)}</text>
            </g>
          ))}
        </svg>
      )}
      {sobre !== null && largura > 0 && (
        <div className="grafico-tip" style={{ left: Math.max(100, Math.min(largura - 100, cx(sobre))), top: Math.max(40, Math.min(yc(colunas.valores[sobre]), yl(linha.valores[sobre]))) }}>
          <small>{nomes?.[sobre] ?? categorias[sobre]}</small>
          <span>{colunas.nome}: {formatoColuna(colunas.valores[sobre])}</span>
          <span>{linha.nome}: {formatoLinha(linha.valores[sobre])}</span>
        </div>
      )}
    </div>
  );
}

/** Variação mês a mês em linha: curva suave em torno do zero; a área acima do zero fica verde-clara (melhorou) e abaixo
 *  vermelho-clara (piorou), com degradê que some no zero. Pontos e números coloridos; a linha se desenha ao abrir. */
export function VariacaoLinha({ categorias, nomes, valores, formato, eixo = formato, rotulo = formato, detalhes, altura = 240 }: {
  categorias: string[]; nomes?: string[]; valores: (number | null)[]; formato: (v: number) => string; eixo?: (v: number) => string;
  rotulo?: (v: number) => string; detalhes?: (string | null)[]; altura?: number;
}) {
  const [ref, largura] = useLargura();
  const [sobre, setSobre] = useState<number | null>(null);
  const id = useId().replace(/:/g, "");
  const vs = valores.filter((v): v is number => v !== null);
  const lim = Math.max(...vs.map(Math.abs), 0) || 1;
  // escala colada no maior valor (com folga para o rótulo); marcas redondas só dentro dela
  const t = marcas(0, lim, 2);
  const ate = lim * 1.28, de = -ate;
  const passoEixo = t.m[1] - t.m[0] || ate;
  const m: number[] = [];
  for (let x = -Math.floor(ate / passoEixo) * passoEixo; x <= ate + 1e-9; x += passoEixo) m.push(+x.toFixed(10));
  const esq = 54, dir = 14, topo = 24, base = 30;
  const passo = categorias.length ? Math.max(0, largura - esq - dir) / categorias.length : 0;
  const cx = (i: number) => esq + passo * (i + 0.5);
  const y = (v: number) => topo + ((ate - v) * (altura - topo - base)) / (ate - de || 1);
  const idx = valores.map((v, i) => (v === null ? -1 : i)).filter((i) => i >= 0);
  const pts = idx.map((i): [number, number] => [+cx(i).toFixed(1), +y(valores[i]!).toFixed(1)]);
  const d = pts.length > 1 ? curva(pts) : "";
  const area = d && `${d} L${pts[pts.length - 1][0]} ${y(0)} L${pts[0][0]} ${y(0)}Z`;
  const y0 = y(0);
  return (
    <div ref={ref} className="grafico" style={{ height: altura }} onMouseLeave={() => setSobre(null)}>
      {largura > 0 && (
        <svg width={largura} height={altura} role="img" aria-label="Variação mês a mês">
          <defs>
            <linearGradient id={`${id}-sobe`} gradientUnits="userSpaceOnUse" x1="0" x2="0" y1={topo} y2={y0}>
              <stop offset="0" stopColor="var(--ok)" stopOpacity="0.32" />
              <stop offset="1" stopColor="var(--ok)" stopOpacity="0.02" />
            </linearGradient>
            <linearGradient id={`${id}-cai`} gradientUnits="userSpaceOnUse" x1="0" x2="0" y1={y0} y2={altura - base}>
              <stop offset="0" stopColor="var(--erro)" stopOpacity="0.02" />
              <stop offset="1" stopColor="var(--erro)" stopOpacity="0.32" />
            </linearGradient>
            <clipPath id={`${id}-acima`}><rect x={0} y={0} width={largura} height={y0} /></clipPath>
            <clipPath id={`${id}-abaixo`}><rect x={0} y={y0} width={largura} height={altura} /></clipPath>
            <clipPath id={`${id}-revela`}><rect className="revela-anima" x={0} y={0} width={largura} height={altura} /></clipPath>
          </defs>
          {m.map((v) => (
            <g key={v}>
              <line x1={esq} x2={largura - dir} y1={y(v)} y2={y(v)} stroke={v === 0 ? "var(--borda-forte)" : "var(--grade)"} strokeWidth={v === 0 ? 1.2 : 1} strokeDasharray={v === 0 ? undefined : "2 4"} />
              <text x={esq - 8} y={y(v) + 3.5} textAnchor="end" className="grafico-eixo">{eixo(v)}</text>
            </g>
          ))}
          {categorias.map((c, i) => (
            <g key={c} onMouseEnter={() => setSobre(i)}>
              <rect x={esq + passo * i} y={topo} width={passo} height={altura - topo - base} fill={sobre === i ? "var(--faixa)" : "transparent"} rx={4} />
              <text x={cx(i)} y={altura - 9} textAnchor="middle" className={`grafico-eixo ${sobre === i ? "ativo" : ""}`}>{c}</text>
            </g>
          ))}
          {area && (
            <g clipPath={`url(#${id}-revela)`} style={{ pointerEvents: "none" }}>
              <path d={area} fill={`url(#${id}-sobe)`} clipPath={`url(#${id}-acima)`} />
              <path d={area} fill={`url(#${id}-cai)`} clipPath={`url(#${id}-abaixo)`} />
              <path d={d} fill="none" stroke="var(--serie)" strokeWidth={1.6} strokeLinejoin="round" strokeLinecap="round" />
            </g>
          )}
          {idx.map((i, k) => {
            const v = valores[i]!;
            return (
              <g key={i} className="rotulo-anima" style={{ animationDelay: `${300 + k * 55}ms`, pointerEvents: "none" }}>
                {sobre === i && <line x1={cx(i)} x2={cx(i)} y1={topo} y2={altura - base} stroke="var(--borda-forte)" />}
                <circle cx={cx(i)} cy={y(v)} r={sobre === i ? 4.2 : 3} fill="var(--cartao)" stroke={v >= 0 ? "var(--ok)" : "var(--erro)"} strokeWidth={1.8} />
                <text x={cx(i)} y={v >= 0 ? y(v) - 10 : y(v) + 18} textAnchor="middle"
                      className={`grafico-rotulo grafico-rotulo-forte ${v >= 0 ? "rotulo-pos" : "rotulo-neg"}`}>{rotulo(v)}</text>
              </g>
            );
          })}
        </svg>
      )}
      {sobre !== null && largura > 0 && valores[sobre] !== null && (
        <div className="grafico-tip" style={{ left: Math.max(100, Math.min(largura - 100, cx(sobre))), top: Math.max(40, y(valores[sobre]!)) }}>
          <small>{nomes?.[sobre] ?? categorias[sobre]}</small>
          <span>{formato(valores[sobre]!)}</span>
          {detalhes?.[sobre] && <small>{detalhes[sobre]}</small>}
        </div>
      )}
    </div>
  );
}

export type ParteRosca = { nome: string; atual: number; anterior: number; cor: string };

/** Rosca com comparação: anel de fora = período atual (destacado); anel de dentro, fino e em degradê = período
 *  anterior, por baixo, na mesma cor. `base` define o círculo inteiro: sem base, 100% = soma das partes (composição);
 *  com base (ex.: faturamento), cada parte ocupa seu % da base e o que sobra fica vazio. */
export function Rosca({ partes, base, centro, formato, ativo, aoAtivar, tamanho = 230 }: {
  partes: ParteRosca[]; base?: { atual: number; anterior: number }; centro: { rotulo: string; valor: string; detalhe?: ReactNode };
  formato: (p: ParteRosca, quota: number, quotaAnterior: number) => string[]; ativo?: number | null; aoAtivar?: (i: number | null) => void; tamanho?: number;
}) {
  const id = useId().replace(/:/g, "");
  const totalAt = base ? base.atual : partes.reduce((s, p) => s + p.atual, 0);
  const totalAnt = base ? base.anterior : partes.reduce((s, p) => s + p.anterior, 0);
  const temAnterior = partes.some((p) => p.anterior);
  const arcos = (campo: "atual" | "anterior", total: number) => {
    let inicio = 0;
    return partes.map((p) => {
      const q = total ? Math.max(0, p[campo]) / total : 0;
      const a = { inicio: inicio * 100, tam: Math.min(q, 1 - inicio) * 100, q };
      inicio += q;
      return a;
    });
  };
  const fora = arcos("atual", totalAt), dentro = arcos("anterior", totalAnt);
  const vao = partes.length > 1 ? 0.7 : 0;
  const sel = ativo ?? null;
  const anel = (r: number, largura: number, lista: typeof fora, classe: string, opacidade: number) => lista.map((a, i) => a.tam > 0.05 && (
    <circle key={i} className={classe} cx={100} cy={100} r={r} fill="none" pathLength={100}
            stroke={partes[i].cor} strokeWidth={sel === i ? largura + 3 : largura} opacity={sel === null || sel === i ? opacidade : opacidade * 0.3}
            strokeDasharray={`${Math.max(0.01, a.tam - vao)} ${100 - Math.max(0.01, a.tam - vao)}`} strokeDashoffset={-a.inicio}
            style={{ animationDelay: `${i * 70}ms`, transition: "opacity .2s, stroke-width .2s" }}
            onMouseEnter={() => aoAtivar?.(i)} onMouseLeave={() => aoAtivar?.(null)} />
  ));
  const info = sel !== null ? formato(partes[sel], fora[sel].q, dentro[sel].q) : null;
  return (
    <div className="rosca" style={{ maxWidth: tamanho }}>
      <svg viewBox="0 0 200 200" role="img" aria-label={centro.rotulo}>
        <defs>
          <radialGradient id={`${id}-esmaece`} cx="100" cy="100" r="74" gradientUnits="userSpaceOnUse">
            <stop offset="0.72" stopColor="#fff" stopOpacity="0.05" />
            <stop offset="1" stopColor="#fff" stopOpacity="0.85" />
          </radialGradient>
          <mask id={`${id}-mascara`}><rect x="0" y="0" width="200" height="200" fill={`url(#${id}-esmaece)`} /></mask>
        </defs>
        <g transform="rotate(-90 100 100)">
          <circle cx={100} cy={100} r={82} fill="none" stroke="var(--grade)" strokeWidth={16} />
          {temAnterior && <g mask={`url(#${id}-mascara)`}>{anel(65, 9, dentro, "arco-anima arco-anterior", 0.9)}</g>}
          {anel(82, 16, fora, "arco-anima", 0.95)}
        </g>
        <text x="100" y={info ? 84 : 90} textAnchor="middle" className="rosca-rotulo">{info ? partes[sel!].nome : centro.rotulo}</text>
        <text x="100" y={info ? 104 : 112} textAnchor="middle" className="rosca-valor">{info ? info[0] : centro.valor}</text>
        {info && info.slice(1).map((t, k) => <text key={k} x="100" y={120 + k * 13} textAnchor="middle" className="rosca-detalhe">{t}</text>)}
      </svg>
      {!info && centro.detalhe && <div className="rosca-centro-detalhe">{centro.detalhe}</div>}
    </div>
  );
}

/** Duas linhas em índice (1º mês = 100) com a área entre elas sombreada: vermelho onde `b` (ex.: despesas) está acima
 *  de `a` (faturamento), verde onde está abaixo. Referência tracejada em 100, pontos, valor final de cada linha. */
export function IndiceDuplo({ categorias, nomes, a, b, detalhe, altura = 260 }: {
  categorias: string[]; nomes?: string[];
  a: { nome: string; valores: number[]; cor: string }; b: { nome: string; valores: number[]; cor: string };
  detalhe?: (i: number) => string[]; altura?: number;
}) {
  const [ref, largura] = useLargura();
  const [sobre, setSobre] = useState<number | null>(null);
  const id = useId().replace(/:/g, "");
  const todos = [...a.valores, ...b.valores, 100];
  const folga = (Math.max(...todos) - Math.min(...todos)) * 0.18 || 5;
  const { de, ate, m } = marcas(Math.min(...todos) - folga, Math.max(...todos) + folga);
  const esq = 44, dir = 46, topo = 16, base = 26;
  const n = categorias.length;
  const passo = n > 1 ? (largura - esq - dir) / (n - 1) : 0;
  const x = (i: number) => esq + i * passo;
  const y = (v: number) => topo + ((ate - v) * (altura - topo - base)) / (ate - de || 1);
  const pa = a.valores.map((v, i): [number, number] => [+x(i).toFixed(1), +y(v).toFixed(1)]);
  const pb = b.valores.map((v, i): [number, number] => [+x(i).toFixed(1), +y(v).toFixed(1)]);
  const ca = n > 1 ? curva(pa) : "", cb = n > 1 ? curva(pb) : "";
  const cbVolta = n > 1 ? curva([...pb].reverse()).replace(/^M/, "L") : "";
  const entre = n > 1 ? `${ca} ${cbVolta} Z` : "";
  return (
    <div ref={ref} className="grafico" style={{ height: altura }} onMouseLeave={() => setSobre(null)}
         onMouseMove={(e) => { if (!passo) return; const r = e.currentTarget.getBoundingClientRect(); setSobre(Math.max(0, Math.min(n - 1, Math.round((e.clientX - r.left - esq) / passo)))); }}>
      {largura > 0 && n > 1 && (
        <svg width={largura} height={altura} role="img" aria-label={`${a.nome} e ${b.nome} em índice`}>
          <defs>
            <clipPath id={`${id}-revela`}><rect className="revela-anima" x={0} y={0} width={largura} height={altura} /></clipPath>
            {categorias.slice(1).map((_, k) => (
              <clipPath key={k} id={`${id}-t${k}`}><rect x={x(k)} y={0} width={passo + 0.5} height={altura} /></clipPath>
            ))}
          </defs>
          {m.map((v) => (
            <g key={v}>
              <line x1={esq} x2={largura - dir} y1={y(v)} y2={y(v)} stroke="var(--grade)" />
              <text x={esq - 8} y={y(v) + 3.5} textAnchor="end" className="grafico-eixo">{v}</text>
            </g>
          ))}
          <line x1={esq} x2={largura - dir} y1={y(100)} y2={y(100)} stroke="var(--borda-forte)" strokeDasharray="3 4" />
          <text x={largura - dir + 6} y={y(100) + 3.5} className="grafico-eixo">base</text>
          {categorias.map((c, i) => <text key={c} x={x(i)} y={altura - 7} textAnchor="middle" className={`grafico-eixo ${sobre === i ? "ativo" : ""}`}>{c}</text>)}
          <g clipPath={`url(#${id}-revela)`}>
            {categorias.slice(1).map((_, k) => {
              const dif = (b.valores[k] - a.valores[k] + b.valores[k + 1] - a.valores[k + 1]) / 2;
              return <path key={k} d={entre} clipPath={`url(#${id}-t${k})`} fill={dif > 0 ? "var(--erro)" : "var(--ok)"} opacity={0.11} />;
            })}
            <path d={ca} fill="none" stroke={a.cor} strokeWidth={1.7} strokeLinecap="round" strokeLinejoin="round" />
            <path d={cb} fill="none" stroke={b.cor} strokeWidth={1.7} strokeLinecap="round" strokeLinejoin="round" />
          </g>
          {[a, b].map((s, j) => (
            <g key={s.nome} className="rotulo-anima" style={{ animationDelay: `${450 + j * 120}ms` }}>
              {s.valores.map((v, i) => <circle key={i} cx={x(i)} cy={y(v)} r={sobre === i ? 3.6 : 2.2} fill="var(--cartao)" stroke={s.cor} strokeWidth={1.4} />)}
              <text x={x(n - 1) + 8} y={y(s.valores[n - 1]) + 4} className="grafico-rotulo grafico-rotulo-forte" style={{ fill: s.cor }}>{Math.round(s.valores[n - 1])}</text>
            </g>
          ))}
          {sobre !== null && <line x1={x(sobre)} x2={x(sobre)} y1={topo} y2={altura - base} stroke="var(--borda-forte)" />}
        </svg>
      )}
      {sobre !== null && largura > 0 && (
        <div className="grafico-tip" style={{ left: Math.max(110, Math.min(largura - 110, x(sobre))), top: Math.max(40, Math.min(y(a.valores[sobre]), y(b.valores[sobre]))) }}>
          <small>{nomes?.[sobre] ?? categorias[sobre]}</small>
          {(detalhe ? detalhe(sobre) : [`${a.nome}: ${a.valores[sobre].toFixed(1)}`, `${b.nome}: ${b.valores[sobre].toFixed(1)}`]).map((t) => <span key={t}>{t}</span>)}
        </div>
      )}
    </div>
  );
}
