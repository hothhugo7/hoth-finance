import { useEffect, useMemo, useState } from "react";
import { api, dinheiro, Dre, LinhaDre, MESES_CURTOS, MESES_NOMES, percentual, valorCurto, valorEixo } from "../api";
import { Grafico } from "../components/Grafico";
import { ColunasLinha, IndiceDuplo, VariacaoLinha } from "../components/GraficoBarras";
import { ComposicaoDespesas } from "./ComposicaoDespesas";
import { Carregando, Metrica, useAviso } from "../components/ui";
import { FiltroPeriodo, usePeriodo } from "../components/Periodo";

/** Evolução dos indicadores mês a mês. Tudo sai da DRE (/api/dre), a mesma regra da DRE Gerencial e do Dashboard:
 *  aqui só se compara mês com mês. Sem dados de 2025 na planilha, a comparação anual aparece como indisponível. */
type Grupo = Extract<LinhaDre, { tipo: "grupo" }>;
type VisaoEbitda = "reais" | "acumulado";
const faixa = (de: number, ate: number) => Array.from({ length: ate - de + 1 }, (_, i) => de + i);
const reais = (v: number) => `${v < 0 ? "−" : ""}R$ ${dinheiro(Math.abs(v))}`;
const pct = (v: number | null) => (v === null || !isFinite(v) ? "—" : `${v < -0.0005 ? "−" : v > 0.0005 ? "+" : ""}${percentual(Math.abs(v))}`);
const pctSimples = (v: number) => `${v < -0.0005 ? "−" : ""}${percentual(Math.abs(v))}`;
const pp = (v: number) => `${v >= 0 ? "+" : "−"}${Math.abs(v * 100).toFixed(1).replace(".", ",")} p.p.`;

/** Tendência linear (mínimos quadrados) dos valores, para a linha tracejada. */
function tendencia(v: number[]) {
  const n = v.length;
  if (n < 2) return v.slice();
  const mx = (n - 1) / 2, my = v.reduce((s, x) => s + x, 0) / n;
  const b = v.reduce((s, y, i) => s + (i - mx) * (y - my), 0) / v.reduce((s, _, i) => s + (i - mx) ** 2, 0);
  return v.map((_, i) => my + b * (i - mx));
}


export function EvolucaoFinanceira() {
  const avisar = useAviso();
  const [d, setD] = useState<Dre | null>(null);
  const [visao, setVisao] = useState<VisaoEbitda>("reais");

  useEffect(() => {
    api.dre().then(setD).catch((e) => avisar("erro", (e as Error).message));
  }, [avisar]);
  const { de, ate } = usePeriodo(d?.meses_fechados || 12, 12);
  const meses = useMemo(() => (d ? faixa(de, ate) : []), [d, de, ate]);
  if (!d) return <section className="pagina"><Carregando texto="Calculando a evolução…" /></section>;

  const grupo = (cod: string) => d.linhas.find((l) => l.tipo === "grupo" && l.codigo === cod) as Grupo | undefined;
  const base = d.linhas.find((l) => l.tipo === "grupo" && l.base) as Grupo | undefined;
  const resultado = (t: string) => d.linhas.find((l) => l.tipo === "resultado" && l.nome.toUpperCase().includes(t));
  const v = (l: LinhaDre | undefined, m: number) => (l ? l.valores[m - 1] ?? 0 : 0);
  const fat = (m: number) => v(base, m);
  const orc = (m: number) => base?.orcado[m - 1] ?? 0;
  const ebitda = (m: number) => v(resultado("EBITDA"), m);
  const margemBruta = (m: number) => v(grupo("01"), m) + v(grupo("02"), m) + v(grupo("03"), m);
  const despOp = (m: number) => ebitda(m) - margemBruta(m);           // negativo
  const mom = (f: (m: number) => number, m: number) => (m > 1 && f(m - 1) ? f(m) / f(m - 1) - 1 : null);

  const rotulos = meses.map((m) => MESES_CURTOS[m - 1]);
  const nomes = meses.map((m) => `${MESES_NOMES[m - 1]} de ${d.ano}`);
  const fats = meses.map(fat), ebs = meses.map(ebitda);
  const temOrc = meses.some((m) => orc(m));
  const total = (f: (m: number) => number) => meses.reduce((s, m) => s + f(m), 0);
  const ultimo = meses[meses.length - 1], primeiro = meses[0];
  const crescimento = fat(primeiro) ? fat(ultimo) / fat(primeiro) - 1 : null;
  const desvioOrc = temOrc ? total(fat) - total(orc) : null;
  const opcoes = MESES_NOMES.map((n, i) => <option key={n} value={i + 1}>{n}{i + 1 > d.meses_fechados ? " (em aberto)" : ""}</option>);

  // EBITDA: mensal (colunas + margem) ou acumulado no período
  let acc = 0;
  const serieEbitda = visao === "reais" ? ebs : ebs.map((x) => (acc += x));

  // Faturamento × despesas: índice com base 100 no primeiro mês; meses em que a despesa cresceu mais que a receita
  const indice = (f: (m: number) => number) => meses.map((m) => (f(primeiro) ? (Math.abs(f(m)) / Math.abs(f(primeiro))) * 100 : 0));
  const alertas = meses.filter((m) => m > 1).map((m) => {
    const pAnt = fat(m - 1) ? Math.abs(despOp(m - 1)) / fat(m - 1) : 0, pAt = fat(m) ? Math.abs(despOp(m)) / fat(m) : 0;
    const cf = mom(fat, m), cd = mom((x) => Math.abs(despOp(x)), m);
    return { m, pAnt, pAt, cf, cd, piorou: pAt - pAnt > 0.0005 };
  }).filter((a) => meses.includes(a.m));


  return (
    <section className="pagina">
      <header className="pagina-cab">
        <div className="pagina-titulo">
          <h1>Evolução Financeira</h1>
          <p className="sub">{MESES_NOMES[de - 1]} a {MESES_NOMES[ate - 1].toLowerCase()} de {d.ano} · mês a mês, com os números da DRE Gerencial</p>
        </div>
      </header>
      <div className="barra-caixa">
        <FiltroPeriodo padrao={d.meses_fechados} limite={12} />
      </div>
      {meses.length < 2 && <p className="mini alerta">Escolha pelo menos dois meses para ver a evolução.</p>}

      <div className="grade-metricas grade-cinco">
        <Metrica rotulo="Faturamento médio" valor={valorCurto(total(fat) / meses.length)} detalhe={`por mês · ${valorCurto(total(fat))} no período`} />
        <Metrica rotulo={`${MESES_CURTOS[ultimo - 1]} × ${MESES_CURTOS[primeiro - 1]}`} valor={pct(crescimento)}
                 tom={crescimento === null ? undefined : crescimento >= 0 ? "ok" : "erro"} detalhe="faturamento do último mês contra o primeiro" />
        <Metrica rotulo="EBITDA no período" valor={valorCurto(total(ebitda))} detalhe={`margem ${total(fat) ? pctSimples(total(ebitda) / total(fat)) : "—"}`} />
        <Metrica rotulo="Desvio do orçado" valor={desvioOrc === null ? "—" : `${desvioOrc < 0 ? "−" : "+"}${valorCurto(Math.abs(desvioOrc))}`}
                 tom={desvioOrc === null ? undefined : desvioOrc >= 0 ? "ok" : "erro"} detalhe={desvioOrc === null ? "sem orçamento de faturamento" : "faturamento realizado − previsto"} />
        <Metrica rotulo="Variação anual (YoY)" valor="—" detalhe={`indisponível: a planilha só tem ${d.ano}`} />
      </div>

      <div className="grade-dash">
        <div className="bloco"><div className="bloco-cab">Faturamento mensal
          <span className="legenda"><span><i />Realizado</span>{temOrc && <span><i className="tracejada" />Orçado</span>}<span><i className="tracejada" style={{ borderTopColor: "var(--cor-4)" }} />Tendência</span></span></div>
          <div className="bloco-grafico">
            <Grafico altura={240} rotulos={rotulos} nomes={nomes} marcadores rotuloFinal={valorCurto}
                     series={[{ nome: "Realizado", valores: fats, area: true }, ...(temOrc ? [{ nome: "Orçado", valores: meses.map(orc), tracejada: true }] : []),
                       ...(meses.length > 2 ? [{ nome: "Tendência", valores: tendencia(fats), tracejada: true, cor: "var(--cor-4)" }] : [])]} />
          </div>
        </div>
        <div className="bloco"><div className="bloco-cab">Variação mensal do faturamento<small>contra o mês anterior (MoM)</small></div>
          <div className="bloco-grafico">
            <VariacaoLinha categorias={rotulos} nomes={nomes} altura={240} valores={meses.map((m) => mom(fat, m))}
                            formato={(x) => pct(x)} eixo={(x) => `${Math.round(x * 100)}%`}
                            detalhes={meses.map((m) => (m > 1 ? `${valorCurto(fat(m))} · antes ${valorCurto(fat(m - 1))} (${reais(fat(m) - fat(m - 1))})` : null))} />
          </div>
        </div>
      </div>

      <div className="grade-dash">
        <div className="bloco"><div className="bloco-cab">EBITDA{visao === "acumulado" ? " acumulado" : " e margem EBITDA"}
          <span className="acoes-cab">
            {visao !== "acumulado" && <span className="legenda"><span><i className="quadrado" style={{ background: "var(--serie)" }} />EBITDA</span><span><i style={{ borderTopColor: "var(--cor-4)", borderTopWidth: 2 }} />Margem</span></span>}
            <div className="segmentos">
              <button className={visao !== "acumulado" ? "ativo" : ""} onClick={() => setVisao("reais")}>Mensal</button>
              <button className={visao === "acumulado" ? "ativo" : ""} onClick={() => setVisao("acumulado")}>Acumulado</button>
            </div>
          </span></div>
          <div className="bloco-grafico">
            {visao === "acumulado" ? (
              <Grafico key="acumulado" altura={240} rotulos={rotulos} nomes={nomes} formato={reais} marcadores rotuloFinal={valorCurto}
                       series={[{ nome: "EBITDA acumulado", valores: serieEbitda, area: true, cor: "var(--cor-1)" }]} />
            ) : (
              <ColunasLinha key="mensal" categorias={rotulos} nomes={nomes} altura={240}
                            colunas={{ nome: "EBITDA", valores: ebs, cor: "var(--serie)" }}
                            linha={{ nome: "Margem EBITDA", valores: meses.map((m) => (fat(m) ? ebitda(m) / fat(m) : 0)), cor: "var(--cor-4)" }}
                            formatoColuna={reais} eixoColuna={valorEixo} formatoLinha={pctSimples} eixoLinha={(x) => `${Math.round(x * 100)}%`} />
            )}
          </div>
        </div>
        <div className="bloco"><div className="bloco-cab">Variação mensal do EBITDA<small>em R$, contra o mês anterior</small></div>
          <div className="bloco-grafico">
            <VariacaoLinha categorias={rotulos} nomes={nomes} altura={240} valores={meses.map((m) => (m > 1 ? ebitda(m) - ebitda(m - 1) : null))}
                            formato={reais} eixo={valorEixo} rotulo={(x) => `${x < 0 ? "−" : "+"}${valorEixo(Math.abs(x)).replace(" mil", "k")}`}
                            detalhes={meses.map((m) => (m > 1 ? `EBITDA ${valorCurto(ebitda(m))} · antes ${valorCurto(ebitda(m - 1))}` : null))} />
          </div>
        </div>
      </div>

      <ComposicaoDespesas d={d} />

      <div className="grade-dash">
        <div className="bloco"><div className="bloco-cab">Faturamento × despesas operacionais
          <span className="legenda"><span><i style={{ borderTopColor: "var(--cor-1)", borderTopWidth: 2 }} />Faturamento</span><span><i style={{ borderTopColor: "var(--cor-2)", borderTopWidth: 2 }} />Despesas operacionais</span></span></div>
          <div className="bloco-grafico">
            <IndiceDuplo categorias={rotulos} nomes={nomes} altura={300}
                         a={{ nome: "Faturamento", valores: indice(fat), cor: "var(--cor-1)" }} b={{ nome: "Despesas operacionais", valores: indice(despOp), cor: "var(--cor-2)" }}
                         detalhe={(i) => [`Faturamento ${indice(fat)[i].toFixed(1).replace(".", ",")} · ${valorCurto(fat(meses[i]))}`,
                                          `Despesas ${indice(despOp)[i].toFixed(1).replace(".", ",")} · ${valorCurto(Math.abs(despOp(meses[i])))}`]} />
          </div>
          <p className="nota form-nota">{MESES_NOMES[primeiro - 1]} = 100. Área vermelha: a despesa andou acima do faturamento; verde: abaixo.</p>
        </div>
        <div className="bloco"><div className="bloco-cab">Despesa operacional em % do faturamento<small>contra o mês anterior</small></div>
          <div className="lista-evolucao">
            {(() => {
              const todos = alertas.flatMap((a) => [a.pAt, a.pAnt]);
              const min = Math.min(...todos) * 0.92, max = Math.max(...todos) * 1.04;
              const pos = (v: number) => `${((v - min) / (max - min || 1)) * 100}%`;
              return alertas.map((a, k) => (
                <div key={a.m} className="linha-evolucao">
                  <span>{MESES_NOMES[a.m - 1]}</span>
                  <span className="regua">
                    <i className="regua-trilho" />
                    <i className="regua-faixa" style={{ left: pos(Math.min(a.pAt, a.pAnt)), width: `calc(${pos(Math.max(a.pAt, a.pAnt))} - ${pos(Math.min(a.pAt, a.pAnt))})`,
                      background: a.piorou ? "var(--erro)" : "var(--ok)", animationDelay: `${k * 50}ms` }} />
                    <i className="regua-antes" style={{ left: pos(a.pAnt) }} title={`antes ${pctSimples(a.pAnt)}`} />
                    <i className="regua-agora" style={{ left: pos(a.pAt), borderColor: a.piorou ? "var(--erro)" : "var(--ok)" }} />
                  </span>
                  <span className="num"><strong>{pctSimples(a.pAt)}</strong></span>
                  <span className={`etiqueta ${a.piorou ? "neg" : "pos"}`}>{pp(a.pAt - a.pAnt)}</span>
                </div>
              ));
            })()}
            {!alertas.length && <p className="nota vazio">Escolha um período a partir de fevereiro para comparar mês a mês.</p>}
          </div>
          {alertas.length > 0 && <p className="nota form-nota">○ mês anterior · ● mês atual. Vermelho: a despesa cresceu mais que a receita; verde: dentro do ritmo.</p>}
        </div>
      </div>

      <div className="bloco"><div className="bloco-cab">Indicadores mês a mês<small>MoM = contra o mês anterior · YoY indisponível (só {d.ano})</small></div>
        <div className="tabela-rolagem">
          <table className="tabela">
            <thead><tr><th>Mês</th><th className="num">Faturamento</th><th className="num">MoM</th><th className="num">Orçado</th><th className="num">Desvio</th>
              <th className="num">Margem bruta</th><th className="num">Despesas op.</th><th className="num">% fat.</th><th className="num">EBITDA</th><th className="num">Margem EBITDA</th><th className="num">MoM EBITDA</th></tr></thead>
            <tbody>
              {meses.map((m) => {
                const mf = mom(fat, m), me = m > 1 ? ebitda(m) - ebitda(m - 1) : null;
                const desvio = orc(m) ? fat(m) - orc(m) : null;
                return (
                  <tr key={m}>
                    <td>{MESES_NOMES[m - 1]}{m > d.meses_fechados ? " *" : ""}</td>
                    <td className="num">{dinheiro(fat(m))}</td>
                    <td className="num">{mf === null ? <span className="mudo">—</span> : <em className={mf >= 0 ? "pos" : "neg"}>{pct(mf)}</em>}</td>
                    <td className="num">{orc(m) ? dinheiro(orc(m)) : <span className="mudo">—</span>}</td>
                    <td className="num">{desvio === null ? <span className="mudo">—</span> : <em className={desvio >= 0 ? "pos" : "neg"}>{reais(desvio)}</em>}</td>
                    <td className="num">{reais(margemBruta(m))}</td>
                    <td className="num">{reais(despOp(m))}</td>
                    <td className="num mudo">{fat(m) ? pctSimples(Math.abs(despOp(m)) / fat(m)) : "—"}</td>
                    <td className="num"><strong>{reais(ebitda(m))}</strong></td>
                    <td className="num">{fat(m) ? pctSimples(ebitda(m) / fat(m)) : "—"}</td>
                    <td className="num">{me === null ? <span className="mudo">—</span> : <em className={me >= 0 ? "pos" : "neg"}>{reais(me)}</em>}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>
    </section>
  );
}
