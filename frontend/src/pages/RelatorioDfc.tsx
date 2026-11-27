import { Fragment } from "react";
import { Dfc, dinheiro, MESES_CURTOS, MESES_NOMES, percentual } from "../api";
import { MarcaImpressao } from "../components/MarcaImpressao";
import { SUBTOTAIS_DFC, zeradosAnomalos } from "../relatorio";
import type { NivelRelatorio } from "./RelatorioDre";

/** DFC só para o papel (aparece apenas na impressão): mesmo padrão do relatório da DRE — preto e branco, A4 paisagem,
 *  marca Hoth Finance. Comparado (um mês por coluna, zero fora do padrão marcado com ○) ou Acumulado (período
 *  somado × período anterior do mesmo tamanho); Analítico (grupos com as contas) ou Sintético (só grupos e totais). */
const soma = (v: number[], ms: number[]) => ms.reduce((s, m) => s + (v[m - 1] ?? 0), 0);
const valor = (v: number) => (Math.abs(v) < 0.005 ? "–" : `${v < 0 ? "−" : ""}${dinheiro(Math.abs(v))}`);
const nome = (n: string) => n.replace(/\s*\(\s*[=+\-]\s*\)\s*$/, "");

export function RelatorioDfc({ d, meses, anteriores, modo, nivel }: { d: Dfc; meses: number[]; anteriores: number[]; modo: "mensal" | "acumulado"; nivel: NivelRelatorio }) {
  const entradas = d.grupos.filter((g) => g.natureza === "Entrada");
  const saidas = d.grupos.filter((g) => g.natureza === "Saída");
  const ent = (ms: number[]) => entradas.reduce((s, g) => s + soma(g.valores, ms), 0);
  const sai = (ms: number[]) => saidas.reduce((s, g) => s + soma(g.valores, ms), 0);
  const ini = (m: number) => d.bancos.reduce((s, b) => s + b.inicial[m - 1], 0);
  const fim = (m: number) => d.bancos.reduce((s, b) => s + b.final[m - 1], 0);
  const base = ent(meses);
  const pct = (v: number) => (base ? percentual(Math.abs(v) / base) : "–");
  const temAnt = modo === "acumulado" && anteriores.length > 0;
  const varPct = (v: number, a: number) => {
    if (!a) return "–";
    const x = (v - a) / Math.abs(a);
    return Math.abs(x) < 0.0005 ? "–" : `${x > 0 ? "+" : "−"}${percentual(Math.abs(x))}`;
  };
  const periodo = meses.length === 1 ? `${MESES_NOMES[meses[0] - 1]} de ${d.ano}` : `${MESES_NOMES[meses[0] - 1]} a ${MESES_NOMES[meses[meses.length - 1] - 1].toLowerCase()} de ${d.ano}`;
  const acum: Record<string, number[]> = {};
  let corrido = Array(12).fill(0) as number[];
  for (const g of d.grupos) { corrido = corrido.map((x, i) => x + g.valores[i]); acum[g.codigo] = corrido; }

  let zerados = 0;
  const linha = (v: number[], marcar: boolean) => {
    if (modo === "mensal") {
      const z = marcar ? zeradosAnomalos(v, meses) : new Set<number>();
      zerados += z.size;
      return <>{meses.map((m) => (z.has(m) ? <td key={m} className="ri-zerado">○ 0,00</td> : <td key={m}>{valor(v[m - 1])}</td>))}<td>{valor(soma(v, meses))}</td><td>{pct(soma(v, meses))}</td></>;
    }
    return <><td>{valor(soma(v, meses))}</td><td>{pct(soma(v, meses))}</td>{temAnt && <><td>{valor(soma(v, anteriores))}</td><td>{varPct(soma(v, meses), soma(v, anteriores))}</td></>}</>;
  };
  const saldo = (rotulo: string, f: (m: number) => number, total: number) => (
    <tr className="ri-saldo"><td>{rotulo}</td>
      {modo === "mensal" ? <>{meses.map((m) => <td key={m}>{valor(f(m))}</td>)}<td>{valor(total)}</td><td /></> : <><td>{valor(total)}</td><td />{temAnt && <><td /><td /></>}</>}
    </tr>
  );
  const colunas = modo === "mensal" ? [...meses.map((m) => MESES_CURTOS[m - 1].toUpperCase()), "TOTAL", "% ENTR."] : ["REALIZADO", "% ENTR.", ...(temAnt ? ["ANTERIOR", "VAR. %"] : [])];

  const corpo = (
    <tbody>
      {saldo("Saldo inicial dos bancos", ini, ini(meses[0]))}
      {d.grupos.map((g) => (
        <Fragment key={g.codigo}>
          <tr className="ri-grupo"><td>{g.codigo} · {nome(g.nome)}</td>{linha(g.valores, nivel === "sintetico")}</tr>
          {nivel === "analitico" && g.contas.filter((c) => meses.some((m) => Math.abs(c.valores[m - 1]) >= 0.005)).map((c) => (
            <tr key={c.codigo} className="ri-conta"><td><span>{c.codigo}</span> {c.conta}</td>{linha(c.valores, true)}</tr>
          ))}
          {SUBTOTAIS_DFC[g.codigo] && <tr className="ri-resultado"><td>{SUBTOTAIS_DFC[g.codigo]}</td>{linha(acum[g.codigo], false)}</tr>}
        </Fragment>
      ))}
      {d.sem_classificacao.some((v) => v) && <tr className="ri-conta"><td>Sem classificação</td>{linha(d.sem_classificacao, false)}</tr>}
      {d.conta_invalida.some((v) => v) && <tr className="ri-conta"><td>Conta inválida</td>{linha(d.conta_invalida, false)}</tr>}
      <tr className="ri-resultado"><td>Variação do saldo</td>{linha(d.total, false)}</tr>
      {saldo("Saldo final dos bancos", fim, fim(meses[meses.length - 1]))}
    </tbody>
  );

  return (
    <div className={`relatorio-impressao ${meses.length > 6 && modo === "mensal" ? "ri-denso" : ""}`}>
      <header className="ri-cab">
        <MarcaImpressao />
        <div className="ri-titulo">
          <h1>Demonstração do Fluxo de Caixa</h1>
          <p>{periodo} · pela data do pagamento · {modo === "mensal" ? "comparado mês a mês" : "acumulado do período"} · {nivel === "analitico" ? "analítico" : "sintético"}</p>
        </div>
        <div className="ri-emissao">
          <span>Emitido em {new Date().toLocaleDateString("pt-BR")} {new Date().toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" })}</span>
          <span>Meses fechados: {d.meses_fechados}{meses.some((m) => m > d.meses_fechados) ? " · inclui mês em aberto" : ""}</span>
        </div>
      </header>
      <div className="ri-resumo">
        {([["Saldo inicial", ini(meses[0])], ["Entradas", ent(meses)], ["Saídas", sai(meses)], ["Variação do saldo", soma(d.total, meses)], ["Saldo final", fim(meses[meses.length - 1])]] as [string, number][]).map(([t, v]) => (
          <div key={t}><span>{t}</span><strong>{v < 0 ? "−" : ""}R$ {valor(Math.abs(v))}</strong></div>
        ))}
      </div>
      <table className="ri-tabela">
        <thead><tr><th>CONTA</th>{colunas.map((c) => <th key={c}>{c}</th>)}</tr></thead>
        {corpo}
      </table>
      <footer className="ri-rodape">
        <span>Entrada positiva, saída negativa, pela data do pagamento (mesma conta da aba DFC). % ENTR. sobre as entradas do período. Subtotais somam os grupos acima; a variação do saldo é o total da DFC.{zerados > 0 ? " ○ zerado num mês em que a conta costuma ter valor (conferir)." : ""}</span>
        <span>Hoth Finance · Hoth Solutions</span>
      </footer>
    </div>
  );
}
