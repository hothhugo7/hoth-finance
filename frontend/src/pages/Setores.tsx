import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ArrowDown, ArrowLeft, ArrowUp, ChartColumn, FileUp, Layers, ListOrdered, Save, ShieldCheck, Sigma, TrendingUpDown, TriangleAlert, Upload } from "lucide-react";
import { api, ConferenciaSetores, dinheiro, MESES_NOMES, PeriodoSetores, ProdutoSetor, percentual, semAcento, valorCurto, valorEixo } from "../api";
import { Carregando, Metrica, Modal, useAviso } from "../components/ui";
import { Colunas, CORES_SETOR, CurvaAbc, Globo, Participacao, Ranking } from "../components/GraficoBarras";
import { abrirProduto, PainelProduto, useProdutoAberto } from "../components/PainelProduto";

type Papel = "geral" | "acougue" | "hortifruti" | "padaria";
const PAPEIS: { id: Papel; nome: string; dica: RegExp }[] = [
  { id: "geral", nome: "Geral", dica: /GERAL|MERCADO/ },
  { id: "acougue", nome: "Açougue", dica: /ACOUGUE/ },
  { id: "hortifruti", nome: "Hortifrúti", dica: /HORTI/ },
  { id: "padaria", nome: "Padaria", dica: /PADARIA/ },
];
const SETORES = ["Mercado", "Açougue", "Hortifrúti", "Padaria"];
const CORES = SETORES.map((s) => CORES_SETOR[s]);
const CORES_ABC = ["var(--cor-1)", "var(--cor-3)", "var(--cor-4)"];
type Aba = "visao" | "setores" | "produtos" | "abc" | "variacao" | "alertas" | "conferencia";
const ABAS: { id: Aba; rotulo: string; icone: typeof Layers }[] = [
  { id: "visao", rotulo: "Visão geral", icone: ChartColumn },
  { id: "setores", rotulo: "Por setor", icone: Layers },
  { id: "produtos", rotulo: "Produtos", icone: ListOrdered },
  { id: "abc", rotulo: "Curva ABC", icone: Sigma },
  { id: "variacao", rotulo: "Ganhos e perdas", icone: TrendingUpDown },
  { id: "alertas", rotulo: "Alertas", icone: TriangleAlert },
  { id: "conferencia", rotulo: "Conferência", icone: ShieldCheck },
];

const nomePeriodo = (p: string) => { const [a, m] = p.split("-"); return `${MESES_NOMES[+m - 1]} de ${a}`; };
const mesCurto = (p: string) => { const [a, m] = p.split("-"); return `${MESES_NOMES[+m - 1].slice(0, 3)}/${a.slice(2)}`; };
const qtde = (v: number) => v.toLocaleString("pt-BR", { maximumFractionDigits: 3 });
const qtdeTexto = (q: Record<string, number>) => Object.entries(q).map(([u, v]) => `${qtde(v)} ${u}`).join(" · ");
const pct = (v: number | null | undefined) => (v === null || v === undefined || !isFinite(v) ? "—" : percentual(v));
const pp = (v: number) => `${v >= 0 ? "+" : "−"}${Math.abs(v * 100).toFixed(2).replace(".", ",")} p.p.`;
const reais = (v: number) => `${v < 0 ? "−" : ""}R$ ${dinheiro(Math.abs(v))}`;
const variacao = (v: number | null | undefined) => (v === null || v === undefined || !isFinite(v) ? <span className="mudo">—</span> :
  <em className={v < 0 ? "neg" : "pos"}>{v < 0 ? <ArrowDown size={12} /> : <ArrowUp size={12} />} {percentual(Math.abs(v))}</em>);
/** Variação em pontos percentuais, colorida: `maiorEhMelhor = false` para custo (CMV subindo é piora). */
const variacaoPp = (v: number, maiorEhMelhor = true) => <em className={(v >= 0) === maiorEhMelhor ? "pos" : "neg"}>{pp(v)}</em>;
const delta = (v: number) => <span className={v < 0 ? "erro" : v > 0 ? "ok" : "mudo"}>{v > 0 ? "+" : ""}{reais(v)}</span>;

function abaDaUrl(): Aba {
  const p = window.location.hash.split("/"); const s = p[p.length - 1] as Aba;   // #/kpis/setores/<aba>
  return ABAS.some((a) => a.id === s) ? s : "visao";
}

export function Setores({ aoVoltar }: { aoVoltar: () => void }) {
  const avisar = useAviso();
  const [periodos, setPeriodos] = useState<{ periodo: string; venda: number; alertas: number }[] | null>(null);
  const [periodo, setPeriodo] = useState("");
  const [dados, setDados] = useState<PeriodoSetores | null>(null);
  const [importando, setImportando] = useState(false);
  const [produto, fecharProduto] = useProdutoAberto();
  const [aba, setAbaEstado] = useState<Aba>(abaDaUrl());
  const setAba = (a: Aba) => { setAbaEstado(a); history.replaceState(null, "", `#/kpis/setores/${a}`); };

  const listar = useCallback(async (escolher?: string) => {
    try {
      const r = await api.setores();
      setPeriodos(r.periodos);
      setPeriodo(escolher ?? r.periodos[r.periodos.length - 1]?.periodo ?? "");
    } catch (e) { avisar("erro", (e as Error).message); }
  }, [avisar]);
  useEffect(() => { listar(); }, [listar]);
  useEffect(() => {
    if (!periodo) { setDados(null); return; }
    setDados(null);
    api.setoresPeriodo(periodo).then(setDados).catch((e) => avisar("erro", (e as Error).message));
  }, [periodo, avisar]);

  const cabecalho = (
    <header className="pagina-cab">
      <div className="pagina-titulo">
        <button className="voltar-dashboard" onClick={aoVoltar}><ArrowLeft size={13} strokeWidth={1.8} /> Visão Executiva</button>
        <h1>Desempenho por Setor</h1>
        <p className="sub">{dados ? `${nomePeriodo(dados.periodo)} · ` : ""}Curva ABC do RET em Mercado, Açougue, Hortifrúti e Padaria{dados?.comparacao.periodo_anterior ? ` · comparado com ${nomePeriodo(dados.comparacao.periodo_anterior).toLowerCase()}` : ""}</p>
      </div>
      <div className="acoes-cab">
        {periodos && periodos.length > 0 && (
          <select className="campo" value={periodo} onChange={(e) => setPeriodo(e.target.value)} aria-label="Mês">
            {[...periodos].reverse().map((p) => <option key={p.periodo} value={p.periodo}>{nomePeriodo(p.periodo)}</option>)}
          </select>
        )}
        <button className="botao primario" onClick={() => setImportando(true)}><FileUp size={16} /> Importar Curvas ABC</button>
      </div>
    </header>
  );
  const importar = importando && <Importacao aoFechar={() => setImportando(false)} aoGravar={(p) => { setImportando(false); listar(p); }} />;

  if (!periodos) return <section className="pagina">{cabecalho}<Carregando texto="Procurando os meses importados…" /></section>;
  if (!periodos.length) {
    return (
      <section className="pagina">{cabecalho}
        <div className="bloco"><p className="nota vazio">Nenhum mês importado. Exporte do RET as 4 Curvas ABC do mês (Geral, Açougue, Hortifrúti e Padaria) e clique em “Importar Curvas ABC”.</p></div>
        {importar}
      </section>
    );
  }

  return (
    <section className="pagina">
      {cabecalho}
      <div className="config-abas" role="tablist">
        {ABAS.map(({ id, rotulo, icone: Icone }) => {
          const selo = id === "alertas" && dados ? new Set(dados.alertas.map((a) => a.codigo)).size : 0;
          return (
            <button key={id} role="tab" aria-selected={aba === id} className={`config-aba ${aba === id ? "ativa" : ""}`} onClick={() => setAba(id)}>
              <Icone size={15} /> {rotulo}{selo > 0 && <span className="selo selo-aviso">{selo}</span>}
            </button>
          );
        })}
      </div>
      {!dados ? <Carregando texto="Lendo o mês…" /> : (
        <div className="aba-conteudo" key={`${aba}-${dados.periodo}`}>
          {dados.estado !== "FINAL" && <p className="mini alerta">Este mês está bloqueado: {dados.bloqueios.join(" ")}</p>}
          {aba === "visao" && <VisaoGeral d={dados} />}
          {aba === "setores" && <PorSetor d={dados} />}
          {aba === "produtos" && <Produtos d={dados} />}
          {aba === "abc" && <AbaCurvaAbc d={dados} />}
          {aba === "variacao" && <GanhosPerdas d={dados} />}
          {aba === "alertas" && <Alertas d={dados} />}
          {aba === "conferencia" && <Conferencia d={dados} />}
        </div>
      )}
      {importar}
      {produto && dados && <PainelProduto codigo={produto} periodo={dados.periodo} aoFechar={fecharProduto} />}
    </section>
  );
}

/* ------------------------------------------------------------------ cálculos comuns */
function resumo(d: PeriodoSetores) {
  const comp = d.comparacao;
  const ant = comp.periodo_anterior;
  const vAnt = (s: string) => comp.setores[s]?.venda_anterior ?? 0;
  const lAnt = (s: string) => comp.setores[s]?.lucro_anterior ?? 0;
  const vendaAnt = SETORES.reduce((s, x) => s + vAnt(x), 0);
  const lucroAnt = SETORES.reduce((s, x) => s + lAnt(x), 0);
  const alertas = new Set(d.alertas.map((a) => a.codigo));
  const impacto = d.produtos.filter((p) => alertas.has(p.codigo) && p.lucro < 0).reduce((s, p) => s + p.lucro, 0);
  return { ant, vAnt, lAnt, vendaAnt, lucroAnt, alertas, impacto };
}

function Cartoes({ d }: { d: PeriodoSetores }) {
  const t = d.total;
  const { ant, vendaAnt, lucroAnt, alertas, impacto } = resumo(d);
  const margemAnt = vendaAnt ? lucroAnt / vendaAnt : null;
  const cmvAnt = SETORES.reduce((s, x) => s + (d.comparacao.setores[x]?.cmv_anterior ?? 0), 0);
  return (
    <div className="grade-metricas grade-cinco">
      <Metrica rotulo="Venda" valor={reais(t.venda)} detalhe={ant ? <>{variacao(t.venda / vendaAnt - 1)} vs {mesCurto(ant)}</> : `${t.produtos} produtos vendidos`} />
      <Metrica rotulo="CMV (RET)" valor={reais(t.cmv)} detalhe={ant && cmvAnt && vendaAnt ? <>{pct(t.cmv / t.venda)} da venda · {variacaoPp(t.cmv / t.venda - cmvAnt / vendaAnt, false)}</> : `${pct(t.cmv / t.venda)} da venda`} />
      <Metrica rotulo="Lucro RET" valor={reais(t.lucro)} detalhe={ant ? <>{variacao(t.lucro / lucroAnt - 1)} vs {mesCurto(ant)}</> : "venda − custo do cadastro"} />
      <Metrica rotulo="Margem RET" valor={pct(t.margem)} detalhe={ant && margemAnt !== null && t.margem !== null ? <>{variacaoPp(t.margem - margemAnt)} vs {mesCurto(ant)}</> : "lucro RET ÷ venda"} />
      <Metrica rotulo="Alertas" valor={String(alertas.size)} tom={alertas.size ? "alerta" : "ok"}
               detalhe={alertas.size ? `produtos · impacto bruto ${reais(impacto)}` : "nenhum produto"} />
    </div>
  );
}

/* ------------------------------------------------------------------ Visão geral */
function VisaoGeral({ d }: { d: PeriodoSetores }) {
  const { ant, vAnt, lAnt } = resumo(d);
  const ind = d.indicadores;
  const atual = d.periodo;
  const serie = (f: (s: string) => number, fa?: (s: string) => number | null) => [
    ...(ant && fa ? [{ nome: mesCurto(ant), valores: SETORES.map(fa), tom: "anterior" as const }] : []),
    { nome: mesCurto(atual), valores: SETORES.map(f), tom: "atual" as const },
  ];
  const legenda = ant && <span className="legenda"><span><i className="quadrado anterior" />{mesCurto(ant)}</span><span><i className="quadrado" />{mesCurto(atual)}</span></span>;
  const top = [...d.produtos].sort((a, b) => b.venda - a.venda).slice(0, 10);
  return (
    <>
      <Cartoes d={d} />
      <div className="grade-tres">
        <div className="bloco"><div className="bloco-cab">Venda por setor{legenda}</div>
          <div className="bloco-grafico"><Colunas titulo="Venda por setor" cores={CORES} categorias={SETORES} series={serie((s) => ind[s].venda, ant ? vAnt : undefined)} formato={reais} eixo={valorEixo} rotulo={valorCurto} /></div></div>
        <div className="bloco"><div className="bloco-cab">Margem RET por setor{legenda}</div>
          <div className="bloco-grafico"><Colunas titulo="Margem RET por setor" cores={CORES} categorias={SETORES} formato={(v) => pct(v)} eixo={(v) => `${Math.round(v * 100)}%`} rotulo={(v) => pct(v)}
            series={serie((s) => ind[s].margem ?? 0, ant ? (s) => d.comparacao.setores[s]?.margem_anterior ?? null : undefined)} /></div></div>
        <div className="bloco"><div className="bloco-cab">Participação na venda<small>{reais(d.total.venda)}</small></div>
          <div className="bloco-corpo"><Participacao partes={SETORES.map((s) => ({ nome: s, valor: ind[s].venda, cor: CORES_SETOR[s] }))} formato={reais} /></div></div>
      </div>
      <div className="grade-dash">
        <div className="bloco"><div className="bloco-cab">Venda e Lucro RET por setor
          <span className="legenda"><span><i className="quadrado" style={{ background: "var(--cor-1)" }} />Venda</span><span><i className="quadrado" style={{ background: "var(--cor-3)" }} />Lucro RET</span></span></div>
          <div className="bloco-grafico"><Colunas titulo="Venda e Lucro RET por setor" categorias={SETORES} formato={reais} eixo={valorEixo} rotulo={valorCurto} altura={335}
            series={[{ nome: "Venda", valores: SETORES.map((s) => ind[s].venda), cor: "var(--cor-1)" }, { nome: "Lucro RET", valores: SETORES.map((s) => ind[s].lucro), cor: "var(--cor-3)" }]} /></div></div>
        <div className="bloco"><div className="bloco-cab">10 produtos que mais venderam<small>venda do mês</small></div>
          <Ranking formato={reais} itens={top.map((p) => ({ aoAbrir: () => abrirProduto(p.codigo), nome: p.produto, detalhe: p.setor, valor: p.venda, selo: p.alertas.length > 0, cor: CORES_SETOR[p.setor] }))} /></div>
      </div>
      {ant && <Contribuicao d={d} vAnt={vAnt} lAnt={lAnt} />}
    </>
  );
}

function Contribuicao({ d, vAnt, lAnt }: { d: PeriodoSetores; vAnt: (s: string) => number; lAnt: (s: string) => number }) {
  const ind = d.indicadores;
  return (
    <div className="bloco"><div className="bloco-cab">Contribuição de cada setor para a variação<small>{nomePeriodo(d.comparacao.periodo_anterior!)} → {nomePeriodo(d.periodo)}</small></div>
      <div className="tabela-larga"><table className="tabela">
        <thead><tr><th>Setor</th><th className="num">Venda anterior</th><th className="num">Venda atual</th><th className="num">Δ Venda</th><th className="num">Venda %</th>
          <th className="num">Δ Lucro RET</th><th className="num">Δ Margem</th></tr></thead>
        <tbody>{SETORES.map((s) => {
          const ma = d.comparacao.setores[s]?.margem_anterior;
          return (
            <tr key={s}><td>{s}</td><td className="num">{reais(vAnt(s))}</td><td className="num">{reais(ind[s].venda)}</td>
              <td className="num">{delta(ind[s].venda - vAnt(s))}</td><td className="num">{variacao(vAnt(s) ? ind[s].venda / vAnt(s) - 1 : null)}</td>
              <td className="num">{delta(ind[s].lucro - lAnt(s))}</td>
              <td className="num">{ma !== null && ma !== undefined && ind[s].margem !== null ? <span className={ind[s].margem! - ma < 0 ? "erro" : "ok"}>{pp(ind[s].margem! - ma)}</span> : "—"}</td></tr>
          );
        })}</tbody>
      </table></div>
    </div>
  );
}

/* ------------------------------------------------------------------ Por setor */
function PorSetor({ d }: { d: PeriodoSetores }) {
  const [setor, setSetor] = useState("Mercado");
  const i = d.indicadores[setor];
  const { ant, vAnt, lAnt } = resumo(d);
  const doSetor = d.produtos.filter((p) => p.setor === setor);
  const alertas = new Set(d.alertas.filter((a) => a.setor === setor).map((a) => a.codigo));
  const classes = ["A", "B", "C"].map((c) => doSetor.filter((p) => p.classe === c));
  return (
    <>
      <div className="segmentos segmentos-largos">
        {SETORES.map((s) => <button key={s} className={setor === s ? "ativo" : ""} onClick={() => setSetor(s)}>{s}</button>)}
      </div>
      <div className="grade-metricas grade-cinco">
        <Metrica rotulo="Venda" valor={reais(i.venda)} detalhe={ant ? <>{variacao(i.venda / vAnt(setor) - 1)} vs {mesCurto(ant)}</> : `${pct(i.venda / d.total.venda)} da venda total`} />
        <Metrica rotulo="Lucro RET" valor={reais(i.lucro)} detalhe={ant ? <>{variacao(i.lucro / lAnt(setor) - 1)} vs {mesCurto(ant)}</> : `${pct(i.lucro / d.total.lucro)} do lucro total`} />
        <Metrica rotulo="Margem RET" valor={pct(i.margem)} detalhe={ant && i.margem !== null && d.comparacao.setores[setor]?.margem_anterior != null ? <>{variacaoPp(i.margem - d.comparacao.setores[setor].margem_anterior!)} vs {mesCurto(ant)}</> : `total da loja: ${pct(d.total.margem)}`} />
        <Metrica rotulo="Produtos vendidos" valor={String(i.produtos)} detalhe={qtdeTexto(i.qtde)} />
        <Metrica rotulo="Alertas" valor={String(alertas.size)} tom={alertas.size ? "alerta" : "ok"} detalhe="explicar na reunião" />
      </div>
      <div className="grade-dupla" key={`a-${setor}`}>
        <div className="bloco"><div className="bloco-cab">Mais vendidos<small>venda</small></div>
          <Ranking formato={reais} itens={[...doSetor].sort((a, b) => b.venda - a.venda).slice(0, 10).map((p) => ({ aoAbrir: () => abrirProduto(p.codigo), nome: p.produto, detalhe: `${qtde(p.qtde)} ${p.un}`, valor: p.venda, selo: p.alertas.length > 0, cor: CORES_SETOR[setor] }))} /></div>
        <div className="bloco"><div className="bloco-cab">Mais lucro<small>Lucro RET</small></div>
          <Ranking formato={reais} itens={[...doSetor].sort((a, b) => b.lucro - a.lucro).slice(0, 10).map((p) => ({ aoAbrir: () => abrirProduto(p.codigo), nome: p.produto, detalhe: pct(p.margem), valor: p.lucro, cor: CORES_SETOR[setor] }))} /></div>
      </div>
      <div className="grade-dupla" key={`b-${setor}`}>
        <div className="bloco"><div className="bloco-cab">Classes ABC do setor<small>classe original do RET</small></div>
          <div className="bloco-grafico"><Colunas titulo="Venda por classe ABC" cores={CORES_ABC} categorias={["A", "B", "C"]} formato={reais} eixo={valorEixo} rotulo={valorCurto} altura={200}
            series={[{ nome: "Venda", valores: classes.map((c) => c.reduce((s, p) => s + p.venda, 0)) }]} /></div>
          <table className="tabela"><tbody>{classes.map((c, n) => (
            <tr key={n}><td>Classe {"ABC"[n]}</td><td className="num">{c.length} produtos</td><td className="num">{pct(c.reduce((s, p) => s + p.venda, 0) / i.venda)} da venda</td>
              <td className="num">margem {pct(c.reduce((s, p) => s + p.venda, 0) ? c.reduce((s, p) => s + p.lucro, 0) / c.reduce((s, p) => s + p.venda, 0) : null)}</td></tr>))}</tbody></table>
        </div>
        <div className="bloco"><div className="bloco-cab">Menor margem<small>entre os 50 que mais vendem</small></div>
          <Ranking formato={(v) => pct(v)} itens={[...doSetor].sort((a, b) => b.venda - a.venda).slice(0, 50)
            .sort((a, b) => (a.margem ?? 0) - (b.margem ?? 0)).slice(0, 10).map((p) => ({ aoAbrir: () => abrirProduto(p.codigo), nome: p.produto, detalhe: reais(p.venda), valor: p.margem ?? 0, selo: p.alertas.length > 0, cor: CORES_SETOR[setor] }))} /></div>
      </div>
    </>
  );
}

/* ------------------------------------------------------------------ Produtos */
type Coluna = "venda" | "lucro" | "margem" | "variacao";
function Produtos({ d }: { d: PeriodoSetores }) {
  const [setor, setSetor] = useState("");
  const [busca, setBusca] = useState("");
  const [ordem, setOrdem] = useState<Coluna>("venda");
  const [soAlertas, setSoAlertas] = useState(false);
  const [limite, setLimite] = useState(50);
  const comp = d.comparacao;
  const lista = useMemo(() => {
    const termos = semAcento(busca).split(/\s+/).filter(Boolean);
    const ant = comp.produtos;
    const chave = (p: ProdutoSetor) => ordem === "variacao" ? (ant[p.codigo]?.venda_anterior ? p.venda / ant[p.codigo].venda_anterior! - 1 : -Infinity)
      : ordem === "margem" ? (p.margem ?? -Infinity) : p[ordem];
    return d.produtos
      .filter((p) => (!setor || p.setor === setor) && (!soAlertas || p.alertas.length) && termos.every((t) => semAcento(`${p.produto} ${p.codigo}`).includes(t)))
      .sort((a, b) => (ordem === "lucro" ? chave(a) - chave(b) : chave(b) - chave(a)));
  }, [d, comp, setor, busca, ordem, soAlertas]);
  const ROT: Record<Coluna, string> = { venda: "Maior venda", lucro: "Pior lucro", margem: "Maior margem", variacao: "Maior alta" };
  return (
    <>
      <div className="barra-caixa">
        <input className="campo" placeholder="Buscar produto ou código" value={busca} onChange={(e) => { setBusca(e.target.value); setLimite(50); }} />
        <select className="campo" value={setor} onChange={(e) => { setSetor(e.target.value); setLimite(50); }}>
          <option value="">Todos os setores</option>{SETORES.map((s) => <option key={s}>{s}</option>)}
        </select>
        <div className="segmentos">
          {(Object.keys(ROT) as Coluna[]).filter((c) => c !== "variacao" || comp.periodo_anterior)
            .map((c) => <button key={c} className={ordem === c ? "ativo" : ""} onClick={() => setOrdem(c)}>{ROT[c]}</button>)}
        </div>
        <label className="nota"><input type="checkbox" checked={soAlertas} onChange={(e) => setSoAlertas(e.target.checked)} /> só alertas</label>
      </div>
      <div className="grade-produtos">
        <div className="bloco"><div className="bloco-cab">{ROT[ordem]}{setor ? ` · ${setor}` : ""}<small>15 primeiros</small></div>
          <Ranking key={`${setor}-${ordem}-${soAlertas}-${busca}`} formato={ordem === "margem" ? (v) => pct(v) : ordem === "variacao" ? (v) => pct(v) : reais}
            itens={lista.slice(0, 15).map((p) => {
              const a = comp.produtos[p.codigo]?.venda_anterior;
              const valor = ordem === "margem" ? p.margem ?? 0 : ordem === "variacao" ? (a ? p.venda / a - 1 : 0) : p[ordem];
              return { aoAbrir: () => abrirProduto(p.codigo), nome: p.produto, detalhe: p.setor, valor, selo: p.alertas.length > 0, cor: CORES_SETOR[p.setor] };
            })} /></div>
        <div className="bloco bloco-globo"><div className="bloco-cab">Mix de produtos<small>{setor || "loja toda"}</small></div>
          <Globo />
          <div className="grade-metricas">
            <Metrica rotulo="Produtos" valor={String(lista.length)} detalhe={`de ${d.produtos.length}`} />
            <Metrica rotulo="Venda" valor={valorCurto(lista.reduce((s, p) => s + p.venda, 0))} detalhe={`média ${reais(lista.length ? lista.reduce((s, p) => s + p.venda, 0) / lista.length : 0)}`} />
          </div>
        </div>
      </div>
      <div className="bloco">
        <div className="bloco-cab">Todos os produtos<small>{lista.length} de {d.produtos.length}</small></div>
        <div className="tabela-rolagem">
          <table className="tabela">
            <thead><tr><th className="num">#</th><th>Produto</th><th>Setor</th><th className="num">Qtde</th><th className="num">Venda</th>
              {comp.periodo_anterior && <th className="num">vs anterior</th>}<th className="num">Part. no setor</th><th className="num">CMV</th><th className="num">Lucro RET</th><th className="num">Margem</th><th>Classe</th></tr></thead>
            <tbody>
              {lista.slice(0, limite).map((p, i) => {
                const ant = comp.produtos[p.codigo];
                return (
                  <tr key={p.codigo} className="linha-clicavel" onClick={() => abrirProduto(p.codigo)}>
                    <td className="num mudo">{i + 1}</td>
                    <td>{p.produto} <span className="mudo">· {p.codigo}</span> {p.alertas.length > 0 && <span className="selo-alerta">Alerta</span>}</td>
                    <td>{p.setor}</td>
                    <td className="num">{qtde(p.qtde)} {p.un}</td>
                    <td className="num">{dinheiro(p.venda)}</td>
                    {comp.periodo_anterior && <td className="num">{ant?.venda_anterior ? variacao(p.venda / ant.venda_anterior - 1) : <span className="mudo">novo</span>}</td>}
                    <td className="num">{pct(p.venda / d.indicadores[p.setor].venda)}</td>
                    <td className="num">{p.cmv === null ? "—" : dinheiro(p.cmv)}</td>
                    <td className={`num ${p.lucro < 0 ? "erro" : ""}`}>{dinheiro(p.lucro)}</td>
                    <td className="num">{pct(p.margem)}</td>
                    <td>{p.classe}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        {lista.length > limite && <button className="botao discreto" onClick={() => setLimite(limite + 200)}>Mostrar mais {Math.min(200, lista.length - limite)}</button>}
      </div>
    </>
  );
}


/* ------------------------------------------------------------------ Curva ABC */
function AbaCurvaAbc({ d }: { d: PeriodoSetores }) {
  const [setor, setSetor] = useState("");
  const ps = d.produtos.filter((p) => !setor || p.setor === setor);
  const venda = ps.reduce((s, p) => s + p.venda, 0);
  const linhas = ["A", "B", "C"].map((c) => {
    const l = ps.filter((p) => p.classe === c);
    const v = l.reduce((s, p) => s + p.venda, 0), lu = l.reduce((s, p) => s + p.lucro, 0);
    return { c, n: l.length, v, lu, m: v ? lu / v : null, ctl: l.filter((p) => p.classe_controle !== p.classe).length };
  });
  return (
    <>
      <div className="segmentos segmentos-largos">
        {["", ...SETORES].map((s) => <button key={s} className={setor === s ? "ativo" : ""} onClick={() => setSetor(s)}>{s || "Loja toda"}</button>)}
      </div>
      <div className="grade-dash" key={`abc-${setor}`}>
        <div className="bloco"><div className="bloco-cab">Curva ABC (Pareto)<small>% da venda acumulada × % dos produtos{setor ? ` · ${setor}` : ""}</small></div>
          <div className="bloco-grafico"><CurvaAbc vendas={ps.map((p) => p.venda)} altura={315} /></div></div>
        <div className="bloco"><div className="bloco-cab">Venda por classe<small>classe original do RET</small></div>
          <div className="bloco-grafico"><Colunas titulo="Venda por classe ABC" cores={CORES_ABC} categorias={["A", "B", "C"]} formato={reais} eixo={valorEixo} rotulo={valorCurto} altura={200}
            series={[{ nome: "Venda", valores: linhas.map((l) => l.v) }]} /></div>
          <table className="tabela">
            <thead><tr><th>Classe</th><th className="num">Produtos</th><th className="num">% venda</th><th className="num">Margem</th></tr></thead>
            <tbody>{linhas.map((l) => <tr key={l.c}><td>{l.c}</td><td className="num">{l.n} <span className="mudo">({pct(l.n / ps.length)})</span></td>
              <td className="num">{pct(venda ? l.v / venda : null)}</td><td className="num">{pct(l.m)}</td></tr>)}</tbody>
          </table>
        </div>
      </div>
      <p className="nota form-nota">A classe é a do RET, calculada sobre a loja toda (A até 50% da venda acumulada, B até 80%, C o restante); a conferência 50/80 deu {d.abc_diferente_do_controle} diferença(s). Filtrando um setor, a curva mostra a concentração dentro dele.</p>
    </>
  );
}

/* ------------------------------------------------------------------ Ganhos e perdas */
function GanhosPerdas({ d }: { d: PeriodoSetores }) {
  const comp = d.comparacao;
  if (!comp.periodo_anterior) {
    return <div className="bloco"><p className="nota vazio">Para comparar, importe também o mês anterior ({nomePeriodo(anteriorDe(d.periodo))}). As variações aparecem aqui sozinhas.</p></div>;
  }
  const ambos = d.produtos.filter((p) => comp.produtos[p.codigo]?.venda_anterior !== null && comp.produtos[p.codigo]?.venda_anterior !== undefined)
    .map((p) => ({ p, dv: p.venda - comp.produtos[p.codigo].venda_anterior! }));
  const novos = d.produtos.filter((p) => comp.produtos[p.codigo]?.venda_anterior == null);
  const inativos = comp.so_no_anterior ?? [];
  const mudaramSetor = d.produtos.filter((p) => comp.produtos[p.codigo]?.setor_anterior && comp.produtos[p.codigo].setor_anterior !== p.setor);
  const item = ({ p, dv }: { p: ProdutoSetor; dv: number }) => ({ aoAbrir: () => abrirProduto(p.codigo), nome: p.produto, detalhe: p.setor, valor: dv, selo: p.alertas.length > 0, cor: CORES_SETOR[p.setor] });
  return (
    <>
      <div className="grade-metricas">
        <Metrica rotulo="Venderam nos dois meses" valor={String(ambos.length)} detalhe={`Δ venda ${reais(ambos.reduce((s, x) => s + x.dv, 0))}`} />
        <Metrica rotulo="Novos no mês" valor={String(novos.length)} detalhe={`${reais(novos.reduce((s, p) => s + p.venda, 0))} em venda · sem venda em ${mesCurto(comp.periodo_anterior)}`} />
        <Metrica rotulo="Sem venda no mês" valor={String(inativos.length)} detalhe={`${reais(inativos.reduce((s, p) => s + p.venda_anterior, 0))} vendidos em ${mesCurto(comp.periodo_anterior)}`} />
        <Metrica rotulo="Mudaram de setor" valor={String(mudaramSetor.length)} detalhe="pelas Curvas ABC setoriais" />
      </div>
      <div className="grade-dupla">
        <div className="bloco"><div className="bloco-cab">Maiores ganhos<small>Δ venda em R$</small></div>
          <Ranking formato={reais} itens={[...ambos].sort((a, b) => b.dv - a.dv).filter((x) => x.dv > 0).slice(0, 12).map(item)} vazio="Nenhum produto vendeu mais." /></div>
        <div className="bloco"><div className="bloco-cab">Maiores perdas<small>Δ venda em R$</small></div>
          <Ranking formato={reais} itens={[...ambos].sort((a, b) => a.dv - b.dv).filter((x) => x.dv < 0).slice(0, 12).map(item)} vazio="Nenhum produto vendeu menos." /></div>
      </div>
      <div className="grade-dupla">
        <div className="bloco"><div className="bloco-cab">Novos no mês<small>maior venda primeiro</small></div>
          <Ranking formato={reais} itens={[...novos].sort((a, b) => b.venda - a.venda).slice(0, 12).map((p) => ({ aoAbrir: () => abrirProduto(p.codigo), nome: p.produto, detalhe: p.setor, valor: p.venda, cor: CORES_SETOR[p.setor] }))} vazio="Nenhum." /></div>
        <div className="bloco"><div className="bloco-cab">Sem venda no mês<small>venda no mês anterior</small></div>
          <Ranking formato={reais} itens={[...inativos].sort((a, b) => b.venda_anterior - a.venda_anterior).slice(0, 12).map((p) => ({ aoAbrir: () => abrirProduto(p.codigo), nome: p.produto, detalhe: p.setor, valor: p.venda_anterior, cor: CORES_SETOR[p.setor] }))} vazio="Nenhum." /></div>
      </div>
      <p className="nota form-nota">Variação por produto só quando o código aparece nos dois meses. “Novo” não quer dizer lançamento, e “sem venda” não quer dizer que saiu de linha.</p>
    </>
  );
}
const anteriorDe = (p: string) => { const [a, m] = p.split("-").map(Number); return m === 1 ? `${a - 1}-12` : `${a}-${String(m - 1).padStart(2, "0")}`; };

/* ------------------------------------------------------------------ Alertas */
function Alertas({ d }: { d: PeriodoSetores }) {
  const codigos = [...new Set(d.alertas.map((a) => a.codigo))];
  const porSetor = SETORES.map((s) => ({ nome: s, valor: new Set(d.alertas.filter((a) => a.setor === s).map((a) => a.codigo)).size }));
  const impacto = codigos.reduce((s, c) => s + Math.min(0, d.alertas.find((a) => a.codigo === c)!.lucro), 0);
  if (!codigos.length) return <div className="bloco"><p className="nota vazio">Nenhum produto em alerta neste mês.</p></div>;
  return (
    <>
      <div className="grade-dash">
        <div className="bloco"><div className="bloco-cab">Produtos em alerta por setor<small>{codigos.length} produtos · impacto bruto {reais(impacto)}</small></div>
          <div className="bloco-grafico"><Colunas titulo="Produtos em alerta por setor" cores={CORES} categorias={SETORES} series={[{ nome: "Produtos", valores: porSetor.map((p) => p.valor) }]} formato={(v) => String(v)} eixo={(v) => String(v)} altura={200} /></div></div>
        <div className="bloco"><div className="bloco-cab">Maior impacto<small>Lucro RET negativo</small></div>
          <Ranking formato={reais} itens={codigos.map((c) => d.alertas.find((a) => a.codigo === c)!).sort((a, b) => a.lucro - b.lucro).slice(0, 8)
            .map((a) => ({ aoAbrir: () => abrirProduto(a.codigo), nome: a.produto, detalhe: a.setor, valor: a.lucro }))} /></div>
      </div>
      <div className="bloco">
        <div className="bloco-cab"><span><TriangleAlert size={15} /> Alertas do mês</span><small>explicar na reunião · não bloqueiam o fechamento</small></div>
        <div className="tabela-rolagem">
          <table className="tabela">
            <thead><tr><th>Produto</th><th>Setor</th><th>Regra</th><th className="num">Qtde</th><th className="num">Venda</th><th className="num">CMV</th><th className="num">Lucro RET</th><th>Classe</th></tr></thead>
            <tbody>
              {codigos.map((c) => {
                const doProduto = d.alertas.filter((a) => a.codigo === c);
                const a = doProduto[0];
                return (
                  <tr key={c} className="linha-clicavel" onClick={() => abrirProduto(c)}>
                    <td>{a.produto} <span className="mudo">· {a.codigo}</span></td><td>{a.setor}</td>
                    <td><span className="selo-alerta">Alerta</span> {doProduto.map((x) => x.regra).join(" · ")}</td>
                    <td className="num">{qtde(a.qtde)} {a.un}</td>
                    <td className="num">{dinheiro(a.venda)}</td><td className="num">{a.cmv === null ? "—" : dinheiro(a.cmv)}</td>
                    <td className="num erro">{dinheiro(a.lucro)}</td><td>{a.classe}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>
    </>
  );
}

/* ------------------------------------------------------------------ Conferência */
function Conferencia({ d }: { d: PeriodoSetores }) {
  const fecha = d.conciliacao.every((c) => c.ok);
  return (
    <>
      <div className="grade-metricas">
        <Metrica rotulo="Estado" valor={d.estado === "FINAL" ? "Fechado" : "Bloqueado"} tom={d.estado === "FINAL" ? "ok" : "alerta"} detalhe={`processado em ${new Date(d.processado_em).toLocaleString("pt-BR")}`} />
        <Metrica rotulo="Setores × Geral" valor={fecha ? "Fecha" : "Não fecha"} tom={fecha ? "ok" : "alerta"} detalhe="produtos, venda, CMV, lucro e quantidade" />
        <Metrica rotulo="Lucro RET × venda − CMV" valor={String(d.lucro_x_venda_menos_cmv)} detalhe="diferenças acima de R$ 0,01 (o RET vale)" />
        <Metrica rotulo="Classe ABC × conferência 50/80" valor={String(d.abc_diferente_do_controle)} detalhe="diferenças (a do RET vale)" />
      </div>
      <div className="grade-dupla">
        <div className="bloco"><div className="bloco-cab">Geral = Mercado + Açougue + Hortifrúti + Padaria</div>
          <div className="tabela-larga"><table className="tabela">
            <thead><tr><th>Controle</th><th className="num">Geral</th><th className="num">Soma dos setores</th><th className="num">Diferença</th><th /></tr></thead>
            <tbody>{d.conciliacao.map((c) => (
              <tr key={c.controle}><td>{c.controle}</td><td className="num">{c.geral.toLocaleString("pt-BR")}</td><td className="num">{c.setores.toLocaleString("pt-BR")}</td>
                <td className="num">{c.diferenca.toLocaleString("pt-BR")}</td><td className={c.ok ? "ok" : "erro"}>{c.ok ? "fecha" : "não fecha"}</td></tr>))}
            </tbody>
          </table></div>
        </div>
        <div className="bloco"><div className="bloco-cab">Arquivos do RET<small>cópias guardadas em Setores\{d.periodo}</small></div>
          <div className="tabela-larga"><table className="tabela">
            <thead><tr><th>Papel</th><th>Arquivo</th><th className="num">Produtos</th><th>SHA-256</th></tr></thead>
            <tbody>{Object.entries(d.fontes).map(([p, f]) => (
              <tr key={p}><td>{PAPEIS.find((x) => x.id === p)?.nome}</td><td>{f.nome}</td><td className="num">{f.produtos}</td><td className="mudo mini">{f.sha256.slice(0, 16)}…</td></tr>))}
            </tbody>
          </table></div>
        </div>
      </div>
    </>
  );
}

function Importacao({ aoFechar, aoGravar }: { aoFechar: () => void; aoGravar: (periodo: string) => void }) {
  const avisar = useAviso();
  const anterior = new Date(new Date().getFullYear(), new Date().getMonth() - 1, 1);
  const [ano, setAno] = useState(anterior.getFullYear());
  const [mes, setMes] = useState(anterior.getMonth() + 1);
  const [arquivos, setArquivos] = useState<Partial<Record<Papel, File>>>({});
  const [soltos, setSoltos] = useState<File[]>([]);
  const [previa, setPrevia] = useState<(ConferenciaSetores & { token: string; ja_existe: boolean }) | null>(null);
  const [ocupado, setOcupado] = useState("");
  const [substituir, setSubstituir] = useState(false);
  const entrada = useRef<HTMLInputElement>(null);
  const periodo = `${ano}-${String(mes).padStart(2, "0")}`;

  const receber = (lista: FileList | null) => {
    if (!lista) return;
    const novos = { ...arquivos };
    const sobra: File[] = [];
    for (const f of Array.from(lista)) {
      const nome = semAcento(f.name);
      const papeis = PAPEIS.filter((p) => p.dica.test(nome));
      if (papeis.length === 1) novos[papeis[0].id] = f; else sobra.push(f);
    }
    setArquivos(novos);
    setSoltos(sobra);
    setPrevia(null);
  };
  const completos = PAPEIS.every((p) => arquivos[p.id]);

  const conferir = async () => {
    setOcupado("Conferindo os 4 relatórios…");
    try { setPrevia(await api.setoresPrevia(periodo, arquivos as Record<Papel, File>)); }
    catch (e) { avisar("erro", (e as Error).message); }
    finally { setOcupado(""); }
  };
  const gravar = async () => {
    if (!previa) return;
    setOcupado("Gravando…");
    try { avisar("ok", (await api.setoresGravar(previa.token, substituir)).detalhe); aoGravar(periodo); }
    catch (e) { avisar("erro", (e as Error).message); }
    finally { setOcupado(""); }
  };

  return (
    <Modal titulo="Importar Curvas ABC do RET" aoFechar={aoFechar}
           acoes={<><button className="botao" onClick={aoFechar}>Cancelar</button>
             {!previa ? <button className="botao primario" disabled={!completos || !!ocupado} onClick={conferir}>Conferir</button>
               : <button className="botao primario" disabled={previa.estado !== "FINAL" || (previa.ja_existe && !substituir) || !!ocupado} onClick={gravar}><Save size={15} /> Gravar o mês</button>}</>}>
      <div className="form-projecao">
        <label>Mês<select className="campo" value={mes} onChange={(e) => { setMes(+e.target.value); setPrevia(null); }}>
          {MESES_NOMES.map((n, i) => <option key={n} value={i + 1}>{n}</option>)}</select></label>
        <label>Ano<input className="campo campo-valor" type="number" value={ano} onChange={(e) => { setAno(+e.target.value); setPrevia(null); }} /></label>
      </div>
      <p className="nota">O relatório do RET não traz o período: confira se o mês acima é o mesmo dos 4 arquivos.</p>
      <div className={"soltar"} role="button" tabIndex={0} onClick={() => entrada.current?.click()}
           onDragOver={(e) => e.preventDefault()} onDrop={(e) => { e.preventDefault(); receber(e.dataTransfer.files); }}>
        <Upload size={24} />
        <strong>Arraste os 4 arquivos (.xls) ou clique para escolher</strong>
        <span>O setor de cada arquivo é reconhecido pelo nome (Geral, Açougue, Hortifruti, Padaria). Os arquivos do RET não são alterados.</span>
        <input ref={entrada} type="file" accept=".xls" multiple hidden onChange={(e) => { receber(e.target.files); e.target.value = ""; }} />
      </div>
      <table className="tabela"><tbody>
        {PAPEIS.map((p) => (
          <tr key={p.id}><td>{p.nome}</td>
            <td>{arquivos[p.id]?.name ?? <span className="mudo">falta</span>}
              {soltos.length > 0 && !arquivos[p.id] && (
                <select className="campo" value="" onChange={(e) => { const f = soltos[+e.target.value]; setArquivos({ ...arquivos, [p.id]: f }); setSoltos(soltos.filter((x) => x !== f)); }}>
                  <option value="">usar o arquivo…</option>{soltos.map((f, i) => <option key={f.name} value={i}>{f.name}</option>)}
                </select>)}
            </td></tr>
        ))}
      </tbody></table>
      {ocupado && <Carregando texto={ocupado} />}
      {previa && (
        <div className="conferencia-setores">
          <p className={previa.estado === "FINAL" ? "mini" : "mini alerta"}>
            {previa.estado === "FINAL" ? `✓ ${nomePeriodo(previa.periodo)}: os 4 setores somam exatamente a Geral — ${previa.total.produtos} produtos, venda R$ ${dinheiro(previa.total.venda)}.`
              : `Bloqueado: ${previa.bloqueios.join(" ")}`}
          </p>
          <table className="tabela"><thead><tr><th>Conferência</th><th className="num">Geral</th><th className="num">Soma dos setores</th><th className="num">Diferença</th><th /></tr></thead>
            <tbody>{previa.conciliacao.map((c) => (
              <tr key={c.controle}><td>{c.controle}</td><td className="num">{c.geral.toLocaleString("pt-BR")}</td><td className="num">{c.setores.toLocaleString("pt-BR")}</td>
                <td className="num">{c.diferenca.toLocaleString("pt-BR")}</td><td className={c.ok ? "ok" : "erro"}>{c.ok ? "fecha" : "não fecha"}</td></tr>))}
            </tbody></table>
          <p className="nota">{new Set(previa.alertas.map((a) => a.codigo)).size} produto(s) em alerta (lucro negativo ou CMV maior que a venda) — aparecem marcados para explicar na reunião.</p>
          {previa.ja_existe && <label className="confirma-malote"><input type="checkbox" checked={substituir} onChange={(e) => setSubstituir(e.target.checked)} /> {nomePeriodo(previa.periodo)} já foi importado: substituir (a versão atual vai para o BKP)</label>}
        </div>
      )}
    </Modal>
  );
}
