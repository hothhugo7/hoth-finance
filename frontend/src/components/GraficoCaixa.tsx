import { useId, useState } from "react";
import { curva } from "./Grafico";
import { marcas, useLargura } from "./GraficoBarras";

export type PassoCascata = { nome: string; valor: number; total?: boolean };

/** Cascata (waterfall): cada passo sobe ou desce a partir do anterior; os totais ("= …") partem do zero em branco Hoth
 *  com degradê. Entrada em verde-sálvia discreto, saída em argila; o número vem por cima. */
export function Cascata({ passos, formato, rotulo = formato, altura = 280 }: {
  passos: PassoCascata[]; formato: (v: number) => string; rotulo?: (v: number) => string; altura?: number;
}) {
  const [ref, largura] = useLargura();
  const [sobre, setSobre] = useState<number | null>(null);
  const id = useId().replace(/:/g, "");
  let acc = 0;
  const barras = passos.map((p) => {
    const de = p.total ? 0 : acc, ate = p.total ? p.valor : acc + p.valor;
    acc = p.total ? p.valor : acc + p.valor;
    return { ...p, de, ate };
  });
  const vs = barras.flatMap((b) => [b.de, b.ate]);
  const { de: mn, ate: mx, m } = marcas(Math.min(0, ...vs), Math.max(0, ...vs) * 1.1 || 1);
  const esq = 58, dir = 8, topo = 22, base = 40;
  const passo = barras.length ? Math.max(0, largura - esq - dir) / barras.length : 0;
  const lb = Math.min(46, passo * 0.58);
  const y = (v: number) => topo + ((mx - v) * (altura - topo - base)) / (mx - mn || 1);
  const cor = (b: (typeof barras)[number]) => (b.total ? "var(--serie)" : b.valor >= 0 ? "var(--cor-3)" : "var(--cor-2)");
  return (
    <div className="cascata-rolagem">
    <div ref={ref} className="grafico" style={{ height: altura }} onMouseLeave={() => setSobre(null)}>
      {largura > 0 && (
        <svg width={largura} height={altura} role="img" aria-label={`Cascata: ${passos.map((p) => p.nome).join(", ")}`}>
          <defs>
            <linearGradient id={`${id}-t`} x1="0" x2="0" y1="0" y2="1">
              <stop offset="0" stopColor="var(--serie)" stopOpacity="0.95" />
              <stop offset="1" stopColor="var(--serie)" stopOpacity="0.25" />
            </linearGradient>
          </defs>
          {m.map((v) => (
            <g key={v}>
              <line x1={esq} x2={largura - dir} y1={y(v)} y2={y(v)} stroke={v === 0 ? "var(--borda-forte)" : "var(--grade)"} />
              <text x={esq - 8} y={y(v) + 3.5} textAnchor="end" className="grafico-eixo">{formato(v)}</text>
            </g>
          ))}
          {barras.map((b, i) => {
            const x = esq + passo * (i + 0.5) - lb / 2;
            const y1 = y(Math.max(b.de, b.ate)), h = Math.max(1, Math.abs(y(b.de) - y(b.ate)));
            const prox = barras[i + 1];
            return (
              <g key={b.nome} onMouseEnter={() => setSobre(i)}>
                <rect x={esq + passo * i} y={topo} width={passo} height={altura - topo - base} fill={sobre === i ? "var(--faixa)" : "transparent"} rx={4} />
                <g className="barra-anima" style={{ animationDelay: `${i * 70}ms`, transformOrigin: `${x}px ${y(b.de)}px` }}>
                  <rect x={x} y={y1} width={lb} height={h} rx={2.5} fill={cor(b)} opacity={b.total ? 0.92 : 0.85} />
                </g>
                {prox && !prox.total && (
                  <line x1={x + lb} x2={x + passo} y1={y(b.ate)} y2={y(b.ate)} stroke="var(--mudo)" strokeDasharray="2 3" strokeWidth={0.8} />
                )}
                <text x={x + lb / 2} y={b.ate >= b.de ? y1 - 6 : y1 + h + 13} textAnchor="middle"
                      className={`grafico-rotulo rotulo-anima ${b.total ? "grafico-rotulo-forte" : ""}`} style={{ animationDelay: `${300 + i * 70}ms` }}>
                  {b.total ? (b.valor < 0 ? "−" : "") : b.valor >= 0 ? "+" : "−"}{rotulo(Math.abs(b.valor))}
                </text>
                <foreignObject x={esq + passo * i} y={altura - base + 6} width={passo} height={base - 6}>
                  <div className={`cascata-nome ${b.total ? "cascata-total" : ""} ${sobre === i ? "ativo" : ""}`}>{b.nome}</div>
                </foreignObject>
              </g>
            );
          })}
        </svg>
      )}
    </div>
    </div>
  );
}

/** Saldo: linha cheia no realizado e tracejada na tendência; abaixo de zero a área fica em vermelho discreto. */
export function SaldoTendencia({ rotulos, nomes, realizado, tendencia, formato, eixo = formato, altura = 250 }: {
  rotulos: string[]; nomes: string[]; realizado: number[]; tendencia: number[]; formato: (v: number) => string; eixo?: (v: number) => string; altura?: number;
}) {
  const [ref, largura] = useLargura();
  const [sobre, setSobre] = useState<number | null>(null);
  const id = useId().replace(/:/g, "");
  const n = rotulos.length, nr = realizado.length;
  const todos = [...realizado, ...tendencia];
  const { de, ate, m } = marcas(Math.min(0, ...todos) * 1.1, Math.max(0, ...todos) * 1.12 || 1);
  const esq = 58, dir = 16, topo = 18, base = 26;
  const px = n > 1 ? (largura - esq - dir) / (n - 1) : 0;
  const x = (i: number) => esq + i * px;
  const y = (v: number) => topo + ((ate - v) * (altura - topo - base)) / (ate - de || 1);
  const pr = realizado.map((v, i): [number, number] => [+x(i).toFixed(1), +y(v).toFixed(1)]);
  const pt = [realizado[nr - 1], ...tendencia].map((v, i): [number, number] => [+x(nr - 1 + i).toFixed(1), +y(v).toFixed(1)]);
  const dR = curva(pr), dT = curva(pt);
  const valor = (i: number) => (i < nr ? realizado[i] : tendencia[i - nr]);
  const zero = y(0);
  return (
    <div ref={ref} className="grafico" style={{ height: altura }} onMouseLeave={() => setSobre(null)}
         onMouseMove={(e) => { const r = ref.current!.getBoundingClientRect(); setSobre(Math.max(0, Math.min(n - 1, Math.round((e.clientX - r.left - esq) / (px || 1))))); }}>
      {largura > 0 && n > 1 && (
        <svg width={largura} height={altura} role="img" aria-label="Saldo realizado e tendência">
          <defs>
            <linearGradient id={`${id}-a`} gradientUnits="userSpaceOnUse" x1="0" x2="0" y1={topo} y2={altura - base}>
              <stop offset="0" stopColor="var(--serie)" stopOpacity="0.16" />
              <stop offset={Math.max(0, Math.min(1, (zero - topo) / (altura - topo - base)))} stopColor="var(--serie)" stopOpacity="0.02" />
              <stop offset={Math.max(0, Math.min(1, (zero - topo) / (altura - topo - base)))} stopColor="var(--erro)" stopOpacity="0.05" />
              <stop offset="1" stopColor="var(--erro)" stopOpacity="0.2" />
            </linearGradient>
            <clipPath id={`${id}-r`}><rect className="revela-anima" x={0} y={0} width={largura} height={altura} /></clipPath>
          </defs>
          <rect x={x(nr - 1)} y={topo} width={x(n - 1) - x(nr - 1) + 6} height={altura - topo - base} fill="var(--faixa)" opacity={0.6} />
          <text x={x(nr - 1) + 8} y={topo + 11} className="grafico-eixo">tendência</text>
          {m.map((v) => (
            <g key={v}>
              <line x1={esq} x2={largura - dir} y1={y(v)} y2={y(v)} stroke={v === 0 ? "var(--borda-forte)" : "var(--grade)"} />
              <text x={esq - 8} y={y(v) + 3.5} textAnchor="end" className="grafico-eixo">{eixo(v)}</text>
            </g>
          ))}
          {rotulos.map((r, i) => <text key={r + i} x={x(i)} y={altura - 7} textAnchor="middle" className={`grafico-eixo ${i === sobre ? "ativo" : ""}`}>{r}</text>)}
          <g clipPath={`url(#${id}-r)`}>
            <path d={`${dR} L${x(nr - 1)} ${zero} L${x(0)} ${zero}Z`} fill={`url(#${id}-a)`} />
            <path d={dR} fill="none" stroke="var(--serie)" strokeWidth={1.6} strokeLinecap="round" strokeLinejoin="round" />
            <path d={dT} fill="none" stroke="var(--serie)" strokeWidth={1.3} strokeDasharray="3 4" strokeLinecap="round" opacity={0.75} />
          </g>
          {Array.from({ length: n }, (_, i) => (
            <circle key={i} className="rotulo-anima" style={{ animationDelay: `${300 + i * 40}ms` }} cx={x(i)} cy={y(valor(i))} r={i === sobre ? 3.4 : 2.3}
                    fill={i < nr ? "var(--cartao)" : "var(--fundo)"} stroke={valor(i) < 0 ? "var(--erro)" : "var(--serie)"} strokeWidth={1.3} />
          ))}
          {sobre !== null && <line x1={x(sobre)} x2={x(sobre)} y1={topo} y2={altura - base} stroke="var(--borda-forte)" />}
        </svg>
      )}
      {sobre !== null && largura > 0 && (
        <div className="grafico-tip" style={{ left: Math.max(90, Math.min(largura - 90, x(sobre))), top: y(valor(sobre)) }}>
          <small>{nomes[sobre]}{sobre >= nr ? " · tendência" : ""}</small><span>{formato(valor(sobre))}</span>
        </div>
      )}
    </div>
  );
}
