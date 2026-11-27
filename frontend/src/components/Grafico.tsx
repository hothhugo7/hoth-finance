import { MouseEvent, useEffect, useId, useRef, useState } from "react";
import { dinheiro, valorEixo } from "../api";

export type Serie = { nome: string; valores: number[]; tracejada?: boolean; area?: boolean; cor?: string };

const MARGEM = { esquerda: 60, direita: 14, topo: 16, base: 26 };

/** Divisões redondas do eixo (1, 2, 2,5, 5 x 10^n). */
function escala(minimo: number, maximo: number, partes = 4) {
  const bruto = (maximo - minimo || Math.abs(maximo) || 1) / partes;
  const potencia = 10 ** Math.floor(Math.log10(bruto));
  const f = bruto / potencia;
  const passo = (f <= 1 ? 1 : f <= 2 ? 2 : f <= 2.5 ? 2.5 : f <= 5 ? 5 : 10) * potencia;
  const de = Math.floor(minimo / passo) * passo;
  const ate = Math.ceil(maximo / passo) * passo;
  const marcas: number[] = [];
  for (let v = de; v <= ate + passo / 2; v += passo) marcas.push(v);
  return { de, ate, marcas };
}

/** Curva suave que não passa do valor real entre dois meses (interpolação monotônica). */
export function curva(p: [number, number][]) {
  if (p.length < 3) return p.map(([x, y], i) => `${i ? "L" : "M"}${x} ${y}`).join(" ");
  const d = p.slice(0, -1).map(([x, y], i) => (p[i + 1][1] - y) / (p[i + 1][0] - x));
  const m = p.map((_, i) => (i === 0 ? d[0] : i === p.length - 1 ? d[i - 1] : d[i - 1] * d[i] <= 0 ? 0 : (2 * d[i - 1] * d[i]) / (d[i - 1] + d[i])));
  let s = `M${p[0][0].toFixed(1)} ${p[0][1].toFixed(1)}`;
  for (let i = 0; i < p.length - 1; i++) {
    const h = (p[i + 1][0] - p[i][0]) / 3;
    s += ` C${(p[i][0] + h).toFixed(1)} ${(p[i][1] + m[i] * h).toFixed(1)} ${(p[i + 1][0] - h).toFixed(1)} ${(p[i + 1][1] - m[i + 1] * h).toFixed(1)} ${p[i + 1][0].toFixed(1)} ${p[i + 1][1].toFixed(1)}`;
  }
  return s;
}

export function Grafico({ series, rotulos, nomes, altura = 206, faixa, selecionado, aoSelecionar, formato, eixo = valorEixo, marcadores, rotuloFinal }: {
  marcadores?: boolean;              // ponto discreto em cada mês da série principal
  rotuloFinal?: (v: number) => string; // valor do último mês escrito ao lado do ponto
  series: Serie[];
  rotulos: string[];                 // eixo: Jan, Fev...
  nomes: string[];                   // dica: Janeiro de 2026...
  altura?: number;
  faixa?: [number, number];          // período destacado
  selecionado?: number;
  aoSelecionar?: (i: number) => void;
  formato?: (v: number) => string;   // dica (padrão: R$)
  eixo?: (v: number) => string;      // eixo vertical (padrão: valores em R$ curtos)
}) {
  const caixa = useRef<HTMLDivElement>(null);
  const [largura, setLargura] = useState(0);
  const [sobre, setSobre] = useState<number | null>(null);
  const id = useId().replace(/:/g, "");

  useEffect(() => {
    const el = caixa.current;
    if (!el) return;
    setLargura(Math.round(el.getBoundingClientRect().width));
    const obs = new ResizeObserver(([e]) => setLargura(Math.round(e.contentRect.width)));
    obs.observe(el);
    return () => obs.disconnect();
  }, []);

  const n = rotulos.length;
  const principal = series[0]?.valores ?? [];
  const todos = series.flatMap((s) => s.valores);
  if (!n || !todos.length) return <div ref={caixa} className="grafico" style={{ height: altura }} />;
  const maior = Math.max(...todos), menor = Math.min(...todos), folga = maior - menor || Math.abs(maior) * 0.1 || 1;
  const { de, ate, marcas } = escala(menor - folga * 0.18, maior + folga * 0.12);
  const { esquerda, direita, topo, base } = MARGEM;
  const passoX = n > 1 ? (largura - esquerda - direita) / (n - 1) : 0;
  const x = (i: number) => (n > 1 ? esquerda + i * passoX : (esquerda + largura - direita) / 2);
  const y = (v: number) => topo + ((ate - v) * (altura - topo - base)) / (ate - de || 1);
  const pontos = (v: number[]) => v.map((a, i): [number, number] => [+x(i).toFixed(1), +y(a).toFixed(1)]);
  const indice = (e: MouseEvent) => {
    const r = caixa.current!.getBoundingClientRect();
    return Math.max(0, Math.min(n - 1, passoX ? Math.round((e.clientX - r.left - esquerda) / passoX) : 0));
  };
  const destaque = sobre ?? selecionado ?? n - 1;

  return (
    <div ref={caixa} className={`grafico ${aoSelecionar ? "clicavel" : ""}`} style={{ height: altura }}
         onMouseMove={(e) => setSobre(indice(e))} onMouseLeave={() => setSobre(null)}
         onClick={(e) => aoSelecionar?.(indice(e))}>
      {largura > 0 && (
        <svg width={largura} height={altura} role="img" aria-label={`Gráfico mensal: ${series.map((s) => s.nome).join(", ")}`}>
          <defs>
            <linearGradient id="grafico-area" x1="0" x2="0" y1="0" y2="1">
              <stop offset="0" stopColor="var(--serie)" stopOpacity="0.12" />
              <stop offset="1" stopColor="var(--serie)" stopOpacity="0" />
            </linearGradient>
            {/* a linha e a área se preenchem da esquerda para a direita ao abrir a tela e ao trocar a série */}
            <clipPath id={`${id}-revela`}>
              <rect key={series.map((s) => s.nome + s.valores.length).join("|")} className="revela-anima" x={0} y={0} width={largura} height={altura} />
            </clipPath>
          </defs>
          {faixa && n > 1 && (faixa[0] > 0 || faixa[1] < n - 1) && (
            <rect x={faixa[0] ? x(faixa[0]) - passoX / 2 : esquerda} y={topo}
                  width={(faixa[1] < n - 1 ? x(faixa[1]) + passoX / 2 : largura - direita) - (faixa[0] ? x(faixa[0]) - passoX / 2 : esquerda)}
                  height={altura - topo - base} fill="var(--faixa)" />
          )}
          {marcas.map((v) => (
            <g key={v}>
              <line x1={esquerda} x2={largura - direita} y1={y(v)} y2={y(v)} stroke="var(--grade)" />
              <text x={esquerda - 10} y={y(v) + 3.5} textAnchor="end" className="grafico-eixo">{eixo(v)}</text>
            </g>
          ))}
          {rotulos.map((r, i) => <text key={r} x={x(i)} y={altura - 7} textAnchor="middle" className={`grafico-eixo ${i === selecionado ? "ativo" : ""}`}>{r}</text>)}
          {series.map((s) => {
            const p = pontos(s.valores), d = curva(p);
            return (
              <g key={s.nome} clipPath={`url(#${id}-revela)`}>
                {s.area && n > 1 && <path d={`${d} L${x(n - 1)} ${y(de)} L${x(0)} ${y(de)}Z`} fill="url(#grafico-area)" />}
                <path d={d} fill="none" stroke={s.cor ?? (s.tracejada ? "var(--mudo)" : "var(--serie)")} strokeWidth={s.tracejada ? 1.1 : 1.5}
                      strokeDasharray={s.tracejada ? "3 4" : undefined} strokeLinecap="round" strokeLinejoin="round" />
              </g>
            );
          })}
          {marcadores && principal.map((v, i) => (
            <circle key={i} className="rotulo-anima" style={{ animationDelay: `${300 + i * 45}ms` }} cx={x(i)} cy={y(v)} r={2.3}
                    fill="var(--cartao)" stroke={series[0]?.cor ?? "var(--serie)"} strokeWidth={1.3} />
          ))}
          {rotuloFinal && n > 0 && (
            <text className="grafico-rotulo grafico-rotulo-forte rotulo-anima" style={{ animationDelay: "700ms" }}
                  x={x(n - 1) - 4} y={y(principal[n - 1]) - 16} textAnchor="end">{rotuloFinal(principal[n - 1])}</text>
          )}
          {(sobre !== null || selecionado !== undefined) && <line x1={x(destaque)} x2={x(destaque)} y1={topo} y2={altura - base} stroke="var(--borda-forte)" />}
          <circle cx={x(destaque)} cy={y(principal[destaque])} r={3} fill="var(--serie)" stroke="var(--cartao)" strokeWidth={1.5} />
        </svg>
      )}
      {sobre !== null && largura > 0 && (
        <div className="grafico-tip" style={{ left: Math.max(90, Math.min(largura - 90, x(sobre))), top: y(principal[sobre]) }}>
          <small>{nomes[sobre]}</small>
          {series.map((s) => <span key={s.nome}>{series.length > 1 ? `${s.nome}: ` : ""}{formato ? formato(s.valores[sobre]) : `R$ ${dinheiro(s.valores[sobre])}`}</span>)}
        </div>
      )}
    </div>
  );
}
