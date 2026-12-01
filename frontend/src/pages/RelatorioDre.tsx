import { FolhaImpressao } from "../components/FolhaImpressao";
import { Fragment } from "react";
import { dinheiro, Dre, LinhaDre, MESES_CURTOS, MESES_NOMES, percentual } from "../api";
import { zeradosAnomalos } from "../relatorio";
import { MarcaImpressao } from "../components/MarcaImpressao";

/** Relatório da DRE só para o papel (aparece apenas na impressão): preto e branco, A4 paisagem, marca Hoth discreta,
 *  cabeçalhos e totais em negrito, todas as contas abertas. Segue o período e o modo escolhidos na tela. */
type Grupo = Extract<LinhaDre, { tipo: "grupo" }>;
const soma = (v: number[], meses: number[]) => meses.reduce((s, m) => s + (v[m - 1] ?? 0), 0);
const valor = (v: number) => (Math.abs(v) < 0.005 ? "–" : `${v < 0 ? "−" : ""}${dinheiro(Math.abs(v))}`);
const nomeLinha = (n: string) => n.replace(/\s*\(\s*[=+\-]\s*\)\s*$/, "");

export type NivelRelatorio = "analitico" | "sintetico";

export function RelatorioDre({ d, meses, anteriores, modo, nivel = "analitico" }: { d: Dre; meses: number[]; anteriores: number[]; modo: "mensal" | "acumulado"; nivel?: NivelRelatorio }) {
  const base = d.linhas.find((l) => l.tipo === "grupo" && l.base) as Grupo | undefined;
  const fat = (ms: number[]) => (base ? soma(base.valores, ms) : 0);
  const resultado = (t: string) => d.linhas.find((l) => l.tipo === "resultado" && l.nome.toUpperCase().includes(t));
  const r = (l: LinhaDre | undefined, ms: number[]) => (l ? soma(l.valores, ms) : 0);
  const margem = (ms: number[]) => ["01", "02", "03"].reduce((s, c) => s + r(d.linhas.find((l) => l.tipo === "grupo" && l.codigo === c), ms), 0);
  const eb = r(resultado("EBITDA"), meses), lu = r(resultado("LÍQUIDO") ?? resultado("LIQUIDO"), meses);
  const f = fat(meses);
  const pct = (v: number) => (f ? `${v / f <= -0.0005 ? "−" : ""}${percentual(Math.abs(v / f))}` : "–");
  const periodo = meses.length === 1 ? `${MESES_NOMES[meses[0] - 1]} de ${d.ano}` : `${MESES_NOMES[meses[0] - 1]} a ${MESES_NOMES[meses[meses.length - 1] - 1].toLowerCase()} de ${d.ano}`;
  const temAnt = modo === "acumulado" && anteriores.length > 0;
  const varPct = (v: number, a: number) => {
    if (!a) return "–";
    const despesa = a < 0 && v <= 0;
    const x = (despesa ? Math.abs(v) - Math.abs(a) : v - a) / Math.abs(a);
    return Math.abs(x) < 0.0005 ? "–" : `${x > 0 ? "+" : "−"}${percentual(Math.abs(x))}`;
  };
  const colunas = modo === "mensal"
    ? [...meses.map((m) => MESES_CURTOS[m - 1].toUpperCase()), "TOTAL", "% FAT."]
    : ["REALIZADO", "% FAT.", ...(temAnt ? ["ANTERIOR", "VAR. %"] : []), "ORÇADO", "VAR. ORÇ."];
  // no comparado, o zero de uma conta que costuma ter valor ganha a marca "○" (conferência: ex. ACIL zerada no mês)
  let zerados = 0;
  const marcar = (v: number[]) => { const z = modo === "mensal" ? zeradosAnomalos(v, meses) : new Set<number>(); zerados += z.size; return z; };
  // % do faturamento DO MÊS, discreto ao lado do valor (a coluna % FAT. continua sendo a do período inteiro)
  const pctMes = (v: number, m: number) => { const fm = fat([m]); return fm && Math.abs(v) >= 0.005 ? `${v / fm <= -0.0005 ? "−" : ""}${percentual(Math.abs(v / fm))}` : ""; };
  const celMes = (v: number, m: number) => <>{valor(v)}{pctMes(v, m) && <small className="ri-pct">{pctMes(v, m)}</small>}</>;
  const celulasMes = (v: number[]) => { const z = marcar(v); return meses.map((m) => (z.has(m) ? <td key={m} className="ri-zerado">○ 0,00</td> : <td key={m}>{celMes(v[m - 1], m)}</td>)); };
  const linhaMensal = (v: number[]) => <>{celulasMes(v)}<td>{valor(soma(v, meses))}</td><td>{pct(soma(v, meses))}</td></>;
  const celulas = (v: number[], orc: number[] | null) => modo === "mensal"
    ? [...meses.map((m) => valor(v[m - 1])), valor(soma(v, meses)), pct(soma(v, meses))]
    : [valor(soma(v, meses)), pct(soma(v, meses)), ...(temAnt ? [valor(soma(v, anteriores)), varPct(soma(v, meses), soma(v, anteriores))] : []),
      orc && soma(orc, meses) ? valor(soma(orc, meses)) : "–", orc && soma(orc, meses) ? varPct(soma(v, meses), soma(orc, meses)) : "–"];

  return (
    <div className={`relatorio-impressao ${meses.length > 6 && modo === "mensal" ? "ri-denso" : ""}`}><FolhaImpressao>
      <header className="ri-cab">
        <MarcaImpressao />
        <div className="ri-titulo">
          <h1>Demonstração do Resultado Gerencial</h1>
          <p><strong>{d.empresa}</strong> · {periodo} · {modo === "mensal" ? "comparado mês a mês" : "acumulado do período"} · {nivel === "analitico" ? "analítico" : "sintético"}</p>
        </div>
        <div className="ri-emissao">
          <span>Emitido em {new Date().toLocaleDateString("pt-BR")} {new Date().toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" })}</span>
          <span>Meses fechados: {d.meses_fechados}{meses.some((m) => m > d.meses_fechados) ? " · inclui mês em aberto" : ""}</span>
        </div>
      </header>

      <div className="ri-resumo">
        {([["Faturamento bruto", f, ""], ["Margem bruta", margem(meses), pct(margem(meses))], ["Despesas operacionais", eb - margem(meses), pct(Math.abs(eb - margem(meses)))],
          ["EBITDA", eb, pct(eb)], ["Lucro líquido", lu, pct(lu)]] as [string, number, string][]).map(([t, v, p]) => (
          <div key={t}><span>{t}</span><strong>{v < 0 ? "−" : ""}R$ {valor(Math.abs(v))}</strong>{p && <small>{p.replace("−", "")} do faturamento</small>}</div>
        ))}
      </div>

      <table className="ri-tabela">
        <thead><tr><th>CONTA</th>{colunas.map((c) => <th key={c}>{c}</th>)}</tr></thead>
        <tbody>
          {d.linhas.map((l, i) => l.tipo === "resultado" ? (
            <tr key={`r${i}`} className="ri-resultado"><td>{nomeLinha(l.nome)}</td>{modo === "mensal" ? <>{meses.map((m) => <td key={m}>{celMes(l.valores[m - 1], m)}</td>)}<td>{valor(soma(l.valores, meses))}</td><td>{pct(soma(l.valores, meses))}</td></> : celulas(l.valores, null).map((c, j) => <td key={j}>{c}</td>)}</tr>
          ) : (
            <Fragment key={l.codigo}>
              <tr className="ri-grupo"><td>{l.codigo} · {nomeLinha(l.nome)}</td>{modo === "mensal" ? linhaMensal(l.valores) : celulas(l.valores, l.orcado).map((c, j) => <td key={j}>{c}</td>)}</tr>
              {nivel === "analitico" && l.contas.filter((c) => meses.some((m) => Math.abs(c.valores[m - 1]) >= 0.005 || Math.abs(c.orcado[m - 1]) >= 0.005)).map((c) => (
                <tr key={c.codigo} className="ri-conta"><td><span>{c.codigo}</span> {c.conta}{c.origem === "manual" ? " ¹" : ""}</td>
                  {modo === "mensal" ? linhaMensal(c.valores) : celulas(c.valores, c.orcado).map((x, j) => <td key={j}>{x}</td>)}</tr>
              ))}
            </Fragment>
          ))}
        </tbody>
      </table>
      <footer className="ri-rodape">
        <span>Hoth Finance · Hoth Solutions</span>
      </footer>
    </FolhaImpressao>
    </div>
  );
}
