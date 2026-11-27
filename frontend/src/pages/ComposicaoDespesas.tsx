import { useMemo, useState } from "react";
import { dinheiro, Dre, LinhaDre, MESES_CURTOS, MESES_NOMES, percentual, valorCurto } from "../api";
import { ParteRosca, Rosca } from "../components/GraficoBarras";

/** Composição das despesas (rascunho do Hugo): período próprio, rosca em R$ e rosca em % do faturamento, com o
 *  período anterior de mesmo tamanho num anel interno em degradê. Grupos ligados/desligados pelas caixas de marcar. */
type Grupo = Extract<LinhaDre, { tipo: "grupo" }>;
const GRUPOS: { codigo: string; nome: string; cor: string }[] = [
  { codigo: "02", nome: "Impostos", cor: "var(--cor-4)" },
  { codigo: "03", nome: "CPV", cor: "var(--cor-1)" },
  { codigo: "04", nome: "Custos indiretos", cor: "var(--cor-2)" },
  { codigo: "05", nome: "Despesas comerciais", cor: "var(--cor-7)" },
  { codigo: "06", nome: "Despesas administrativas", cor: "var(--cor-3)" },
  { codigo: "07", nome: "Despesas c/ pessoal", cor: "var(--cor-5)" },
  { codigo: "09", nome: "Despesas não operacionais", cor: "var(--cor-6)" },
  { codigo: "10", nome: "Bens e aquisições", cor: "var(--cor-8)" },
];
const faixa = (de: number, ate: number) => Array.from({ length: ate - de + 1 }, (_, i) => de + i);
const pct = (v: number) => `${(v * 100).toFixed(1).replace(".", ",")}%`;

/** Variação de despesa pelo tamanho: gastou mais = "+" vermelho; gastou menos = "−" verde. */
function Var({ atual, anterior, emPontos = false }: { atual: number; anterior: number; emPontos?: boolean }) {
  if (!anterior && !emPontos) return <span className="mudo">—</span>;
  const x = emPontos ? atual - anterior : atual / anterior - 1;
  if (Math.abs(x) < 0.0005) return <span className="mudo">=</span>;
  const txt = emPontos ? `${(Math.abs(x) * 100).toFixed(1).replace(".", ",")} p.p.` : percentual(Math.abs(x));
  return <em className={x > 0 ? "neg" : "pos"}>{x > 0 ? "+" : "−"}{txt}</em>;
}

export function ComposicaoDespesas({ d }: { d: Dre }) {
  const [de, setDe] = useState(d.meses_fechados);
  const [ate, setAte] = useState(d.meses_fechados);
  const [ligados, setLigados] = useState<Set<string>>(new Set(GRUPOS.map((g) => g.codigo)));
  const [ativo, setAtivo] = useState<number | null>(null);
  const meses = useMemo(() => faixa(de, ate), [de, ate]);
  const anteriores = de - meses.length >= 1 ? faixa(de - meses.length, de - 1) : [];
  const grupo = (c: string) => d.linhas.find((l) => l.tipo === "grupo" && l.codigo === c) as Grupo | undefined;
  const base = d.linhas.find((l) => l.tipo === "grupo" && l.base) as Grupo | undefined;
  const soma = (l: Grupo | undefined, ms: number[]) => ms.reduce((s, m) => s + Math.abs(l?.valores[m - 1] ?? 0), 0);
  const fatAt = soma(base, meses), fatAnt = soma(base, anteriores);
  const visiveis = GRUPOS.filter((g) => ligados.has(g.codigo));
  const partes: ParteRosca[] = visiveis.map((g) => ({ nome: g.nome, cor: g.cor, atual: soma(grupo(g.codigo), meses), anterior: soma(grupo(g.codigo), anteriores) }));
  const totAt = partes.reduce((s, p) => s + p.atual, 0), totAnt = partes.reduce((s, p) => s + p.anterior, 0);
  const nomePer = (ms: number[]) => (ms.length === 1 ? `${MESES_NOMES[ms[0] - 1]}` : `${MESES_CURTOS[ms[0] - 1]}–${MESES_CURTOS[ms[ms.length - 1] - 1]}`);
  const opcoes = MESES_NOMES.slice(0, Math.max(d.meses_fechados, 1)).map((n, i) => <option key={n} value={i + 1}>{n}</option>);
  const alternar = (c: string) => setLigados((s) => { const n = new Set(s); if (n.has(c)) { if (n.size > 1) n.delete(c); } else n.add(c); return n; });
  const chave = `${de}-${ate}-${[...ligados].join("")}`;

  return (
    <div className="bloco">
      <div className="bloco-cab">Composição das despesas
        <span className="acoes-cab">
          <label className="nota">Mês <select className="campo campo-pequeno" value={de} onChange={(e) => { const x = +e.target.value; setDe(x); if (x > ate) setAte(x); }}>{opcoes}</select></label>
          <label className="nota">até <select className="campo campo-pequeno" value={ate} onChange={(e) => { const x = +e.target.value; setAte(x); if (x < de) setDe(x); }}>{opcoes}</select></label>
        </span>
      </div>
      <div className="composicao">
        <div className="composicao-roscas" key={chave}>
          <div>
            <div className="composicao-titulo">R$ valor</div>
            <Rosca partes={partes} ativo={ativo} aoAtivar={setAtivo}
                   centro={{ rotulo: nomePer(meses), valor: valorCurto(totAt), detalhe: anteriores.length ? <><Var atual={totAt} anterior={totAnt} /> <span className="mudo">vs {nomePer(anteriores)}</span></> : null }}
                   formato={(p, q, qa) => [valorCurto(p.atual), `${pct(q)} das despesas`, anteriores.length ? `antes ${valorCurto(p.anterior)} (${pct(qa)})` : ""]} />
          </div>
          <div>
            <div className="composicao-titulo">% do faturamento</div>
            <Rosca partes={partes} base={{ atual: fatAt, anterior: fatAnt }} ativo={ativo} aoAtivar={setAtivo}
                   centro={{ rotulo: "do faturamento", valor: fatAt ? pct(totAt / fatAt) : "—",
                     detalhe: anteriores.length && fatAnt ? <><Var atual={totAt / fatAt} anterior={totAnt / fatAnt} emPontos /> <span className="mudo">vs {nomePer(anteriores)}</span></> : null }}
                   formato={(p, q, qa) => [pct(q), `do faturamento`, anteriores.length ? `antes ${pct(qa)}` : ""]} />
          </div>
        </div>
        <div className="composicao-lista">
          <div className="composicao-cab"><span /><span>Grupo</span><span className="num">{nomePer(meses)}</span><span className="num">% fat.</span><span className="num">{anteriores.length ? `vs ${nomePer(anteriores)}` : ""}</span></div>
          {GRUPOS.map((g) => {
            const on = ligados.has(g.codigo);
            const i = visiveis.findIndex((x) => x.codigo === g.codigo);
            const at = soma(grupo(g.codigo), meses), an = soma(grupo(g.codigo), anteriores);
            return (
              <label key={g.codigo} className={`composicao-item ${on ? "" : "desligado"} ${ativo !== null && ativo === i ? "ativo" : ""}`}
                     onMouseEnter={() => on && setAtivo(i)} onMouseLeave={() => setAtivo(null)}>
                <input type="checkbox" checked={on} onChange={() => alternar(g.codigo)} />
                <span className="composicao-nome"><i style={{ background: g.cor }} />{g.nome}</span>
                <span className="num">R$ {dinheiro(at)}</span>
                <span className="num mudo">{fatAt ? pct(at / fatAt) : "—"}</span>
                <span className="num">{anteriores.length ? <Var atual={at} anterior={an} /> : ""}</span>
              </label>
            );
          })}
          <div className="composicao-total"><span /><span>Total marcado</span><span className="num">R$ {dinheiro(totAt)}</span><span className="num">{fatAt ? pct(totAt / fatAt) : "—"}</span>
            <span className="num">{anteriores.length ? <Var atual={totAt} anterior={totAnt} /> : ""}</span></div>
          <p className="nota">Anel de fora: {nomePer(meses)}. Anel de dentro, em degradê: {anteriores.length ? nomePer(anteriores) : "sem período anterior (começa em janeiro)"}. Despesa que subiu aparece em vermelho; que caiu, em verde.</p>
        </div>
      </div>
    </div>
  );
}
