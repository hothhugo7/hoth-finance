import { Fragment, useEffect, useMemo, useState } from "react";
import { ChevronDown, ChevronRight, ChevronsDownUp, ChevronsUpDown, FileSpreadsheet, Printer, Sheet, X } from "lucide-react";
import { useAcesso } from "../acesso";
import { api, bonito, ContaDre, DetalheDre, dataBR, dinheiro, Dre, LinhaDre, MESES_CURTOS, MESES_NOMES, percentual, valorCurto } from "../api";
import { Carregando, NumeroAnimado, useAviso } from "../components/ui";
import { RelatorioDre } from "./RelatorioDre";
import { OpcoesImpressao, OpcoesRelatorio } from "../components/OpcoesImpressao";
import { Comentario } from "../components/Comentario";
import { FiltroPeriodo, usePeriodo } from "../components/Periodo";
import { useDemoTabela } from "../components/Demo";

type Modo = "mensal" | "acumulado";
const soma = (v: number[], meses: number[]) => meses.reduce((s, m) => s + (v[m - 1] ?? 0), 0);
const reais = (v: number) => (Math.abs(v) < 0.005 ? "—" : `${v < 0 ? "−" : ""}${dinheiro(Math.abs(v))}`);
const nomeLinha = (n: string) => bonito(n.replace(/\s*\(\s*[=+\-]\s*\)\s*$/, ""));
const faixa = (de: number, ate: number) => Array.from({ length: ate - de + 1 }, (_, i) => de + i);
/** Variação atual × comparado. Despesa (os dois negativos) é lida pelo tamanho: subir = "+" em vermelho, cair = "−" em
 *  verde. Receita e resultado: subir = "+" em verde. `pct`: em % do comparado; senão em R$. */
const Delta = ({ v, a, pct = false }: { v: number; a: number; pct?: boolean }) => {
  const despesa = a < 0 && v <= 0;
  const d = despesa ? Math.abs(v) - Math.abs(a) : v - a;
  const x = pct ? (a ? d / Math.abs(a) : null) : d;
  if (x === null || !isFinite(x) || Math.abs(x) < (pct ? 0.0005 : 0.005)) return <span className="mudo">—</span>;
  const bom = despesa ? x < 0 : x > 0;
  return <em className={bom ? "pos" : "neg"}>{x > 0 ? "+" : "−"}{pct ? percentual(Math.abs(x)) : dinheiro(Math.abs(x))}</em>;
};

export function DreGerencial() {
  const avisar = useAviso();
  const { podeGravar } = useAcesso();
  const [gerando, setGerando] = useState(false);
  const planilha = async () => {
    setGerando(true);
    try { avisar("ok", (await api.planilhaGerada()).detalhe); } catch (e) { avisar("erro", (e as Error).message); } finally { setGerando(false); }
  };
  const [d, setD] = useState<Dre | null>(null);
  const [modo, setModo] = useState<Modo>("mensal");
  const [verPct, setVerPct] = useState(false);
  const [abertos, setAbertos] = useState<Set<string>>(new Set());
  const [detalhe, setDetalhe] = useState<{ conta: ContaDre; meses: number[] } | null>(null);
  const regua = useDemoTabela();
  const [exportando, setExportando] = useState(false);
  // impressão: Comparado (mês a mês) ou Acumulado; Analítico (com as contas) ou Sintético (só grupos e resultados)
  const [impressao, setImpressao] = useState<OpcoesRelatorio>({ modo: "mensal", nivel: "analitico" });
  const [escolhendo, setEscolhendo] = useState(false);
  const imprimir = () => { setEscolhendo(false); setTimeout(() => window.print(), 80); };

  useEffect(() => {
    api.dre().then(setD).catch((e) => avisar("erro", (e as Error).message));
  }, [avisar]);

  const { de, ate } = usePeriodo(d?.meses_fechados || 12, 12);
  const meses = useMemo(() => (d ? faixa(de, ate) : []), [d, de, ate]);
  // período anterior de mesmo tamanho (ex.: jul–set → abr–jun); sem meses antes de janeiro, não há comparação
  const anteriores = useMemo(() => (de - meses.length >= 1 ? faixa(de - meses.length, de - 1) : []), [de, meses.length]);
  if (!d || !ate) return <section className="pagina"><Carregando texto="Montando a DRE…" /></section>;

  const base = d.linhas.find((l) => l.tipo === "grupo" && l.base) as Extract<LinhaDre, { tipo: "grupo" }> | undefined;
  const fat = (ms: number[]) => (base ? soma(base.valores, ms) : 0);
  const grupo = (cod: string) => d.linhas.find((l) => l.tipo === "grupo" && l.codigo === cod) as Extract<LinhaDre, { tipo: "grupo" }> | undefined;
  const resultado = (texto: string) => d.linhas.find((l) => l.tipo === "resultado" && l.nome.toUpperCase().includes(texto));
  const valor = (l: { valores: number[] } | undefined, ms: number[]) => (l ? soma(l.valores, ms) : 0);
  const margem = (ms: number[]) => valor(grupo("01"), ms) + valor(grupo("02"), ms) + valor(grupo("03"), ms);
  const ebitda = (ms: number[]) => valor(resultado("EBITDA"), ms);
  const lucro = (ms: number[]) => valor(resultado("LÍQUIDO") ?? resultado("LIQUIDO"), ms);
  const fechado = (m: number) => m <= d.meses_fechados;
  const opcoes = MESES_NOMES.map((n, i) => <option key={n} value={i + 1}>{n}{fechado(i + 1) ? "" : " (em aberto)"}</option>);
  const temAnt = anteriores.length > 0;
  const texto = `${de === ate ? MESES_NOMES[de - 1] : `${MESES_NOMES[de - 1]} a ${MESES_NOMES[ate - 1].toLowerCase()}`} de ${d.ano}`;

  const cartoes: [string, number, number | null, string][] = [
    ["Faturamento", fat(meses), temAnt ? fat(anteriores) : null, `${meses.length} ${meses.length > 1 ? "meses" : "mês"}`],
    ["Margem bruta", margem(meses), temAnt ? margem(anteriores) : null, `${percentual(fat(meses) ? margem(meses) / fat(meses) : 0)} do fat.`],
    ["Despesas operacionais", ebitda(meses) - margem(meses), temAnt ? ebitda(anteriores) - margem(anteriores) : null, `${percentual(fat(meses) ? Math.abs(ebitda(meses) - margem(meses)) / fat(meses) : 0)} do fat.`],
    ["EBITDA", ebitda(meses), temAnt ? ebitda(anteriores) : null, `margem ${percentual(fat(meses) ? ebitda(meses) / fat(meses) : 0)}`],
    ["Lucro líquido", lucro(meses), temAnt ? lucro(anteriores) : null, `margem ${percentual(fat(meses) ? lucro(meses) / fat(meses) : 0)}`],
  ];
  const grupos = d.linhas.filter((l) => l.tipo === "grupo").map((l) => (l as { codigo: string }).codigo);
  const alternar = (cod: string) => setAbertos((a) => { const n = new Set(a); if (n.has(cod)) n.delete(cod); else n.add(cod); return n; });

  const exportar = async () => {
    setExportando(true);
    try { avisar("ok", (await api.dreExcel(de, ate)).detalhe); } catch (e) { avisar("erro", (e as Error).message); } finally { setExportando(false); }
  };

  // célula de valor: em R$ ou em % do faturamento do(s) mesmo(s) mês(es)
  const celula = (v: number, ms: number[], forte = false, cls = "", mes?: number) => {
    const f = fat(ms);
    const txt = verPct ? (f ? percentual(v / f) : "—") : reais(v);
    return <td className={`num ${cls} ${v < -0.005 && forte ? "neg-forte" : ""}`} data-mes={mes}>{txt}</td>;
  };

  const linhaValores = (v: number[], orc: number[] | null, forte = false) => modo === "mensal" ? (
    <>{meses.map((m) => <Fragment key={m}>{celula(v[m - 1], [m], forte, "", m)}</Fragment>)}
      {celula(soma(v, meses), meses, forte, "col-total")}
      <td className="num mudo col-pct">{fat(meses) ? percentual(soma(v, meses) / fat(meses)) : "—"}</td></>
  ) : (
    <>{celula(soma(v, meses), meses, forte)}
      <td className="num mudo">{fat(meses) ? percentual(soma(v, meses) / fat(meses)) : "—"}</td>
      {temAnt && <>{celula(soma(v, anteriores), anteriores)}<td className="num"><Delta v={soma(v, meses)} a={soma(v, anteriores)} /></td>
        <td className="num"><Delta v={soma(v, meses)} a={soma(v, anteriores)} pct /></td></>}
      <td className="num">{orc ? reais(soma(orc, meses)) : <span className="mudo">—</span>}</td>
      <td className="num">{orc && soma(orc, meses) ? <Delta v={soma(v, meses)} a={soma(orc, meses)} /> : <span className="mudo">—</span>}</td></>
  );

  return (
    <section className="pagina pagina-larga dre-pagina">
      <header className="pagina-cab">
        <div className="pagina-titulo">
          <h1>DRE Gerencial</h1>
          <p className="sub">{texto} · regra da DRE gerencial · clique numa conta para ver de onde vem o valor</p>
        </div>
        <div className="acoes-cab nao-imprimir">
          <button className="botao discreto" disabled={exportando} onClick={exportar}><FileSpreadsheet size={15} /> Excel</button>
          <button className="botao discreto" onClick={() => setEscolhendo(true)}><Printer size={15} /> Imprimir / PDF</button>
          {podeGravar && <button className="botao discreto" disabled={gerando} onClick={planilha}
                  title="Capa, DRE, DFC e Lançamentos, só com valores — para reunião e contador"><Sheet size={15} aria-hidden="true" /> {gerando ? "Gerando…" : "Planilha completa"}</button>}
        </div>
      </header>

      <div className="barra-caixa nao-imprimir">
        <FiltroPeriodo padrao={d.meses_fechados} limite={12} />
      </div>
      {meses.some((m) => !fechado(m)) && <p className="mini alerta">O período inclui mês em aberto (a Capa diz {d.meses_fechados} meses fechados): os valores ainda podem mudar.</p>}

      <div className="grade-metricas grade-cinco">
        {cartoes.map(([t, v, ant, det]) => (
          <div className="metrica" key={t}>
            <span className="metrica-rotulo">{t}</span>
            <strong className="metrica-valor"><NumeroAnimado texto={valorCurto(v)} /></strong>
            <span className="metrica-detalhe">{ant !== null ? <><Delta v={v} a={ant} pct /> vs {MESES_CURTOS[anteriores[0] - 1]}{anteriores.length > 1 ? `–${MESES_CURTOS[anteriores[anteriores.length - 1] - 1]}` : ""} · </> : null}{det}</span>
          </div>
        ))}
      </div>

      <div className="bloco">
        <div className="bloco-cab">
          <span>Demonstração do resultado{modo === "acumulado" ? " · acumulado do período" : ""}</span>
          <span className="acoes-cab nao-imprimir">
            {temAnt || modo === "mensal" ? null : <small>sem período anterior para comparar</small>}
            <div className="segmentos segmentos-pequenos">
              <button className={modo === "mensal" ? "ativo" : ""} onClick={() => setModo("mensal")}>Mensal</button>
              <button className={modo === "acumulado" ? "ativo" : ""} onClick={() => setModo("acumulado")}>Acumulado</button>
            </div>
            <div className="segmentos segmentos-pequenos" title="Valores em reais ou em % do faturamento do mês">
              <button className={!verPct ? "ativo" : ""} onClick={() => setVerPct(false)}>R$</button>
              <button className={verPct ? "ativo" : ""} onClick={() => setVerPct(true)}>% fat.</button>
            </div>
            <button className="botao discreto" title="Abrir todos os grupos" onClick={() => setAbertos(new Set(grupos))}><ChevronsUpDown size={14} /></button>
            <button className="botao discreto" title="Recolher todos os grupos" onClick={() => setAbertos(new Set())}><ChevronsDownUp size={14} /></button>
          </span>
        </div>
        <div className={`tabela-rolagem tabela-dre demo ${modo === "mensal" ? "demo-fixas" : ""}`}>
          {regua.estilo}
          <table {...regua.tabela}>
            <thead><tr><th>Conta</th>
              {modo === "mensal" ? <>{meses.map((m) => <th key={m} className="num" title={`${MESES_NOMES[m - 1]}${fechado(m) ? "" : " (em aberto)"}`}>{MESES_CURTOS[m - 1]}{fechado(m) ? "" : "*"}</th>)}<th className="num col-total" title="Total do período">Total</th><th className="num col-pct" title="do faturamento">% fat.</th></>
                : <><th className="num">Realizado</th><th className="num">% fat.</th>
                  {temAnt && <><th className="num">Anterior</th><th className="num">Δ R$</th><th className="num">Δ %</th></>}
                  <th className="num">Orçado</th><th className="num">Δ orçado</th></>}
            </tr></thead>
            <tbody>
              {d.linhas.map((l, i) => l.tipo === "resultado" ? (
                <tr key={`r${i}`} className="linha-resultado"><td title={nomeLinha(l.nome)}>{nomeLinha(l.nome)}</td>{linhaValores(l.valores, null, true)}</tr>
              ) : (
                <Fragment key={l.codigo}>
                  <tr className={`linha-grupo clicavel ${abertos.has(l.codigo) ? "aberto" : ""}`} onClick={() => alternar(l.codigo)} aria-expanded={abertos.has(l.codigo)}>
                    <td title={nomeLinha(l.nome)}><ChevronRight size={14} className="demo-seta" /> {nomeLinha(l.nome)} <span className="demo-qtd">{l.contas.length}</span></td>
                    {linhaValores(l.valores, l.orcado)}
                  </tr>
                  {abertos.has(l.codigo) && l.contas.map((c) => (
                    <tr key={c.codigo} className={`linha-conta clicavel ${detalhe?.conta.codigo === c.codigo ? "selecionada" : ""}`}
                        onClick={(e) => { const m = Number((e.target as HTMLElement).closest("td")?.dataset.mes); setDetalhe({ conta: c, meses: m ? [m] : meses }); }}>
                      <td title={`${c.codigo} ${bonito(c.conta)} · clique num mês para ver só ele`}><span className="demo-codigo">{c.codigo}</span> {bonito(c.conta)}
                        {c.origem === "manual" && <span className="selo-origem" title="Valor digitado na aba DRE Manual">manual</span>}
                        {c.meses_com_ajuste.some((m) => meses.includes(m)) && <span className="selo-origem" title="Tem ajuste na aba Ajustes DRE">ajuste</span>}</td>
                      {linhaValores(c.valores, c.orcado)}
                    </tr>
                  ))}
                </Fragment>
              ))}
            </tbody>
          </table>
        </div>
        {regua.leitura}
        <p className="nota form-nota">Clique numa conta para ver de onde vem o valor do período, ou num mês dela para ver só aquele mês. Valores com o sinal da DRE (despesa negativa). Variações: receita e resultado em verde quando sobem; despesa mostra o quanto o gasto subiu (+, vermelho) ou caiu (−, verde).
          {meses.some((m) => !fechado(m)) ? " * mês em aberto." : ""}</p>
      </div>

      {detalhe && <PainelConta conta={detalhe.conta} meses={detalhe.meses} fatPeriodo={fat(detalhe.meses)} aoFechar={() => setDetalhe(null)} />}
      <RelatorioDre d={d} meses={meses} anteriores={anteriores} modo={impressao.modo} nivel={impressao.nivel} />
      {escolhendo && <OpcoesImpressao titulo="Imprimir / PDF da DRE" periodo={texto} valor={impressao} aoMudar={setImpressao}
                                      aoImprimir={imprimir} aoFechar={() => setEscolhendo(false)} acumulado="com período anterior e orçado" />}
    </section>
  );
}

/** Painel lateral: o que forma o valor da conta no período, mês a mês, com a origem de cada número. */
function PainelConta({ conta, meses, fatPeriodo, aoFechar }: { conta: ContaDre; meses: number[]; fatPeriodo: number; aoFechar: () => void }) {
  const [x, setX] = useState<DetalheDre | null>(null);
  const [erro, setErro] = useState("");
  const [soContam, setSoContam] = useState(true);
  useEffect(() => {
    setX(null);
    setErro("");
    api.dreDetalhe(conta.conta, meses).then(setX).catch((e) => setErro((e as Error).message));
  }, [conta.conta, meses]);
  useEffect(() => {
    const esc = (e: KeyboardEvent) => e.key === "Escape" && aoFechar();
    window.addEventListener("keydown", esc);
    return () => window.removeEventListener("keydown", esc);
  }, [aoFechar]);
  const maior = x ? Math.max(...meses.map((m) => Math.abs(x.por_mes[m] ?? 0)), 1) : 1;
  const itens = x ? x.itens.filter((i) => !soContam || i.conta) : [];
  const fora = x ? x.itens.filter((i) => !i.conta).length : 0;

  return (
    <>
      <div className="gaveta-fundo nao-imprimir" onClick={aoFechar} />
      <aside className="gaveta nao-imprimir" role="dialog" aria-label={`Detalhe de ${conta.conta}`}>
        <div className="gaveta-cab">
          <div><small className="mudo">{conta.codigo} · {conta.origem === "manual" ? "DRE Manual" : "lançamentos"}</small><h3>{conta.conta}</h3></div>
          <button className="icone" aria-label="Fechar" onClick={aoFechar}><X size={16} /></button>
        </div>
        {erro ? <div className="gaveta-corpo"><p>{erro}</p></div> : !x ? <Carregando texto="Buscando os lançamentos…" /> : (
          <div className="gaveta-corpo">
            <div className="grade-metricas">
              <div className="metrica"><span className="metrica-rotulo">Na DRE</span><strong className="metrica-valor">{reais(x.total)}</strong>
                <span className="metrica-detalhe">{fatPeriodo ? `${percentual(Math.abs(x.total) / fatPeriodo)} do faturamento` : ""}</span></div>
              <div className="metrica"><span className="metrica-rotulo">Itens que formam</span><strong className="metrica-valor">{x.itens.filter((i) => i.conta).length}</strong>
                <span className="metrica-detalhe">{x.fecha ? <em className="pos">soma = valor da DRE ✓</em> : <em className="neg">soma {reais(x.soma_itens)} ≠ DRE</em>}</span></div>
            </div>
            <div className="gaveta-meses">
              {meses.map((m) => (
                <div key={m} className="gaveta-mes"><span>{MESES_CURTOS[m - 1]}</span>
                  <span className="fio"><i style={{ width: `${(Math.abs(x.por_mes[m] ?? 0) / maior) * 100}%`, background: (x.por_mes[m] ?? 0) < 0 ? "var(--cor-2)" : "var(--cor-1)" }} /></span>
                  <span className="num">{reais(x.por_mes[m] ?? 0)}</span></div>
              ))}
            </div>
            {fora > 0 && <label className="nota"><input type="checkbox" checked={!soContam} onChange={(e) => setSoContam(!e.target.checked)} /> mostrar também os {fora} lançamento(s) que não entram na DRE</label>}
            <div className="gaveta-itens">
              {meses.map((m) => {
                const doMes = itens.filter((i) => i.mes === m);
                if (!doMes.length) return null;
                return (
                  <div key={m}>
                    <div className="gaveta-mes-titulo"><span>{MESES_NOMES[m - 1]}</span><span className="num">{reais(x.por_mes[m] ?? 0)}</span></div>
                    {doMes.map((i, n) => (
                      <div key={n} className={`gaveta-item ${i.conta ? "" : "fora"}`}>
                        <div className="gaveta-item-linha">
                          <span className="gaveta-item-desc">{i.tipo === "lancamento" ? dataBR(i.data) : i.tipo === "manual" ? "DRE Manual" : "Ajuste"} · {i.descricao}</span>
                          <span className={`num ${i.valor < 0 ? "" : "pos"}`}>{reais(i.valor)}</span>
                        </div>
                        <small className="mudo">
                          {i.tipo === "lancamento" ? [i.banco, i.origem].filter(Boolean).join(" · ") : i.tipo === "ajuste" ? (i.motivo || "sem motivo informado") : "valor de competência digitado na planilha"}
                          {!i.conta && ` · não entra: ${i.motivo_fora}`}
                        </small>
                        {i.tipo === "lancamento" && i.id && <Comentario id={i.id} texto={i.observacao ?? ""} compacto />}
                      </div>
                    ))}
                  </div>
                );
              })}
              {!itens.length && <p className="nota vazio">Nada nesta conta no período.</p>}
            </div>
          </div>
        )}
      </aside>
    </>
  );
}
