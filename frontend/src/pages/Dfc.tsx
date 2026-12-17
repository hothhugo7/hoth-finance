import { Fragment, useEffect, useMemo, useState } from "react";
import { ChevronRight, ChevronsDownUp, ChevronsUpDown, Printer } from "lucide-react";
import { api, bonito, Dfc as Dados, dinheiro, MESES_CURTOS, MESES_NOMES, percentual, valorCurto } from "../api";
import { FiltroPeriodo, usePeriodo } from "../components/Periodo";
import { Carregando, NumeroAnimado, useAviso } from "../components/ui";
import { useDemoTabela } from "../components/Demo";
import { OpcoesImpressao, OpcoesRelatorio } from "../components/OpcoesImpressao";
import { SUBTOTAIS_DFC as SUBTOTAIS } from "../relatorio";
import { RelatorioDfc } from "./RelatorioDfc";

/** DFC no formato da DRE Gerencial: grupos que abrem nas contas, mês a mês, com subtotais e o saldo dos bancos.
 *  Mesma conta da aba DFC da planilha (lançamentos pela data do pagamento, `/api/dfc`). Os subtotais são somas
 *  dos grupos acima deles; a variação do saldo é o total da DFC (inclui lançamentos sem classificação). */
type Modo = "mensal" | "acumulado";
const soma = (v: number[], ms: number[]) => ms.reduce((s, m) => s + (v[m - 1] ?? 0), 0);
const reais = (v: number) => (Math.abs(v) < 0.005 ? "—" : `${v < 0 ? "−" : ""}${dinheiro(Math.abs(v))}`);
const nome = (n: string) => bonito(n.replace(/\s*\(\s*[=+\-]\s*\)\s*$/, ""));

export function Dfc() {
  const avisar = useAviso();
  const [d, setD] = useState<Dados | null>(null);
  const [modo, setModo] = useState<Modo>("mensal");
  const [abertos, setAbertos] = useState<Set<string>>(new Set());
  const regua = useDemoTabela();
  const [impressao, setImpressao] = useState<OpcoesRelatorio>({ modo: "mensal", nivel: "analitico" });
  const [escolhendo, setEscolhendo] = useState(false);
  useEffect(() => { api.dfc().then(setD).catch((e) => avisar("erro", (e as Error).message)); }, [avisar]);
  const { de, ate } = usePeriodo(d?.meses_fechados || 12, 12);
  const meses = useMemo(() => Array.from({ length: ate - de + 1 }, (_, i) => de + i), [de, ate]);
  // período anterior de mesmo tamanho, para o acumulado impresso (jul–set × abr–jun)
  const anteriores = useMemo(() => (de - meses.length >= 1 ? Array.from({ length: meses.length }, (_, i) => de - meses.length + i) : []), [de, meses.length]);
  if (!d) return <section className="pagina"><Carregando texto="Montando a DFC…" /></section>;

  const mf = d.meses_fechados || d.ultimo_mes;
  const fechado = (m: number) => m <= mf;
  const entradas = d.grupos.filter((g) => g.natureza === "Entrada");
  const ent = (ms: number[]) => entradas.reduce((s, g) => s + soma(g.valores, ms), 0);
  const saidasGrupos = d.grupos.filter((g) => g.natureza === "Saída");
  const sai = (ms: number[]) => saidasGrupos.reduce((s, g) => s + soma(g.valores, ms), 0);
  const saldoIni = d.bancos.reduce((s, b) => s + b.inicial[de - 1], 0);
  const saldoFim = d.bancos.reduce((s, b) => s + b.final[ate - 1], 0);
  const saldoIniMes = (m: number) => d.bancos.reduce((s, b) => s + b.inicial[m - 1], 0);
  const saldoFimMes = (m: number) => d.bancos.reduce((s, b) => s + b.final[m - 1], 0);
  const controle = soma(d.sem_classificacao, meses) + soma(d.conta_invalida, meses);
  const alternar = (c: string) => setAbertos((a) => { const n = new Set(a); if (n.has(c)) n.delete(c); else n.add(c); return n; });
  const texto = `${de === ate ? MESES_NOMES[de - 1] : `${MESES_NOMES[de - 1]} a ${MESES_NOMES[ate - 1].toLowerCase()}`} de ${d.ano}`;

  // subtotais acumulados pela ordem dos grupos
  const acum: Record<string, number[]> = {};
  let corrido = Array(12).fill(0) as number[];
  for (const g of d.grupos) { corrido = corrido.map((x, i) => x + g.valores[i]); acum[g.codigo] = corrido; }

  const base = ent(meses);
  // conferência: a conta abre a consulta de Lançamentos já filtrada (período inteiro ou o mês clicado)
  const verLancamentos = (conta: string, mes: number) => {
    const ultimo = (m: number) => new Date(d.ano, m, 0).getDate();
    const a = mes || de, b = mes || ate;
    const q = new URLSearchParams({ conta, de: `${d.ano}-${String(a).padStart(2, "0")}-01`, ate: `${d.ano}-${String(b).padStart(2, "0")}-${ultimo(b)}` });
    window.location.hash = `#/lancamentos?${q}`;
  };
  const cel = (v: number, forte = false, cls = "", mes?: number) => <td className={`num ${cls} ${forte && v < -0.005 ? "neg-forte" : ""}`} data-mes={mes}>{reais(v)}</td>;
  const valores = (v: number[], forte = false) => modo === "mensal" ? (
    <>{meses.map((m) => <Fragment key={m}>{cel(v[m - 1], forte, "", m)}</Fragment>)}{cel(soma(v, meses), forte, "col-total")}
      <td className="num mudo col-pct">{base ? percentual(Math.abs(soma(v, meses)) / base) : "—"}</td></>
  ) : (
    <>{cel(soma(v, meses), forte)}<td className="num mudo">{base ? percentual(Math.abs(soma(v, meses)) / base) : "—"}</td></>
  );
  const linhaSaldo = (rotulo: string, f: (m: number) => number, total: number) => (
    <tr className="linha-saldo"><td>{rotulo}</td>
      {modo === "mensal" ? <>{meses.map((m) => <td key={m} className="num">{reais(f(m))}</td>)}<td className="num col-total">{reais(total)}</td><td className="col-pct" /></> : <><td className="num">{reais(total)}</td><td /></>}
    </tr>
  );

  return (
    <section className="pagina pagina-larga dre-pagina">
      <header className="pagina-cab">
        <div className="pagina-titulo">
          <h1>DFC</h1>
          <p className="sub">{texto} · demonstração do fluxo de caixa pela data do pagamento · regra da DFC gerencial</p>
        </div>
        <div className="acoes-cab nao-imprimir">
          <button className="botao discreto" onClick={() => setEscolhendo(true)}><Printer size={15} /> Imprimir / PDF</button>
        </div>
      </header>
      <div className="barra-caixa"><FiltroPeriodo padrao={mf} limite={12} fechados={mf} /></div>
      {meses.some((m) => !fechado(m)) && <p className="mini alerta">O período inclui mês em aberto: os valores ainda podem mudar.</p>}
      {Math.abs(controle) > 0.005 && <p className="mini alerta">R$ {reais(controle)} no período sem classificação ou com conta inválida — corrija em Lançamentos.</p>}

      <div className="grade-metricas grade-cinco">
        {([["Saldo inicial", saldoIni, `início de ${MESES_CURTOS[de - 1].toLowerCase()}`],
          ["Entradas", ent(meses), "recebido no período"],
          ["Saídas", sai(meses), "sem transferências entre contas"],
          ["Variação do saldo", soma(d.total, meses), "todas as contas, com movimentações"],
          ["Saldo final", saldoFim, `fim de ${MESES_CURTOS[ate - 1].toLowerCase()}, pelo sistema`]] as [string, number, string][]).map(([t, v, det]) => (
          <div className={`metrica ${(t === "Variação do saldo" || t === "Saldo final") && v < 0 ? "metrica-erro" : ""}`} key={t}>
            <span className="metrica-rotulo">{t}</span><strong className="metrica-valor"><NumeroAnimado texto={valorCurto(v)} /></strong><span className="metrica-detalhe">{det}</span>
          </div>
        ))}
      </div>

      <div className="bloco">
        <div className="bloco-cab">
          <span>Demonstração do fluxo de caixa{modo === "acumulado" ? " · acumulado do período" : ""}</span>
          <span className="acoes-cab">
            <div className="segmentos segmentos-pequenos">
              <button className={modo === "mensal" ? "ativo" : ""} onClick={() => setModo("mensal")}>Mensal</button>
              <button className={modo === "acumulado" ? "ativo" : ""} onClick={() => setModo("acumulado")}>Acumulado</button>
            </div>
            <button className="botao discreto" title="Abrir todos os grupos" onClick={() => setAbertos(new Set(d.grupos.map((g) => g.codigo)))}><ChevronsUpDown size={14} /></button>
            <button className="botao discreto" title="Recolher todos os grupos" onClick={() => setAbertos(new Set())}><ChevronsDownUp size={14} /></button>
          </span>
        </div>
        <div className={`tabela-rolagem tabela-dre demo ${modo === "mensal" ? "demo-fixas" : ""}`}>
          {regua.estilo}
          <table {...regua.tabela}>
            <thead><tr><th>Conta</th>
              {modo === "mensal" ? <>{meses.map((m) => <th key={m} className="num" title={`${MESES_NOMES[m - 1]}${fechado(m) ? "" : " (em aberto)"}`}>{MESES_CURTOS[m - 1]}{fechado(m) ? "" : "*"}</th>)}<th className="num col-total" title="Total do período">Total</th></> : <th className="num">Realizado</th>}
              <th className="num col-pct" title="das entradas">% ent.</th></tr></thead>
            <tbody>
              {linhaSaldo("Saldo inicial dos bancos", saldoIniMes, saldoIni)}
              {d.grupos.map((g) => (
                <Fragment key={g.codigo}>
                  <tr className={`linha-grupo clicavel ${abertos.has(g.codigo) ? "aberto" : ""}`} onClick={() => alternar(g.codigo)} aria-expanded={abertos.has(g.codigo)}>
                    <td title={nome(g.nome)}><ChevronRight size={14} className="demo-seta" /> {nome(g.nome)} <span className="demo-qtd">{g.contas.length}</span></td>
                    {valores(g.valores)}
                  </tr>
                  {abertos.has(g.codigo) && g.contas.map((c) => (
                    <tr key={c.codigo} className="linha-conta clicavel" onClick={(e) => verLancamentos(c.conta, Number((e.target as HTMLElement).closest("td")?.dataset.mes) || 0)}>
                      <td title={`${c.codigo} ${bonito(c.conta)} · clique para ver os lançamentos (num mês: só ele)`}><span className="demo-codigo">{c.codigo}</span> {bonito(c.conta)}</td>{valores(c.valores)}</tr>
                  ))}
                  {SUBTOTAIS[g.codigo] && <tr className="linha-resultado"><td title={SUBTOTAIS[g.codigo]}>{SUBTOTAIS[g.codigo]}</td>{valores(acum[g.codigo], true)}</tr>}
                </Fragment>
              ))}
              {d.sem_classificacao.some((v) => v) && <tr className="linha-conta"><td>Sem classificação</td>{valores(d.sem_classificacao)}</tr>}
              {d.conta_invalida.some((v) => v) && <tr className="linha-conta"><td>Conta inválida</td>{valores(d.conta_invalida)}</tr>}
              <tr className="linha-resultado"><td>Variação do saldo</td>{valores(d.total, true)}</tr>
              {linhaSaldo("Saldo final dos bancos", saldoFimMes, saldoFim)}
            </tbody>
          </table>
        </div>
        {regua.leitura}
        <p className="nota form-nota">Clique numa conta para conferir os lançamentos do período, ou num mês dela para ver só aquele mês. Entrada positiva, saída negativa. Os subtotais somam os grupos acima deles; a variação do saldo é o total da DFC (com movimentações bancárias e lançamentos sem classificação) e liga o saldo inicial ao final.
          {meses.some((m) => !fechado(m)) ? " * mês em aberto." : ""}</p>
      </div>

      <div className="bloco">
        <div className="bloco-cab">Saldo por banco<small>saldo inicial do ano + movimento · informado = saldo do extrato</small></div>
        <div className="tabela-rolagem demo">
          <table className="tabela">
            <thead><tr><th>Banco</th><th className="num">Início de {MESES_CURTOS[de - 1]}</th><th className="num">Movimento</th><th className="num">Fim de {MESES_CURTOS[ate - 1]}</th><th className="num">Informado</th></tr></thead>
            <tbody>
              {d.bancos.filter((b) => b.inicial[de - 1] || b.final[ate - 1] || soma(b.movimento, meses)).map((b) => {
                const info = ate < 12 ? b.informado[ate] : null;
                const dif = info !== null && info !== undefined ? info - b.final[ate - 1] : null;
                return (
                  <tr key={b.banco}>
                    <td>{b.banco} <span className="mudo">· {b.tipo}</span></td>
                    <td className="num">{reais(b.inicial[de - 1])}</td>
                    <td className="num">{reais(soma(b.movimento, meses))}</td>
                    <td className="num"><strong>{reais(b.final[ate - 1])}</strong></td>
                    <td className={`num ${dif !== null && Math.abs(dif) > 0.005 ? "erro" : ""}`}>
                      {info !== null && info !== undefined ? <>{reais(info)}{dif !== null && Math.abs(dif) > 0.005 && <small> (dif. {reais(dif)})</small>}</> : <span className="mudo">—</span>}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>
      <RelatorioDfc d={d} meses={meses} anteriores={anteriores} modo={impressao.modo} nivel={impressao.nivel} />
      {escolhendo && <OpcoesImpressao titulo="Imprimir / PDF da DFC" periodo={texto} valor={impressao} aoMudar={setImpressao}
                                      aoImprimir={() => { setEscolhendo(false); setTimeout(() => window.print(), 80); }}
                                      aoFechar={() => setEscolhendo(false)} acumulado="com o período anterior do mesmo tamanho" />}
    </section>
  );
}
